"""Print an evidence-led timeline for the Pune opening case, without sending mail."""

import argparse
from pathlib import Path

from renewal_engine import answer, explain, parse_time, prepare
from starter import TABLES, read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path("data/1000/renewal"))
    args = parser.parse_args()
    tables = {name: list(read(args.folder, name)) for name in TABLES}
    context = prepare(tables)
    tasks = {(row["org"], row["id"]): row for row in tables["tasks"]}
    sources = {
        (row["org"], row["room"], row["id"]): row
        for row in tables["documents"]
    }

    opening = []
    for question in read(args.folder, "questions"):
        if not question.get("text", "").startswith("Has anyone secured the buses"):
            continue
        task = tasks.get((question["org"], question["task"]))
        if task is None:
            continue
        source = sources.get((task["org"], task["room"], task["source"]))
        if source and "Schedule PN-N12." in source.get("text", ""):
            opening.append((parse_time(question["at"]), question, task))
    if not opening:
        parser.error("Could not find the Pune opening case in this folder")

    start, first_question, first_task = min(opening, key=lambda row: row[0])
    finish = start.replace(hour=17, minute=1)
    timeline = [
        question
        for question in read(args.folder, "questions")
        if question.get("org") == first_question["org"]
        and question.get("task") == first_task["id"]
        and start <= parse_time(question["at"]) <= finish
        and answer(question, context)["agreement"] is not None
    ]
    timeline.sort(key=lambda question: (parse_time(question["at"]), question["id"]))
    print("WorkElate renewal replay - recommendations only; no messages are sent.")
    for question in timeline:
        print("\n" + explain(question, context))


if __name__ == "__main__":
    main()
