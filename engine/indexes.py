"""Indexed read-only snapshot context for efficient Renewal question answering."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .timeutils import parse_ts


def _attach_ts(row: Dict[str, Any], field: str = "at") -> Dict[str, Any]:
    """Return a shallow copy of row with pre-parsed datetime fields for fast comparison."""
    enriched = dict(row)
    if field in row and row[field] is not None:
        enriched[f"_{field}"] = parse_ts(row[field])
    return enriched


class RenewalContext:
    """In-memory multi-key indexes over all Renewal tables."""

    def __init__(self, tables: Dict[str, List[Dict[str, Any]]]) -> None:
        self.raw_tables = tables
        self.staff_by_id: Dict[str, Dict[str, Any]] = {}
        self.staff_by_org_email: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self.tasks_by_id: Dict[str, Dict[str, Any]] = {}
        self.docs_by_id: Dict[str, Dict[str, Any]] = {}

        self.access_by_key: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
        self.amendments_by_parent: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
        self.quotations_by_parent_lot: Dict[Tuple[str, str, str, str], List[Dict[str, Any]]] = defaultdict(list)
        self.docs_by_room: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)

        self.mail_by_room: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
        self.mail_by_quote_room: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)

        self.policy_by_room: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
        self.signoffs_by_quote: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
        self.chat_by_task: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
        self.handoffs_by_task: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
        self.reminders_by_task: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)

        self._build_all(tables)

    def _build_all(self, tables: Dict[str, List[Dict[str, Any]]]) -> None:
        for row in tables.get("staff", []):
            self.staff_by_id[row["id"]] = row
            self.staff_by_org_email[(row["org"], row["email"])] = row

        for row in tables.get("tasks", []):
            enriched = _attach_ts(row, "at")
            enriched["_due"] = parse_ts(row["due"])
            self.tasks_by_id[row["id"]] = enriched

        for row in tables.get("access", []):
            enriched = _attach_ts(row, "at")
            self.access_by_key[(row["org"], row["room"], row["viewer"])].append(enriched)

        for row in tables.get("documents", []):
            self._index_document(row)

        for row in tables.get("mail", []):
            self._index_mail(row)

        for row in tables.get("policy", []):
            enriched = _attach_ts(row, "at")
            self.policy_by_room[(row["org"], row["room"])].append(enriched)

        for row in tables.get("signoffs", []):
            enriched = _attach_ts(row, "at")
            self.signoffs_by_quote[(row["org"], row["room"], row["quote"])].append(enriched)

        for row in tables.get("chat", []):
            enriched = _attach_ts(row, "at")
            self.chat_by_task[(row["org"], row["room"], row["link"])].append(enriched)

        for row in tables.get("handoffs", []):
            enriched = _attach_ts(row, "at")
            self.handoffs_by_task[(row["org"], row["room"], row["task"])].append(enriched)

        for row in tables.get("reminders", []):
            enriched = _attach_ts(row, "at")
            enriched["_due"] = parse_ts(row["due"])
            self.reminders_by_task[(row["org"], row["room"], row["task"])].append(enriched)

        self._sort_lists()

    def _index_document(self, row: Dict[str, Any]) -> None:
        enriched = _attach_ts(row, "at")
        enriched["_effective"] = parse_ts(row["effective"])
        enriched["_access_ends"] = parse_ts(row["access_ends"]) if row.get("access_ends") else None
        self.docs_by_id[row["id"]] = enriched
        self.docs_by_room[(row["org"], row["room"])].append(enriched)
        parent = row.get("parent")
        if row["kind"] == "amendment" and parent:
            self.amendments_by_parent[(row["org"], row["room"], parent)].append(enriched)
        elif row["kind"] == "quotation" and parent and row.get("lot"):
            self.quotations_by_parent_lot[(row["org"], row["room"], parent, row["lot"])].append(enriched)

    def _index_mail(self, row: Dict[str, Any]) -> None:
        enriched = _attach_ts(row, "at")
        self.mail_by_room[(row["org"], row["room"])].append(enriched)
        for doc_id in row.get("files") or ():
            self.mail_by_quote_room[(row["org"], row["room"], doc_id)].append(enriched)

    def _sort_lists(self) -> None:
        def by_at_id(item: Dict[str, Any]) -> Tuple[datetime, str]:
            return (item["_at"], item["id"])

        for bucket in (
            self.access_by_key,
            self.amendments_by_parent,
            self.quotations_by_parent_lot,
            self.docs_by_room,
            self.mail_by_room,
            self.mail_by_quote_room,
            self.policy_by_room,
            self.signoffs_by_quote,
            self.chat_by_task,
            self.handoffs_by_task,
            self.reminders_by_task,
        ):
            for lst in bucket.values():
                lst.sort(key=by_at_id)

    def apply_single_record(self, table: str, record: Dict[str, Any]) -> None:
        """Incrementally add or update one record in-memory (for live-update benchmarks)."""
        if table == "policy":
            enriched = _attach_ts(record, "at")
            key = (record["org"], record["room"])
            lst = [x for x in self.policy_by_room[key] if x["id"] != record["id"]]
            lst.append(enriched)
            lst.sort(key=lambda x: (x["_at"], x["id"]))
            self.policy_by_room[key] = lst
        elif table == "signoffs":
            enriched = _attach_ts(record, "at")
            key = (record["org"], record["room"], record["quote"])
            lst = [x for x in self.signoffs_by_quote[key] if x["id"] != record["id"]]
            lst.append(enriched)
            lst.sort(key=lambda x: (x["_at"], x["id"]))
            self.signoffs_by_quote[key] = lst
        elif table == "mail":
            enriched = _attach_ts(record, "at")
            rkey = (record["org"], record["room"])
            lst = [x for x in self.mail_by_room[rkey] if x["id"] != record["id"]]
            lst.append(enriched)
            lst.sort(key=lambda x: (x["_at"], x["id"]))
            self.mail_by_room[rkey] = lst
            for doc_id in record.get("files") or ():
                qkey = (record["org"], record["room"], doc_id)
                qlst = [x for x in self.mail_by_quote_room[qkey] if x["id"] != record["id"]]
                qlst.append(enriched)
                qlst.sort(key=lambda x: (x["_at"], x["id"]))
                self.mail_by_quote_room[qkey] = qlst
        elif table == "handoffs":
            enriched = _attach_ts(record, "at")
            key = (record["org"], record["room"], record["task"])
            lst = [x for x in self.handoffs_by_task[key] if x["id"] != record["id"]]
            lst.append(enriched)
            lst.sort(key=lambda x: (x["_at"], x["id"]))
            self.handoffs_by_task[key] = lst
        elif table == "chat":
            enriched = _attach_ts(record, "at")
            key = (record["org"], record["room"], record["link"])
            lst = [x for x in self.chat_by_task[key] if x["id"] != record["id"]]
            lst.append(enriched)
            lst.sort(key=lambda x: (x["_at"], x["id"]))
            self.chat_by_task[key] = lst
        elif table == "access":
            enriched = _attach_ts(record, "at")
            key = (record["org"], record["room"], record["viewer"])
            lst = [x for x in self.access_by_key[key] if x["id"] != record["id"]]
            lst.append(enriched)
            lst.sort(key=lambda x: (x["_at"], x["id"]))
            self.access_by_key[key] = lst
        elif table == "reminders":
            enriched = _attach_ts(record, "at")
            enriched["_due"] = parse_ts(record["due"])
            key = (record["org"], record["room"], record["task"])
            lst = [x for x in self.reminders_by_task[key] if x["id"] != record["id"]]
            lst.append(enriched)
            lst.sort(key=lambda x: (x["_at"], x["id"]))
            self.reminders_by_task[key] = lst
        elif table == "documents":
            self._index_document(record)
            self._sort_lists()
        else:
            raise ValueError(f"Unsupported incremental table update: {table}")

    def resolve_staff(self, org: str, staff_id: str) -> Optional[Dict[str, Any]]:
        """Resolve a staff record only within the given organisation."""
        staff = self.staff_by_id.get(staff_id)
        if staff is None or staff["org"] != org:
            return None
        return staff

    def resolve_staff_by_email(self, org: str, email: str) -> Optional[Dict[str, Any]]:
        """Resolve a staff record by email within the given organisation."""
        return self.staff_by_org_email.get((org, email))
