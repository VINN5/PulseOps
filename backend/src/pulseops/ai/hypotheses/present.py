from __future__ import annotations

from typing import Any

from pulseops.ai.hypotheses.orchestrator import OrchestratorResult
from pulseops.core.pipeline import PipelineResult
from pulseops.models.claims import Hypothesis

MAX_SHOWN_CHARS = 120
MAX_LABEL_CHARS = 40


def safe_text(value: object, limit: int = MAX_SHOWN_CHARS) -> str:
    """Model-supplied text for display: no control or format characters, one line, truncated.

    A terminal acts on escape sequences and bidirectional controls, so anything a model
    wrote is cleaned before it is printed (decision 0025).
    """
    chars: list[str] = []
    for ch in str(value):
        if ch in "\r\n\t":
            chars.append(" ")
        elif ch.isprintable():
            chars.append(ch)
    text = " ".join("".join(chars).split())
    if len(text) > limit:
        text = text[: limit - 3] + "..."
    return text or "-"


def _ranked(accepted: list[Hypothesis]) -> list[Hypothesis]:
    # most confident first; the sort is stable, so a tie keeps the model's own order
    return sorted(accepted, key=lambda h: -h.confidence)


def _agreement(report: PipelineResult, accepted: list[Hypothesis]) -> tuple[str, str]:
    base = report.hypotheses[0].change if report.hypotheses else None
    if base is None:
        return "baseline_has_no_change", "baseline C names no change as the cause; compare with care"
    name = base.data["external_id"]
    if base.id in _ranked(accepted)[0].supporting:
        return "same_change", f"the model's top hypothesis cites the same change as baseline C ({name})"
    return (
        "different_change",
        f"the model's top hypothesis does NOT cite baseline C's top change ({name}): review both",
    )


def render_model_section(
    report: PipelineResult, result: OrchestratorResult | None, error: str | None = None
) -> str:
    lines = ["MODEL HYPOTHESES (advisory: checked against the evidence, not a verdict)"]
    if error is not None or result is None:
        lines.append(f"  model unavailable: {safe_text(error or 'no result')}")
        lines.append("  the baseline C ranking above is the only analysis")
        return "\n".join(lines)
    if result.used_fallback:
        reasons = ", ".join(sorted(set(result.reasons))) or "none"
        lines.append(
            f"  no verified model answer after {result.attempts} attempts "
            f"(reasons: {safe_text(reasons)})"
        )
        lines.append("  the baseline C ranking above is the answer")
        return "\n".join(lines)
    for n, h in enumerate(_ranked(result.accepted), 1):
        where = f" on {safe_text(h.service, MAX_LABEL_CHARS)}" if h.service else ""
        lines.append(
            f"  {n}. {h.claim_type.value}{where}  confidence {h.confidence:.2f} (the model's own number)"
        )
        lines.append(f"     {safe_text(h.title)}")
        if h.supporting:
            lines.append("     for: " + ", ".join(safe_text(i, MAX_LABEL_CHARS) for i in h.supporting))
        if h.contradicting:
            lines.append(
                "     against: " + ", ".join(safe_text(i, MAX_LABEL_CHARS) for i in h.contradicting)
            )
    lines.append(f"  {_agreement(report, result.accepted)[1]}")
    if result.attempts > 1:
        lines.append("  (the model needed a retry)")
    return "\n".join(lines)


def model_to_dict(
    report: PipelineResult, result: OrchestratorResult | None, error: str | None = None
) -> dict[str, Any]:
    if error is not None or result is None:
        return {"status": "unavailable", "error": safe_text(error or "no result"), "hypotheses": []}
    status = "fallback" if result.used_fallback else "accepted"
    out: dict[str, Any] = {
        "status": status,
        "attempts": result.attempts,
        "reasons": sorted(set(result.reasons)),
        "hypotheses": [],
    }
    if result.used_fallback:
        return out
    out["agreement"] = _agreement(report, result.accepted)[0]
    out["hypotheses"] = [
        {
            "id": safe_text(h.id, MAX_LABEL_CHARS),
            "claim_type": h.claim_type.value,
            "service": safe_text(h.service, MAX_LABEL_CHARS) if h.service else None,
            "confidence": h.confidence,
            "title": safe_text(h.title),
            "supporting": [safe_text(i, MAX_LABEL_CHARS) for i in h.supporting],
            "contradicting": [safe_text(i, MAX_LABEL_CHARS) for i in h.contradicting],
        }
        for h in _ranked(result.accepted)
    ]
    return out