from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from mock_model.fake_model import FakeModel
from pulseops.ai.hypotheses.orchestrator import run_model_step
from pulseops.core.evidence_bundle.bundle import build_bundle
from pulseops.core.pipeline import run_pipeline
from pulseops.models.claims import ClaimType, Hypothesis
from pulseops.models.evidence import EvidenceType

POOL = Path(__file__).resolve().parents[3] / "scenarios" / "pool_exhaustion" / "capture"
BUNDLE = build_bundle(run_pipeline(POOL))
SYMPTOM = datetime(2026, 3, 14, 2, 14, tzinfo=timezone.utc)
CAUSE = next(
    e for e in BUNDLE.items
    if e.type == EvidenceType.CHANGE_EVENT and e.subtype == "config_change"
)
LINKED = BUNDLE.supporting[CAUSE.id]
MARKER = "HOSTILE-MARKER-4471"


def hyp(hid, claim, conf, supporting, title="t"):
    return Hypothesis(
        id=hid, title=title, claim_type=claim, confidence=conf, supporting=list(supporting)
    )


def good_top():
    return hyp("H1", ClaimType.BAD_CONFIG, 0.9, [CAUSE.id, *LINKED])


def weak_valid():
    return hyp("H2", ClaimType.SLOW_DEPENDENCY, 0.6, [LINKED[0]])


def bad_top(title="t"):
    # cites the change but no metric: rejected (type_fit, unlinked_change)
    return hyp("H1", ClaimType.BAD_CONFIG, 0.9, [CAUSE.id], title=title)


def dump(*hs):
    return json.dumps([h.model_dump(mode="json") for h in hs])


def test_fixture_has_linked_metrics():
    assert LINKED


def test_valid_top_with_nothing_rejected_is_one_call():
    m = FakeModel(dump(good_top(), weak_valid()))
    r = run_model_step(m, BUNDLE, SYMPTOM)
    assert r.attempts == 1 and not r.used_fallback
    assert len(r.accepted) == 2
    assert len(m.prompts) == 1


def test_accepted_top_with_a_rejected_weaker_hypothesis_skips_the_retry():
    fabricated = hyp("H2", ClaimType.SLOW_DEPENDENCY, 0.3, ["E-met-00000000"])
    m = FakeModel(dump(good_top(), fabricated))
    r = run_model_step(m, BUNDLE, SYMPTOM)
    assert r.attempts == 1 and not r.used_fallback
    assert [h.id for h in r.accepted] == ["H1"]


def test_rejected_top_with_an_accepted_weaker_hypothesis_triggers_a_retry():
    m = FakeModel(dump(bad_top(), weak_valid()), dump(good_top()))
    r = run_model_step(m, BUNDLE, SYMPTOM)
    assert r.attempts == 2 and not r.used_fallback
    assert [h.claim_type for h in r.accepted] == [ClaimType.BAD_CONFIG]
    assert len(m.prompts) == 2
    assert "your most confident hypothesis was rejected" in m.prompts[1]


def test_rejected_top_twice_falls_back_even_though_a_weaker_one_passes():
    m = FakeModel(dump(bad_top(), weak_valid()), dump(bad_top(), weak_valid()))
    r = run_model_step(m, BUNDLE, SYMPTOM)
    assert r.used_fallback and r.accepted == [] and r.attempts == 2


def test_a_tie_in_confidence_goes_to_the_first_listed():
    first = hyp("H1", ClaimType.BAD_CONFIG, 0.8, [CAUSE.id])  # rejected
    second = hyp("H2", ClaimType.SLOW_DEPENDENCY, 0.8, [LINKED[0]])  # valid
    m = FakeModel(dump(first, second), dump(good_top()))
    r = run_model_step(m, BUNDLE, SYMPTOM)
    assert r.attempts == 2


def test_hostile_title_of_the_rejected_top_never_reaches_the_retry():
    m = FakeModel(dump(bad_top(title=MARKER), weak_valid()), dump(good_top()))
    run_model_step(m, BUNDLE, SYMPTOM)
    assert len(m.prompts) == 2
    assert MARKER not in m.prompts[1]