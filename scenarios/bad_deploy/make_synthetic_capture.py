r"""Generates a deterministic synthetic capture for the bad_deploy scenario.

Run: python scenarios\bad_deploy\make_synthetic_capture.py
Ground truth is written here, at generation time, never afterwards.

A deploy of inventory (v3.8.2) raises inventory latency, which propagates up to cart and
storefront. Decoys: a config change on search one minute BEFORE the deploy (search stays flat)
and an older deploy of search. Different services, magnitudes, noise and date from pool_exhaustion.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
OUT = HERE / "capture"
T0 = datetime(2026, 4, 2, 9, 0, tzinfo=timezone.utc)
STEP = 15  # seconds between samples
N = 120    # 30 minutes
SEED = 20260402

TOPOLOGY = [("storefront", "cart"), ("storefront", "search"), ("cart", "inventory")]


def idx(h: int, m: int, s: int = 0) -> int:
    t = datetime(2026, 4, 2, h, m, s, tzinfo=timezone.utc)
    return int((t - T0).total_seconds() // STEP)


INVENTORY_AT = idx(9, 19)        # 09:19:00
CART_AT = idx(9, 19, 45)         # 09:19:45
STOREFRONT_AT = idx(9, 21, 30)   # 09:21:30

# callee -> ((mean, sd) before, (mean, sd) after, step index). Span durations follow the
# callee's latency metric, as in pool_exhaustion.
CALLEE = {
    "cart": ((140, 12), (520, 40), CART_AT),
    "inventory": ((60, 6), (330, 25), INVENTORY_AT),
    "search": ((85, 5), None, None),
}


def make(rng, base, noise, step_at=None, after=None, after_noise=None):
    y = rng.normal(base, noise, N)
    if step_at is not None:
        y[step_at:] = rng.normal(after, after_noise or noise, N - step_at)
    return np.clip(y, 0, None)


def shape(callee: str, i: int) -> tuple[float, float]:
    before, after, at = CALLEE[callee]
    return after if (after is not None and i >= at) else before


def make_traces(rng) -> list[dict]:
    """Two spans per edge per 15 s step."""
    spans: list[dict] = []
    for i in range(N):
        for caller, callee in TOPOLOGY:
            for _ in range(2):
                t = T0 + timedelta(seconds=STEP * i + float(rng.uniform(0, STEP)))
                mean, sd = shape(callee, i)
                dur = max(1.0, float(rng.normal(mean + 3, sd)))  # +3 ms call overhead
                spans.append({"caller": caller, "callee": callee,
                              "timestamp": t.isoformat(), "duration_ms": round(dur, 3)})
    spans.sort(key=lambda s: s["timestamp"])
    for n, s in enumerate(spans):
        s["trace_id"] = f"t{n:05d}"
    return spans


def main() -> None:
    rng = np.random.default_rng(SEED)
    ts = [(T0 + timedelta(seconds=STEP * i)).isoformat() for i in range(N)]
    series = {
        "inventory/latency_p99": make(rng, 60, 6, INVENTORY_AT, 330, 25),
        "inventory/request_rate": make(rng, 180, 7),
        "cart/latency_p99": make(rng, 140, 12, CART_AT, 520, 40),
        "cart/request_rate": make(rng, 260, 10),
        "storefront/latency_p99": make(rng, 310, 25, STOREFRONT_AT, 760, 50),
        "storefront/request_rate": make(rng, 400, 14),
        "search/latency_p99": make(rng, 85, 5),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    metrics = {k: {"timestamps": ts, "values": [round(float(v), 3) for v in y]}
               for k, y in series.items()}
    (OUT / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")

    events = [
        {"id": "chg-4415", "kind": "deploy", "service": "inventory",
         "time": "2026-04-02T09:17:40+00:00", "summary": "inventory v3.8.2",
         "actor": "ci", "ref": "commit 7be2d0"},
        {"id": "chg-4412", "kind": "config_change", "service": "search",
         "time": "2026-04-02T09:16:50+00:00", "summary": "search_cache_ttl 300 -> 120",
         "actor": "ops", "ref": "commit 41c9aa"},
        {"id": "chg-4398", "kind": "deploy", "service": "search",
         "time": "2026-04-02T08:41:30+00:00", "summary": "search v5.1.0",
         "actor": "ci", "ref": "commit d02f6b"},
    ]
    (OUT / "events.json").write_text(json.dumps(events, indent=2), encoding="utf-8")

    trigger = {
        "service": "storefront", "symptom_metric": "latency_p99",
        "alert_time": "2026-04-02T09:24:00+00:00",
        "window_start": T0.isoformat(),
    }
    (OUT / "trigger.json").write_text(json.dumps(trigger, indent=2), encoding="utf-8")

    # Separate RNG so adding spans never shifts the metric draws above.
    spans = make_traces(np.random.default_rng(SEED + 1))
    (OUT / "traces.json").write_text(json.dumps(spans), encoding="utf-8")

    truth = {
        "service": "inventory", "claim_type": "bad_deploy",
        "trigger": "chg-4415", "decoys": ["chg-4412", "chg-4398"], "allowed_alternates": [],
        "injected_changes": {
            "inventory/latency_p99": ts[INVENTORY_AT],
            "cart/latency_p99": ts[CART_AT],
            "storefront/latency_p99": ts[STOREFRONT_AT],
        },
        "synthetic": True,
    }
    (HERE / "expected_root_cause.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    print(f"wrote capture to {OUT}")


if __name__ == "__main__":
    main()