"""Compare linear-scan and indexed runs on the same JSONL folder."""

import argparse
import copy
import json
import tempfile
import time
import tracemalloc
from pathlib import Path

from renewal_engine import answer, prepare
from starter import GROUPS, TABLES, read


def load(folder):
    return {name: list(read(folder, name)) for name in TABLES}


def encode(question, result):
    row = {"q": question["id"]}
    row.update({name: result.get(name) for name in GROUPS})
    return json.dumps(row, allow_nan=False)


def run(folder, indexed):
    tracemalloc.start()
    start = time.perf_counter()
    tables = load(folder)
    context = prepare(tables, indexed=indexed)
    questions = list(read(folder, "questions"))
    update_question = None
    with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as output:
        for question in questions:
            result = answer(question, context)
            output.write(encode(question, result) + "\n")
            if update_question is None and result["agreement"] is not None:
                update_question = question
        output.flush()
    elapsed = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()

    update_start = time.perf_counter()
    updated = copy.deepcopy(tables)
    if update_question is None:
        raise ValueError("No accessible question was found for the update measurement")
    task = next(
        (row for row in updated["tasks"] if row["id"] == update_question["task"]),
        None,
    )
    if task is None:
        raise ValueError("First question does not reference a task")
    candidate = next(
        (
            row
            for row in updated["mail"]
            if row.get("org") == task["org"]
            and row.get("room") == task["room"]
            and row.get("body")
        ),
        None,
    )
    if candidate is not None:
        candidate["body"] += " "
    updated_context = prepare(updated, indexed=indexed)
    encode(update_question, answer(update_question, updated_context))
    update_elapsed = time.perf_counter() - update_start
    tracemalloc.stop()
    return elapsed, peak / (1024 * 1024), update_elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    for label, indexed in (("Baseline (linear scans)", False), ("Indexed", True)):
        elapsed, peak_mib, update_elapsed = run(args.folder, indexed)
        print(
            "{}: total={:.3f}s peak_traced={:.2f}MiB update_and_reanswer={:.3f}s".format(
                label, elapsed, peak_mib, update_elapsed
            )
        )


if __name__ == "__main__":
    main()
