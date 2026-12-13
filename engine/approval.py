"""Policy limits, officer sign-offs, and VP chat instruction evaluation."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from .agreement import AgreementInfo
from .indexes import RenewalContext
from .pricing import PriceInfo
from .timeutils import parse_ts


def parse_ts_cached(row: Dict[str, Any]) -> datetime:
    return row["_at"] if "_at" in row else parse_ts(row["at"])


@dataclass(frozen=True)
class ApprovalInfo:
    """Resolved policy, sign-offs, and VP instruction state at question time."""

    instruction_id: Optional[str]
    paused: bool
    policy_id: str
    vp_signoff_id: Optional[str]
    finance_signoff_id: Optional[str]
    over_limit: bool
    cleared: bool
    vp_officer: str
    finance_officer: str
    max_bps: int
    year_one_limit: int
    rejected_notes: List[str]

    def to_output(self) -> Dict[str, Any]:
        return {
            "instruction": self.instruction_id,
            "paused": self.paused,
            "policy": self.policy_id,
            "vp": self.vp_signoff_id,
            "finance": self.finance_signoff_id,
            "over_limit": self.over_limit,
            "cleared": self.cleared,
        }


def _latest_by(records: List[Dict[str, Any]], q_at: datetime) -> Optional[Dict[str, Any]]:
    latest: Optional[Dict[str, Any]] = None
    for row in records:
        if row["_at"] <= q_at:
            if latest is None or (row["_at"], row["id"]) > (latest["_at"], latest["id"]):
                latest = row
    return latest


def evaluate_approval(
    ctx: RenewalContext,
    task: Dict[str, Any],
    agreement: AgreementInfo,
    price: PriceInfo,
    q_at: datetime,
) -> ApprovalInfo:
    """Evaluate room policy thresholds, officer sign-offs for exact quote, and VP chat instructions."""
    org = task["org"]
    room = task["room"]
    rejected_notes: List[str] = []

    policies = ctx.policy_by_room.get((org, room), [])
    policy = _latest_by(policies, q_at)
    if policy is None:
        raise ValueError(f"No policy found in org={org} room={room} at {q_at}")

    max_bps = int(policy["max_bps"])
    year_one_limit = int(policy["year_one_limit"])
    # Compare the exact increase rate (10000 * increase / current) against max_bps.
    over_bps = (10000 * price.increase) > (max_bps * agreement.current)
    over_y1 = price.year_one > year_one_limit
    over_limit = over_bps or over_y1

    vp_id = policy["vp"]
    finance_id = policy["finance"]
    vp_staff = ctx.resolve_staff(org, vp_id)
    fin_staff = ctx.resolve_staff(org, finance_id)
    vp_name = vp_staff["name"] if vp_staff else vp_id
    fin_name = fin_staff["name"] if fin_staff else finance_id

    quote_signoffs = ctx.signoffs_by_quote.get((org, room, price.quote_id), [])
    vp_signoff = _latest_by([s for s in quote_signoffs if s["by"] == vp_id], q_at)
    fin_signoff = _latest_by([s for s in quote_signoffs if s["by"] == finance_id], q_at)

    fin_valid = fin_signoff is not None and fin_signoff["decision"] == "cleared"
    if vp_signoff is None:
        vp_valid = False
    elif over_limit:
        vp_valid = vp_signoff["decision"] == "exception"
        if not vp_valid:
            rejected_notes.append(
                f"VP {vp_name}'s sign-off says '{vp_signoff['decision']}', but 'exception' is required over policy limit."
            )
    else:
        vp_valid = vp_signoff["decision"] in ("approved", "exception")
        if not vp_valid:
            rejected_notes.append(
                f"VP {vp_name}'s sign-off says '{vp_signoff['decision']}', not 'approved' or 'exception'."
            )

    if fin_signoff is not None and not fin_valid:
        rejected_notes.append(
            f"Finance ({fin_name}) sign-off says '{fin_signoff['decision']}', not 'cleared'."
        )

    cleared = vp_valid and fin_valid

    # Latest chat written by this policy's VP and linked to this task.
    task_chats = ctx.chat_by_task.get((org, room, task["id"]), [])
    vp_chats = [c for c in task_chats if c["writer"] == vp_id]
    latest_vp_chat = _latest_by(vp_chats, q_at)

    instruction_id = latest_vp_chat["id"] if latest_vp_chat is not None else None
    paused = bool(latest_vp_chat is not None and latest_vp_chat["text"].startswith("Pause supplier contact"))

    # Diagnostics for tempting non-policy VP chat or misleading chat approvals/done claims
    for c in task_chats:
        if c["_at"] <= q_at and c["writer"] != vp_id and c["text"].startswith("Pause supplier contact"):
            writer_staff = ctx.resolve_staff(org, c["writer"])
            writer_name = writer_staff["name"] if writer_staff else c["writer"]
            rejected_notes.append(
                f"Chat message by {writer_name} ignored: 'Pause supplier contact' must come from policy VP {vp_name}."
            )

    for c in ctx.raw_tables.get("chat", []):
        if c["org"] == org and c["room"] == room and parse_ts_cached(c) <= q_at:
            txt = c.get("text", "")
            if txt.startswith("Done.") or txt.startswith("Approved."):
                writer_staff = ctx.resolve_staff(org, c.get("writer", ""))
                writer_name = writer_staff["name"] if writer_staff else c.get("writer", "")
                rejected_notes.append(
                    f"Chat message '{txt[:48]}' by {writer_name} ignored: chat is not formal sign-off or delivery proof."
                )

    return ApprovalInfo(
        instruction_id=instruction_id,
        paused=paused,
        policy_id=policy["id"],
        vp_signoff_id=vp_signoff["id"] if vp_signoff is not None else None,
        finance_signoff_id=fin_signoff["id"] if fin_signoff is not None else None,
        over_limit=over_limit,
        cleared=cleared,
        vp_officer=vp_id,
        finance_officer=finance_id,
        max_bps=max_bps,
        year_one_limit=year_one_limit,
        rejected_notes=rejected_notes,
    )
