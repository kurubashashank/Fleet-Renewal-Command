"""WorkElate Renewal Decision Engine CLI (Python 3.9+ stdlib only)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List

from engine.answer import GROUPS, answer as engine_answer, explain_question, prepare as engine_prepare
from engine.loader import REQUIRED_TABLES, load_questions, load_tables, read_jsonl

TABLES = list(REQUIRED_TABLES)


def read(folder: Path, name: str) -> Iterable[Dict[str, Any]]:
    """Read a JSONL table from folder (official starter helper)."""
    return read_jsonl(folder, name)


def prepare(tables: Dict[str, List[Dict[str, Any]]]):
    """Build multi-key lookup structures for the dataset."""
    return engine_prepare(tables)


def answer(question: Dict[str, Any], context) -> Dict[str, Any]:
    """Return the five official Renewal result groups for one question snapshot."""
    return engine_answer(question, context)


def _write_jsonl(questions: Iterable[Dict[str, Any]], context, out_stream) -> int:
    count = 0
    for q in questions:
        result = answer(q, context)
        payload = {
            "q": q["id"],
            "agreement": result["agreement"],
            "price": result["price"],
            "approval": result["approval"],
            "followup": result["followup"],
            "next": result["next"],
        }
        out_stream.write(json.dumps(payload, allow_nan=False, separators=(",", ":")) + "\n")
        count += 1
    return count


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, help="Directory containing questions.jsonl")
    cli.add_argument("--inspect", action="store_true", help="List counts and exit")
    cli.add_argument("--output", "-o", type=Path, default=None, help="Write JSONL to file instead of stdout")
    cli.add_argument("--explain", type=str, default=None, help="Print human-readable explanation for one question ID")
    cli.add_argument("--demo", action="store_true", help="Run Pune opening case walkthrough through 5:01 pm")
    args = cli.parse_args()

    try:
        if args.inspect:
            for name in TABLES + ["questions"]:
                print(name, sum(1 for _ in read(args.folder, name)))
            print("Output fields", "q", *GROUPS)
            return 0

        tables = load_tables(args.folder)
        context = prepare(tables)
        questions = load_questions(args.folder)

        if args.explain:
            target = next((q for q in questions if q["id"] == args.explain), None)
            if target is None:
                print(f"Question ID not found: {args.explain}", file=sys.stderr)
                return 1
            print(json.dumps(explain_question(target, context), indent=2, ensure_ascii=False))
            return 0

        if args.demo:
            pune_qs = [q for q in questions if q["task"] == "x79d7179279ab"]
            if not pune_qs:
                pune_qs = questions[:6]
            for q in pune_qs:
                exp = explain_question(q, context)
                print(f"=== {exp['q']} @ {exp['at']} ===")
                print(exp["summary"])
                if exp["rejected_evidence"]:
                    print("Rejected tempting evidence:", exp["rejected_evidence"][0])
                print("Scored:", json.dumps(exp["scored"], separators=(",", ":")))
                print()
            return 0

        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("w", encoding="utf-8", newline="\n") as handle:
                _write_jsonl(questions, context, handle)
        else:
            _write_jsonl(questions, context, sys.stdout)
        return 0
    except (FileNotFoundError, NotADirectoryError, ValueError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
