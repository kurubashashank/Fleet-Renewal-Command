"""Evaluation endpoints wrapping the official WorkElate checker."""
from __future__ import annotations

from fastapi import APIRouter

from ...models.schemas import RunChallengeRequest
from ...services.challenge_service import challenge_service

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.post("/run")
def run_evaluation(req: RunChallengeRequest) -> dict:
    return challenge_service.start_run(req.dataset_id, run_checker=True)


@router.get("/{run_id}")
def get_evaluation(run_id: str) -> dict:
    return challenge_service.get_run_results(run_id)
