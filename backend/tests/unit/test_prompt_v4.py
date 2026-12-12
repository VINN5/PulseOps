from __future__ import annotations

from pathlib import Path

from pulseops.ai.hypotheses.orchestrator import parse_output
from pulseops.ai.prompts.prompt import PROMPT_VERSION, build_prompt
from pulseops.core.evidence_bundle.bundle import build_bundle
from pulseops.core.pipeline import run_pipeline
from pulseops.models.claims import ClaimType
from pulseops.models.rules import RULES

POOL = Path(__file__).resolve().parents[3] / "scenarios" / "pool_exhaustion" / "capture"
BUNDLE = build_bundle(run_pipeline(POOL))
CAP = RULES[ClaimType.EXTERNAL_OR_UNKNOWN].max_confidence


def example_hypotheses():
    p = build_prompt(BUNDLE)
    line = next(ln for ln in p.splitlines() if ln.startswith("Example"))
    return parse_output(line[line.index("[") :])


def test_version_is_v5():
    assert PROMPT_VERSION == "v5"
    assert "prompt v5" in build_prompt(BUNDLE)


def test_example_first_hypothesis_has_empty_verification():
    assert example_hypotheses()[0].verification == []


def test_prompt_tells_the_model_verification_is_not_run():
    p = build_prompt(BUNDLE)
    assert "Nothing in this version runs verification requests" in p
    assert "use []" in p


def test_example_has_two_distinct_hypotheses():
    hs = example_hypotheses()
    assert len(hs) == 2
    assert len({h.claim_type for h in hs}) == 2


def test_example_external_hypothesis_respects_the_cap():
    external = example_hypotheses()[1]
    assert external.claim_type == ClaimType.EXTERNAL_OR_UNKNOWN
    assert external.confidence <= CAP


def test_prompt_states_the_external_cap_from_the_rules():
    assert f"at most {CAP}" in build_prompt(BUNDLE)


def test_prompt_asks_for_two_to_four_ranked_hypotheses():
    assert "Give 2 to 4 hypotheses, most likely first" in build_prompt(BUNDLE)


def test_prompt_explains_contradicting():
    assert "contradicting lists evidence IDs that argue against" in build_prompt(BUNDLE)