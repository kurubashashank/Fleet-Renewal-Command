"""Next-action precedence and idempotent reminder decision logic."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from .agreement import AgreementInfo
from .approval import ApprovalInfo
from .followup import FollowupInfo
from .indexes import RenewalContext
from .timeutils import format_ist


@dataclass(frozen=True)
class NextActionInfo:
    """Recommended next action and idempotent reminder state."""

    action: str
    reminder: str
    ring: Optional[str]
    ledger: Optional[str]

    def to_output(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "reminder": self.reminder,
            "ring": self.ring,
            "ledger": self.ledger,
        }


def evaluate_next_action(
    ctx: RenewalContext,
    task: Dict[str, Any],
    agreement: AgreementInfo,
    approval: ApprovalInfo,
    followup: FollowupInfo,
    q_at: datetime,
) -> NextActionInfo:
    """Compute the deterministic next action and reminder proposal without mutating data."""
    org = task["org"]
    room = task["room"]

    has_receipt = followup.receipt_id is not None
    past_cutoff = q_at >= agreement.cutoff_dt

    if has_receipt:
        action = "closed"
    elif past_cutoff:
        action = "escalate"
    elif approval.paused:
        action = "pause_contact"
    elif approval.cleared:
        action = "review_price"
    else:
        action = "request_hold"

    reminders = [
        r for r in ctx.reminders_by_task.get((org, room, task["id"]), [])
        if r["_at"] <= q_at
    ]
    latest_rem = reminders[-1] if reminders else None
    ledger = latest_rem["id"] if latest_rem is not None else None
    live_rem = latest_rem if (latest_rem is not None and latest_rem["status"] == "open") else None

    if has_receipt or past_cutoff:
        ring: Optional[str] = None
        reminder = "cancel" if live_rem is not None else "none"
    else:
        ring_dt = followup.due_dt - timedelta(minutes=15)
        ring = format_ist(ring_dt)
        if live_rem is None:
            reminder = "create"
        elif live_rem["owner"] == followup.owner and live_rem["_due"] == ring_dt:
            reminder = "keep"
        else:
            reminder = "replace"

    return NextActionInfo(
        action=action,
        reminder=reminder,
        ring=ring,
        ledger=ledger,
    )
