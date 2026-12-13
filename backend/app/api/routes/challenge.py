"""Challenge, dataset, question, evidence, and timeline endpoints."""
from __future__ import annotations

import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from engine.timeutils import parse_ts
from ...models.schemas import AskAssistantRequest, QuestionAnalyzeRequest, RunChallengeRequest, SimulateChangeRequest
from ...services.challenge_service import challenge_service
from ...services.llm_service import llm_service

router = APIRouter(prefix="/api", tags=["challenge"])
_COMPLETE_RE = re.compile(r"^(\d+)/(\d+) complete \| (\d+) missing$")
_GROUP_RE = re.compile(r"([a-z]+)\s+(\d+)/(\d+)")


def _legacy_dataset_id(dataset_id: str) -> str:
    if dataset_id == "pilot":
        return "1000"
    if dataset_id == "rollout":
        return "10000"
    return dataset_id


def _console_dataset_id(dataset_id: str) -> str:
    return "pilot" if dataset_id == "1000" else "rollout"


def _console_run(run: dict) -> dict:
    checker = run.get("checker")
    return {
        **run,
        "state": "failed" if run.get("status") in {"failed", "cancelled"} else run.get("status"),
        "finished_at": run.get("completed_at"),
        "completed_questions": run.get("processed_questions", 0),
        "checker": (
            {
                **checker,
                "output": checker.get("raw_output", ""),
                "error": checker.get("stderr", ""),
            }
            if checker
            else None
        ),
    }


def _evidence_ids(scored: dict) -> set[str]:
    ids = set()
    paths = (
        ("agreement", "source"),
        ("agreement", "riders"),
        ("price", "quote"),
        ("price", "letter"),
        ("approval", "instruction"),
        ("approval", "policy"),
        ("approval", "vp"),
        ("approval", "finance"),
        ("followup", "handoff"),
        ("followup", "receipt"),
        ("next", "ledger"),
    )
    for group, key in paths:
        value = (scored.get(group) or {}).get(key)
        if isinstance(value, str):
            ids.add(value)
        elif isinstance(value, list):
            ids.update(item for item in value if isinstance(item, str))
    return ids


@router.get("/challenge/info")
def challenge_info() -> dict:
    return {
        "name": "Are the 12 buses booked?",
        "track": "renewal",
        "opening_pilot_question": "x29e267e6f08b",
        "opening_rollout_question": "x3f117b2f2c07",
        "groups": ["agreement", "price", "approval", "followup", "next"],
        "datasets": [
            {**row, "id": _console_dataset_id(row["id"])}
            for row in challenge_service.list_datasets()
        ],
    }


@router.get("/datasets")
def list_datasets() -> dict:
    return {"datasets": challenge_service.list_datasets()}


@router.get("/datasets/{dataset_id}/tasks")
def list_tasks(dataset_id: str) -> dict:
    return {"tasks": challenge_service.list_tasks(dataset_id)}


@router.get("/datasets/{dataset_id}/questions")
def list_questions(
    dataset_id: str,
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    access: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
) -> dict:
    return challenge_service.get_questions(
        dataset_id=_legacy_dataset_id(dataset_id),
        search=search,
        category=category,
        access=access,
        limit=limit,
        offset=offset,
    )


@router.post("/challenge/simulate")
def simulate_change(req: SimulateChangeRequest) -> dict:
    return challenge_service.simulate_change_and_replay(
        dataset_id=_legacy_dataset_id(req.dataset_id),
        question_id=req.question_id,
        scenario=req.scenario,
    )


@router.get("/datasets/{dataset_id}/questions/{question_id}")
def question_detail(dataset_id: str, question_id: str) -> dict:
    return challenge_service.get_question_detail(_legacy_dataset_id(dataset_id), question_id)


@router.post("/challenge/question/analyze")
def analyze_question_with_llm(req: QuestionAnalyzeRequest) -> dict:
    detail = challenge_service.get_question_detail(req.dataset_id, req.question_id)
    llm_result = llm_service.analyze_question(
        question=detail["question"],
        explain_payload=detail,
        simulate_grok_failure=req.simulate_grok_failure,
    )
    return {
        "question_id": req.question_id,
        "dataset_id": req.dataset_id,
        "deterministic": detail,
        "llm": llm_result,
    }


@router.post("/assistant/ask")
def ask_assistant(req: AskAssistantRequest) -> dict:
    ds_list = challenge_service.list_datasets()
    ds_meta = next((d for d in ds_list if d["id"] == req.dataset_id), None)
    default_qid = ds_meta["default_question_id"] if ds_meta else None
    qid = req.question_id or default_qid
    if not qid:
        raise AppError(f"No questions found in dataset {req.dataset_id}.", status_code=404)
    detail = challenge_service.get_question_detail(req.dataset_id, qid)
    reply = llm_service.answer_user_question(req.prompt, detail)
    resolved = detail.get("resolved") or {}
    fu = (detail.get("scored") or {}).get("followup") or {}
    return {
        "question_id": qid,
        "at": detail.get("at_display") or detail.get("at"),
        "viewer_name": resolved.get("viewer_name"),
        "owner_name": resolved.get("owner_label"),
        "bus_booked": bool(fu.get("receipt")),
        "state": fu.get("state", "denied"),
        "answer": reply["answer"],
        "key_points": reply["key_points"],
        "next_step": reply["next_step"],
        "citations": reply["citations"],
        "verification_checks": detail.get("verification_checks", []),
        "reminder_proposal": (detail.get("scored") or {}).get("next"),
        "supplier_draft": detail.get("supplier_draft"),
    }


@router.post("/challenge/run")
def run_challenge(req: RunChallengeRequest) -> dict:
    return _console_run(
        challenge_service.start_run(
            _legacy_dataset_id(req.dataset_id), run_checker=req.run_checker
        )
    )


@router.post("/challenge/cancel/{run_id}")
def cancel_challenge(run_id: str) -> dict:
    return _console_run(challenge_service.cancel_run(run_id))


@router.get("/challenge/status/{run_id}")
def run_status(run_id: str) -> dict:
    return _console_run(challenge_service.get_run_status(run_id))


@router.get("/challenge/results/{run_id}")
def run_results(run_id: str) -> dict:
    result = challenge_service.get_run_results(run_id)
    rows = [
        {"q": row["q"], **(row.get("scored") or {})}
        for row in result.get("rows", [])
    ]
    return {**_console_run(result), "results": rows, "rows": result.get("rows", [])}


@router.get("/challenge/results/{run_id}/download")
def download_run_results(run_id: str) -> FileResponse:
    path = challenge_service.get_run_output_path(run_id)
    return FileResponse(path=str(path), filename=path.name, media_type="application/x-ndjson")


@router.get("/challenge/runs")
def list_runs() -> dict:
    return {"runs": [_console_run(run) for run in challenge_service.list_runs()]}


@router.get("/evidence")
def list_evidence(
    dataset_id: str = Query(default="1000"),
    kind: Optional[str] = Query(default=None),
    room: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    question_id: Optional[str] = Query(default=None, min_length=1, max_length=80),
    table: Optional[str] = Query(default=None, max_length=40),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    dataset_id = _legacy_dataset_id(dataset_id)
    selected_kind = table if table and table != "all" else kind
    if question_id:
        detail = challenge_service.get_question_detail(dataset_id, question_id)
        if not detail["access_granted"]:
            raise HTTPException(status_code=404, detail="Question not available")
        question = detail["question"]
        allowed_ids = _evidence_ids(detail["scored"])
        available = challenge_service.list_evidence(
            dataset_id=dataset_id,
            kind=selected_kind,
            room=detail["room"],
            search=search,
            limit=500,
        )["items"]
        visible = []
        snapshot_at = parse_ts(question["at"])
        for item in available:
            if selected_kind and item["table"] != selected_kind:
                continue
            record = item["record"]
            if record.get("org") != question["org"]:
                continue
            event_at = record.get("_at")
            if event_at is None and record.get("at"):
                event_at = parse_ts(record["at"])
            if event_at is not None and event_at > snapshot_at:
                continue
            visible.append(
                {
                    **{key: value for key, value in record.items() if not key.startswith("_")},
                    "id": item["id"],
                    "table": item["table"],
                    "source_file": item["source_file"],
                    "verified": item["id"] in allowed_ids,
                    "linked_question_ids": [question_id],
                }
            )
        return {
            "question_id": question_id,
            "snapshot_at": question["at"],
            "total": len(visible),
            "items": visible[:limit],
        }
    return challenge_service.list_evidence(
        dataset_id=dataset_id, kind=selected_kind, room=room, search=search, limit=limit
    )


@router.get("/evidence/{evidence_id}")
def get_evidence(evidence_id: str, dataset_id: str = Query(default="1000")) -> dict:
    return challenge_service.get_evidence_by_id(_legacy_dataset_id(dataset_id), evidence_id)


@router.get("/timeline")
def get_timeline(
    dataset_id: str = Query(default="1000"),
    task_id: Optional[str] = Query(default=None),
    snapshot_at: Optional[str] = Query(default=None),
    question_id: Optional[str] = Query(default=None, min_length=1, max_length=80),
) -> dict:
    dataset_id = _legacy_dataset_id(dataset_id)
    if question_id:
        detail = challenge_service.get_question_detail(dataset_id, question_id)
        if not detail["access_granted"]:
            raise HTTPException(status_code=404, detail="Question not available")
        task_id = detail["question"]["task"]
        snapshot_at = detail["question"]["at"]
        used_ids = _evidence_ids(detail["scored"])
    else:
        used_ids = set()
    result = challenge_service.get_timeline(
        dataset_id=dataset_id, task_id=task_id, snapshot_at=snapshot_at
    )
    if not question_id:
        return result
    result["events"] = [
        {
            "id": event.get("id"),
            "table": event["table"],
            "at": event.get("at", ""),
            "label": event.get("title", event["table"]),
            "detail": event.get("detail", ""),
            "verified": event.get("id") in used_ids,
        }
        for event in result["events"]
    ]
    return result


@router.get("/timeline/{snapshot_id}")
def get_timeline_for_snapshot(snapshot_id: str, dataset_id: str = Query(default="1000")) -> dict:
    dataset_id = _legacy_dataset_id(dataset_id)
    detail = challenge_service.get_question_detail(dataset_id, snapshot_id)
    q = detail["question"]
    tl = challenge_service.get_timeline(dataset_id=dataset_id, task_id=q["task"], snapshot_at=q["at"])
    tl["question_detail"] = detail
    return tl


@router.get("/overview/{dataset_id}")
def get_overview(dataset_id: str) -> dict:
    legacy_id = _legacy_dataset_id(dataset_id)
    datasets = challenge_service.list_datasets()
    dataset = next(row for row in datasets if row["id"] == legacy_id)
    runs = [
        row for row in challenge_service.list_runs()
        if row.get("dataset_id") == legacy_id
    ]
    runs.sort(key=lambda row: row.get("started_at", ""), reverse=True)
    latest = _console_run(runs[0]) if runs else None
    checker = latest.get("checker") if latest else None
    group_scores = []
    complete = expected = missing = None
    action_distribution = []
    if checker:
        complete_match = _COMPLETE_RE.match(checker.get("summary", ""))
        if complete_match:
            complete, expected, missing = map(int, complete_match.groups())
        group_scores = [
            {"name": name, "passed": int(passed), "total": int(total)}
            for name, passed, total in _GROUP_RE.findall(checker.get("groups_breakdown", ""))
        ]
        if latest and latest["state"] == "completed":
            result = challenge_service.get_run_results(latest["run_id"])
            counts: dict[str, int] = {}
            for row in result.get("rows", []):
                category = row.get("category", "unknown")
                counts[category] = counts.get(category, 0) + 1
            action_distribution = [
                {"name": name, "value": value} for name, value in sorted(counts.items())
            ]
    return {
        "dataset_id": dataset_id,
        "total_questions": dataset["question_count"],
        "processed_questions": latest["completed_questions"] if latest else 0,
        "passed_groups": checker.get("groups_breakdown", "") if checker else None,
        "passed_questions": complete,
        "failed_questions": max(expected - complete - missing, 0)
        if expected is not None and complete is not None and missing is not None
        else None,
        "checker": checker,
        "last_run": latest,
        "action_distribution": action_distribution,
        "group_scores": group_scores,
        "recent_runs": [_console_run(row) for row in runs[:5]],
    }
