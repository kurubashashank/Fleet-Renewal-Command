"""Tests for Grok-first/Gemini-second LLM orchestration, secret sanitization, and FastAPI routes."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

RENEWAL_ROOT = Path(__file__).resolve().parents[3]
if str(RENEWAL_ROOT) not in sys.path:
    sys.path.insert(0, str(RENEWAL_ROOT))

from backend.app.core.exceptions import ProviderError
from backend.app.core.logging_config import sanitize_text
from backend.app.main import app
from backend.app.services.llm_service import LLMService


def _valid_json_str(label: str = "verified") -> str:
    return json.dumps({
        "intent": "status_check",
        "focus_areas": ["reservation", "pricing"],
        "explanation": f"Grounded {label} summary.",
        "decision_summary": "Buses are not yet reserved.",
        "recommended_next_action": "Send capacity-only HOLD message.",
    })


def _make_mock_service(configured: bool = True, return_value: str | None = None, side_effect: Exception | None = None):
    svc = MagicMock()
    svc.model = "mock-model"
    svc.is_configured.return_value = configured
    if side_effect is not None:
        svc.generate_json.side_effect = side_effect
    else:
        svc.generate_json.return_value = return_value if return_value is not None else _valid_json_str()
    return svc


def test_grok_success_does_not_call_gemini() -> None:
    grok = _make_mock_service(return_value=_valid_json_str("grok"))
    gemini = _make_mock_service(return_value=_valid_json_str("gemini"))
    llm = LLMService(grok=grok, gemini=gemini, max_retries=0)

    res = llm.run_structured("Check status")
    assert res["status"] == "ok"
    assert res["provider_used"] == "grok"
    assert res["fallback_triggered"] is False
    assert grok.generate_json.call_count == 1
    assert gemini.generate_json.call_count == 0


def test_grok_timeout_triggers_gemini_fallback() -> None:
    grok = _make_mock_service(side_effect=ProviderError("grok", "timeout", "timed out"))
    gemini = _make_mock_service(return_value=_valid_json_str("gemini"))
    llm = LLMService(grok=grok, gemini=gemini, max_retries=0)

    res = llm.run_structured("Check status")
    assert res["status"] == "ok"
    assert res["provider_used"] == "gemini_fallback"
    assert res["fallback_triggered"] is True
    assert "timed out" in res["grok_error"]
    assert gemini.generate_json.call_count == 1


def test_grok_api_error_triggers_gemini_fallback() -> None:
    grok = _make_mock_service(side_effect=ProviderError("grok", "api_error", "HTTP 502"))
    gemini = _make_mock_service(return_value=_valid_json_str("gemini"))
    llm = LLMService(grok=grok, gemini=gemini, max_retries=0)

    res = llm.run_structured("Check status")
    assert res["status"] == "ok"
    assert res["provider_used"] == "gemini_fallback"


def test_grok_empty_response_triggers_gemini_fallback() -> None:
    grok = _make_mock_service(return_value="   ")
    gemini = _make_mock_service(return_value=_valid_json_str("gemini"))
    llm = LLMService(grok=grok, gemini=gemini, max_retries=0)

    res = llm.run_structured("Check status")
    assert res["status"] == "ok"
    assert res["provider_used"] == "gemini_fallback"


def test_grok_malformed_json_triggers_gemini_fallback() -> None:
    grok = _make_mock_service(return_value="{broken json")
    gemini = _make_mock_service(return_value=_valid_json_str("gemini"))
    llm = LLMService(grok=grok, gemini=gemini, max_retries=0)

    res = llm.run_structured("Check status")
    assert res["status"] == "ok"
    assert res["provider_used"] == "gemini_fallback"


def test_grok_invented_id_rejected_and_falls_back() -> None:
    bad_payload = json.dumps({
        "intent": "status_check",
        "focus_areas": ["reservation"],
        "explanation": "Confirmed via xdeadbeef1234.",
        "decision_summary": "Booked.",
        "recommended_next_action": "None.",
    })
    grok = _make_mock_service(return_value=bad_payload)
    gemini = _make_mock_service(return_value=_valid_json_str("gemini"))
    llm = LLMService(grok=grok, gemini=gemini, max_retries=0)

    res = llm.run_structured("Check status", allowed_ids={"x29e267e6f08b"})
    assert res["status"] == "ok"
    assert res["provider_used"] == "gemini_fallback"
    assert "unverified record IDs" in res["grok_error"]


def test_both_providers_unavailable() -> None:
    grok = _make_mock_service(side_effect=ProviderError("grok", "api_error", "grok down"))
    gemini = _make_mock_service(side_effect=ProviderError("gemini", "api_error", "gemini down"))
    llm = LLMService(grok=grok, gemini=gemini, max_retries=0)

    res = llm.run_structured("Check status")
    assert res["status"] == "unavailable"
    assert res["provider_used"] == "none"
    assert res["data"] is None
    assert "grok down" in res["grok_error"]
    assert "gemini down" in res["gemini_error"]


def test_secret_redaction() -> None:
    sample = "Authorization: Bearer secret_token_12345 AIzaSyDummyTestKey0123456789abcdefghij gsk_DummyTestKey0123456789abcdefghij"
    redacted = sanitize_text(sample)
    assert "AIzaSy" not in redacted
    assert "gsk_" not in redacted
    assert "secret_token_12345" not in redacted
    assert "[REDACTED]" in redacted


def test_fastapi_endpoints() -> None:
    client = TestClient(app)

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_settings = client.get("/api/settings")
    assert r_settings.status_code == 200
    body = r_settings.json()
    assert body["provider_priority"] == ["grok", "gemini"]
    assert "xai_api_key" not in json.dumps(body).lower() or "grok_configured" in body

    r_ds = client.get("/api/datasets")
    assert r_ds.status_code == 200
    assert len(r_ds.json()["datasets"]) == 2

    r_qs = client.get("/api/datasets/1000/questions?search=x29e267e6f08b")
    assert r_qs.status_code == 200
    assert r_qs.json()["total"] == 1

    r_detail = client.get("/api/datasets/1000/questions/x29e267e6f08b")
    assert r_detail.status_code == 200
    assert r_detail.json()["scored"]["next"]["action"] == "request_hold"

    r_tl = client.get("/api/timeline/x29e267e6f08b?dataset_id=1000")
    assert r_tl.status_code == 200
    assert r_tl.json()["task_id"] == "x79d7179279ab"

    r_ev = client.get("/api/evidence?dataset_id=1000&limit=10")
    assert r_ev.status_code == 200
    assert len(r_ev.json()["items"]) == 10


def test_assistant_ask_endpoint(monkeypatch) -> None:
    from backend.app.services import llm_service as llm_mod

    monkeypatch.setattr(
        llm_mod.llm_service,
        "run_structured",
        lambda **kwargs: {
            "status": "ok",
            "provider_used": "grok",
            "provider_label": "Grok response",
            "fallback_triggered": False,
            "grok_error": None,
            "gemini_error": None,
            "demo_simulated_failure": False,
            "cached": False,
            "data": {
                "intent": "general_renewal",
                "focus_areas": ["Reservation status", "Price increase"],
                "explanation": "The 12 buses are not reserved yet; Arjun Mehta is overdue.",
                "decision_summary": "No valid HOLD receipt has reached pune.nights@copperleaf.example.",
                "recommended_next_action": "Send a capacity-only HOLD PN-N12 message immediately.",
            },
        },
    )
    client = TestClient(app)
    resp = client.post(
        "/api/assistant/ask",
        json={"dataset_id": "1000", "question_id": "x29e267e6f08b", "prompt": "Are the 12 buses booked?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["viewer_name"] == "Leena Das"
    assert data["bus_booked"] is False
    assert "Arjun Mehta" in data["answer"]
    assert "grok_error" not in data and "provider_used" not in data


def test_simulation_pagination_and_12h_times() -> None:
    client = TestClient(app)

    # Paginated server-side filtering
    page_res = client.get("/api/datasets/1000/questions?access=granted&limit=10&offset=5")
    assert page_res.status_code == 200
    page_json = page_res.json()
    assert page_json["total"] > 10
    assert len(page_json["items"]) == 10
    assert "AM IST" in page_json["items"][0]["at_display"] or "PM IST" in page_json["items"][0]["at_display"]

    # Detail 12-hour checks & separation of signoffs from chat
    detail = client.get("/api/datasets/1000/questions/x29e267e6f08b").json()
    assert "PM IST" in detail["at_display"] or "AM IST" in detail["at_display"]
    assert "PM IST" in detail["agreement_details"]["cutoff"] or "AM IST" in detail["agreement_details"]["cutoff"]
    assert detail["supplier_draft"] is not None
    assert "max_bps" not in detail["supplier_draft"]["body"]
    assert "INR" not in detail["supplier_draft"]["body"]

    # Live Change: Deliver valid HOLD email
    sim_hold = client.post(
        "/api/challenge/simulate",
        json={"dataset_id": "1000", "question_id": "x29e267e6f08b", "scenario": "deliver_hold_email"},
    )
    assert sim_hold.status_code == 200
    hold_data = sim_hold.json()
    assert hold_data["idempotent_replay_verified"] is True
    assert hold_data["after"]["booked"] is True
    assert hold_data["after"]["action"] == "closed"
    assert hold_data["after"]["reminder"] == "cancel"

    # Live Change: Accept handoff
    sim_handoff = client.post(
        "/api/challenge/simulate",
        json={"dataset_id": "1000", "question_id": "x29e267e6f08b", "scenario": "accept_handoff"},
    )
    assert sim_handoff.status_code == 200
    assert sim_handoff.json()["after"]["reminder"] == "replace"

    # Duplicate replay: zero state drift
    sim_dup = client.post(
        "/api/challenge/simulate",
        json={"dataset_id": "1000", "question_id": "x29e267e6f08b", "scenario": "duplicate_replay"},
    )
    assert sim_dup.status_code == 200
    assert sim_dup.json()["changes"] == []
    assert sim_dup.json()["idempotent_replay_verified"] is True

    # Remaining judge demo edge cases: internal Done chat, draft/wrong-desk email, future record, proposed handoff
    for edge in ("internal_done_chat", "draft_or_wrong_desk", "future_record_hidden", "proposed_handoff"):
        edge_res = client.post(
            "/api/challenge/simulate",
            json={"dataset_id": "1000", "question_id": "x29e267e6f08b", "scenario": edge},
        )
        assert edge_res.status_code == 200
        edge_json = edge_res.json()
        assert edge_json["idempotent_replay_verified"] is True
        assert edge_json["after"]["booked"] is False
        assert edge_json["after"]["action"] == "request_hold"
        assert edge_json["changes"] == []


def test_privacy_isolation_in_api() -> None:
    client = TestClient(app)
    qs = client.get("/api/datasets/1000/questions?access=denied&limit=5").json()["items"]
    assert len(qs) > 0
    denied_id = qs[0]["id"]

    detail = client.get(f"/api/datasets/1000/questions/{denied_id}").json()
    assert detail["access_granted"] is False
    assert all(detail["scored"][g] is None for g in ("agreement", "price", "approval", "followup", "next"))
    assert detail["supplier_draft"] is None

    sim_denied = client.post(
        "/api/challenge/simulate",
        json={"dataset_id": "1000", "question_id": denied_id, "scenario": "deliver_hold_email"},
    )
    assert sim_denied.status_code == 400


def test_ask_chief_rejects_contradictory_llm_booking_claim() -> None:
    from backend.app.services.challenge_service import challenge_service

    detail = challenge_service.get_question_detail("1000", "x708fb3f590a1")
    # Mock primary provider hallucinating "not been secured" on a booked 'late' snapshot -> Gemini fixes it
    bad_grok = _make_mock_service(
        return_value=json.dumps({
            "intent": "reservation_check",
            "focus_areas": ["Owner: Nisha Paul (backup)"],
            "explanation": "The reservation is late, meaning the buses have not been secured.",
            "decision_summary": "Overdue reservation status.",
            "recommended_next_action": "Notify Nisha Paul of the overdue status.",
        })
    )
    good_gemini = _make_mock_service(
        return_value=json.dumps({
            "intent": "reservation_check",
            "focus_areas": ["Reserved by Nisha Paul at 4:47 PM IST"],
            "explanation": "Yes, the 12 buses are reserved—Nisha Paul delivered the HOLD email before the 5:00 PM IST cut-off.",
            "decision_summary": "Buses reserved (late, workflow closed).",
            "recommended_next_action": "Close follow-up and cancel any remaining open reminder.",
        })
    )
    svc = LLMService(grok=bad_grok, gemini=good_gemini, max_retries=0)
    reply = svc.answer_user_question("has anyone secured the buses with nisha paul", detail)
    assert bad_grok.generate_json.call_count == 1
    assert good_gemini.generate_json.call_count == 1
    assert "not been secured" not in reply["answer"].lower()
    assert "reserved" in reply["answer"].lower()


def test_ask_chief_executive_briefing_preserves_detailed_sections() -> None:
    from backend.app.services.challenge_service import challenge_service

    detail = challenge_service.get_question_detail("1000", "x6f6af0e1c895")
    briefing_grok = _make_mock_service(
        return_value=json.dumps({
            "intent": "general_renewal",
            "focus_areas": [
                "Risk: 12 buses are NOT booked yet (overdue past 3:30 PM IST, 5:00 PM IST cut-off).",
                "Cause: Earlier drafts, bounces, wrong-desk emails, and chat claims did not qualify; handoff to Nisha Paul at 4:20 PM IST.",
                "Pricing: Quote r3 is INR 54,96,000/yr (+4.09%, Year-One INR 56,16,000), within policy.",
                "Approvals: Finance (Neha Iyer) cleared and VP (Vikram Shah) approved r3.",
                "Next Action: Review price & ensure Nisha Paul sends HOLD PN-N12 to pune.nights@copperleaf.example before 5:00 PM IST.",
            ],
            "explanation": "At 4:43 PM IST, commercial approvals for quote r3 are cleared, but the 12 buses remain unreserved and overdue ahead of the 5:00 PM IST cut-off.",
            "decision_summary": "Approvals cleared; buses still unbooked.",
            "recommended_next_action": "Nisha Paul should send HOLD PN-N12 / to pune.nights@copperleaf.example before 5:00 PM IST while completing review_price.",
        })
    )
    svc = LLMService(grok=briefing_grok, gemini=_make_mock_service(), max_retries=0)
    reply = svc.answer_user_question(
        "Give me the complete executive briefing with risk, cause, approval and next actions",
        detail,
    )
    assert len(reply["key_points"]) == 5
    assert any(pt.startswith("Risk:") for pt in reply["key_points"])
    assert any(pt.startswith("Approvals:") for pt in reply["key_points"])
