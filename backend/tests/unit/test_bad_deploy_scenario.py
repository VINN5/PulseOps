from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from pulseops.ai.citation_checker.checker import check_hypothesis
from pulseops.core.evidence_bundle.bundle import build_bundle
from pulseops.core.pipeline import run_pipeline
from pulseops.models.claims import ClaimType, Hypothesis

SCENARIO = Path(__file__).resolve().parents[3] / "scenarios" / "bad_deploy"
R = run_pipeline(SCENARIO / "capture")
BUNDLE = build_bundle(R)
KEY = json.loads((SCENARIO / "expected_root_cause.json").read_text(encoding="utf-8"))
SYMPTOM = datetime(2026, 4, 2, 9, 24, tzinfo=timezone.utc)
TRIGGER = KEY["trigger"]
DECOYS = KEY["decoys"]
CHANGES = {c.data["external_id"]: c for c in R.changes}
METRICS = {m.service: m for m in R.metrics}
BY_EXTERNAL = {h.change.data["external_id"]: h for h in R.hypotheses if h.change is not None}
EXTERNAL = next(h for h in R.hypotheses if h.change is None)


def hyp(claim, conf, *cited):
    return Hypothesis(
        id="H1", title="t", claim_type=claim, confidence=conf,
        supporting=[e.id for e in cited],
    )


def codes(violations):
    return {v.code for v in violations}


def test_exactly_the_three_injected_metric_changes_are_detected():
    found = {(m.service, m.data["metric"]) for m in R.metrics}
    assert found == {
        ("inventory", "latency_p99"),
        ("cart", "latency_p99"),
        ("storefront", "latency_p99"),
    }
    assert len(R.metrics) == 3


def test_each_detection_is_within_a_minute_of_its_injected_time():
    for series, when in KEY["injected_changes"].items():
        service = series.split("/")[0]
        injected = datetime.fromisoformat(when)
        detected = METRICS[service].event_time
        assert abs((detected - injected).total_seconds()) <= 60, series


def test_the_upstream_line_names_the_source_service():
    assert KEY["service"] in R.upstream


def test_baseline_c_ranks_the_answer_keys_trigger_first():
    top = R.hypotheses[0]
    assert top.change is not None
    assert top.change.data["external_id"] == TRIGGER
    assert top.score >= 0.8


def test_decoys_score_below_the_external_hypothesis():
    for decoy in DECOYS:
        assert BY_EXTERNAL[decoy].score < EXTERNAL.score


def test_blaming_the_true_deploy_passes_the_checker():
    h = hyp(ClaimType.BAD_DEPLOY, 0.8, CHANGES[TRIGGER], METRICS["inventory"])
    assert check_hypothesis(h, BUNDLE, SYMPTOM) == []


def test_a_decoy_deploy_cited_beside_the_real_metric_is_rejected():
    h = hyp(ClaimType.BAD_DEPLOY, 0.8, CHANGES["chg-4398"], METRICS["inventory"])
    assert "unlinked_change" in codes(check_hypothesis(h, BUNDLE, SYMPTOM))


def test_a_decoy_config_change_cited_beside_the_real_metric_is_rejected():
    h = hyp(ClaimType.BAD_CONFIG, 0.8, CHANGES["chg-4412"], METRICS["inventory"])
    assert "unlinked_change" in codes(check_hypothesis(h, BUNDLE, SYMPTOM))