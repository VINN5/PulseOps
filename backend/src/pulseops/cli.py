from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import structlog
from dotenv import load_dotenv

from pulseops.ai.hypotheses.orchestrator import Model, OrchestratorResult, run_model_step
from pulseops.ai.hypotheses.present import model_to_dict, render_model_section
from pulseops.ai.llm_client.chain import model_from_env
from pulseops.ai.llm_client.client import LLMError
from pulseops.core.evidence_bundle.bundle import build_bundle
from pulseops.core.pipeline import PipelineResult, run_pipeline
from pulseops.core.report import render_report
from pulseops.core.report_json import report_to_dict


def send_logs_to_stderr() -> None:
    """Keep stdout clean for the report and its JSON; client log lines go to stderr."""
    structlog.configure(logger_factory=structlog.PrintLoggerFactory(file=sys.stderr))


def _ask_model(
    result: PipelineResult, model_factory: Callable[[], Model] | None
) -> tuple[OrchestratorResult | None, str | None]:
    """Run the optional model step. Returns (result, error text); never raises."""
    try:
        if model_factory is None:
            send_logs_to_stderr()
            load_dotenv()  # only here: importing pulseops never reads .env
            model = model_from_env()
        else:
            model = model_factory()
    except LLMError as e:
        return None, str(e)
    except Exception as e:  # the optional step must not kill the deterministic report
        return None, type(e).__name__
    symptom = datetime.fromisoformat(result.trigger["alert_time"])
    return run_model_step(model, build_bundle(result), symptom), None


def main(
    argv: list[str] | None = None, model_factory: Callable[[], Model] | None = None
) -> int:
    p = argparse.ArgumentParser(prog="pulseops")
    p.add_argument("scenario", type=Path, help="scenario folder that contains capture/")
    p.add_argument("--json", action="store_true", help="print metric evidence as JSON")
    p.add_argument(
        "--report-json", action="store_true", help="print the full report as JSON"
    )
    p.add_argument(
        "--model",
        action="store_true",
        help="also ask a language model; its answer is checked against the evidence and "
        "shown beside baseline C (needs an API key, see README)",
    )
    args = p.parse_args(argv)

    result = run_pipeline(args.scenario / "capture")

    if args.json:
        print(json.dumps([e.model_dump(mode="json") for e in result.metrics], indent=2))
        return 0

    model_result, error = _ask_model(result, model_factory) if args.model else (None, None)

    if args.report_json:
        data = report_to_dict(result)
        data["model"] = model_to_dict(result, model_result, error) if args.model else None
        print(json.dumps(data, indent=2))
        return 0

    print(render_report(result))
    if args.model:
        print()
        print(render_model_section(result, model_result, error))
    return 0


if __name__ == "__main__":
    sys.exit(main())