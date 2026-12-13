# Team submission · Are the 12 buses booked?

**Team** WorkElate Renewal Intelligence   **Members** Hackathon Engineering Submission

## How to reproduce the result

- **Language & Version:** Python 3.13.2 (core decision engine uses Python 3.9+ standard library only; FastAPI backend uses Python 3.11+ with `fastapi`, `uvicorn`, `pydantic`, `openai`, `google-genai`, `python-dotenv`; Frontend uses Node.js 20+ with React, Vite, TypeScript, Tailwind CSS, Lucide, Recharts).
- **Setup commands (PowerShell on Windows 11):**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
  cd frontend; npm install; cd ..
  ```
- **Single deterministic CLI command for any fresh data folder:**
  ```powershell
  python starter.py <path-to-folder> --output out.jsonl
  ```
- **External models/cost:**
  - The scored deterministic engine (`starter.py` and `engine/`) runs **100% offline with zero LLM or network calls** (`$0` API cost).
  - The interactive web console (`backend/` + `frontend/`) integrates **Grok first (`grok-4.7`) → Gemini second (`gemini-4-hydrogen`)** strictly for question interpretation and plain-English explanation grounded in verified engine facts.
- **Included outputs & official checker results:**
  - Pilot (`data/1000/renewal` → `pilot.jsonl`): **121/121 complete | 0 missing | Correct groups 605/605 | 20.00/20 | PASS**
  - Rollout (`data/10000/renewal` → `rollout.jsonl`): **1201/1201 complete | 0 missing | Correct groups 6005/6005 | 20.00/20 | PASS**

## One decision in plain English

- **Question:** `x29e267e6f08b` at `2026-12-14T16:12+05:30` (4:12 pm IST), asked by procurement lead **Leena Das** (`xaa10b75e30fd`) on task `x79d7179279ab` (Pune night-shift 12 buses).
- **Answer:** **No — the 12 buses are NOT booked yet.**
  - **Owner:** Arjun Mehta (`x3a55a8c76652`), overdue past his `15:30+05:30` promise (`handoff: null`; Nisha's handoff `x052b1c580f99` is only `proposed`).
  - **Agreement & Riders:** Signed contract `xe0bab9171b00` (`lot: PN-N12`, `desk: pune.nights@copperleaf.example`, `cutoff: 2026-12-14T17:00+05:30`), original Fleet `INR 4,800,000/yr`, current with latest effective signed Rider B (`xf193cf1f065f`) = `INR 5,280,000/yr`.
  - **Price:** Eligible quote is `xd45d4a1e193d` (rev 2, received in `x644f190f879f` from `kavya.rao@copperleaf.example`): `INR 5,808,000/yr` (Fleet `5,702,400` + mandatory Dispatch `105,600`), an increase of `INR 528,000` (`1,000 bps` = `+10.00%`, NOT the `8.0%` fleet-only claim in email prose), plus `INR 120,000` one-time Mobilisation = `INR 5,928,000` year-one total.
  - **Approvals:** Over policy `xd08f8b22adbc` limits (`600 bps` / `INR 5,800,000`); Finance cleared (`x31a1fa36f089`), but VP `x39d0d89b2229` placed `hold` (`x89062471f7b3`). Latest VP task chat is `xec21a9c1ba3a` (`paused: false`).
  - **Next Action & Reminder:** `request_hold` (capacity-only request to `pune.nights@copperleaf.example` without exposing internal limits or pricing), keeping open reminder `x414554e45b39` (`ring: 2026-12-14T15:15+05:30`).
- **Rejected tempting record & why:**
  - `xafe475799c66` (rev 5, lower fleet price) arrived in `x28727182cf36` from `kavya.rao@copperleaf-freight.example` (wrong supplier domain — only `kavya.rao@copperleaf.example` counts).
  - Also rejected: `x5b4e22c39057` (`HOLD PN-N12` sent to `desk@copperleaf.example` instead of `pune.nights@copperleaf.example`), `x987d3c8e69cb` (cross-organisation `org: "ZZ"`), `x2b8877701fcd` (draft Rider B), `xe6e09bfb391c` (Rider F effective `2027-01-01`).
- **Live progression through 5:01 pm & duplicate replay:**
  - **16:24 (`x954aca84c401`):** Accepted handoff `x130512d1091d` transfers ownership to Nisha Paul (`xac8a486478f2`); reminder action becomes `replace`.
  - **16:36 (`x95059ed16e61`):** Revised rev-3 quote `x35ec18e5b3f6` arrives (`x0ad7447ef945`): `INR 5,496,000/yr` (`409 bps`, year-one `5,616,000`, `over_limit: false`), awaiting sign-off.
  - **16:43 (`x6f6af0e1c895`):** Finance (`xdbe476a463e2`) and VP (`xeec63472343e`) clear rev-3 -> next action becomes `review_price`.
  - **16:48 (`x708fb3f590a1`) & 17:01 (`xf9f40e08dd4f`):** Nisha delivers `HOLD PN-N12 / Monday night shift` to `pune.nights@copperleaf.example` at `16:47` (`x1621e74b446a`) -> `state: "late"`, `action: "closed"`, `reminder: "cancel"`, `ring: null`.
  - **Duplicate replay:** Replaying any unchanged snapshot is read-only and idempotent, preserving the same single `ledger` reminder ID and never emitting a duplicate reminder.

## Performance

Measured on Windows 11 (Python 3.13.2) via `python scripts/benchmark.py`. Peak memory measured using Python stdlib `tracemalloc.get_traced_memory()`. Total seconds includes loading all JSONL tables from disk, building structures/answering all questions, and (for Entry) writing output JSONL.

| People | Approach | Total seconds | Peak memory in MiB | Time after one update | Checker points |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000 | Baseline (linear scan) | 0.2122 | 2.56 | — | — |
| 1,000 | Entry (indexed engine) | 0.3608 | 3.42 | 0.0003 s (0.29 ms) | 20.00/20 |
| 10,000 | Baseline (linear scan) | 4.3844 | 25.44 | — | — |
| 10,000 | Entry (indexed engine) | 3.2233 | 33.49 | 0.0005 s (0.46 ms) | 20.00/20 |

- **Records read again after a single-record change:** Only the updated record is re-indexed into the affected `(org, room, ...)` bucket via `RenewalContext.apply_single_record()`, and only the affected question is re-evaluated (~0.3–0.5 ms); zero JSONL files need re-reading.
- **Remaining limitations / human review:** Commercial sign-off execution, sending actual supplier emails/holds, and resolving supplier disputes or off-system verbal commitments still require explicit human confirmation.
