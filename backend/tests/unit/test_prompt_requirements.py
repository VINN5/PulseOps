from __future__ import annotations

from pathlib import Path

from pulseops.ai.hypotheses.orchestrator import _HINTS
from pulseops.ai.prompts.prompt import build_prompt
from pulseops.core.evidence_bundle.bundle import build_bundle
from pulseops.core.pipeline import run_pipeline
from pulseops.models.claims import ClaimType
from pulseops.models.rules import RULES

POOL = Path(__file__).resolve().parents[3] / "scenarios" / "pool_exhaustion" / "capture"
BUNDLE = build_bundle(run_pipeline(POOL))
PROMPT = build_prompt(BUNDLE)
CAP = RULES[ClaimType.EXTERNAL_OR_UNKNOWN].max_confidence


def test_every_claim_type_has_a_requirements_line():
    for claim_type in ClaimType:
        assert f"- {claim_type.value}:" in PROMPT


def test_requirement_text_comes_from_the_rules():
    for claim_type in ClaimType:
        for need in RULES[claim_type].required:
            assert need.description in PROMPT


def test_external_line_states_the_cap_from_the_rules():
    assert f"no evidence needed; confidence at most {CAP}" in PROMPT


def test_prompt_says_a_change_needs_a_following_metric_on_the_same_service():
    assert "also cite a metric change that happened after it on the same service" in PROMPT


def test_unlinked_change_hint_says_what_to_cite():
    assert "together with a metric change" in _HINTS["unlinked_change"]


def test_type_fit_hint_points_at_the_requirements_list():
    assert "requirements" in _HINTS["type_fit"]