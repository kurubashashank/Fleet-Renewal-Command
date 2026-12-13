"""JSONL loading and schema validation for WorkElate Renewal datasets."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterator, List

REQUIRED_TABLES = (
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


def read_jsonl(folder: Path, name: str) -> Iterator[Dict[str, Any]]:
    """Yield parsed JSON objects from <folder>/<name>.jsonl with clear error messages."""
    path = folder / f"{name}.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"Missing required input file: {path}")
    with path.open(encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Malformed JSON in {path.name} line {line_no}: {exc}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"Expected JSON object in {path.name} line {line_no}")
            if not isinstance(record.get("id"), str) or not record["id"]:
                raise ValueError(f"Missing string 'id' in {path.name} line {line_no}")
            yield record


def load_tables(folder: Path) -> Dict[str, List[Dict[str, Any]]]:
    """Load all required Renewal tables once from a dataset folder."""
    if not folder.is_dir():
        raise NotADirectoryError(f"Input folder does not exist or is not a directory: {folder}")
    return {name: list(read_jsonl(folder, name)) for name in REQUIRED_TABLES}


def load_questions(folder: Path) -> List[Dict[str, Any]]:
    """Load questions.jsonl from a dataset folder."""
    return list(read_jsonl(folder, "questions"))
