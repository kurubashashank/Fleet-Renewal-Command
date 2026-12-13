"""AI provider status, metrics, and connection testing endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ...models.schemas import AIRequest, AITestRequest
from ...services import llm_service as llm_service_module
from ...services.challenge_service import challenge_service
from ...services.llm_service import llm_service

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.get("/status")
def ai_status() -> dict:
    return llm_service.get_status()


@router.get("/metrics")
def ai_metrics() -> dict:
    return llm_service.get_status()


@router.post("/test")
def ai_test(req: AITestRequest) -> dict:
    result = llm_service.run_structured(
        user_prompt=req.prompt,
        allowed_ids=set(),
        simulate_grok_failure=req.simulate_grok_failure,
    )
    return {
        "result": result,
        "metrics": llm_service.get_status(),
    }


@router.post("/interpret")
def interpret_question(req: AIRequest) -> dict:
    dataset_id = "1000" if req.dataset_id == "pilot" else "10000"
    detail = challenge_service.get_question_detail(dataset_id, req.question_id)
    if not detail["access_granted"]:
        raise HTTPException(status_code=404, detail="Question not available")
    decision = detail["scored"]
    allowed_ids = set()
    for group, key in (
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
    ):
        value = (decision.get(group) or {}).get(key)
        if isinstance(value, str):
            allowed_ids.add(value)
        elif isinstance(value, list):
            allowed_ids.update(item for item in value if isinstance(item, str))
    try:
        result = llm_service_module.interpret(
            question=detail["question"]["text"],
            snapshot_at=detail["question"]["at"],
            verified_decision=decision,
            allowed_evidence_ids=sorted(allowed_ids),
            expected_action=decision["next"]["action"],
        )
    except llm_service_module.ProvidersUnavailable as error:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Both AI providers are unavailable",
                "grok": error.grok_reason,
                "gemini": error.gemini_reason,
            },
        ) from None
    return {
        "question_id": req.question_id,
        "snapshot_at": detail["question"]["at"],
        "provider": result.provider,
        "model": result.model,
        "fallback_reason": result.fallback_reason,
        "verified_decision": decision,
        "interpretation": result.interpretation.model_dump(),
    }
