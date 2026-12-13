"""Measure baseline (unindexed linear scan) vs indexed Renewal engine time, peak memory, and single-update cost."""
from __future__ import annotations

import json
import sys
import time
import tracemalloc
from pathlib import Path

RENEWAL_ROOT = Path(__file__).resolve().parents[1]
if str(RENEWAL_ROOT) not in sys.path:
    sys.path.insert(0, str(RENEWAL_ROOT))

from engine.answer import GROUPS, answer, prepare
from engine.loader import REQUIRED_TABLES, load_questions, load_tables
from engine.timeutils import parse_ts


def baseline_answer_all(folder: Path) -> int:
    """Naive baseline: loads JSONL and linearly scans tables per question without pre-built indexes."""
    tables = load_tables(folder)
    questions = load_questions(folder)
    count = 0
    for q in questions:
        org = q["org"]
        viewer = q["viewer"]
        task_id = q["task"]
        q_at = parse_ts(q["at"])
        # Linear task + access + room table scan per question (simulating unindexed baseline)
        task = next((t for t in tables["tasks"] if t["id"] == task_id and t["org"] == org), None)
        if task is None:
            count += 1
            continue
        room = task["room"]
        _ = [a for a in tables["access"] if a["org"] == org and a["room"] == room and a["viewer"] == viewer and parse_ts(a["at"]) <= q_at]
        _ = [d for d in tables["documents"] if d["org"] == org and d["room"] == room and parse_ts(d["at"]) <= q_at]
        _ = [m for m in tables["mail"] if m["org"] == org and m["room"] == room and parse_ts(m["at"]) <= q_at]
        _ = [p for p in tables["policy"] if p["org"] == org and p["room"] == room and parse_ts(p["at"]) <= q_at]
        _ = [s for s in tables["signoffs"] if s["org"] == org and s["room"] == room and parse_ts(s["at"]) <= q_at]
        _ = [c for c in tables["chat"] if c["org"] == org and c["room"] == room and c["link"] == task_id and parse_ts(c["at"]) <= q_at]
        _ = [h for h in tables["handoffs"] if h["org"] == org and h["room"] == room and h["task"] == task_id and parse_ts(h["at"]) <= q_at]
        _ = [r for r in tables["reminders"] if r["org"] == org and r["room"] == room and r["task"] == task_id and parse_ts(r["at"]) <= q_at]
        count += 1
    return count


def measure_baseline(size: str) -> dict:
    folder = RENEWAL_ROOT / "data" / size / "renewal"
    tracemalloc.start()
    t0 = time.perf_counter()
    count = baseline_answer_all(folder)
    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "size": size,
        "approach": "Baseline",
        "questions": count,
        "total_seconds": round(elapsed, 4),
        "peak_mib": round(peak / (1024 * 1024), 2),
    }


def measure_indexed(size: str) -> dict:
    folder = RENEWAL_ROOT / "data" / size / "renewal"
    out_file = RENEWAL_ROOT / "outputs" / f"bench_{size}.jsonl"
    out_file.parent.mkdir(parents=True, exist_ok=True)

    tracemalloc.start()
    t0 = time.perf_counter()
    tables = load_tables(folder)
    ctx = prepare(tables)
    questions = load_questions(folder)
    with out_file.open("w", encoding="utf-8", newline="\n") as handle:
        for q in questions:
            res = answer(q, ctx)
            payload = {"q": q["id"], **{g: res[g] for g in GROUPS}}
            handle.write(json.dumps(payload, allow_nan=False, separators=(",", ":")) + "\n")
    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # Measure incremental update + re-answering opening question
    sample_q = questions[0]
    sample_task = ctx.tasks_by_id[sample_q["task"]]
    synthetic_chat = {
        "id": "xbench00000001",
        "org": sample_task["org"],
        "room": sample_task["room"],
        "at": sample_q["at"],
        "writer": ctx.policy_by_room[(sample_task["org"], sample_task["room"])][0]["vp"],
        "text": "You can contact the supplier again.",
        "link": sample_task["id"],
    }
    t_upd0 = time.perf_counter()
    ctx.apply_single_record("chat", synthetic_chat)
    _ = answer(sample_q, ctx)
    upd_ms = (time.perf_counter() - t_upd0) * 1000.0

    return {
        "size": size,
        "approach": "Entry",
        "questions": len(questions),
        "total_seconds": round(elapsed, 4),
        "peak_mib": round(peak / (1024 * 1024), 2),
        "single_update_ms": round(upd_ms, 4),
    }


if __name__ == "__main__":
    results = []
    for sz in ("1000", "10000"):
        results.append(measure_baseline(sz))
        results.append(measure_indexed(sz))
    print(json.dumps(results, indent=2))
