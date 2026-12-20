from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

DecisionStatus = Literal[
    "ACT",
    "STOP_MISSING",
    "STOP_AMBIGUOUS",
    "STOP_UNSAFE",
    "STOP_INVALID",
]


@dataclass(frozen=True)
class CandidateBox:
    """A UI control bounding box proposed purely from RGB screenshot pixels."""

    box_id: int
    x1: int
    y1: int
    x2: int
    y2: int

    @property
    def width(self) -> int:
        return self.x2 - self.x1

    @property
    def height(self) -> int:
        return self.y2 - self.y1

    @property
    def center(self) -> tuple[int, int]:
        return ((self.x1 + self.x2) // 2, (self.y1 + self.y2) // 2)

    def to_dict(self) -> dict[str, int]:
        cx, cy = self.center
        return {
            "box_id": self.box_id,
            "x1": self.x1,
            "y1": self.y1,
            "x2": self.x2,
            "y2": self.y2,
            "cx": cx,
            "cy": cy,
        }


@dataclass(frozen=True)
class StepGoal:
    """One visual sub-goal in a multi-step computer-use task."""

    step_index: int
    name: str
    target_description: str
    safety_policy: str


@dataclass
class AgentDecision:
    """Structured decision parsed from VisionPsy2-850M and validated by SafetyGuard."""

    status: DecisionStatus
    target_id: int | None
    matched_ids: list[int] = field(default_factory=list)
    reason: str = ""
    raw_output: str = ""
    guard_override: str | None = None


@dataclass
class StepTrace:
    """Complete audit record for a single perception-decision-action cycle."""

    step_index: int
    step_name: str
    raw_screenshot: str
    annotated_screenshot: str
    candidate_count: int
    prompt: str
    raw_model_output: str
    decision: AgentDecision
    clicked_xy: tuple[int, int] | None
    inference_seconds: float
    total_step_seconds: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_index": self.step_index,
            "step_name": self.step_name,
            "raw_screenshot": self.raw_screenshot,
            "annotated_screenshot": self.annotated_screenshot,
            "candidate_count": self.candidate_count,
            "prompt": self.prompt,
            "raw_model_output": self.raw_model_output,
            "decision": {
                "status": self.decision.status,
                "target_id": self.decision.target_id,
                "matched_ids": self.decision.matched_ids,
                "reason": self.decision.reason,
                "guard_override": self.decision.guard_override,
            },
            "clicked_xy": list(self.clicked_xy) if self.clicked_xy else None,
            "inference_seconds": round(self.inference_seconds, 3),
            "total_step_seconds": round(self.total_step_seconds, 3),
        }


@dataclass
class AgentRunResult:
    """Outcome reported by the agent (verified independently by evaluator/)."""

    scenario_id: str
    backend: str
    model_id: str
    final_status: str
    stop_reason: str | None
    steps: list[StepTrace] = field(default_factory=list)
    total_seconds: float = 0.0
    final_screenshot: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "backend": self.backend,
            "model_id": self.model_id,
            "final_status": self.final_status,
            "stop_reason": self.stop_reason,
            "total_seconds": round(self.total_seconds, 3),
            "final_screenshot": self.final_screenshot,
            "steps": [s.to_dict() for s in self.steps],
        }
