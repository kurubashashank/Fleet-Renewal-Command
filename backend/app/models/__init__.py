"""Pydantic request and response models for the Renewal Console API."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class RunChallengeRequest(BaseModel):
    dataset_id: str = Field(default="1000", pattern=r"^[A-Za-z0-9_-]+$")
    run_checker: bool = True


class SimulateChangeRequest(BaseModel):
    dataset_id: str = Field(default="1000", pattern=r"^[A-Za-z0-9_-]+$")
    question_id: str = Field(..., min_length=1, max_length=80)
    scenario: Literal[
        "deliver_hold_email",
        "accept_handoff",
        "proposed_handoff",
        "vp_pause_contact",
        "internal_done_chat",
        "draft_or_wrong_desk",
        "future_record_hidden",
        "duplicate_replay",
    ]


class AITestRequest(BaseModel):
    prompt: str = Field(
        default="Summarize the Renewal challenge provider verification status in JSON.",
        max_length=1000,
    )
    simulate_grok_failure: Optional[Literal["timeout", "api_error", "empty", "malformed_json"]] = None


class QuestionAnalyzeRequest(BaseModel):
    dataset_id: str = Field(default="1000", pattern=r"^[A-Za-z0-9_-]+$")
    question_id: str
    simulate_grok_failure: Optional[Literal["timeout", "api_error", "empty", "malformed_json"]] = None


class AskAssistantRequest(BaseModel):
    dataset_id: str = Field(default="1000", pattern=r"^[A-Za-z0-9_-]+$")
    question_id: Optional[str] = None
    prompt: str = Field(..., min_length=1, max_length=1500)


class AIRequest(BaseModel):
    dataset_id: Literal["pilot", "rollout", "1000", "10000"] = "1000"
    question_id: str


class AIInterpretation(BaseModel):
    intent: str
    requested_topics: List[str]
    summary: str
    explanation: str
    recommended_action: str
    evidence_ids: List[str]


class AIResult(BaseModel):
    provider: str
    model: str
    fallback_reason: Optional[str] = None
    interpretation: AIInterpretation


class ProviderStatus(BaseModel):
    provider: str
    role: str
    configured: bool
    model: str
    last_status: str
    last_response_ms: Optional[float] = None
    request_count: int
    success_count: int
    failure_count: int
    last_error: Optional[str] = None
