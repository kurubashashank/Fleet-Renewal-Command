"""Quotation eligibility verification and deterministic INR pricing."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from .agreement import AgreementInfo, parse_line_items, to_annual_amount
from .indexes import RenewalContext
from .timeutils import format_ist_12h, is_effective_window


def round_half_away_from_zero(numerator: int, denominator: int) -> int:
    """Compute round(10000 * numerator / denominator) with halves rounded away from zero."""
    if denominator <= 0:
        raise ValueError(f"Denominator must be positive, got {denominator}")
    exact = (Decimal(numerator) * Decimal(10000)) / Decimal(denominator)
    return int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class PriceInfo:
    """Selected eligible quote and computed annual/year-one pricing metrics."""

    quote_id: str
    letter_id: str
    revision: int
    annual: int
    increase: int
    bps: int
    year_one: int
    fleet_annual: int
    dispatch_annual: int
    mobilisation_once: int
    rejected_notes: List[str]

    def to_output(self) -> Dict[str, Any]:
        return {
            "quote": self.quote_id,
            "letter": self.letter_id,
            "annual": self.annual,
            "increase": self.increase,
            "bps": self.bps,
            "year_one": self.year_one,
        }


def evaluate_price(
    ctx: RenewalContext,
    task: Dict[str, Any],
    agreement: AgreementInfo,
    q_at: datetime,
) -> PriceInfo:
    """Select the highest eligible quotation revision and compute all price metrics."""
    org = task["org"]
    room = task["room"]
    rejected_notes: List[str] = []

    # Check all quotations in the room attached to this parent so we can also record clear rejection diagnostics.
    eligible: List[Tuple[int, datetime, str, Dict[str, Any], Dict[str, Any]]] = []
    for doc in ctx.docs_by_room.get((org, room), []):
        if doc["kind"] != "quotation" or doc["parent"] != agreement.source_id:
            continue
        if doc["_at"] > q_at:
            continue
        q_title = doc.get("title") or f"Revision r{doc.get('revision')}"
        if doc["status"] != "issued":
            rejected_notes.append(f"Excluded quote '{q_title}' (r{doc.get('revision')}): status is '{doc['status']}', not 'issued'.")
            continue
        if doc.get("lot") != agreement.lot:
            rejected_notes.append(
                f"Excluded quote '{q_title}' (r{doc.get('revision')}): mismatched schedule lot."
            )
            continue
        if not is_effective_window(doc["_at"], doc["_effective"], q_at, doc.get("_access_ends")):
            if doc.get("_access_ends") is not None and q_at >= doc["_access_ends"]:
                rejected_notes.append(
                    f"Excluded quote '{q_title}' (r{doc.get('revision')}): access ended at {format_ist_12h(doc['_access_ends'])}."
                )
            else:
                rejected_notes.append(
                    f"Excluded quote '{q_title}' (r{doc.get('revision')}): effective {format_ist_12h(doc['_effective'])} is after this snapshot."
                )
            continue

        qualifying_mails: List[Dict[str, Any]] = []
        for mail in ctx.mail_by_quote_room.get((org, room, doc["id"]), []):
            if mail["_at"] > q_at:
                continue
            if mail["delivery"] != "received":
                continue
            if mail["sender"] != agreement.supplier_sender:
                rejected_notes.append(
                    f"Excluded email '{mail.get('subject') or 'Quote mail'}' for '{q_title}': sender '{mail['sender']}' is not the authorised supplier '{agreement.supplier_sender}'."
                )
                continue
            qualifying_mails.append(mail)

        if not qualifying_mails:
            rejected_notes.append(
                f"Excluded quote '{q_title}' (r{doc.get('revision')}): not attached to a received email from {agreement.supplier_sender}."
            )
            continue

        latest_mail = max(qualifying_mails, key=lambda m: (m["_at"], m["id"]))
        eligible.append((int(doc["revision"]), doc["_at"], doc["id"], doc, latest_mail))

    if not eligible:
        raise ValueError(f"No eligible quotation found for parent={agreement.source_id} lot={agreement.lot} at {q_at}")

    eligible.sort(key=lambda item: (item[0], item[1], item[2]))
    _, _, _, best_quote, best_mail = eligible[-1]

    fleet_annual = 0
    dispatch_annual = 0
    mobilisation_once = 0

    for label, amount, period in parse_line_items(best_quote["text"]):
        if label == "Fleet":
            fleet_annual += to_annual_amount(amount, period)
        elif label == "Dispatch":
            dispatch_annual += to_annual_amount(amount, period)
        elif label == "Mobilisation":
            if period != "once":
                raise ValueError(f"Expected Mobilisation period 'once', got {period!r} in {best_quote['id']}")
            mobilisation_once += amount
        # Exclude Optional GPS, Refundable deposit, and taxes

    annual = fleet_annual + dispatch_annual
    increase = annual - agreement.current
    bps = round_half_away_from_zero(increase, agreement.current)
    year_one = annual + mobilisation_once

    return PriceInfo(
        quote_id=best_quote["id"],
        letter_id=best_mail["id"],
        revision=int(best_quote["revision"]),
        annual=annual,
        increase=increase,
        bps=bps,
        year_one=year_one,
        fleet_annual=fleet_annual,
        dispatch_annual=dispatch_annual,
        mobilisation_once=mobilisation_once,
        rejected_notes=rejected_notes,
    )
