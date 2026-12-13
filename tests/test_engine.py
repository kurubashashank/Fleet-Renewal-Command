"""Comprehensive unit and regression tests for the deterministic Renewal engine."""
from __future__ import annotations

import copy
import unittest
from typing import Any, Dict, List

from engine.answer import GROUPS, answer, explain_question, prepare
from engine.timeutils import format_ist_12h, parse_ts


def _base_tables() -> Dict[str, List[Dict[str, Any]]]:
    """Create a minimal clean synthetic fixture covering one org, room, and task."""
    return {
        "staff": [
            {"id": "s_lead", "org": "TW", "name": "Leena", "email": "lead@tw.example", "role": "lead", "active": True},
            {"id": "s_buyer", "org": "TW", "name": "Arjun", "email": "buyer@tw.example", "role": "buyer", "active": True},
            {"id": "s_backup", "org": "TW", "name": "Nisha", "email": "backup@tw.example", "role": "backup", "active": True},
            {"id": "s_vp", "org": "TW", "name": "Vikram", "email": "vp@tw.example", "role": "vp", "active": True},
            {"id": "s_fin", "org": "TW", "name": "Neha", "email": "fin@tw.example", "role": "finance", "active": True},
            {"id": "s_other", "org": "ZZ", "name": "Other", "email": "lead@zz.example", "role": "lead", "active": True},
        ],
        "access": [
            {"id": "acc1", "org": "TW", "room": "r1", "at": "2026-12-07T18:00+05:30", "viewer": "s_lead", "state": "grant"},
        ],
        "tasks": [
            {
                "id": "t1",
                "org": "TW",
                "room": "r1",
                "at": "2026-12-11T22:00+05:30",
                "source": "doc_base",
                "origin": "m0",
                "owner": "s_buyer",
                "due": "2026-12-14T15:30+05:30",
                "title": "Confirm bus reservation",
                "summary": "Hold buses",
            }
        ],
        "documents": [
            {
                "id": "doc_base",
                "org": "TW",
                "room": "r1",
                "at": "2026-08-09T14:40+05:30",
                "kind": "agreement",
                "title": "Base",
                "author": "s_buyer",
                "docket": "f0",
                "parent": None,
                "status": "signed",
                "effective": "2026-08-14T11:20+05:30",
                "text": (
                    "Schedule PN-N12. Signed by both parties.\n"
                    "Fleet | INR 4,00,000 | month\n"
                    "Refundable deposit | INR 1,25,000 | once\n"
                    "Only offers from kavya@supplier.example count.\n"
                    "Write to desk@supplier.example before 2026-12-14T17:00+05:30 to keep 12 buses available."
                ),
            },
            {
                "id": "rider_b1",
                "org": "TW",
                "room": "r1",
                "at": "2026-12-10T17:40+05:30",
                "kind": "amendment",
                "title": "Rider B",
                "author": "s_buyer",
                "docket": "f1",
                "parent": "doc_base",
                "series": "B",
                "status": "signed",
                "effective": "2026-12-11T05:20+05:30",
                "text": "Standby vehicles | INR 40,000 | month\nOne-time fit-out | INR 45,000 | once",
            },
            {
                "id": "q_r1",
                "org": "TW",
                "room": "r1",
                "at": "2026-12-14T12:00+05:30",
                "kind": "quotation",
                "title": "Quote r1",
                "author": None,
                "docket": "f2",
                "parent": "doc_base",
                "status": "issued",
                "effective": "2026-12-14T12:00+05:30",
                "access_ends": None,
                "lot": "PN-N12",
                "revision": 1,
                "text": (
                    "Fleet | INR 4,75,200 | month\n"
                    "Dispatch | INR 8,800 | month\n"
                    "Optional GPS | INR 9,500 | month\n"
                    "Mobilisation | INR 1,20,000 | once\n"
                    "Refundable deposit | INR 1,80,000 | once"
                ),
            },
        ],
        "mail": [
            {
                "id": "m_quote_1",
                "org": "TW",
                "room": "r1",
                "at": "2026-12-14T12:05+05:30",
                "thread": "th1",
                "sender": "kavya@supplier.example",
                "to": "lead@tw.example",
                "subject": "Quote",
                "body": "Attached",
                "delivery": "received",
                "files": ["q_r1"],
            }
        ],
        "policy": [
            {
                "id": "pol1",
                "org": "TW",
                "room": "r1",
                "at": "2026-12-10T04:20+05:30",
                "vp": "s_vp",
                "finance": "s_fin",
                "max_bps": 600,
                "year_one_limit": 5800000,
                "note": "Current",
            }
        ],
        "signoffs": [],
        "chat": [],
        "handoffs": [],
        "reminders": [],
    }


def _q(at: str = "2026-12-14T16:12+05:30", viewer: str = "s_lead", org: str = "TW", task: str = "t1") -> Dict[str, Any]:
    return {"id": "q1", "org": org, "viewer": viewer, "task": task, "at": at, "text": "Status?"}


class TestRenewalEngine(unittest.TestCase):
    def test_access_denied_cases(self) -> None:
        tables = _base_tables()
        # No grant for buyer
        ctx = prepare(tables)
        res = answer(_q(viewer="s_buyer"), ctx)
        self.assertEqual(res, {g: None for g in GROUPS})

        # Different org
        res_org = answer(_q(org="ZZ", viewer="s_other"), ctx)
        self.assertEqual(res_org, {g: None for g in GROUPS})

        # Wrong room (grant in r2, task in r1)
        t2 = copy.deepcopy(tables)
        t2["access"] = [{"id": "acc2", "org": "TW", "room": "r2", "at": "2026-12-07T18:00+05:30", "viewer": "s_lead", "state": "grant"}]
        self.assertEqual(answer(_q(), prepare(t2)), {g: None for g in GROUPS})

        # Revoked access (exclusive at exact revoke instant)
        t3 = copy.deepcopy(tables)
        t3["access"].append({"id": "acc_rev", "org": "TW", "room": "r1", "at": "2026-12-14T16:12+05:30", "viewer": "s_lead", "state": "revoke"})
        self.assertEqual(answer(_q(at="2026-12-14T16:12+05:30"), prepare(t3)), {g: None for g in GROUPS})
        self.assertIsNotNone(answer(_q(at="2026-12-14T16:11+05:30"), prepare(t3))["agreement"])

    def test_future_event_does_not_leak(self) -> None:
        tables = _base_tables()
        tables["handoffs"].append({"id": "ho1", "org": "TW", "room": "r1", "at": "2026-12-14T16:20+05:30", "task": "t1", "to": "s_backup", "status": "accepted"})
        ctx = prepare(tables)
        early = answer(_q(at="2026-12-14T16:12+05:30"), ctx)
        late = answer(_q(at="2026-12-14T16:20+05:30"), ctx)
        self.assertEqual(early["followup"]["owner"], "s_buyer")
        self.assertIsNone(early["followup"]["handoff"])
        self.assertEqual(late["followup"]["owner"], "s_backup")
        self.assertEqual(late["followup"]["handoff"], "ho1")

    def test_amendments_timing_draft_parent_and_credit(self) -> None:
        tables = _base_tables()
        # Recorded but not yet effective
        tables["documents"].append({
            "id": "rider_future_eff", "org": "TW", "room": "r1", "at": "2026-12-13T10:00+05:30",
            "kind": "amendment", "title": "F", "author": "s_buyer", "docket": "f", "parent": "doc_base",
            "series": "F", "status": "signed", "effective": "2027-01-01T00:00+05:30",
            "text": "Standby vehicles | INR 80,000 | month",
        })
        # Effective earlier, but recorded after question time
        tables["documents"].append({
            "id": "rider_future_rec", "org": "TW", "room": "r1", "at": "2026-12-14T16:30+05:30",
            "kind": "amendment", "title": "G", "author": "s_buyer", "docket": "f", "parent": "doc_base",
            "series": "G", "status": "signed", "effective": "2026-12-10T00:00+05:30",
            "text": "Standby vehicles | INR 80,000 | month",
        })
        # Draft amendment on same series
        tables["documents"].append({
            "id": "rider_draft", "org": "TW", "room": "r1", "at": "2026-12-14T10:00+05:30",
            "kind": "amendment", "title": "B draft", "author": "s_buyer", "docket": "f", "parent": "doc_base",
            "series": "B", "status": "draft", "effective": "2026-12-10T00:00+05:30",
            "text": "Standby vehicles | INR 99,000 | month",
        })
        # Wrong parent agreement
        tables["documents"].append({
            "id": "rider_wrong_parent", "org": "TW", "room": "r1", "at": "2026-12-14T10:00+05:30",
            "kind": "amendment", "title": "Wrong", "author": "s_buyer", "docket": "f", "parent": "other_doc",
            "series": "H", "status": "signed", "effective": "2026-12-10T00:00+05:30",
            "text": "Standby vehicles | INR 99,000 | month",
        })
        # Valid Service credit rider C
        tables["documents"].append({
            "id": "rider_c", "org": "TW", "room": "r1", "at": "2026-12-12T10:00+05:30",
            "kind": "amendment", "title": "C", "author": "s_buyer", "docket": "f", "parent": "doc_base",
            "series": "C", "status": "signed", "effective": "2026-12-13T00:00+05:30",
            "text": "Service credit | INR 5,000 | month\nOne-time fit-out | INR 25,000 | once",
        })
        res = answer(_q(), prepare(tables))
        self.assertEqual(sorted(res["agreement"]["riders"]), ["rider_b1", "rider_c"])
        self.assertEqual(res["agreement"]["original"], 4800000)
        # 4,800,000 + 480,000 - 60,000 = 5,220,000
        self.assertEqual(res["agreement"]["current"], 5220000)

    def test_quote_eligibility_pricing_and_half_away_rounding(self) -> None:
        tables = _base_tables()
        # Wrong lot rev 6
        tables["documents"].append({
            "id": "q_wrong_lot", "org": "TW", "room": "r1", "at": "2026-12-14T13:00+05:30",
            "kind": "quotation", "title": "r6", "author": None, "docket": "f", "parent": "doc_base",
            "status": "issued", "effective": "2026-12-14T13:00+05:30", "access_ends": None,
            "lot": "PN-N12-B", "revision": 6, "text": "Fleet | INR 1,00,000 | month",
        })
        tables["mail"].append({
            "id": "m_wrong_lot", "org": "TW", "room": "r1", "at": "2026-12-14T13:05+05:30",
            "thread": "th", "sender": "kavya@supplier.example", "to": "lead@tw.example",
            "subject": "Q", "body": "Q", "delivery": "received", "files": ["q_wrong_lot"],
        })
        # Wrong supplier rev 5
        tables["documents"].append({
            "id": "q_wrong_sup", "org": "TW", "room": "r1", "at": "2026-12-14T13:00+05:30",
            "kind": "quotation", "title": "r5", "author": None, "docket": "f", "parent": "doc_base",
            "status": "issued", "effective": "2026-12-14T13:00+05:30", "access_ends": None,
            "lot": "PN-N12", "revision": 5, "text": "Fleet | INR 1,00,000 | month",
        })
        tables["mail"].append({
            "id": "m_wrong_sup", "org": "TW", "room": "r1", "at": "2026-12-14T13:05+05:30",
            "thread": "th", "sender": "other@other.example", "to": "lead@tw.example",
            "subject": "Q", "body": "Q", "delivery": "received", "files": ["q_wrong_sup"],
        })
        # Missing from email files rev 8
        tables["documents"].append({
            "id": "q_no_mail", "org": "TW", "room": "r1", "at": "2026-12-14T13:00+05:30",
            "kind": "quotation", "title": "r8", "author": None, "docket": "f", "parent": "doc_base",
            "status": "issued", "effective": "2026-12-14T13:00+05:30", "access_ends": None,
            "lot": "PN-N12", "revision": 8, "text": "Fleet | INR 1,00,000 | month",
        })
        # Expired quote access rev 4
        tables["documents"].append({
            "id": "q_expired", "org": "TW", "room": "r1", "at": "2026-12-14T13:00+05:30",
            "kind": "quotation", "title": "r4", "author": None, "docket": "f", "parent": "doc_base",
            "status": "issued", "effective": "2026-12-14T13:00+05:30", "access_ends": "2026-12-14T16:12+05:30",
            "lot": "PN-N12", "revision": 4, "text": "Fleet | INR 1,00,000 | month",
        })
        tables["mail"].append({
            "id": "m_exp", "org": "TW", "room": "r1", "at": "2026-12-14T13:05+05:30",
            "thread": "th", "sender": "kavya@supplier.example", "to": "lead@tw.example",
            "subject": "Q", "body": "Q", "delivery": "received", "files": ["q_expired"],
        })
        # Repeated q_r1 in a later email
        tables["mail"].append({
            "id": "m_quote_2", "org": "TW", "room": "r1", "at": "2026-12-14T16:00+05:30",
            "thread": "th", "sender": "kavya@supplier.example", "to": "lead@tw.example",
            "subject": "Q2", "body": "Q2", "delivery": "received", "files": ["q_r1"],
        })
        res = answer(_q(), prepare(tables))
        self.assertEqual(res["price"]["quote"], "q_r1")
        self.assertEqual(res["price"]["letter"], "m_quote_2")
        # 4,75,200 * 12 + 8,800 * 12 = 5,702,400 + 105,600 = 5,808,000
        self.assertEqual(res["price"]["annual"], 5808000)
        # current = 4,800,000 + 480,000 = 5,280,000 -> increase = 528,000 -> bps = 1000
        self.assertEqual(res["price"]["increase"], 528000)
        self.assertEqual(res["price"]["bps"], 1000)
        self.assertEqual(res["price"]["year_one"], 5928000)

        # Half-away-from-zero rounding check: 10000 * 1 / 20000 = 0.5 -> 1 (not 0 from banker's rounding!)
        from engine.pricing import round_half_away_from_zero
        self.assertEqual(round_half_away_from_zero(1, 20000), 1)
        self.assertEqual(round_half_away_from_zero(3, 20000), 2)
        self.assertEqual(round_half_away_from_zero(-1, 20000), -1)

    def test_approvals_pause_and_resume(self) -> None:
        tables = _base_tables()
        # Finance says approved (not cleared), VP says approved (but over_limit requires exception!)
        tables["signoffs"].extend([
            {"id": "so_f1", "org": "TW", "room": "r1", "at": "2026-12-14T14:00+05:30", "quote": "q_r1", "by": "s_fin", "decision": "approved"},
            {"id": "so_v1", "org": "TW", "room": "r1", "at": "2026-12-14T14:01+05:30", "quote": "q_r1", "by": "s_vp", "decision": "approved"},
        ])
        tables["chat"].extend([
            {"id": "c1", "org": "TW", "room": "r1", "at": "2026-12-14T15:00+05:30", "writer": "s_vp", "text": "Pause supplier contact until audit", "link": "t1"},
        ])
        ctx = prepare(tables)
        r1 = answer(_q(at="2026-12-14T15:30+05:30"), ctx)
        self.assertTrue(r1["approval"]["over_limit"])
        self.assertFalse(r1["approval"]["cleared"])
        self.assertTrue(r1["approval"]["paused"])
        self.assertEqual(r1["approval"]["instruction"], "c1")
        self.assertEqual(r1["next"]["action"], "pause_contact")

        # Now Finance clears, VP gives exception, and VP sends non-pause chat replacing pause
        tables["signoffs"].extend([
            {"id": "so_f2", "org": "TW", "room": "r1", "at": "2026-12-14T15:40+05:30", "quote": "q_r1", "by": "s_fin", "decision": "cleared"},
            {"id": "so_v2", "org": "TW", "room": "r1", "at": "2026-12-14T15:41+05:30", "quote": "q_r1", "by": "s_vp", "decision": "exception"},
        ])
        tables["chat"].append(
            {"id": "c2", "org": "TW", "room": "r1", "at": "2026-12-14T15:45+05:30", "writer": "s_vp", "text": "You can contact the supplier again.", "link": "t1"}
        )
        r2 = answer(_q(at="2026-12-14T15:50+05:30"), prepare(tables))
        self.assertTrue(r2["approval"]["cleared"])
        self.assertFalse(r2["approval"]["paused"])
        self.assertEqual(r2["approval"]["instruction"], "c2")
        self.assertEqual(r2["next"]["action"], "review_price")

    def test_reservations_handoffs_and_reminders(self) -> None:
        tables = _base_tables()
        # Proposed handoff (does not change owner)
        tables["handoffs"].append({"id": "ho_prop", "org": "TW", "room": "r1", "at": "2026-12-14T15:10+05:30", "task": "t1", "to": "s_backup", "status": "proposed"})
        # Invalid emails: draft, bounced, wrong desk, wrong lot, personal sender
        tables["mail"].extend([
            {"id": "m_draft", "org": "TW", "room": "r1", "at": "2026-12-14T15:15+05:30", "thread": "t", "sender": "buyer@tw.example", "to": "desk@supplier.example", "subject": "H", "body": "HOLD PN-N12 / go", "delivery": "draft", "files": []},
            {"id": "m_bounced", "org": "TW", "room": "r1", "at": "2026-12-14T15:16+05:30", "thread": "t", "sender": "buyer@tw.example", "to": "desk@supplier.example", "subject": "H", "body": "HOLD PN-N12 / go", "delivery": "bounced", "files": []},
            {"id": "m_personal", "org": "TW", "room": "r1", "at": "2026-12-14T15:17+05:30", "thread": "t", "sender": "buyer@tw.example", "to": "kavya@supplier.example", "subject": "H", "body": "HOLD PN-N12 / go", "delivery": "delivered", "files": []},
            {"id": "m_bad_lot", "org": "TW", "room": "r1", "at": "2026-12-14T15:18+05:30", "thread": "t", "sender": "buyer@tw.example", "to": "desk@supplier.example", "subject": "H", "body": "HOLD PN-N12-B / go", "delivery": "delivered", "files": []},
            # Exact cutoff is exclusive!
            {"id": "m_at_cutoff", "org": "TW", "room": "r1", "at": "2026-12-14T17:00+05:30", "thread": "t", "sender": "buyer@tw.example", "to": "desk@supplier.example", "subject": "H", "body": "HOLD PN-N12 / late", "delivery": "delivered", "files": []},
        ])
        tables["reminders"].append({"id": "rem1", "org": "TW", "room": "r1", "at": "2026-12-14T15:00+05:30", "task": "t1", "owner": "s_buyer", "due": "2026-12-14T15:15+05:30", "status": "open"})

        ctx = prepare(tables)
        # At 15:25: open, reminder keep
        r_open = answer(_q(at="2026-12-14T15:25+05:30"), ctx)
        self.assertEqual(r_open["followup"]["owner"], "s_buyer")
        self.assertEqual(r_open["followup"]["state"], "open")
        self.assertEqual(r_open["next"]["reminder"], "keep")

        # Duplicate replay produces identical result
        self.assertEqual(answer(_q(at="2026-12-14T15:25+05:30"), ctx), r_open)

        # At 16:00: overdue, reminder keep
        r_over = answer(_q(at="2026-12-14T16:00+05:30"), ctx)
        self.assertEqual(r_over["followup"]["state"], "overdue")
        self.assertEqual(r_over["next"]["reminder"], "keep")

        # At 17:00 exact cutoff: expired, cancel live reminder, action escalate
        r_exp = answer(_q(at="2026-12-14T17:00+05:30"), ctx)
        self.assertEqual(r_exp["followup"]["state"], "expired")
        self.assertIsNone(r_exp["followup"]["receipt"])
        self.assertEqual(r_exp["next"]["action"], "escalate")
        self.assertEqual(r_exp["next"]["reminder"], "cancel")
        self.assertIsNone(r_exp["next"]["ring"])

        # Add accepted handoff at 16:20 -> reminder becomes replace; add valid delivery by new owner at 16:45 -> late & closed & cancel
        tables["handoffs"].append({"id": "ho_acc", "org": "TW", "room": "r1", "at": "2026-12-14T16:20+05:30", "task": "t1", "to": "s_backup", "status": "accepted"})
        ctx2 = prepare(tables)
        r_rep = answer(_q(at="2026-12-14T16:25+05:30"), ctx2)
        self.assertEqual(r_rep["followup"]["owner"], "s_backup")
        self.assertEqual(r_rep["next"]["reminder"], "replace")

        tables["mail"].append({"id": "m_valid", "org": "TW", "room": "r1", "at": "2026-12-14T16:45+05:30", "thread": "t", "sender": "backup@tw.example", "to": "desk@supplier.example", "subject": "H", "body": "HOLD PN-N12 / shift", "delivery": "delivered", "files": []})
        r_done = answer(_q(at="2026-12-14T16:50+05:30"), prepare(tables))
        self.assertEqual(r_done["followup"]["state"], "late")
        self.assertEqual(r_done["followup"]["receipt"], "m_valid")
        self.assertEqual(r_done["next"]["action"], "closed")
        self.assertEqual(r_done["next"]["reminder"], "cancel")

    def test_12h_format_and_supplier_draft_privacy(self) -> None:
        self.assertEqual(format_ist_12h(parse_ts("2026-12-14T16:12+05:30")), "14 Dec 2026, 4:12 PM IST")
        self.assertEqual(format_ist_12h(parse_ts("2026-12-14T00:05+05:30")), "14 Dec 2026, 12:05 AM IST")
        self.assertEqual(format_ist_12h(parse_ts("2026-12-14T12:00+05:30")), "14 Dec 2026, 12:00 PM IST")

        tables = _base_tables()
        ctx = prepare(tables)
        exp = explain_question(_q(), ctx)
        draft = exp["supplier_draft"]
        self.assertIsNotNone(draft)
        self.assertEqual(draft["to"], "desk@supplier.example")
        self.assertTrue(draft["body"].startswith("HOLD PN-N12 / "))
        self.assertIn("5:00 PM IST", draft["body"])
        # Privacy guardrail: internal limits, pricing, or approval terms must never leak to supplier draft
        for forbidden in ("5800000", "58,00,000", "600", "max_bps", "year_one", "INR", "5,808,000", "58,08,000", "approved"):
            self.assertNotIn(forbidden.lower(), draft["body"].lower())

        # Access denied must withhold all details
        denied = explain_question(_q(viewer="s_buyer"), ctx)
        self.assertFalse(denied["access_granted"])
        self.assertEqual(denied["scored"], {g: None for g in GROUPS})
        self.assertIsNone(denied["supplier_draft"])
        self.assertNotIn("PN-N12", denied["summary"])

    def test_cross_timezone_utc_and_policy_and_done_chat_guardrails(self) -> None:
        tables = _base_tables()
        # Internal "Done." chat and non-policy-officer signoff
        tables["chat"].append({
            "id": "c_done", "org": "TW", "room": "r1", "at": "2026-12-14T16:10+05:30",
            "writer": "s_buyer", "text": "Done. Buses confirmed!", "link": "t1",
        })
        tables["signoffs"].append({
            "id": "so_wrong_officer", "org": "TW", "room": "r1", "at": "2026-12-14T16:05+05:30",
            "quote": "q_r1", "by": "s_backup", "decision": "cleared",
        })
        # Newer policy replaces max_bps to 1200 and raises year_one_limit above 5,928,000
        tables["policy"].append({
            "id": "pol2", "org": "TW", "room": "r1", "at": "2026-12-14T10:42+00:00",  # 16:12 IST inclusive!
            "vp": "s_vp", "finance": "s_fin", "max_bps": 1200, "year_one_limit": 6000000, "note": "Updated",
        })
        # Same instant in UTC (+00:00): 2026-12-14T10:42+00:00 == 2026-12-14T16:12+05:30
        res = answer(_q(at="2026-12-14T10:42+00:00"), prepare(tables))
        self.assertEqual(res["approval"]["policy"], "pol2")
        self.assertFalse(res["approval"]["over_limit"])
        self.assertIsNone(res["approval"]["finance"])
        self.assertIsNone(res["followup"]["receipt"])
        self.assertEqual(res["next"]["action"], "request_hold")


if __name__ == "__main__":
    unittest.main()
