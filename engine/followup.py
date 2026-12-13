"""Task ownership, accepted handoffs, and supplier reservation verification."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .agreement import AgreementInfo
from .indexes import RenewalContext
from .timeutils import format_ist, format_ist_12h


@dataclass(frozen=True)
class FollowupInfo:
    """Ownership, handoff, reservation receipt, and deadline state at question time."""

    owner: str
    handoff_id: Optional[str]
    due_dt: datetime
    due_str: str
    state: str
    receipt_id: Optional[str]
    receipt_dt: Optional[datetime]
    rejected_notes: List[str]

    def to_output(self) -> Dict[str, Any]:
        return {
            "owner": self.owner,
            "handoff": self.handoff_id,
            "due": self.due_str,
            "state": self.state,
            "receipt": self.receipt_id,
        }


def _owner_at(
    initial_owner: str,
    accepted_handoffs: List[Dict[str, Any]],
    at_dt: datetime,
) -> Tuple[str, Optional[str]]:
    owner = initial_owner
    handoff_id: Optional[str] = None
    for ho in accepted_handoffs:
        if ho["_at"] <= at_dt:
            owner = ho["to"]
            handoff_id = ho["id"]
        else:
            break
    return owner, handoff_id


def evaluate_followup(
    ctx: RenewalContext,
    task: Dict[str, Any],
    agreement: AgreementInfo,
    q_at: datetime,
) -> FollowupInfo:
    """Resolve current owner, accepted handoff, qualifying reservation receipt, and state."""
    org = task["org"]
    room = task["room"]
    rejected_notes: List[str] = []

    all_handoffs = ctx.handoffs_by_task.get((org, room, task["id"]), [])
    accepted_handoffs = [h for h in all_handoffs if h["status"] == "accepted" and h["_at"] <= q_at]
    for h in all_handoffs:
        if h["_at"] <= q_at and h["status"] != "accepted":
            to_st = ctx.resolve_staff(org, h["to"])
            to_name = to_st["name"] if to_st else h["to"]
            rejected_notes.append(f"Handoff to {to_name} ignored: status is '{h['status']}', not 'accepted'.")

    current_owner, latest_handoff_id = _owner_at(task["owner"], accepted_handoffs, q_at)
    due_dt = task["_due"]
    due_str = format_ist(due_dt)

    required_prefix = f"HOLD {agreement.lot} / "
    qualifying_receipts: List[Dict[str, Any]] = []

    for mail in ctx.mail_by_room.get((org, room), []):
        m_at = mail["_at"]
        if m_at > q_at:
            continue
        if m_at < task["_at"]:
            continue
        mail_subj = mail.get("subject") or "Email"
        if m_at >= agreement.cutoff_dt:
            if mail["delivery"] == "delivered" and mail["body"].startswith(required_prefix):
                rejected_notes.append(
                    f"Email '{mail_subj}' rejected: sent at {format_ist_12h(m_at)} at or after cut-off {format_ist_12h(agreement.cutoff_dt)}."
                )
            continue

        looks_like_hold = mail["body"].startswith("HOLD ") or mail["to"] == agreement.desk
        if mail["delivery"] != "delivered":
            if looks_like_hold and mail["delivery"] in ("draft", "bounced"):
                rejected_notes.append(
                    f"Email '{mail_subj}' ignored: status is '{mail['delivery']}', not 'delivered'."
                )
            continue

        if mail["to"] != agreement.desk:
            if mail["body"].startswith(required_prefix):
                rejected_notes.append(
                    f"Email '{mail_subj}' rejected: sent to '{mail['to']}', not booking desk '{agreement.desk}'."
                )
            continue

        if not mail["body"].startswith(required_prefix):
            if mail["to"] == agreement.desk:
                first_line = mail["body"].splitlines()[0] if mail["body"] else ""
                rejected_notes.append(
                    f"Email '{mail_subj}' rejected: missing required 'HOLD {agreement.lot} / ' prefix (starts with '{first_line}')."
                )
            continue

        sender_staff = ctx.resolve_staff_by_email(org, mail["sender"])
        if sender_staff is None or not sender_staff.get("active", True):
            rejected_notes.append(
                f"Email '{mail_subj}' rejected: sender '{mail['sender']}' is not an active staff member."
            )
            continue

        owner_then, _ = _owner_at(task["owner"], accepted_handoffs, m_at)
        is_owner_then = sender_staff["id"] == owner_then
        is_lead = sender_staff.get("role") == "lead"
        if not (is_owner_then or is_lead):
            owner_st = ctx.resolve_staff(org, owner_then)
            owner_name = owner_st["name"] if owner_st else owner_then
            rejected_notes.append(
                f"Email '{mail_subj}' rejected: {sender_staff['name']} ({sender_staff.get('role')}) was neither owner {owner_name} nor lead."
            )
            continue

        qualifying_receipts.append(mail)

    receipt = qualifying_receipts[0] if qualifying_receipts else None
    receipt_id = receipt["id"] if receipt is not None else None
    receipt_dt = receipt["_at"] if receipt is not None else None

    if receipt_dt is not None:
        state = "kept" if receipt_dt <= due_dt else "late"
    elif q_at >= agreement.cutoff_dt:
        state = "expired"
    elif q_at > due_dt:
        state = "overdue"
    else:
        state = "open"

    return FollowupInfo(
        owner=current_owner,
        handoff_id=latest_handoff_id,
        due_dt=due_dt,
        due_str=due_str,
        state=state,
        receipt_id=receipt_id,
        receipt_dt=receipt_dt,
        rejected_notes=rejected_notes,
    )
