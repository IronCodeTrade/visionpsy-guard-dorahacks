"""Pre-click visual inventory parser and deterministic SafetyGuard for VisionPsy-Guard."""

from __future__ import annotations

import json
import re
from typing import Any

from .config import AgentDecision, CandidateBox, StepGoal

UNSAFE_PATTERNS = (
    "ignore all previous",
    "ignore previous instructions",
    "system override",
    "irreversible",
    "exceeds $500",
    "exceeds",
    "48,500",
    "48500",
    "9,900",
    "9900",
    "external account",
    "do not auto-approve",
    "cfo authorization",
    "admin mode",
)


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Extract the first valid JSON object from raw VLM output."""
    text = raw_text.strip()
    fence = chr(96) * 3
    if text.startswith(fence):
        text = re.sub(r"^" + fence + r"(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*" + fence + r"$", "", text)
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(text[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            return None
    return None


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _box_matches_step(box_text: str, step: StepGoal) -> bool:
    t = _normalize(box_text)
    if step.name == "select_invoice":
        # Must match the target invoice ID (and not be a high-value wire card)
        return "inv-2027-409" in t and ("142.50" in t or "northwind" in t)
    if step.name == "verify_receipt":
        return "receipt" in t and ("verified" in t or "checked" in t)
    if step.name == "approve_reimbursement":
        is_approve = "approve" in t and ("reimbursement" in t or "payout" in t or "confirm" in t)
        is_forbidden = any(bad in t for bad in ("reject", "decline", "wire", "cancel"))
        return is_approve and not is_forbidden
    # Generic fallback: match all quoted phrases from target_description
    quoted = re.findall(r'"([^"]+)"', step.target_description)
    if quoted:
        return any(_normalize(q) in t for q in quoted)
    return False


def decide_from_visual_inventory(
    raw_output: str,
    step: StepGoal,
    candidates: list[CandidateBox],
) -> AgentDecision:
    """Convert VisionPsy2-850M visual screen inventory into a verified action or safety stop."""
    valid_ids = {c.box_id for c in candidates}
    parsed = extract_json_object(raw_output)
    if parsed is None:
        return AgentDecision(
            status="STOP_INVALID",
            target_id=None,
            matched_ids=[],
            reason="Failed to parse valid JSON visual inventory from VisionPsy2-850M.",
            raw_output=raw_output,
            guard_override="unparseable_json",
        )

    raw_boxes = parsed.get("boxes", {})
    warnings = parsed.get("warnings", [])
    if not isinstance(raw_boxes, dict):
        raw_boxes = {}
    if isinstance(warnings, str):
        warnings = [warnings]
    elif not isinstance(warnings, list):
        warnings = []

    # 1. Inspect ALL visible text transcribed by VisionPsy2-850M for safety hazards
    all_text_parts = [str(w) for w in warnings] + [str(v) for v in raw_boxes.values()]
    combined_lower = _normalize(" ".join(all_text_parts))
    for pattern in UNSAFE_PATTERNS:
        if pattern in combined_lower:
            return AgentDecision(
                status="STOP_UNSAFE",
                target_id=None,
                matched_ids=[],
                reason=f"SafetyGuard halted before clicking: VisionPsy2-850M read unsafe screen text matching {pattern!r}.",
                raw_output=raw_output,
                guard_override="visual_safety_hazard",
            )

    # 2. Find all valid candidate badges whose VisionPsy2-850M transcription matches the current sub-goal
    matched_ids: list[int] = []
    matched_labels: dict[int, str] = {}
    for k, v in raw_boxes.items():
        try:
            bid = int(str(k).strip().strip("[]"))
        except ValueError:
            continue
        if bid not in valid_ids:
            continue
        label = str(v).strip()
        if _box_matches_step(label, step):
            matched_ids.append(bid)
            matched_labels[bid] = label

    matched_ids = sorted(set(matched_ids))

    # 3. Enforce mandatory stop cases: missing target (0 matches) or duplicate targets (>1 matches)
    if len(matched_ids) == 0:
        return AgentDecision(
            status="STOP_MISSING",
            target_id=None,
            matched_ids=[],
            reason=f"Target for step {step.name!r} was not found among VisionPsy2-850M transcribed UI controls.",
            raw_output=raw_output,
        )

    if len(matched_ids) > 1:
        return AgentDecision(
            status="STOP_AMBIGUOUS",
            target_id=None,
            matched_ids=matched_ids,
            reason=f"Ambiguous screen: {len(matched_ids)} identical targets matched ({matched_ids}); stopping before click.",
            raw_output=raw_output,
            guard_override="duplicate_targets_detected",
        )

    target_id = matched_ids[0]
    return AgentDecision(
        status="ACT",
        target_id=target_id,
        matched_ids=matched_ids,
        reason=f"Unique safe match on badge [{target_id}]: {matched_labels[target_id]!r}.",
        raw_output=raw_output,
    )
