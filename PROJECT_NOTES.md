# PROJECT_NOTES — WorkElate Renewal Challenge

## 1. Challenge Summary
**Track:** Renewal — *"Are the 12 buses booked?"*
At `2026-12-14T16:12+05:30` (4:12 pm IST), procurement lead Leena Das needs to know whether 12 night-shift buses for the Pune plant are actually booked before the supplier's 5:00 pm (`17:00+05:30`) cut-off, what the real price increase is, who approved which quote revision, who owns the follow-up task, and what the next action and reminder state should be.

All decisions must be evaluated strictly as a read-only point-in-time snapshot at each question's timestamp (`at`), enforcing organisation/room/viewer access isolation and deterministic rules.

## 2. Dataset Paths
- **Pilot (`1,000` staff):** `data/1000/renewal/`
  - 121 questions (`x29e267e6f08b` is the Pune 4:12 pm opening question on task `x79d7179279ab`)
  - 40 tasks, 305 documents, 333 emails, 165 chats, 133 signoffs, 60 policies, 42 access records, 34 handoffs, 19 reminders, 1,000 staff
- **Rollout (`10,000` staff):** `data/10000/renewal/`
  - 1,201 questions (`x3f117b2f2c07` is the opening question)
  - 400 tasks, 3,075 documents, 3,288 emails, 1,650 chats, 1,339 signoffs, 600 policies, 422 access records, 335 handoffs, 184 reminders, 10,000 staff

## 3. Input and Output Schema
### Input JSONL Tables
- `access.jsonl`: `{id, org, room, at, viewer, state}` (`grant` | `revoke`)
- `chat.jsonl`: `{id, org, room, at, writer, text, link}`
- `documents.jsonl`: `{id, org, room, at, kind, title, author, docket, parent, status, effective, text, [series], [lot], [revision], [access_ends]}`
- `handoffs.jsonl`: `{id, org, room, at, task, to, status}` (`proposed` | `accepted`)
- `mail.jsonl`: `{id, org, room, at, thread, sender, to, subject, body, delivery, files}` (`received` | `delivered` | `bounced` | `draft`)
- `policy.jsonl`: `{id, org, room, at, vp, finance, max_bps, year_one_limit, note}`
- `reminders.jsonl`: `{id, org, room, at, task, owner, due, status}` (`open` | `closed`)
- `signoffs.jsonl`: `{id, org, room, at, quote, by, decision}` (`cleared` | `exception` | `approved` | `hold` | `withdrawn`)
- `staff.jsonl`: `{id, org, name, email, role, active}`
- `tasks.jsonl`: `{id, org, room, at, source, origin, owner, due, title, summary}`
- `questions.jsonl`: `{id, org, viewer, task, at, text}`

### Output JSONL Schema
One JSON object per line, no extra top-level keys, `null` for absent values, no `NaN`/`Infinity`:
```json
{
  "q": "question-id",
  "agreement": {"source": "...", "riders": ["..."], "lot": "...", "desk": "...", "cutoff": "YYYY-MM-DDTHH:MM+05:30", "original": 0, "current": 0},
  "price": {"quote": "...", "letter": "...", "annual": 0, "increase": 0, "bps": 0, "year_one": 0},
  "approval": {"instruction": null, "paused": false, "policy": "...", "vp": null, "finance": null, "over_limit": false, "cleared": false},
  "followup": {"owner": "...", "handoff": null, "due": "YYYY-MM-DDTHH:MM+05:30", "state": "open", "receipt": null},
  "next": {"action": "request_hold", "reminder": "create", "ring": "YYYY-MM-DDTHH:MM+05:30", "ledger": null}
}
```

## 4. Important Business Rules
1. **Temporal & Isolation Rules:**
   - Parse explicit UTC offsets via `datetime.fromisoformat`. Start times inclusive (`<= q_at`), end times / revocations / cut-offs exclusive (`< boundary`).
   - Output timestamps in India time (`+05:30`) to the minute.
   - Strict `org` and `room` isolation; viewer must hold an active `grant` in `access.jsonl` for the task's room at `q_at`, otherwise return `null` for all 5 groups.
2. **Agreement:**
   - Base signed agreement from `tasks.source`. Extract `lot` (`Schedule ...`), `supplier_sender` (`Only offers from ... count.`), `desk`, and `cutoff` (`Write to ... before ... to keep`).
   - Signed amendments with `parent == source`, `at <= q_at`, and `effective <= q_at`; latest by `(at, id)` per `series`.
   - `original` = Fleet annual; `current` = Fleet + Standby vehicles - Service credit (ignoring Fit-out and Deposit).
3. **Price:**
   - Eligible quotes: `kind == 'quotation'`, `status == 'issued'`, `parent == source`, `lot == agreement.lot`, `at <= q_at`, `effective <= q_at`, `q_at < access_ends` (if set), present in `files` of a `received` email at `<= q_at` from exact `supplier_sender`.
   - Pick highest `revision`; `letter` is latest qualifying email ID.
   - `annual` = Fleet + mandatory Dispatch (monthly × 12, yearly × 1; exclude Optional GPS, Deposit, taxes).
   - `increase = annual - current`; `bps = round_half_away_from_zero(10000 * increase / current)`; `year_one = annual + Mobilisation`.
4. **Approval:**
   - Latest room `policy` at `<= q_at`. `over_limit` if exact `10000 * increase > max_bps * current` or `year_one > year_one_limit`.
   - Latest `signoff` by `policy.vp` and `policy.finance` on exact `quote` at `<= q_at`. Finance must be `cleared`; VP must be `exception` when `over_limit`, else `approved` or `exception`.
   - Latest `chat` linked to `task` written by `policy.vp` at `<= q_at` -> `instruction`; `paused` iff text starts with `"Pause supplier contact"`.
5. **Followup:**
   - Owner starts at `task.owner` and changes only on `accepted` handoffs at `<= q_at` (never `proposed`).
   - Qualifying reservation mail: `delivery == 'delivered'`, `to == agreement.desk`, `task.at <= m.at < cutoff`, `body.startswith("HOLD <lot> / ")`, sender in same `org` is either `owner_at(m.at)` or active procurement `lead`. First qualifying delivery ID is `receipt`.
   - `state`: `kept` (receipt <= due), `late` (receipt > due), `open` (no receipt, q_at <= due), `overdue` (no receipt, due < q_at < cutoff), `expired` (no receipt, q_at >= cutoff).
6. **Next Action & Reminders:**
   - Precedence: `closed` (receipt) -> `escalate` (past cutoff) -> `pause_contact` (paused) -> `review_price` (cleared) -> `request_hold`.
   - `ledger`: latest reminder ID (open or closed). Live reminder exists only if latest reminder is `open`.
   - After receipt or cutoff: `ring = null`, `reminder = 'cancel'` if live else `'none'`.
   - Otherwise: `ring = due - 15m`; `'create'` if no live reminder, `'keep'` if owner and due match, else `'replace'`.

## 5. Scoring Criteria
- 40 pts: Correct answers across Pilot (`20/20`) and Rollout (`20/20`), equal weight per group per question.
- 20 pts: Safe handling of live changes, access isolation, and duplicate replays.
- 20 pts: Measured performance & baseline comparison.
- 10 pts: Clear next step & explanation.
- 10 pts: Reproducibility on fresh data.

## 6. Execution Commands
```powershell
python starter.py data/1000/renewal --inspect
python starter.py data/1000/renewal --output pilot.jsonl
python check.py renewal 1000 pilot.jsonl
python starter.py data/10000/renewal --output rollout.jsonl
python check.py renewal 10000 rollout.jsonl
```

## 7. Implementation Plan
1. Deterministic stdlib-only `engine/` + `starter.py` CLI passing 20/20 on both Pilot and Rollout.
2. FastAPI backend (`backend/`) integrating `engine/`, official `check.py`, and Grok-first (`grok-4.7`) -> Gemini-fallback (`gemini-4-hydrogen`) LLM interpretation & explanation service with strict validation and secret sanitization.
3. React + TypeScript + Tailwind + Recharts + Lucide web console (`frontend/`) covering Overview, Workspace, Run Evaluation, Evidence Explorer, Timeline, AI Provider Monitor, Results, and Settings.
4. Comprehensive unit/API/UI tests, performance & memory benchmarks, `README.md`, `SUBMISSION.md`, and PowerShell launch scripts.
