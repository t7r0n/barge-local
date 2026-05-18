from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field


class PartialHypothesis(BaseModel):
    t_ms: int
    utterance_id: str
    text: str
    is_final: bool = False


class ToolCall(BaseModel):
    t_ms: int
    utterance_id: str
    tool: str
    args: dict[str, str] = Field(default_factory=dict)
    expected_tool: str | None = None


class TurnLabel(BaseModel):
    utterance_id: str
    final_text: str
    intent: str
    expected_tool: str | None = None


class CallScenario(BaseModel):
    id: str
    title: str
    audio_seconds: float
    partials: list[PartialHypothesis]
    tool_calls: list[ToolCall]
    labels: list[TurnLabel]
    expected_retractions: int
    expected_barge_ins: int


class TurnFinding(BaseModel):
    scenario_id: str
    utterance_id: str
    root_cause: str
    severity: str
    detail: str
    patch: str


class ScenarioScore(BaseModel):
    scenario_id: str
    asr_wer: float
    intent_drift: float
    tool_correctness: float
    time_to_first_token_ms: int
    retraction_recall: float
    replay_jitter_ms: float
    findings: list[TurnFinding]


class RunSummary(BaseModel):
    run_id: str
    scenario_count: int
    result_count: int
    finding_count: int
    retraction_recall: float
    avg_tool_correctness: float
    p95_replay_jitter_ms: float
    report_generation_seconds: float
    pass_gates: bool


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]
