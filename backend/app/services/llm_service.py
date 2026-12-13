"""Mandatory Grok-first, Gemini-second LLM orchestration with strict validation."""
from __future__ import annotations

import json
import hashlib
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set

from ..config import settings
from ..core.exceptions import ProviderError
from ..core.logging_config import configure_logging, sanitize_text
from ..core.validators import collect_allowed_ids, parse_and_validate_llm_json
from ..models.schemas import AIInterpretation, AIResult
from .gemini_service import GeminiService
from .grok_service import GrokService

logger = configure_logging()

_SYSTEM_PROMPT = (
    "You are an enterprise procurement decision explainer for the WorkElate Renewal challenge. "
    "You ONLY interpret the question and summarize the verified deterministic facts provided in the prompt. "
    "You MUST NOT invent IDs, prices, approvals, bookings, timestamps, or facts not present in the verified data. "
    "Return strictly a valid JSON object with keys: "
    '"intent" (one of: "status_check", "price_check", "approval_check", "reservation_check", "next_action", "general_renewal"), '
    '"focus_areas" (array of short strings), '
    '"explanation" (concise evidence-grounded explanation), '
    '"decision_summary" (one-sentence summary of why the decision was reached), '
    '"recommended_next_action" (clear next step based solely on verified facts).'
)


@dataclass
class ProviderMetrics:
    provider: str
    role: str
    model: str
    configured: bool
    last_status: str = "idle"
    last_response_ms: Optional[float] = None
    request_count: int = 0
    success_count: int = 0
    failure_count: int = 0
    last_error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider": self.provider,
            "role": self.role,
            "configured": self.configured,
            "model": self.model,
            "last_status": self.last_status,
            "last_response_ms": self.last_response_ms,
            "request_count": self.request_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "last_error": self.last_error,
        }


class LLMService:
    """Enforces Grok-first, Gemini-second fallback, bounded retries, and output validation."""

    def __init__(
        self,
        grok: Optional[GrokService] = None,
        gemini: Optional[GeminiService] = None,
        max_retries: Optional[int] = None,
    ) -> None:
        self.grok = grok or GrokService(
            api_key=settings.xai_api_key,
            model=settings.grok_model,
            timeout=settings.llm_timeout_seconds,
        )
        self.gemini = gemini or GeminiService(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout=settings.llm_timeout_seconds,
        )
        self.max_retries = settings.llm_max_retries if max_retries is None else max_retries

        self.grok_metrics = ProviderMetrics(
            provider="grok",
            role="Primary",
            model=self.grok.effective_model() if isinstance(self.grok, GrokService) else self.grok.model,
            configured=self.grok.is_configured(),
        )
        self.gemini_metrics = ProviderMetrics(
            provider="gemini",
            role="Fallback",
            model=self.gemini.model,
            configured=self.gemini.is_configured(),
        )
        self._cache: Dict[str, Dict[str, Any]] = {}
        self.last_provider: Optional[str] = None

    def get_status(self) -> Dict[str, Any]:
        return {
            "priority": ["grok", "gemini"],
            "grok": self.grok_metrics.to_dict(),
            "gemini": self.gemini_metrics.to_dict(),
        }

    def _call_with_retry(
        self,
        service: Any,
        metrics: ProviderMetrics,
        user_prompt: str,
        allowed_ids: Optional[Set[str]],
        simulate_failure: Optional[str] = None,
        post_validate: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        attempts = 1 + max(0, self.max_retries)
        last_exc: Optional[ProviderError] = None

        for attempt in range(attempts):
            metrics.request_count += 1
            start = time.perf_counter()
            try:
                if simulate_failure == "timeout":
                    raise ProviderError(metrics.provider, "simulated_timeout", "Demo mode: simulated Grok timeout.")
                if simulate_failure == "api_error":
                    raise ProviderError(metrics.provider, "simulated_api_error", "Demo mode: simulated Grok API error.")
                if simulate_failure == "empty":
                    raw = ""
                elif simulate_failure == "malformed_json":
                    raw = "{not valid json"
                else:
                    raw = service.generate_json(_SYSTEM_PROMPT, user_prompt)

                parsed = parse_and_validate_llm_json(raw, allowed_ids=allowed_ids)
                if post_validate is not None:
                    post_validate(parsed)
                elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
                metrics.success_count += 1
                metrics.last_status = "ok"
                metrics.last_response_ms = elapsed_ms
                metrics.last_error = None
                return parsed
            except ProviderError as exc:
                elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
                metrics.failure_count += 1
                metrics.last_status = "error"
                metrics.last_response_ms = elapsed_ms
                metrics.last_error = sanitize_text(exc.message)
                last_exc = exc
                if exc.category in ("not_configured", "simulated_timeout", "simulated_api_error"):
                    break
            except Exception as exc:  # noqa: BLE001
                elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
                metrics.failure_count += 1
                metrics.last_status = "invalid_output"
                metrics.last_response_ms = elapsed_ms
                metrics.last_error = sanitize_text(f"Validation/parse failure: {exc}")
                last_exc = ProviderError(metrics.provider, "validation_error", metrics.last_error)
                if simulate_failure in ("empty", "malformed_json"):
                    break

            if attempt + 1 < attempts:
                time.sleep(0.25)

        assert last_exc is not None
        raise last_exc

    def run_structured(
        self,
        user_prompt: str,
        allowed_ids: Optional[Set[str]] = None,
        simulate_grok_failure: Optional[str] = None,
        cache_key: Optional[str] = None,
        post_validate: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        """Run Grok first; automatically fall back to Gemini on any Grok error or invalid JSON."""
        if cache_key and not simulate_grok_failure and cache_key in self._cache:
            cached = dict(self._cache[cache_key])
            cached["cached"] = True
            return cached

        grok_error: Optional[str] = None
        try:
            data = self._call_with_retry(
                self.grok,
                self.grok_metrics,
                user_prompt,
                allowed_ids=allowed_ids,
                simulate_failure=simulate_grok_failure,
                post_validate=post_validate,
            )
            self.last_provider = "grok"
            result = {
                "status": "ok",
                "provider_used": "grok",
                "provider_label": "Grok response",
                "fallback_triggered": False,
                "grok_error": None,
                "gemini_error": None,
                "demo_simulated_failure": bool(simulate_grok_failure),
                "cached": False,
                "data": data,
            }
            if cache_key and not simulate_grok_failure:
                self._cache[cache_key] = dict(result)
            return result
        except ProviderError as exc:
            grok_error = sanitize_text(exc.message)
            logger.warning("Grok attempt failed (%s); falling back to Gemini.", grok_error)

        try:
            data = self._call_with_retry(
                self.gemini,
                self.gemini_metrics,
                user_prompt,
                allowed_ids=allowed_ids,
                simulate_failure=None,
                post_validate=post_validate,
            )
            self.last_provider = "gemini_fallback"
            result = {
                "status": "ok",
                "provider_used": "gemini_fallback",
                "provider_label": "Gemini fallback response",
                "fallback_triggered": True,
                "grok_error": grok_error,
                "gemini_error": None,
                "demo_simulated_failure": bool(simulate_grok_failure),
                "cached": False,
                "data": data,
            }
            if cache_key and not simulate_grok_failure:
                self._cache[cache_key] = dict(result)
            return result
        except ProviderError as exc:
            gemini_error = sanitize_text(exc.message)
            logger.error("Gemini fallback also failed (%s).", gemini_error)
            self.last_provider = None
            return {
                "status": "unavailable",
                "provider_used": "none",
                "provider_label": "Both providers unavailable",
                "fallback_triggered": True,
                "grok_error": grok_error,
                "gemini_error": gemini_error,
                "demo_simulated_failure": bool(simulate_grok_failure),
                "cached": False,
                "data": None,
            }

    def analyze_question(
        self,
        question: Dict[str, Any],
        explain_payload: Dict[str, Any],
        simulate_grok_failure: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Use Grok->Gemini to classify question intent & explain deterministic verified facts."""
        allowed_ids = collect_allowed_ids(explain_payload)
        allowed_ids.add(question["id"])
        prompt_payload = {
            "question_id": question["id"],
            "question_at": explain_payload["at"],
            "question_text": question["text"],
            "access_granted": explain_payload["access_granted"],
            "verified_decision": explain_payload["scored"] if explain_payload["access_granted"] else None,
            "deterministic_summary": explain_payload["summary"],
            "rejected_evidence_sample": explain_payload["rejected_evidence"][:3],
        }
        user_prompt = (
            "Interpret this WorkElate Renewal question and explain the verified deterministic decision.\n"
            + json.dumps(prompt_payload, ensure_ascii=False)
        )
        return self.run_structured(
            user_prompt=user_prompt,
            allowed_ids=allowed_ids,
            simulate_grok_failure=simulate_grok_failure,
            cache_key=f"{question['org']}:{question['id']}",
        )

    def answer_user_question(
        self,
        user_question: str,
        explain_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Answer a user's natural-language question via Grok->Gemini grounded strictly in verified facts."""
        allowed_ids = collect_allowed_ids(explain_payload)
        resolved = explain_payload.get("resolved") or {}
        scored = explain_payload.get("scored") or {}

        if not explain_payload.get("access_granted"):
            return {
                "answer": "Access is restricted for this viewer at the selected timestamp, so renewal details cannot be disclosed.",
                "key_points": [explain_payload.get("access_reason", "No active room grant at question time.")],
                "next_step": "Verify viewer access permissions before sharing task details.",
                "citations": [],
            }

        fu = scored.get("followup") or {}
        ap = scored.get("approval") or {}
        nx = scored.get("next") or {}
        ag = scored.get("agreement") or {}
        pr = scored.get("price") or {}
        booked = bool(fu.get("receipt"))
        fu_state = fu.get("state", "open")
        nx_action = nx.get("action", "request_hold")

        if booked:
            booking_truth = (
                f"YES — THE 12 BUSES ARE RESERVED AND SECURED. Valid HOLD email was delivered by "
                f"{resolved.get('receipt_sender_name') or 'owner'} at {resolved.get('receipt_at')} to "
                f"{resolved.get('receipt_to') or ag.get('desk')}. "
                + (
                    f"State is 'late' ONLY because it was sent after internal promise {resolved.get('due_display')}, "
                    f"but BEFORE supplier cut-off {(explain_payload.get('agreement_details') or {}).get('cutoff')}. "
                    if fu_state == "late"
                    else f"State is '{fu_state}' (delivered on time by internal promise). "
                )
                + "Workflow action is 'closed' and any open reminder should be cancelled."
            )
        elif fu_state == "expired":
            booking_truth = (
                f"NO — THE BUSES ARE NOT BOOKED and the supplier cut-off "
                f"({(explain_payload.get('agreement_details') or {}).get('cutoff')}) has passed (state='expired', action='escalate')."
            )
        else:
            booking_truth = (
                f"NO — THE BUSES ARE NOT BOOKED YET. No valid delivered HOLD email has reached "
                f"{ag.get('desk')} (state='{fu_state}', internal due={resolved.get('due_display')})."
            )

        q_lower = user_question.lower()
        wants_briefing = any(
            kw in q_lower
            for kw in ("briefing", "risk", "cause", "why", "detail", "approval", "next action", "compare", "breakdown", "summary", "all")
        ) or len(user_question.split()) >= 11

        cost_comp = explain_payload.get("cost_comparison") or {}
        grounded_context = {
            "buses_secured": booked,
            "booking_status_truth": booking_truth,
            "snapshot_time_ist": explain_payload.get("at_display") or explain_payload.get("at"),
            "cutoff_time_ist": (explain_payload.get("agreement_details") or {}).get("cutoff"),
            "due_time_ist": resolved.get("due_display"),
            "ring_time_ist": resolved.get("ring_display"),
            "booking_desk": ag.get("desk"),
            "lot": ag.get("lot"),
            "viewer_name": resolved.get("viewer_name"),
            "task_title": resolved.get("task_title"),
            "owner_name": resolved.get("owner_label"),
            "handoff_status": resolved.get("handoff_status"),
            "handoff_at": resolved.get("handoff_at"),
            "receipt_sender_name": resolved.get("receipt_sender_name"),
            "receipt_to": resolved.get("receipt_to"),
            "receipt_at": resolved.get("receipt_at"),
            "receipt_first_line": resolved.get("receipt_first_line"),
            "agreement_title": resolved.get("agreement_title"),
            "riders": resolved.get("rider_details"),
            "quote_title": resolved.get("quote_title"),
            "quote_revision": resolved.get("quote_revision"),
            "letter_subject": resolved.get("letter_subject"),
            "cost_comparison": cost_comp,
            "vp_name": resolved.get("vp_name"),
            "vp_decision": resolved.get("vp_decision"),
            "finance_name": resolved.get("finance_name"),
            "finance_decision": resolved.get("finance_decision"),
            "approval_cleared": bool(ap.get("cleared")),
            "over_limit": bool(ap.get("over_limit")),
            "vp_contact_paused": bool(ap.get("paused")),
            "policy_max_bps": resolved.get("policy_max_bps"),
            "policy_year_one_limit": resolved.get("policy_year_one_limit"),
            "instruction_text": resolved.get("instruction_text"),
            "next_action": nx_action,
            "reminder_action": nx.get("reminder"),
            "scored": scored,
            "breakdown": explain_payload.get("breakdown"),
            "rejected_evidence": explain_payload.get("rejected_evidence", [])[:8],
            "deterministic_summary": explain_payload.get("summary"),
        }

        if wants_briefing:
            format_guidance = (
                "The user requested a detailed/multi-part answer or executive briefing. Directly address EVERY section they asked for "
                "(such as Risk, Root Cause, Pricing & Approvals, and Next Actions) using exact verified names, INR figures, and 12-hour IST times. "
                '"intent": "general_renewal", '
                '"focus_areas": array of 4 to 6 COMPLETE "Topic: detail" fact sentences (never bare 1-word labels; each must include concrete names, INR figures, or 12-hour IST times, e.g., '
                '"Risk: 12 buses unbooked and overdue past 3:30 PM IST with 5:00 PM IST cut-off.", '
                '"Cause: Earlier drafts, bounces, and chat claims did not qualify; handoff accepted at 4:20 PM IST.", '
                '"Approvals: Finance (Neha Iyer) cleared and VP (Vikram Shah) approved r3 at +4.09%.", '
                '"Next Action: Review price and send HOLD PN-N12 to desk before 5:00 PM IST."), '
                '"explanation": crisp 2-4 sentence executive briefing synthesizing the exact state, root cause, approval status, and immediate risk, '
                '"decision_summary": short 5-10 word headline status, '
                '"recommended_next_action": clear, actionable next step naming the responsible owner, exact action/desk/cut-off, and reminder status.\n\n'
            )
            max_bullets = 6
        else:
            format_guidance = (
                "Be concise and avoid repetition. "
                '"intent": "general_renewal", '
                '"focus_areas": array of AT MOST 3 short, high-signal fact bullets (under 14 words each), '
                '"explanation": direct 1-2 sentence summary answering ONLY what the user asked without repeating the bullets, '
                '"decision_summary": short 5-10 word headline status, '
                '"recommended_next_action": single concise sentence stating who should do what next (aligned strictly with next_action, owner_name, and approval_cleared).\n\n'
            )
            max_bullets = 3

        assistant_prompt = (
            "Answer the user's exact question as Chief, an executive procurement assistant. "
            "CRITICAL FACT RULE: Never contradict 'buses_secured' or 'booking_status_truth'. "
            "If buses_secured is true and state is 'late', explain clearly that the buses ARE reserved/secured before supplier cut-off "
            "(simply sent after the internal promise time) and the reservation follow-up is 'closed'. "
            "If buses_secured is false, never claim the buses are booked/secured — even if approvals are cleared, the buses remain unbooked until a valid HOLD email is delivered to booking_desk! "
            "Use human-readable agreement/quote titles, person names, and 12-hour IST times "
            "(e.g. '4:43 PM IST', never 24-hour timestamps or raw hex IDs like x... or lot... in prose). Base every name, amount, and status strictly on the verified facts below.\n"
            f"{format_guidance}"
            f"User question: {user_question}\n"
            f"Verified snapshot facts: {json.dumps(grounded_context, ensure_ascii=False)}"
        )

        def _post_validate_ask(parsed: Dict[str, Any]) -> None:
            combined = " ".join(
                [
                    str(parsed.get("explanation", "")),
                    str(parsed.get("decision_summary", "")),
                    str(parsed.get("recommended_next_action", "")),
                    " ".join(str(x) for x in (parsed.get("focus_areas") or [])),
                ]
            ).lower()
            if booked:
                for bad in ("not been secured", "not secured", "not booked", "not been booked", "not reserved", "no valid receipt", "no receipt"):
                    if bad in combined:
                        raise ValueError(f"LLM contradicted verified booked=True status with {bad!r}.")
                if fu_state == "late" and "overdue" in combined:
                    raise ValueError("LLM mislabeled 'late' (already booked) state as 'overdue'.")
            else:
                for positive in ("buses are booked", "buses are secured", "buses are reserved", "have been booked", "have been secured", "have been reserved"):
                    if positive in combined and f"not {positive}" not in combined:
                        raise ValueError(f"LLM falsely claimed booking when buses_secured=False ({positive!r}).")

        llm_res = self.run_structured(
            user_prompt=assistant_prompt,
            allowed_ids=allowed_ids,
            cache_key=f"ask_v4:{explain_payload.get('q')}:{user_question.strip().lower()}",
            post_validate=_post_validate_ask,
        )

        if llm_res.get("status") == "ok" and llm_res.get("data"):
            data = llm_res["data"]
            return {
                "answer": data["explanation"],
                "key_points": (data.get("focus_areas") or [])[:max_bullets],
                "next_step": data["recommended_next_action"],
                "citations": _build_human_citations(explain_payload)[:2],
            }

        # Deterministic concise fallback if external providers fail or contradict verified facts
        cutoff_disp = (explain_payload.get("agreement_details") or {}).get("cutoff") or ag.get("cutoff", "—")
        if booked:
            ans = (
                f"Yes — the 12 buses ARE reserved ({fu_state}). "
                f"{resolved.get('receipt_sender_name') or resolved.get('owner_name') or 'Owner'} delivered the HOLD email to "
                f"{resolved.get('receipt_to') or ag.get('desk')} at {resolved.get('receipt_at') or 'snapshot time'} "
                f"(before the {cutoff_disp} cut-off)."
            )
            nxt_msg = (
                "No supplier hold needed (workflow closed; cancel open reminder). "
                + (
                    "Commercial approvals are cleared."
                    if ap.get("cleared")
                    else "Separate Finance/VP price sign-off is still pending."
                )
            )
        else:
            ans = (
                f"No — the 12 buses are NOT booked yet ({fu_state}). "
                f"Responsible owner is {resolved.get('owner_label', '—')}."
            )
            nxt_msg = f"Action: {nx_action.replace('_', ' ')} (reminder: {nx.get('reminder', '—')})."

        return {
            "answer": ans,
            "key_points": [
                f"Offer: INR {pr.get('annual', 0):,}/yr (+{pr.get('bps', 0)/100:.2f}%), Year-One INR {pr.get('year_one', 0):,}",
                f"Approvals: {'Cleared' if ap.get('cleared') else 'Not cleared'}",
                f"Desk: {ag.get('desk', '—')} before {cutoff_disp}",
            ],
            "next_step": nxt_msg,
            "citations": _build_human_citations(explain_payload)[:2],
        }


def _build_human_citations(explain_payload: Dict[str, Any]) -> List[str]:
    scored = explain_payload.get("scored") or {}
    resolved = explain_payload.get("resolved") or {}
    cites: List[str] = []
    if scored.get("agreement"):
        cites.append(f"Agreement: {resolved.get('agreement_title', scored['agreement']['source'])} ({scored['agreement']['source']})")
    if scored.get("price"):
        cites.append(f"Quote: {resolved.get('quote_title', scored['price']['quote'])} ({scored['price']['quote']})")
    if scored.get("followup") and scored["followup"].get("receipt"):
        cites.append(f"Receipt: {scored['followup']['receipt']}")
    return cites


llm_service = LLMService()


class ProvidersUnavailable(Exception):
    def __init__(self, grok_reason: str, gemini_reason: str) -> None:
        super().__init__("Both configured AI providers are unavailable.")
        self.grok_reason = grok_reason
        self.gemini_reason = gemini_reason


def _validated_request(
    question: str,
    snapshot_at: str,
    verified_decision: Dict[str, Any],
    allowed_evidence_ids: List[str],
    expected_action: str,
) -> Dict[str, Any]:
    allowed_ids = set(allowed_evidence_ids)
    prompt_data = {
        "question": question[:1000],
        "snapshot_at": snapshot_at,
        "verified_decision": verified_decision,
        "allowed_evidence_ids": sorted(allowed_ids),
        "expected_action": expected_action,
    }

    def validate(parsed: Dict[str, Any]) -> None:
        evidence_ids = parsed.get("evidence_ids")
        if not isinstance(evidence_ids, list) or not all(
            isinstance(value, str) for value in evidence_ids
        ):
            raise ValueError("evidence_ids must be an array of strings.")
        if not set(evidence_ids).issubset(allowed_ids):
            raise ValueError("LLM cited evidence outside the authorized snapshot.")
        if parsed.get("recommended_action") != expected_action:
            raise ValueError("LLM recommended action disagreed with the verified decision.")

    return {"prompt_data": prompt_data, "validate": validate}


def _run_console_request(
    question: str,
    snapshot_at: str,
    verified_decision: Dict[str, Any],
    allowed_evidence_ids: List[str],
    expected_action: str,
) -> AIResult:
    request = _validated_request(
        question, snapshot_at, verified_decision, allowed_evidence_ids, expected_action
    )
    serialized = json.dumps(request["prompt_data"], ensure_ascii=True, sort_keys=True)
    user_prompt = (
        "Interpret the user's question using only the verified decision below. Return the "
        "standard fields intent, focus_areas, explanation, decision_summary, and "
        "recommended_next_action, plus evidence_ids (IDs copied only from "
        "allowed_evidence_ids) and recommended_action (exactly the expected_action value). "
        "Never invent facts, IDs, prices, approvals, bookings, names, or timestamps. "
        "The recommended_action must match exactly; do not replace it with prose.\n"
        + serialized
    )
    cache_key = hashlib.sha256(
        (serialized + "|" + expected_action).encode("utf-8")
    ).hexdigest()
    result = llm_service.run_structured(
        user_prompt=user_prompt,
        allowed_ids=set(allowed_evidence_ids),
        cache_key=cache_key,
        post_validate=request["validate"],
    )
    if result["status"] != "ok":
        raise ProvidersUnavailable(
            result.get("grok_error") or "Grok request failed",
            result.get("gemini_error") or "Gemini request failed",
        )
    data = result["data"]
    interpretation = AIInterpretation(
        intent=data["intent"],
        requested_topics=data["focus_areas"],
        summary=data["decision_summary"],
        explanation=data["explanation"],
        recommended_action=data["recommended_action"],
        evidence_ids=data["evidence_ids"],
    )
    return AIResult(
        provider=result["provider_used"],
        model=llm_service.grok.model
        if result["provider_used"] == "grok"
        else llm_service.gemini.model,
        fallback_reason=result.get("grok_error"),
        interpretation=interpretation,
    )


def interpret(
    question: str,
    snapshot_at: str,
    verified_decision: Dict[str, Any],
    allowed_evidence_ids: List[str],
    expected_action: str,
) -> AIResult:
    return _run_console_request(
        question, snapshot_at, verified_decision, allowed_evidence_ids, expected_action
    )


def test_connection() -> AIResult:
    return _run_console_request(
        question="Return a minimal connection-check interpretation.",
        snapshot_at="test",
        verified_decision={
            "agreement": {"source": None, "riders": []},
            "price": {"quote": None},
            "approval": {"cleared": False},
            "followup": {"receipt": None},
            "next": {"action": "request_hold"},
        },
        allowed_evidence_ids=[],
        expected_action="request_hold",
    )


def status() -> Dict[str, Any]:
    metrics = llm_service.get_status()

    def provider_summary(name: str) -> Dict[str, Any]:
        row = metrics[name]
        return {
            "configured": row["configured"],
            "model": row["model"],
            "requests": row["request_count"],
            "successes": row["success_count"],
            "failures": row["failure_count"],
            "last_status": row["last_status"],
            "last_response_ms": row["last_response_ms"],
            "last_error": row["last_error"],
        }

    gemini = provider_summary("gemini")
    gemini["fallback_requests"] = metrics["gemini"]["request_count"]
    return {
        "last_provider": llm_service.last_provider,
        "grok": provider_summary("grok"),
        "gemini": gemini,
    }
