"""Orchestration of all five Renewal result groups and human-readable explanations."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .access import check_access
from .agreement import parse_line_items, reconstruct_agreement, to_annual_amount
from .approval import evaluate_approval
from .followup import evaluate_followup
from .indexes import RenewalContext
from .next_action import evaluate_next_action
from .pricing import evaluate_price
from .timeutils import format_ist, format_ist_12h, is_effective_window, parse_ts

GROUPS = ("agreement", "price", "approval", "followup", "next")


def prepare(tables: Dict[str, List[Dict[str, Any]]]) -> RenewalContext:
    """Build reusable multi-key lookup indexes for a dataset."""
    return RenewalContext(tables)


def answer(question: Dict[str, Any], ctx: RenewalContext) -> Dict[str, Any]:
    """Compute the exact five scored result groups for a single question snapshot."""
    org = question["org"]
    viewer = question["viewer"]
    task_id = question["task"]
    q_at = parse_ts(question["at"])

    allowed, task, _ = check_access(ctx, org, viewer, task_id, q_at)
    if not allowed or task is None:
        return {group: None for group in GROUPS}

    agreement = reconstruct_agreement(ctx, task, q_at)
    price = evaluate_price(ctx, task, agreement, q_at)
    approval = evaluate_approval(ctx, task, agreement, price, q_at)
    followup = evaluate_followup(ctx, task, agreement, q_at)
    next_act = evaluate_next_action(ctx, task, agreement, approval, followup, q_at)

    return {
        "agreement": agreement.to_output(),
        "price": price.to_output(),
        "approval": approval.to_output(),
        "followup": followup.to_output(),
        "next": next_act.to_output(),
    }


def explain_question(question: Dict[str, Any], ctx: RenewalContext) -> Dict[str, Any]:
    """Produce a detailed, traceable, privacy-safe explanation alongside the scored groups."""
    org = question["org"]
    viewer = question["viewer"]
    task_id = question["task"]
    q_at = parse_ts(question["at"])
    q_time_ist = format_ist(q_at)
    q_time_12h = format_ist_12h(q_at)

    allowed, task, access_reason = check_access(ctx, org, viewer, task_id, q_at)
    if not allowed or task is None:
        return {
            "q": question["id"],
            "at": q_time_ist,
            "at_display": q_time_12h,
            "access_granted": False,
            "access_reason": access_reason,
            "scored": {group: None for group in GROUPS},
            "rejected_evidence": [],
            "summary": "Access denied: no active room grant exists for this viewer at the question timestamp.",
            "supplier_draft": None,
        }

    agreement = reconstruct_agreement(ctx, task, q_at)
    price = evaluate_price(ctx, task, agreement, q_at)
    approval = evaluate_approval(ctx, task, agreement, price, q_at)
    followup = evaluate_followup(ctx, task, agreement, q_at)
    next_act = evaluate_next_action(ctx, task, agreement, approval, followup, q_at)

    scored = {
        "agreement": agreement.to_output(),
        "price": price.to_output(),
        "approval": approval.to_output(),
        "followup": followup.to_output(),
        "next": next_act.to_output(),
    }

    rejected = (
        agreement.rejected_notes
        + price.rejected_notes
        + approval.rejected_notes
        + followup.rejected_notes
    )

    owner_staff = ctx.resolve_staff(org, followup.owner)
    owner_label = f"{owner_staff['name']} ({followup.owner})" if owner_staff else followup.owner

    supplier_draft = None
    if next_act.action == "request_hold":
        # Capacity-only draft: strictly excludes internal limits, pricing, and approvals.
        supplier_draft = {
            "to": agreement.desk,
            "subject": f"Capacity hold request — {agreement.lot}",
            "body": (
                f"HOLD {agreement.lot} / Night shift capacity confirmation\n"
                f"Please hold the vehicles for schedule {agreement.lot} ahead of {format_ist_12h(agreement.cutoff_dt)}. "
                f"This message confirms capacity only; commercial terms remain subject to separate sign-off."
            ),
        }

    # Build full quote-by-quote comparison visible at q_at
    quote_comparison = []
    for doc in ctx.docs_by_room.get((org, task["room"]), []):
        if doc["kind"] != "quotation" or doc["parent"] != agreement.source_id or doc["_at"] > q_at:
            continue
        items = parse_line_items(doc["text"])
        q_fleet = sum(to_annual_amount(amt, per) for lbl, amt, per in items if lbl == "Fleet")
        q_disp = sum(to_annual_amount(amt, per) for lbl, amt, per in items if lbl == "Dispatch")
        q_mob = sum(amt for lbl, amt, per in items if lbl == "Mobilisation" and per == "once")
        q_gps = sum(to_annual_amount(amt, per) for lbl, amt, per in items if lbl == "Optional GPS")
        q_dep = sum(amt for lbl, amt, per in items if lbl == "Refundable deposit" and per == "once")
        q_annual = q_fleet + q_disp
        q_y1 = q_annual + q_mob

        eligible = True
        status_reason = "Eligible"
        if doc["status"] != "issued":
            eligible = False
            status_reason = f"Draft ({doc['status']})"
        elif doc.get("lot") != agreement.lot:
            eligible = False
            status_reason = f"Wrong lot ({doc.get('lot')})"
        elif not is_effective_window(doc["_at"], doc["_effective"], q_at, doc.get("_access_ends")):
            eligible = False
            status_reason = "Access ended" if (doc.get("_access_ends") and q_at >= doc["_access_ends"]) else "Not yet effective"
        else:
            valid_mails = [
                m for m in ctx.mail_by_quote_room.get((org, task["room"], doc["id"]), [])
                if m["_at"] <= q_at and m["delivery"] == "received" and m["sender"] == agreement.supplier_sender
            ]
            if not valid_mails:
                eligible = False
                other_mails = [
                    m for m in ctx.mail_by_quote_room.get((org, task["room"], doc["id"]), [])
                    if m["_at"] <= q_at and m["delivery"] == "received"
                ]
                status_reason = (
                    f"Wrong supplier ({other_mails[0]['sender']})"
                    if other_mails
                    else "Not attached to received email from authorised supplier"
                )

        is_selected = doc["id"] == price.quote_id
        if is_selected:
            status_reason = "Selected (Highest eligible revision)"
        elif eligible:
            status_reason = "Superseded by higher eligible revision"

        quote_comparison.append({
            "id": doc["id"],
            "title": doc["title"],
            "revision": int(doc.get("revision") or 0),
            "lot": doc.get("lot"),
            "status": doc["status"],
            "recorded_at": format_ist_12h(doc["_at"]),
            "fleet_annual": q_fleet,
            "dispatch_annual": q_disp,
            "annual_recurring": q_annual,
            "mobilisation_once": q_mob,
            "year_one": q_y1,
            "optional_gps_annual": q_gps,
            "deposit_once": q_dep,
            "eligible": eligible,
            "selected": is_selected,
            "reason": status_reason,
        })
    quote_comparison.sort(key=lambda item: item["revision"])

    cost_comparison = {
        "original_annual": agreement.original,
        "current_annual": agreement.current,
        "standby_net_annual": agreement.current - agreement.original,
        "quoted_fleet_annual": price.fleet_annual,
        "quoted_dispatch_annual": price.dispatch_annual,
        "quoted_annual": price.annual,
        "annual_increase": price.increase,
        "increase_pct": round(price.bps / 100.0, 2),
        "increase_bps": price.bps,
        "mobilisation_once": price.mobilisation_once,
        "year_one_total": price.year_one,
        "policy_max_bps": approval.max_bps,
        "policy_max_pct": round(approval.max_bps / 100.0, 2),
        "policy_year_one_limit": approval.year_one_limit,
        "over_limit": approval.over_limit,
        "excluded_optional_gps_annual": next((q["optional_gps_annual"] for q in quote_comparison if q["selected"]), 0),
        "excluded_deposit_once": next((q["deposit_once"] for q in quote_comparison if q["selected"]), 0),
    }

    # Detailed Agreements & Amendments evaluation visible at q_at
    base_doc = ctx.docs_by_id[agreement.source_id]
    selected_rider_set = set(agreement.riders)
    amendments_list = []
    other_agreements_list = []
    for doc in ctx.docs_by_room.get((org, task["room"]), []):
        if doc["_at"] > q_at:
            continue
        if doc["kind"] == "agreement":
            if doc["id"] != agreement.source_id:
                other_agreements_list.append({
                    "id": doc["id"],
                    "title": doc["title"],
                    "status": doc["status"],
                    "recorded_at": format_ist_12h(doc["_at"]),
                    "effective_at": format_ist_12h(doc["_effective"]),
                    "reason": "Draft agreement (not signed)" if doc["status"] != "signed" else "Not the agreement referenced by task",
                })
        elif doc["kind"] == "amendment":
            items = parse_line_items(doc["text"])
            standby_ann = sum(to_annual_amount(amt, per) for lbl, amt, per in items if lbl == "Standby vehicles")
            credit_ann = sum(to_annual_amount(amt, per) for lbl, amt, per in items if lbl == "Service credit")
            fitout_once = sum(amt for lbl, amt, per in items if lbl == "One-time fit-out" and per == "once")
            delta = standby_ann - credit_ann
            is_sel = doc["id"] in selected_rider_set
            if is_sel:
                reason = f"Applied (latest effective signed Rider {doc.get('series') or ''})".strip()
            elif doc["parent"] != agreement.source_id:
                reason = "Rejected: Attached to a different/draft parent agreement"
            elif doc["status"] != "signed":
                reason = f"Rejected: Status is {doc['status']} (not signed)"
            elif doc["_effective"] > q_at:
                reason = f"Rejected: Effective {format_ist_12h(doc['_effective'])} (in the future)"
            else:
                reason = f"Superseded by newer signed Rider {doc.get('series') or ''}".strip()
            amendments_list.append({
                "id": doc["id"],
                "title": doc["title"],
                "series": doc.get("series"),
                "status": doc["status"],
                "recorded_at": format_ist_12h(doc["_at"]),
                "effective_at": format_ist_12h(doc["_effective"]),
                "annual_delta": delta,
                "fitout_once": fitout_once,
                "selected": is_sel,
                "reason": reason,
            })

    agreement_details = {
        "base_id": base_doc["id"],
        "base_title": base_doc["title"],
        "base_status": base_doc["status"],
        "recorded_at": format_ist_12h(base_doc["_at"]),
        "effective_at": format_ist_12h(base_doc["_effective"]),
        "lot": agreement.lot,
        "supplier_sender": agreement.supplier_sender,
        "desk": agreement.desk,
        "cutoff": format_ist_12h(agreement.cutoff_dt),
        "original_annual": agreement.original,
        "current_annual": agreement.current,
        "amendments": amendments_list,
        "other_agreements": other_agreements_list,
    }

    # Detailed Policy, Sign-offs & VP Chat Instructions visible at q_at
    def _staff_display(sid: Optional[str]) -> str:
        if not sid:
            return "—"
        st = ctx.resolve_staff(org, sid)
        return f"{st['name']} ({st['role']})" if st else sid

    active_policy_doc = next(
        (p for p in ctx.policy_by_room.get((org, task["room"]), []) if p["id"] == approval.policy_id),
        None,
    )
    signoffs_list = []
    for doc in ctx.docs_by_room.get((org, task["room"]), []):
        if doc["kind"] != "quotation":
            continue
        for so in ctx.signoffs_by_quote.get((org, task["room"], doc["id"]), []):
            if so["_at"] > q_at:
                continue
            is_active_quote = doc["id"] == price.quote_id
            counts = so["id"] in (approval.vp_signoff_id, approval.finance_signoff_id)
            if counts:
                if so["id"] == approval.finance_signoff_id:
                    reason = "Active Finance vote (cleared)" if so["decision"] == "cleared" else f"Active Finance vote ({so['decision']} — requires 'cleared')"
                else:
                    if approval.over_limit:
                        reason = "Active VP vote (valid exception)" if so["decision"] == "exception" else f"Active VP vote ({so['decision']} — 'exception' required over limit)"
                    else:
                        reason = "Active VP vote (approved)" if so["decision"] in ("approved", "exception") else f"Active VP vote ({so['decision']})"
            elif not is_active_quote:
                reason = f"Ignored: Sign-off is for {doc['title']}, not active quote"
            elif so["by"] not in (approval.vp_officer, approval.finance_officer):
                reason = "Ignored: Officer not named in active room policy"
            else:
                reason = "Superseded by newer sign-off from same officer"
            signoffs_list.append({
                "id": so["id"],
                "officer": _staff_display(so["by"]),
                "quote_title": doc["title"],
                "decision": so["decision"],
                "at": format_ist_12h(so["_at"]),
                "_sort_at": format_ist(so["_at"]),
                "is_active_quote": is_active_quote,
                "counted": counts,
                "reason": reason,
            })
    signoffs_list.sort(key=lambda s: s.pop("_sort_at"))

    chat_instructions = []
    for c in ctx.raw_tables.get("chat", []):
        if c["org"] != org or c["room"] != task["room"]:
            continue
        c_at = parse_ts(c["at"])
        if c_at > q_at:
            continue
        is_active_inst = c["id"] == approval.instruction_id
        if is_active_inst:
            effect = "Active VP instruction (pauses contact)" if approval.paused else "Active VP instruction (contact allowed)"
        elif c["link"] != task["id"]:
            effect = "Ignored: Linked to a different task"
        elif c["writer"] != approval.vp_officer:
            effect = "Ignored: Not written by active policy VP"
        else:
            effect = "Superseded by newer VP instruction"
        chat_instructions.append({
            "id": c["id"],
            "writer": _staff_display(c["writer"]),
            "at": format_ist_12h(c_at),
            "_sort_at": format_ist(c_at),
            "text": c["text"],
            "same_task": c["link"] == task["id"],
            "active_instruction": is_active_inst,
            "effect": effect,
        })
    chat_instructions.sort(key=lambda c: c.pop("_sort_at"))

    approval_details = {
        "policy_id": approval.policy_id,
        "policy_recorded_at": format_ist_12h(active_policy_doc["_at"]) if active_policy_doc else None,
        "policy_note": active_policy_doc.get("note") if active_policy_doc else None,
        "vp_name": _staff_display(approval.vp_officer),
        "finance_name": _staff_display(approval.finance_officer),
        "max_bps": approval.max_bps,
        "max_pct": round(approval.max_bps / 100.0, 2),
        "year_one_limit": approval.year_one_limit,
        "over_limit": approval.over_limit,
        "cleared": approval.cleared,
        "paused": approval.paused,
        "signoffs": signoffs_list,
        "chat_instructions": chat_instructions,
    }

    cutoff_12h = format_ist_12h(agreement.cutoff_dt)
    ring_12h = format_ist_12h(parse_ts(next_act.ring)) if next_act.ring else None
    verification_checks = [
        {
            "label": "1. Signed Contract & Valid Amendments",
            "passed": True,
            "detail": (
                f"Signed agreement {agreement.source_id} (lot {agreement.lot}), "
                f"{len(agreement.riders)} valid amendment(s), booking desk {agreement.desk}, cut-off {cutoff_12h}."
            ),
        },
        {
            "label": "2. Recurring vs One-Time Pricing",
            "passed": True,
            "detail": (
                f"Current annual INR {agreement.current:,}; quoted recurring INR {price.annual:,}/yr "
                f"(+INR {price.increase:,}, +{price.bps / 100:.2f}%); separate one-time Mobilisation INR {price.mobilisation_once:,} "
                f"-> Year-one total INR {price.year_one:,}."
            ),
        },
        {
            "label": "3. Financial Approval vs Operational Authorization",
            "passed": approval.cleared and not approval.paused,
            "detail": (
                f"Financial & VP quote approval: {'Cleared' if approval.cleared else 'Not cleared (over limit or pending)'}; "
                f"Operational contact: {'Paused by VP' if approval.paused else 'Allowed for capacity hold only'}."
            ),
        },
        {
            "label": "4. Delivered Email & HOLD Format Verification",
            "passed": followup.receipt_id is not None,
            "detail": (
                f"Verified delivered email {followup.receipt_id} to {agreement.desk} with 'HOLD {agreement.lot} / '."
                if followup.receipt_id
                else f"No delivered 'HOLD {agreement.lot} / ' email from owner or lead to {agreement.desk} yet (chat claims do not count)."
            ),
        },
        {
            "label": "5. Owner, Next Action & Simulated Reminder/Draft",
            "passed": True,
            "detail": (
                f"Responsible owner: {owner_label}; action: {next_act.action}; reminder: {next_act.reminder}"
                + (f" at {ring_12h}" if ring_12h else "")
                + " (simulated for human review only; no external messages sent)."
            ),
        },
    ]

    summary = (
        f"Question {question['id']} at {q_time_12h}: owner is {owner_label}; "
        f"reservation state is {followup.state!r}"
        + (f" (receipt {followup.receipt_id})" if followup.receipt_id else " (no valid receipt yet)")
        + f"; selected quote {price.quote_id} (rev {price.revision}, letter {price.letter_id}) "
        f"is INR {price.annual:,}/yr (+{price.bps / 100:.2f}%, year-one INR {price.year_one:,}); "
        f"next action is {next_act.action!r} (reminder {next_act.reminder!r})."
    )

    return {
        "q": question["id"],
        "at": q_time_ist,
        "at_display": q_time_12h,
        "room": task["room"],
        "task": task["id"],
        "access_granted": True,
        "access_reason": access_reason,
        "scored": scored,
        "breakdown": {
            "original_fleet_annual": agreement.original,
            "current_annual_with_riders": agreement.current,
            "quote_revision": price.revision,
            "quote_fleet_annual": price.fleet_annual,
            "quote_dispatch_annual": price.dispatch_annual,
            "quote_mobilisation_once": price.mobilisation_once,
            "year_one_total": price.year_one,
            "policy_max_bps": approval.max_bps,
            "policy_year_one_limit": approval.year_one_limit,
            "vp_officer": approval.vp_officer,
            "finance_officer": approval.finance_officer,
        },
        "verification_checks": verification_checks,
        "cost_comparison": cost_comparison,
        "quote_comparison": quote_comparison,
        "agreement_details": agreement_details,
        "approval_details": approval_details,
        "rejected_evidence": rejected,
        "summary": summary,
        "supplier_draft": supplier_draft,
    }
