from __future__ import annotations

from typing import Any

from pulseops.core.evidence_bundle.bundle import build_bundle
from pulseops.core.pipeline import PipelineResult

SCHEMA = "pulseops.report/1"


def _ext(ev) -> str:
    return ev.data["external_id"]


def report_to_dict(r: PipelineResult) -> dict[str, Any]:
    """The deterministic report as plain data. Mirrors render_report; no model involved."""
    bundle = build_bundle(r)
    kept = {e.id for e in bundle.items}  # only cite what the bundle actually contains
    t = r.trigger

    rows = [(m.event_time, m.id, "metric_change", m.service, m.summary) for m in r.metrics]
    rows += [
        (c.event_time, c.id, "change_event", c.service, f"{c.subtype}: {c.summary} ({_ext(c)})")
        for c in r.changes
    ]
    timeline = [
        {"time": when.isoformat(), "id": eid, "type": kind, "service": svc, "summary": text}
        for when, eid, kind, svc, text in sorted(rows, key=lambda x: (x[0], x[1]))
    ]

    unmatched_ids = {c.id for c in r.unmatched_changes}
    hypotheses: list[dict[str, Any]] = []
    for n, h in enumerate(r.hypotheses, 1):
        if h.change is None:
            hypotheses.append({"rank": n, "kind": "external_or_unknown", "score": float(h.score)})
            continue
        c = h.change
        matched = c.id not in unmatched_ids
        supporting = (
            [c.id, *[i for i in bundle.supporting.get(c.id, []) if i in kept]] if matched else []
        )
        hypotheses.append({
            "rank": n,
            "kind": c.subtype,
            "change_id": c.id,
            "external_id": _ext(c),
            "service": c.service,
            "score": float(h.score),
            "features": {
                "same_service": float(h.same_service),
                "proximity": float(h.proximity),
                "topology": float(h.topology),
                "magnitude": float(h.magnitude),
            },
            "matched_metric_changes": matched,
            "supporting": supporting,
        })

    return {
        "schema": SCHEMA,
        "incident": {
            "service": t["service"],
            "symptom_metric": t["symptom_metric"],
            "alert_time": t["alert_time"],
            "window_start": t["window_start"],
            "baseline_end": r.baseline_end.isoformat(),
        },
        "timeline": timeline,
        "upstream": list(r.upstream),
        "graph_fallback": any(h.fallback for h in r.hypotheses),
        "baseline_hypotheses": hypotheses,
    }