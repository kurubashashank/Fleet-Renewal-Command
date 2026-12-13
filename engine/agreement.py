"""Agreement and amendment reconstruction."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Tuple

from .indexes import RenewalContext
from .timeutils import format_ist, format_ist_12h, is_effective_window, parse_ts

_SCHEDULE_RE = re.compile(r"Schedule\s+([A-Za-z0-9_-]+)\.")
_SENDER_RE = re.compile(r"Only offers from\s+(\S+)\s+count\.")
_DESK_CUTOFF_RE = re.compile(r"Write to\s+(\S+)\s+before\s+(\S+)\s+to keep")
_AMOUNT_RE = re.compile(r"INR\s+([0-9,]+)")


@dataclass(frozen=True)
class AgreementInfo:
    """Structured representation of the active agreement and riders at question time."""

    source_id: str
    riders: List[str]
    lot: str
    supplier_sender: str
    desk: str
    cutoff_dt: datetime
    cutoff_str: str
    original: int
    current: int
    rejected_notes: List[str]

    def to_output(self) -> Dict[str, Any]:
        return {
            "source": self.source_id,
            "riders": list(self.riders),
            "lot": self.lot,
            "desk": self.desk,
            "cutoff": self.cutoff_str,
            "original": self.original,
            "current": self.current,
        }


def parse_line_items(text: str) -> List[Tuple[str, int, str]]:
    """Parse 'Label | INR amount | period' lines from a document body."""
    items: List[Tuple[str, int, str]] = []
    for raw_line in text.splitlines():
        if "|" not in raw_line:
            continue
        parts = [part.strip() for part in raw_line.split("|")]
        if len(parts) != 3:
            continue
        label, amount_str, period = parts
        match = _AMOUNT_RE.search(amount_str)
        if not match:
            raise ValueError(f"Could not parse INR amount in line: {raw_line!r}")
        amount = int(match.group(1).replace(",", ""))
        if period not in ("month", "year", "once"):
            raise ValueError(f"Unsupported billing period {period!r} in line: {raw_line!r}")
        items.append((label, amount, period))
    return items


def to_annual_amount(amount: int, period: str) -> int:
    """Convert a recurring monthly or yearly line item to an annual integer INR value."""
    if period == "month":
        return amount * 12
    if period == "year":
        return amount
    raise ValueError(f"Expected recurring period ('month' or 'year'), got {period!r}")


def reconstruct_agreement(
    ctx: RenewalContext,
    task: Dict[str, Any],
    q_at: datetime,
) -> AgreementInfo:
    """Reconstruct the signed base agreement and latest effective signed riders."""
    org = task["org"]
    room = task["room"]
    source_id = task["source"]

    base = ctx.docs_by_id.get(source_id)
    if (
        base is None
        or base["org"] != org
        or base["room"] != room
        or base["kind"] != "agreement"
        or base["status"] != "signed"
        or not is_effective_window(base["_at"], base["_effective"], q_at)
    ):
        raise ValueError(f"Task source {source_id} is not a valid signed effective agreement at {q_at}")

    lot_m = _SCHEDULE_RE.search(base["text"])
    sender_m = _SENDER_RE.search(base["text"])
    desk_m = _DESK_CUTOFF_RE.search(base["text"])
    if not (lot_m and sender_m and desk_m):
        raise ValueError(f"Agreement {source_id} missing required schedule/sender/desk/cutoff clause")

    lot = lot_m.group(1)
    supplier_sender = sender_m.group(1)
    desk = desk_m.group(1)
    cutoff_dt = parse_ts(desk_m.group(2))

    original = 0
    for label, amount, period in parse_line_items(base["text"]):
        if label == "Fleet":
            original += to_annual_amount(amount, period)

    candidates = ctx.amendments_by_parent.get((org, room, source_id), [])
    latest_by_series: Dict[str, Dict[str, Any]] = {}
    rejected_notes: List[str] = []

    for doc in candidates:
        title = doc.get("title") or f"Rider {doc.get('series') or ''}".strip()
        if doc["status"] != "signed":
            if doc["_at"] <= q_at:
                rejected_notes.append(f"Excluded draft amendment '{title}' (status is '{doc['status']}', not 'signed').")
            continue
        if doc["_at"] > q_at:
            continue
        if doc["_effective"] > q_at:
            rejected_notes.append(
                f"Excluded amendment '{title}' (Series {doc.get('series')}): effective {format_ist_12h(doc['_effective'])} is after this snapshot."
            )
            continue
        series_key = doc.get("series") or doc["id"]
        prev = latest_by_series.get(series_key)
        if prev is None or (doc["_at"], doc["id"]) > (prev["_at"], prev["id"]):
            latest_by_series[series_key] = doc

    selected_riders = sorted(latest_by_series.values(), key=lambda d: (d.get("series") or "", d["id"]))
    current = original
    for rider in selected_riders:
        for label, amount, period in parse_line_items(rider["text"]):
            if label == "Standby vehicles":
                current += to_annual_amount(amount, period)
            elif label == "Service credit":
                current -= to_annual_amount(amount, period)
            # Exclude One-time fit-out and Refundable deposit

    return AgreementInfo(
        source_id=source_id,
        riders=[r["id"] for r in selected_riders],
        lot=lot,
        supplier_sender=supplier_sender,
        desk=desk,
        cutoff_dt=cutoff_dt,
        cutoff_str=format_ist(cutoff_dt),
        original=original,
        current=current,
        rejected_notes=rejected_notes,
    )
