import copy
import unittest

from renewal_engine import answer, half_away_from_zero, prepare


TABLE_NAMES = (
    "access",
    "chat",
    "documents",
    "handoffs",
    "mail",
    "policy",
    "reminders",
    "signoffs",
    "staff",
    "tasks",
)


def fixture():
    tables = {name: [] for name in TABLE_NAMES}
    tables["tasks"].append(
        {
            "id": "task",
            "org": "ORG",
            "room": "ROOM",
            "at": "2026-12-14T08:00+05:30",
            "source": "agreement",
            "owner": "buyer",
            "due": "2026-12-14T15:30+05:30",
        }
    )
    tables["access"].append(
        {
            "id": "grant",
            "org": "ORG",
            "room": "ROOM",
            "viewer": "viewer",
            "at": "2026-12-14T08:00+05:30",
            "state": "grant",
        }
    )
    tables["documents"].extend(
        [
            {
                "id": "agreement",
                "org": "ORG",
                "room": "ROOM",
                "kind": "agreement",
                "status": "signed",
                "parent": None,
                "at": "2026-08-01T10:00+05:30",
                "effective": "2026-08-01T10:00+05:30",
                "text": (
                    "Schedule LOT-1.\n"
                    "Fleet | INR 1,000 | month\n"
                    "Only offers from supplier@example.com count.\n"
                    "Write to desk@example.com before "
                    "2026-12-14T17:00+05:30."
                ),
            },
            {
                "id": "rider-old",
                "org": "ORG",
                "room": "ROOM",
                "kind": "amendment",
                "status": "signed",
                "parent": "agreement",
                "series": "B",
                "at": "2026-12-14T14:50+05:30",
                "effective": "2026-12-14T14:00+05:30",
                "text": (
                    "Standby vehicles | INR 100 | month\n"
                    "Service credit | INR 50 | month\n"
                    "One-time fit-out | INR 400 | once"
                ),
            },
            {
                "id": "rider-future-record",
                "org": "ORG",
                "room": "ROOM",
                "kind": "amendment",
                "status": "signed",
                "parent": "agreement",
                "series": "B",
                "at": "2026-12-14T16:01+05:30",
                "effective": "2026-12-14T14:00+05:30",
                "text": "Standby vehicles | INR 900 | month",
            },
            {
                "id": "rider-future-effective",
                "org": "ORG",
                "room": "ROOM",
                "kind": "amendment",
                "status": "signed",
                "parent": "agreement",
                "series": "C",
                "at": "2026-12-14T14:00+05:30",
                "effective": "2026-12-14T16:01+05:30",
                "text": "Standby vehicles | INR 900 | month",
            },
            {
                "id": "rider-draft",
                "org": "ORG",
                "room": "ROOM",
                "kind": "amendment",
                "status": "draft",
                "parent": "agreement",
                "series": "D",
                "at": "2026-12-14T14:00+05:30",
                "effective": "2026-12-14T14:00+05:30",
                "text": "Standby vehicles | INR 900 | month",
            },
            {
                "id": "quote",
                "org": "ORG",
                "room": "ROOM",
                "kind": "quotation",
                "status": "issued",
                "parent": "agreement",
                "revision": 2,
                "lot": "LOT-1",
                "access_ends": None,
                "at": "2026-12-14T15:00+05:30",
                "effective": "2026-12-14T15:00+05:30",
                "text": (
                    "Fleet | INR 1,100 | month\n"
                    "Dispatch | INR 20 | month\n"
                    "Mobilisation | INR 300 | once\n"
                    "Optional GPS | INR 900 | month\n"
                    "Refundable deposit | INR 1,000 | once"
                ),
            },
            {
                "id": "expired-quote",
                "org": "ORG",
                "room": "ROOM",
                "kind": "quotation",
                "status": "issued",
                "parent": "agreement",
                "revision": 3,
                "lot": "LOT-1",
                "access_ends": "2026-12-14T16:00+05:30",
                "at": "2026-12-14T15:30+05:30",
                "effective": "2026-12-14T15:30+05:30",
                "text": "Fleet | INR 9,000 | month",
            },
        ]
    )
    tables["mail"].extend(
        [
            {
                "id": "letter-old",
                "org": "ORG",
                "room": "ROOM",
                "at": "2026-12-14T15:01+05:30",
                "sender": "supplier@example.com",
                "to": "buyer@example.com",
                "delivery": "received",
                "files": ["quote"],
                "body": "First copy.",
            },
            {
                "id": "letter-latest",
                "org": "ORG",
                "room": "ROOM",
                "at": "2026-12-14T15:10+05:30",
                "sender": "supplier@example.com",
                "to": "buyer@example.com",
                "delivery": "received",
                "files": ["quote"],
                "body": "Repeated copy.",
            },
            {
                "id": "expired-letter",
                "org": "ORG",
                "room": "ROOM",
                "at": "2026-12-14T15:31+05:30",
                "sender": "supplier@example.com",
                "to": "buyer@example.com",
                "delivery": "received",
                "files": ["expired-quote"],
                "body": "Expired offer.",
            },
        ]
    )
    tables["policy"].append(
        {
            "id": "policy",
            "org": "ORG",
            "room": "ROOM",
            "at": "2026-12-14T08:00+05:30",
            "vp": "vp",
            "finance": "finance",
            "max_bps": 600,
            "year_one_limit": 14000,
        }
    )
    tables["signoffs"].extend(
        [
            {
                "id": "vp-vote",
                "org": "ORG",
                "room": "ROOM",
                "at": "2026-12-14T15:20+05:30",
                "quote": "quote",
                "by": "vp",
                "decision": "exception",
            },
            {
                "id": "finance-vote",
                "org": "ORG",
                "room": "ROOM",
                "at": "2026-12-14T15:21+05:30",
                "quote": "quote",
                "by": "finance",
                "decision": "cleared",
            },
        ]
    )
    tables["staff"].extend(
        [
            {"id": "buyer", "org": "ORG", "email": "buyer@example.com", "role": "buyer", "active": True},
            {"id": "backup", "org": "ORG", "email": "backup@example.com", "role": "backup", "active": True},
            {"id": "lead", "org": "ORG", "email": "lead@example.com", "role": "lead", "active": True},
            {"id": "vp", "org": "ORG", "email": "vp@example.com", "role": "vp", "active": True},
            {"id": "finance", "org": "ORG", "email": "finance@example.com", "role": "finance", "active": True},
            {"id": "viewer", "org": "ORG", "email": "viewer@example.com", "role": "lead", "active": True},
        ]
    )
    tables["handoffs"].append(
        {
            "id": "handoff",
            "org": "ORG",
            "room": "ROOM",
            "task": "task",
            "at": "2026-12-14T15:50+05:30",
            "to": "backup",
            "status": "accepted",
        }
    )
    tables["mail"].extend(
        [
            {
                "id": "not-current-owner",
                "org": "ORG",
                "room": "ROOM",
                "at": "2026-12-14T15:55+05:30",
                "sender": "buyer@example.com",
                "to": "desk@example.com",
                "delivery": "delivered",
                "files": [],
                "body": "HOLD LOT-1 / Monday shift",
            },
            {
                "id": "reservation",
                "org": "ORG",
                "room": "ROOM",
                "at": "2026-12-14T15:56+05:30",
                "sender": "lead@example.com",
                "to": "desk@example.com",
                "delivery": "delivered",
                "files": [],
                "body": "HOLD LOT-1 / Monday shift",
            },
        ]
    )
    tables["reminders"].append(
        {
            "id": "reminder",
            "org": "ORG",
            "room": "ROOM",
            "task": "task",
            "at": "2026-12-14T15:00+05:30",
            "owner": "buyer",
            "due": "2026-12-14T15:15+05:30",
            "status": "open",
        }
    )
    question = {
        "id": "q",
        "org": "ORG",
        "viewer": "viewer",
        "task": "task",
        "at": "2026-12-14T16:00+05:30",
    }
    return tables, question


class RenewalEngineTests(unittest.TestCase):
    def test_scoped_reconstruction_and_reservation(self):
        tables, question = fixture()
        result = answer(question, prepare(tables))
        self.assertEqual(result["agreement"]["riders"], ["rider-old"])
        self.assertEqual(result["agreement"]["original"], 12000)
        self.assertEqual(result["agreement"]["current"], 12600)
        self.assertEqual(result["price"], {
            "quote": "quote",
            "letter": "letter-latest",
            "annual": 13440,
            "increase": 840,
            "bps": 667,
            "year_one": 13740,
        })
        self.assertEqual(result["approval"]["vp"], "vp-vote")
        self.assertTrue(result["approval"]["cleared"])
        self.assertEqual(result["followup"]["owner"], "backup")
        self.assertEqual(result["followup"]["receipt"], "reservation")
        self.assertEqual(result["followup"]["state"], "late")
        self.assertEqual(result["next"]["action"], "closed")
        self.assertEqual(result["next"]["reminder"], "cancel")

    def test_revocation_denies_all_groups_without_leaking_details(self):
        tables, question = fixture()
        tables["access"].append(
            {
                "id": "revoke",
                "org": "ORG",
                "room": "ROOM",
                "viewer": "viewer",
                "at": question["at"],
                "state": "revoke",
            }
        )
        result = answer(question, prepare(tables))
        self.assertEqual(set(result), {"agreement", "price", "approval", "followup", "next"})
        self.assertTrue(all(value is None for value in result.values()))

    def test_future_quote_and_cutoff_delivery_are_not_visible(self):
        tables, question = fixture()
        question["at"] = "2026-12-14T14:59+05:30"
        result = answer(question, prepare(tables))
        self.assertIsNone(result["price"]["quote"])

        tables, question = fixture()
        tables["mail"] = [
            row for row in tables["mail"] if row["id"] not in {"reservation", "not-current-owner"}
        ]
        tables["mail"].append(
            {
                "id": "at-cutoff",
                "org": "ORG",
                "room": "ROOM",
                "at": "2026-12-14T17:00+05:30",
                "sender": "lead@example.com",
                "to": "desk@example.com",
                "delivery": "delivered",
                "files": [],
                "body": "HOLD LOT-1 / Monday shift",
            }
        )
        question["at"] = "2026-12-14T17:00+05:30"
        result = answer(question, prepare(tables))
        self.assertIsNone(result["followup"]["receipt"])
        self.assertEqual(result["followup"]["state"], "expired")
        self.assertEqual(result["next"]["action"], "escalate")

    def test_latest_closed_reminder_is_not_live_and_replay_is_stable(self):
        tables, question = fixture()
        tables["reminders"].append(
            {
                "id": "closed",
                "org": "ORG",
                "room": "ROOM",
                "task": "task",
                "at": "2026-12-14T15:59+05:30",
                "owner": "backup",
                "due": "2026-12-14T15:15+05:30",
                "status": "closed",
            }
        )
        context = prepare(tables)
        first = answer(question, context)
        second = answer(copy.deepcopy(question), context)
        self.assertEqual(first, second)
        self.assertEqual(first["next"]["ledger"], "closed")
        self.assertEqual(first["next"]["reminder"], "none")

    def test_half_values_round_away_from_zero(self):
        self.assertEqual(half_away_from_zero(1, 2), 1)
        self.assertEqual(half_away_from_zero(-1, 2), -1)
        self.assertEqual(half_away_from_zero(3, 2), 2)


if __name__ == "__main__":
    unittest.main()
