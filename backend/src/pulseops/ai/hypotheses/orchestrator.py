from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from pulseops.ai.citation_checker.checker import check_all
from pulseops.ai.prompts.prompt import build_prompt
from pulseops.core.evidence_bundle.bundle import EvidenceBundle
from pulseops.models.claims import Hypothesis


class Model(Protocol):
    def complete(self, prompt: str) -> str: ...


@dataclass(frozen=True)
class OrchestratorResult:
    accepted: list[Hypothesis]
    used_fallback: bool  # True => caller should render baseline C instead
    attempts: int  # 1 or 2
    reasons: list[str]  # why we retried / fell back


def parse_output(raw: str) -> list[Hypothesis]:
    """Strict: a JSON array of objects that validate as Hypothesis, else ValueError."""
    try:
        data = json.loads(raw)
    except (TypeError, ValueError) as e:
        raise ValueError("bad_json") from e
    if not isinstance(data, list):
        raise ValueError("not_a_list")
    try:
        return [Hypothesis.model_validate(item) for item in data]
    except Exception as e:
        raise ValueError("bad_schema") from e


_HINTS = {
    "fabricated_id": "you cited evidence IDs that are not in the bundle",
    "uncited": "a claim had no supporting evidence",
    "type_fit": "supporting must include what the claim type requires (see the requirements list) and respect any confidence cap",
    "time_sanity": "cited evidence postdates the symptom",
    "template_not_allowed": "a verification template is not on the allow-list",
    "bad_params": "a verification request had the wrong parameters",
    "unlinked_change": "cite each change event together with a metric change that followed it on the same service",
}

# Fixed text, like _HINTS: nothing the model wrote goes back into the retry prompt.
_TOP_HINT = "top_rejected: your most confident hypothesis was rejected"


def _attempt(
    model: Model, prompt: str, bundle: EvidenceBundle, symptom_time: datetime
) -> tuple[list[Hypothesis], list[str], list[str], bool]:
    """One model call. Returns (accepted, reason codes, feedback lines, top_accepted).

    top_accepted is True only when the model's most confident hypothesis passed the checker
    (decision 0022). On a tie in confidence the first listed counts as the top.
    """
    try:
        raw = model.complete(prompt)
    except Exception:
        return [], ["model_error"], ["model_error: the model call failed"], False
    try:
        hs = parse_output(raw)
    except ValueError as e:
        code = str(e)
        return [], [code], [f"{code}: output must be a JSON array of hypothesis objects"], False
    except Exception:
        return [], ["bad_schema"], ["bad_schema: output could not be parsed"], False
    if not hs:
        return [], ["no_hypotheses"], ["no_hypotheses: the array was empty"], False
    try:
        result = check_all(hs, bundle, symptom_time)
    except Exception:
        return [], ["checker_error"], ["checker_error: the output could not be checked"], False
    reasons = [v.code for _, vs in result.rejected for v in vs]
    # Feedback is built from our own fixed text keyed by violation code.
    # Violation.detail echoes model-supplied strings, so it must not go back in.
    feedback = [f"{c}: {_HINTS.get(c, 'rule violated')}" for c in sorted(set(reasons))]
    top = max(hs, key=lambda h: h.confidence)
    top_accepted = top in result.accepted
    if not top_accepted:
        feedback.append(_TOP_HINT)
    return result.accepted, reasons, feedback, top_accepted


def run_model_step(
    model: Model, bundle: EvidenceBundle, symptom_time: datetime
) -> OrchestratorResult:
    """A model answer is used only if its most confident hypothesis passes the checker.

    One retry, with fixed feedback, when nothing passed or the top hypothesis was rejected.
    If the top hypothesis is still rejected, fall back to baseline C (decision 0022).
    """
    prompt = build_prompt(bundle)
    accepted, reasons, feedback, top_ok = _attempt(model, prompt, bundle, symptom_time)
    if accepted and top_ok:
        return OrchestratorResult(accepted, False, 1, reasons)

    retry_prompt = prompt + "\n\nYour previous answer was rejected:\n" + "\n".join(feedback)
    accepted2, reasons2, _, top_ok2 = _attempt(model, retry_prompt, bundle, symptom_time)
    all_reasons = reasons + reasons2
    if accepted2 and top_ok2:
        return OrchestratorResult(accepted2, False, 2, all_reasons)
    return OrchestratorResult([], True, 2, all_reasons)