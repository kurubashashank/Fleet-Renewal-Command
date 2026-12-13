"""Deterministic, offline decision engine for the WorkElate renewal exercise."""

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP


IST = timezone(timedelta(hours=5, minutes=30))
LINE_RE = re.compile(
    r"^\s*(.*?)\s*\|\s*INR\s*([\d,]+(?:\.\d+)?)\s*\|\s*(month|year|once)\s*$",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
LOT_RE = re.compile(r"\bSchedule\s+([^\s.]+)")
CUTOFF_RE = re.compile(
    r"\bbefore\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?[+-]\d{2}:\d{2})"
)


def parse_time(value):
    if value is None:
        return None
    try:
        result = datetime.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError("Invalid ISO timestamp: {!r}".format(value)) from error
    if result.tzinfo is None:
        raise ValueError("Timestamp must include a UTC offset: {!r}".format(value))
    return result


def format_time(value):
    if value is None:
        return None
    rendered = value.astimezone(IST).strftime("%Y-%m-%dT%H:%M%z")
    return rendered[:-2] + ":" + rendered[-2:]


def half_away_from_zero(numerator, denominator):
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    sign = -1 if numerator < 0 else 1
    magnitude = abs(numerator)
    return sign * ((2 * magnitude + denominator) // (2 * denominator))


def annual_amount(amount, term):
    if term == "month":
        return amount * 12
    if term == "year":
        return amount
    return 0


def line_items(document):
    items = []
    for line in document.get("text", "").splitlines():
        match = LINE_RE.match(line)
        if match:
            label, amount, term = match.groups()
            items.append(
                (label.strip(), Decimal(amount.replace(",", "")), term.lower())
            )
    return items


def _row_key(row):
    return (parse_time(row["at"]), row.get("id", ""))


def prepare(tables, indexed=True):
    """Keep the original tables and optionally build scoped lookup indexes."""
    context = {"tables": tables, "indexed": indexed}
    if not indexed:
        return context

    indexes = {
        "task": {},
        "document": {},
        "room": {},
        "staff_org": {},
        "staff_id": {},
        "staff_email": {},
    }
    for row in tables.get("tasks", []):
        indexes["task"][(row.get("org"), row.get("id"))] = row
    for row in tables.get("documents", []):
        indexes["document"][(row.get("org"), row.get("room"), row.get("id"))] = row
    for name in (
        "access",
        "chat",
        "documents",
        "handoffs",
        "mail",
        "policy",
        "reminders",
        "signoffs",
    ):
        scoped = {}
        for row in tables.get(name, []):
            scoped.setdefault((row.get("org"), row.get("room")), []).append(row)
        for rows in scoped.values():
            rows.sort(key=_row_key)
        indexes["room"][name] = scoped
    for row in tables.get("staff", []):
        org = row.get("org")
        indexes["staff_org"].setdefault(org, []).append(row)
        indexes["staff_id"][(org, row.get("id"))] = row
        indexes["staff_email"][(org, row.get("email"))] = row
    context["indexes"] = indexes
    return context


def _room_rows(context, table, org, room):
    if context.get("indexed"):
        return context["indexes"]["room"].get(table, {}).get((org, room), ())
    return (
        row
        for row in context["tables"].get(table, [])
        if row.get("org") == org and row.get("room") == room
    )


def _staff_rows(context, org):
    if context.get("indexed"):
        return context["indexes"]["staff_org"].get(org, ())
    return [row for row in context["tables"].get("staff", []) if row.get("org") == org]


def _task(context, org, task_id):
    if context.get("indexed"):
        return context["indexes"]["task"].get((org, task_id))
    for row in context["tables"].get("tasks", []):
        if row.get("org") == org and row.get("id") == task_id:
            return row
    return None


def _document(context, org, room, document_id):
    if context.get("indexed"):
        return context["indexes"]["document"].get((org, room, document_id))
    for row in _room_rows(context, "documents", org, room):
        if row.get("id") == document_id:
            return row
    return None


def _latest(rows):
    candidates = list(rows)
    return max(candidates, key=_row_key) if candidates else None


def _visible(row, now):
    return parse_time(row["at"]) <= now


def _permitted(context, question, task, now):
    latest = _latest(
        row
        for row in _room_rows(context, "access", question["org"], task["room"])
        if row.get("viewer") == question.get("viewer") and _visible(row, now)
    )
    return latest is not None and latest.get("state") == "grant"


def _parse_agreement(document):
    lot_match = LOT_RE.search(document.get("text", ""))
    emails = EMAIL_RE.findall(document.get("text", ""))
    cutoff_match = CUTOFF_RE.search(document.get("text", ""))
    supplier = emails[0] if emails else None
    desk = emails[1] if len(emails) > 1 else None
    cutoff = parse_time(cutoff_match.group(1)) if cutoff_match else None
    return (lot_match.group(1) if lot_match else None, supplier, desk, cutoff)


def _agreement(context, task, org, room, now):
    source_id = task.get("source")
    source = _document(context, org, room, source_id)
    if (
        source is None
        or source.get("kind") != "agreement"
        or source.get("status") != "signed"
        or not _visible(source, now)
        or parse_time(source.get("effective")) > now
    ):
        return (
            {
                "source": source_id,
                "riders": [],
                "lot": None,
                "desk": None,
                "cutoff": None,
                "original": None,
                "current": None,
            },
            None,
        )

    lot, supplier, desk, cutoff = _parse_agreement(source)
    original = sum(
        (annual_amount(amount, term) for label, amount, term in line_items(source)
         if label.casefold() == "fleet"),
        Decimal(0),
    )
    amendments = [
        row
        for row in _room_rows(context, "documents", org, room)
        if row.get("kind") == "amendment"
        and row.get("status") == "signed"
        and row.get("parent") == source_id
        and row.get("series") is not None
        and _visible(row, now)
        and parse_time(row.get("effective")) <= now
    ]
    latest_by_series = {}
    for amendment in amendments:
        series = amendment["series"]
        if series not in latest_by_series or _row_key(amendment) > _row_key(
            latest_by_series[series]
        ):
            latest_by_series[series] = amendment

    standby = Decimal(0)
    credits = Decimal(0)
    for amendment in latest_by_series.values():
        for label, amount, term in line_items(amendment):
            if label.casefold() == "standby vehicles":
                standby += annual_amount(amount, term)
            elif label.casefold() == "service credit":
                credits += annual_amount(amount, term)

    current = original + standby - credits
    agreement = {
        "source": source_id,
        "riders": sorted(row["id"] for row in latest_by_series.values()),
        "lot": lot,
        "desk": desk,
        "cutoff": format_time(cutoff),
        "original": int(original),
        "current": int(current),
    }
    details = {
        "source": source,
        "supplier": supplier,
        "cutoff_dt": cutoff,
        "original": int(original),
        "standby": int(standby),
        "credits": int(credits),
    }
    return agreement, details


def _quote(context, org, room, now, source_id, lot, supplier, current):
    if not (source_id and lot and supplier):
        return (
            {
                "quote": None,
                "letter": None,
                "annual": None,
                "increase": None,
                "bps": None,
                "year_one": None,
            },
            None,
        )

    mails = [
        row
        for row in _room_rows(context, "mail", org, room)
        if row.get("delivery") == "received"
        and row.get("sender") == supplier
        and _visible(row, now)
    ]
    mail_by_document = {}
    for mail in mails:
        for file_id in mail.get("files", []):
            mail_by_document.setdefault(file_id, []).append(mail)

    candidates = []
    for document in _room_rows(context, "documents", org, room):
        if (
            document.get("kind") != "quotation"
            or document.get("status") != "issued"
            or document.get("parent") != source_id
            or document.get("lot") != lot
            or not _visible(document, now)
            or parse_time(document.get("effective")) > now
        ):
            continue
        access_ends = parse_time(document.get("access_ends"))
        if access_ends is not None and now >= access_ends:
            continue
        qualifying_mails = mail_by_document.get(document.get("id"), [])
        if not qualifying_mails:
            continue
        letter = _latest(qualifying_mails)
        candidates.append((document, letter))

    if not candidates:
        return (
            {
                "quote": None,
                "letter": None,
                "annual": None,
                "increase": None,
                "bps": None,
                "year_one": None,
            },
            None,
        )

    document, letter = max(
        candidates,
        key=lambda pair: (
            pair[0].get("revision", -1),
            parse_time(pair[1]["at"]),
            parse_time(pair[0]["at"]),
            pair[0]["id"],
            pair[1]["id"],
        ),
    )
    fleet = Decimal(0)
    dispatch = Decimal(0)
    mobilisation = Decimal(0)
    for label, amount, term in line_items(document):
        if label.casefold() == "fleet":
            fleet += annual_amount(amount, term)
        elif label.casefold() == "dispatch":
            dispatch += annual_amount(amount, term)
        elif label.casefold() == "mobilisation" and term == "once":
            mobilisation += amount
    annual = fleet + dispatch
    increase = annual - Decimal(current)
    annual_int = int(annual)
    increase_int = int(increase)
    bps = half_away_from_zero(increase_int * 10000, int(current))
    price = {
        "quote": document["id"],
        "letter": letter["id"],
        "annual": annual_int,
        "increase": increase_int,
        "bps": bps,
        "year_one": int(annual + mobilisation),
    }
    details = {
        "document": document,
        "letter": letter,
        "fleet": int(fleet),
        "dispatch": int(dispatch),
        "mobilisation": int(mobilisation),
    }
    return price, details


def _approval(context, org, room, task, now, price, current):
    policy = _latest(
        row
        for row in _room_rows(context, "policy", org, room)
        if _visible(row, now)
    )
    policy_id = policy["id"] if policy else None
    if policy is None:
        return {
            "instruction": None,
            "paused": False,
            "policy": None,
            "vp": None,
            "finance": None,
            "over_limit": False,
            "cleared": False,
        }, None, None

    over_limit = False
    if price.get("quote") is not None:
        increase = price["increase"]
        over_limit = (
            10000 * increase > policy["max_bps"] * current
            or price["year_one"] > policy["year_one_limit"]
        )

    signoffs = [
        row
        for row in _room_rows(context, "signoffs", org, room)
        if row.get("quote") == price.get("quote")
        and _visible(row, now)
    ]
    vp_signoff = _latest(row for row in signoffs if row.get("by") == policy["vp"])
    finance_signoff = _latest(
        row for row in signoffs if row.get("by") == policy["finance"]
    )
    finance_ok = finance_signoff is not None and finance_signoff.get("decision") == "cleared"
    if over_limit:
        vp_ok = vp_signoff is not None and vp_signoff.get("decision") == "exception"
    else:
        vp_ok = vp_signoff is not None and vp_signoff.get("decision") in {
            "approved",
            "exception",
        }
    cleared = bool(price.get("quote") and finance_ok and vp_ok)

    instruction = _latest(
        row
        for row in _room_rows(context, "chat", org, room)
        if row.get("writer") == policy["vp"]
        and row.get("link") == task["id"]
        and _visible(row, now)
    )
    approval = {
        "instruction": instruction["id"] if instruction else None,
        "paused": bool(
            instruction and instruction.get("text", "").startswith("Pause supplier contact")
        ),
        "policy": policy_id,
        "vp": vp_signoff["id"] if vp_signoff else None,
        "finance": finance_signoff["id"] if finance_signoff else None,
        "over_limit": over_limit,
        "cleared": cleared,
    }
    return approval, policy, instruction


def _owner_at(context, org, room, task, at):
    owner = task["owner"]
    handoff = None
    accepted = [
        row
        for row in _room_rows(context, "handoffs", org, room)
        if row.get("task") == task["id"]
        and row.get("status") == "accepted"
        and parse_time(row["at"]) <= at
    ]
    latest = _latest(accepted)
    if latest:
        owner = latest["to"]
        handoff = latest["id"]
    return owner, handoff


def _followup(context, task, org, room, now, agreement, agreement_details):
    owner, handoff_id = _owner_at(context, org, room, task, now)
    due = parse_time(task["due"])
    cutoff = agreement_details.get("cutoff_dt") if agreement_details else None
    staff = list(_staff_rows(context, org))
    staff_by_email = {row.get("email"): row for row in staff}
    leads = {
        row["id"]
        for row in staff
        if row.get("role") == "lead" and row.get("active") is True
    }
    owner_at_send = {}
    qualifying = []
    for mail in _room_rows(context, "mail", org, room):
        sent_at = parse_time(mail["at"])
        if (
            not _visible(mail, now)
            or mail.get("delivery") != "delivered"
            or sent_at <= parse_time(task["at"])
            or cutoff is None
            or sent_at >= cutoff
            or mail.get("to") != agreement.get("desk")
            or not mail.get("body", "").startswith(
                "HOLD {} / ".format(agreement.get("lot") or "")
            )
        ):
            continue
        sender = staff_by_email.get(mail.get("sender"))
        if sender is None:
            continue
        sender_id = sender["id"]
        if sender_id not in owner_at_send:
            owner_at_send[sender_id] = _owner_at(
                context, org, room, task, sent_at
            )[0]
        if sender_id == owner_at_send[sender_id] or sender_id in leads:
            qualifying.append(mail)

    receipt = min(qualifying, key=_row_key) if qualifying else None
    if receipt is not None:
        state = "kept" if parse_time(receipt["at"]) <= due else "late"
    elif cutoff is not None and now >= cutoff:
        state = "expired"
    elif now <= due:
        state = "open"
    else:
        state = "overdue"

    return {
        "owner": owner,
        "handoff": handoff_id,
        "due": format_time(due),
        "state": state,
        "receipt": receipt["id"] if receipt else None,
    }, receipt, due, cutoff


def _next(context, task, org, room, now, approval, followup, due, cutoff):
    ledger_rows = [
        row
        for row in _room_rows(context, "reminders", org, room)
        if row.get("task") == task["id"] and _visible(row, now)
    ]
    ledger = _latest(ledger_rows)
    live = ledger if ledger and ledger.get("status") == "open" else None
    expired = followup["state"] == "expired"

    if followup["receipt"] is not None:
        action = "closed"
    elif cutoff is not None and now >= cutoff:
        action = "escalate"
    elif approval["paused"]:
        action = "pause_contact"
    elif approval["cleared"]:
        action = "review_price"
    else:
        action = "request_hold"

    if followup["receipt"] is not None or expired:
        ring = None
        reminder_action = "cancel" if live else "none"
    else:
        ring_dt = due - timedelta(minutes=15)
        ring = format_time(ring_dt)
        live_due = parse_time(live["due"]) if live else None
        if live is None:
            reminder_action = "create"
        elif live.get("owner") == followup["owner"] and live_due == ring_dt:
            reminder_action = "keep"
        else:
            reminder_action = "replace"
    return {
        "action": action,
        "reminder": reminder_action,
        "ring": ring,
        "ledger": ledger["id"] if ledger else None,
    }


def answer(question, context):
    org = question.get("org")
    now = parse_time(question["at"])
    task = _task(context, org, question.get("task"))
    if task is None or parse_time(task["at"]) > now:
        return {key: None for key in ("agreement", "price", "approval", "followup", "next")}

    room = task["room"]
    if not _permitted(context, question, task, now):
        return {key: None for key in ("agreement", "price", "approval", "followup", "next")}

    agreement, agreement_details = _agreement(context, task, org, room, now)
    price, _ = _quote(
        context,
        org,
        room,
        now,
        task.get("source"),
        agreement.get("lot"),
        agreement_details.get("supplier") if agreement_details else None,
        agreement.get("current"),
    )
    approval, _, _ = _approval(
        context, org, room, task, now, price, agreement.get("current")
    )
    followup, _, due, cutoff = _followup(
        context, task, org, room, now, agreement, agreement_details
    )
    next_action = _next(
        context, task, org, room, now, approval, followup, due, cutoff
    )
    return {
        "agreement": agreement,
        "price": price,
        "approval": approval,
        "followup": followup,
        "next": next_action,
    }


def explain(question, context):
    result = answer(question, context)
    if result["agreement"] is None:
        return "Access denied or task unavailable; no task details are disclosed."

    task = _task(context, question["org"], question["task"])
    now = parse_time(question["at"])
    org, room = question["org"], task["room"]
    agreement, details = _agreement(context, task, org, room, now)
    price, price_details = _quote(
        context,
        org,
        room,
        now,
        task.get("source"),
        agreement.get("lot"),
        details.get("supplier") if details else None,
        agreement.get("current"),
    )
    approval, policy, instruction = _approval(
        context, org, room, task, now, price, agreement.get("current")
    )
    followup, receipt, due, cutoff = _followup(
        context, task, org, room, now, agreement, details
    )
    rows = [
        "Question {} at {}".format(question["id"], format_time(now)),
        "Owner: {} (accepted handoff: {}).".format(
            followup["owner"], followup["handoff"] or "none"
        ),
        "Agreement {} with riders {}.".format(
            agreement["source"], ", ".join(agreement["riders"]) or "none"
        ),
        "Quote {} via email {}.".format(
            price["quote"] or "none", price["letter"] or "none"
        ),
    ]
    if price_details:
        rows.append(
            "Price: Fleet INR {}; Dispatch INR {}; annual INR {}; current INR {}; "
            "increase INR {}; {} bps; mobilisation INR {}; year one INR {}.".format(
                price_details["fleet"],
                price_details["dispatch"],
                price["annual"],
                agreement["current"],
                price["increase"],
                price["bps"],
                price_details["mobilisation"],
                price["year_one"],
            )
        )
    rows.append(
        "Policy {}; VP sign-off {}; Finance sign-off {}; over limit {}; cleared {}.".format(
            approval["policy"],
            approval["vp"],
            approval["finance"],
            approval["over_limit"],
            approval["cleared"],
        )
    )
    rows.append(
        "VP instruction {}: {}.".format(
            approval["instruction"],
            instruction.get("text") if instruction else "none",
        )
    )
    if receipt:
        rows.append("Reservation delivered: {}.".format(receipt["id"]))
    else:
        rows.append("No qualifying reservation; follow-up state is {}.".format(followup["state"]))
        rejected = _rejected_reservation(context, task, org, room, now, agreement, details)
        if rejected:
            rows.append(
                "Tempting but invalid mail {}: {}.".format(rejected[0], rejected[1])
            )
    rows.append(
        "Next action {}; reminder {} at {}; ledger {}.".format(
            result["next"]["action"],
            result["next"]["reminder"],
            result["next"]["ring"] or "none",
            result["next"]["ledger"] or "none",
        )
    )
    return "\n".join(rows)


def _rejected_reservation(context, task, org, room, now, agreement, details):
    if not details:
        return None
    cutoff = details.get("cutoff_dt")
    staff_by_email = {row.get("email"): row for row in _staff_rows(context, org)}
    for mail in sorted(_room_rows(context, "mail", org, room), key=_row_key):
        if not _visible(mail, now) or "HOLD" not in mail.get("body", ""):
            continue
        sent_at = parse_time(mail["at"])
        if sent_at <= parse_time(task["at"]):
            reason = "it was not sent after task creation"
        elif cutoff is not None and sent_at >= cutoff:
            reason = "it was at or after the supplier cut-off"
        elif mail.get("delivery") != "delivered":
            reason = "delivery state is {}".format(mail.get("delivery"))
        elif mail.get("to") != agreement.get("desk"):
            reason = "it was addressed to a different mailbox"
        elif not mail.get("body", "").startswith(
            "HOLD {} / ".format(agreement.get("lot") or "")
        ):
            reason = "its HOLD prefix does not match the exact lot"
        else:
            sender = staff_by_email.get(mail.get("sender"))
            if sender is None:
                reason = "the sender is not an organisation staff member"
            else:
                owner, _ = _owner_at(context, org, room, task, sent_at)
                if sender["id"] != owner and sender.get("role") != "lead":
                    reason = "the sender was not the then-owner or procurement lead"
                else:
                    continue
        return mail["id"], reason
    return None
