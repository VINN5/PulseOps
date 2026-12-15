from __future__ import annotations

import json
from pathlib import Path

import structlog
from mock_model.fake_model import FakeModel

from pulseops.ai.llm_client.client import LLMError
from pulseops.cli import main, send_logs_to_stderr
from pulseops.core.evidence_bundle.bundle import build_bundle
from pulseops.core.pipeline import run_pipeline
from pulseops.models.claims import ClaimType, Hypothesis
from pulseops.models.evidence import EvidenceType

SCENARIO = Path(__file__).resolve().parents[3] / "scenarios" / "pool_exhaustion"
BUNDLE = build_bundle(run_pipeline(SCENARIO / "capture"))
CAUSE = next(
    e for e in BUNDLE.items
    if e.type == EvidenceType.CHANGE_EVENT and e.subtype == "config_change"
)
LINKED = BUNDLE.supporting[CAUSE.id]
DIRTY = "evil\x1b[31mred\u202e flipped\nnext line"


def hyp(hid, claim, conf, supporting, title="t", service=None):
    return Hypothesis(
        id=hid, title=title, claim_type=claim, confidence=conf,
        supporting=list(supporting), service=service,
    )


def good_top(title="t", service=None):
    return hyp("H1", ClaimType.BAD_CONFIG, 0.9, [CAUSE.id, *LINKED], title, service)


def weak_valid():
    return hyp("H2", ClaimType.SLOW_DEPENDENCY, 0.6, [LINKED[0]])


def bad_top(title="t"):
    return hyp("H1", ClaimType.BAD_CONFIG, 0.9, [CAUSE.id], title)  # no metric: rejected


def dump(*hs):
    return json.dumps([h.model_dump(mode="json") for h in hs])


# A BaseException, so the CLI's 'except Exception' cannot swallow it.
class ModelWasBuilt(BaseException):
    pass


def boom():
    raise ModelWasBuilt("model factory must not be called")


def run_cli(capsys, *args, model=None):
    factory = (lambda: model) if model is not None else boom
    code = main([str(SCENARIO), *args], model_factory=factory)
    return code, capsys.readouterr().out


def test_default_run_has_no_model_section_and_never_builds_a_model(capsys):
    code = main([str(SCENARIO)], model_factory=boom)
    out = capsys.readouterr().out
    assert code == 0 and "INCIDENT" in out and "MODEL HYPOTHESES" not in out


def test_model_flag_prints_the_checked_hypotheses_after_the_report(capsys):
    code, out = run_cli(capsys, "--model", model=FakeModel(dump(good_top("orders pool shrank"))))
    assert code == 0
    assert out.index("HYPOTHESES (scores") < out.index("MODEL HYPOTHESES")
    assert "bad_config" in out and "orders pool shrank" in out


def test_agreement_line_when_the_model_cites_baseline_cs_top_change(capsys):
    _, out = run_cli(capsys, "--model", model=FakeModel(dump(good_top())))
    assert "cites the same change as baseline C (chg-2291)" in out


def test_disagreement_line_when_it_does_not(capsys):
    _, out = run_cli(capsys, "--model", model=FakeModel(dump(weak_valid())))
    assert "does NOT cite baseline C's top change (chg-2291)" in out


def test_fallback_prints_no_model_hypotheses_and_says_so(capsys):
    m = FakeModel(dump(bad_top("UNVERIFIED-CLAIM")), dump(bad_top("UNVERIFIED-CLAIM")))
    _, out = run_cli(capsys, "--model", model=m)
    assert "no verified model answer after 2 attempts" in out
    assert "the baseline C ranking above is the answer" in out
    assert "UNVERIFIED-CLAIM" not in out


def test_unavailable_model_still_prints_the_report(capsys):
    def no_key():
        raise LLMError("ANTHROPIC_API_KEY is not set")

    code = main([str(SCENARIO), "--model"], model_factory=no_key)
    out = capsys.readouterr().out
    assert code == 0 and "INCIDENT" in out
    assert "model unavailable: ANTHROPIC_API_KEY is not set" in out


def test_unexpected_exception_reports_only_its_class_name(capsys):
    def broken():
        raise RuntimeError("SECRET-TEXT-123")

    main([str(SCENARIO), "--model"], model_factory=broken)
    out = capsys.readouterr().out
    assert "RuntimeError" in out and "SECRET-TEXT-123" not in out


def test_control_characters_in_model_text_are_stripped(capsys):
    _, out = run_cli(
        capsys, "--model", model=FakeModel(dump(good_top(DIRTY, service="orders\x1b[2J")))
    )
    assert "\x1b" not in out and "\u202e" not in out
    line = next(ln for ln in out.splitlines() if "evil" in ln)
    assert "next line" in line


def test_long_titles_are_truncated(capsys):
    _, out = run_cli(capsys, "--model", model=FakeModel(dump(good_top("A" * 500))))
    line = next(ln for ln in out.splitlines() if ln.strip().startswith("AAAA"))
    assert len(line) < 140 and line.endswith("...")


def test_report_json_baseline(capsys):
    _, out = run_cli(capsys, "--report-json")
    data = json.loads(out)
    assert data["schema"] == "pulseops.report/1"
    assert data["incident"]["service"] == "checkout"
    assert data["baseline_hypotheses"][0]["external_id"] == "chg-2291"
    assert data["model"] is None


def test_report_json_with_model(capsys):
    m = FakeModel(dump(good_top(DIRTY)))
    _, out = run_cli(capsys, "--report-json", "--model", model=m)
    model = json.loads(out)["model"]
    assert model["status"] == "accepted" and model["agreement"] == "same_change"
    first = model["hypotheses"][0]
    assert first["claim_type"] == "bad_config" and "evil" in first["title"]
    assert all(ch.isprintable() for ch in first["title"])


def test_report_json_when_the_model_falls_back(capsys):
    m = FakeModel(dump(bad_top()), dump(bad_top()))
    _, out = run_cli(capsys, "--report-json", "--model", model=m)
    model = json.loads(out)["model"]
    assert model["status"] == "fallback" and model["hypotheses"] == []


def test_json_flag_is_unchanged(capsys):
    _, out = run_cli(capsys, "--json")
    data = json.loads(out)
    assert isinstance(data, list) and data
    assert all(item["id"].startswith("E-met-") for item in data)


def test_json_flag_never_builds_a_model(capsys):
    code = main([str(SCENARIO), "--json", "--model"], model_factory=boom)
    assert code == 0
    assert isinstance(json.loads(capsys.readouterr().out), list)


def test_json_timeline_ids_all_appear_in_the_text_report(capsys):
    _, text = run_cli(capsys)
    _, out = run_cli(capsys, "--report-json")
    ids = [row["id"] for row in json.loads(out)["timeline"]]
    assert ids and all(i in text for i in ids)


def test_log_lines_go_to_stderr_not_stdout(capsys):
    structlog.reset_defaults()
    try:
        send_logs_to_stderr()
        structlog.get_logger("t").info("probe_event")
        cap = capsys.readouterr()
        assert "probe_event" in cap.err and "probe_event" not in cap.out
    finally:
        structlog.reset_defaults()