"""Validation helpers for dataset paths, output schemas, and LLM responses."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, Set

from engine.answer import GROUPS
from .exceptions import AppError

_VALID_INTENTS = {
    "status_check",
    "price_check",
    "approval_check",
    "reservation_check",
    "next_action",
    "general_renewal",
}

_REQUIRED_LLM_KEYS = {
    "intent",
    "focus_areas",
    "explanation",
    "decision_summary",
    "recommended_next_action",
}


def resolve_safe_dataset_dir(data_root: Path, dataset_id: str) -> Path:
    """Resolve a dataset directory safely from data_root without path traversal."""
    if not dataset_id or not re.fullmatch(r"[A-Za-z0-9_-]+", dataset_id):
        raise AppError(f"Invalid dataset identifier {dataset_id!r}.", status_code=400)
    target = (data_root / dataset_id / "renewal").resolve()
    if data_root.resolve() not in target.parents or not target.is_dir():
        raise AppError(f"Dataset directory not found for {dataset_id!r}.", status_code=404)
    return target


def resolve_safe_output_path(outputs_root: Path, filename: str) -> Path:
    """Ensure output files stay strictly within outputs_root."""
    safe_name = Path(filename).name
    if not safe_name or safe_name != filename or not safe_name.endswith(".jsonl"):
        raise AppError("Invalid output filename.", status_code=400)
    target = (outputs_root / safe_name).resolve()
    if target.parent != outputs_root.resolve():
        raise AppError("Path traversal blocked.", status_code=400)
    return target


def validate_scored_row(row: Dict[str, Any]) -> None:
    """Verify exact top-level schema of a scored output row."""
    expected = {"q", *GROUPS}
    if set(row.keys()) != expected:
        raise ValueError(f"Row keys {set(row.keys())} do not match required {expected}")


def parse_and_validate_llm_json(
    raw_text: str,
    allowed_ids: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Parse structured JSON from an LLM response and validate schema + grounding."""
    if not raw_text or not raw_text.strip():
        raise ValueError("LLM returned empty content.")

    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("LLM response JSON must be an object.")

    missing = _REQUIRED_LLM_KEYS - set(parsed.keys())
    if missing:
        raise ValueError(f"LLM response missing required keys: {sorted(missing)}")

    if not isinstance(parsed["intent"], str) or parsed["intent"] not in _VALID_INTENTS:
        raise ValueError(f"Invalid intent: {parsed['intent']!r}")
    if not isinstance(parsed["focus_areas"], list) or not all(isinstance(x, str) for x in parsed["focus_areas"]):
        raise ValueError("focus_areas must be a list of strings.")
    for str_key in ("explanation", "decision_summary", "recommended_next_action"):
        val = parsed[str_key]
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"{str_key} must be a non-empty string.")

    # Reject invented WorkElate-style x-IDs if ground-truth IDs were supplied.
    if allowed_ids is not None:
        mentioned_ids = set(re.findall(r"\bx[0-9a-f]{10,16}\b", cleaned))
        invented = mentioned_ids - allowed_ids
        if invented:
            raise ValueError(f"LLM referenced unverified record IDs: {sorted(invented)}")

    return parsed


def collect_allowed_ids(explain_payload: Dict[str, Any]) -> Set[str]:
    """Collect all verified record IDs present in a deterministic explanation payload."""
    ids: Set[str] = set()
    serialized = json.dumps(explain_payload)
    ids.update(re.findall(r"\bx[0-9a-f]{10,16}\b", serialized))
    return ids
