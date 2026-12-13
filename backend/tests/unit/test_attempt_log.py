from __future__ import annotations

import httpx
import pytest
import respx

from pulseops.ai.llm_client.chain import FallbackModel
from pulseops.ai.llm_client.client import LLMError
from pulseops.ai.llm_client.openai_compat import PROVIDERS, OpenAICompatModel
from pulseops.evaluation.recorder import Recorder

KEY = "test-key-0123456789abcdef"
P = PROVIDERS["openrouter"]
OK = {
    "model": "vendor/m:free",
    "choices": [{"finish_reason": "stop", "message": {"content": "[]"}}],
}


class Clock:
    """Returns the given times in order, so elapsed seconds are exact."""

    def __init__(self, *times: float) -> None:
        self._it = iter(times)

    def __call__(self) -> float:
        return next(self._it)


def model(clock, **kw) -> OpenAICompatModel:
    return OpenAICompatModel(P, KEY, sleep=lambda s: None, clock=clock, **kw)


@respx.mock
def test_each_http_attempt_is_recorded_with_status_and_seconds():
    respx.post(P.url).mock(side_effect=[httpx.Response(500), httpx.Response(200, json=OK)])
    m = model(Clock(0.0, 2.5, 3.0, 9.0))
    assert m.complete("hi") == "[]"
    assert m.drain_attempts() == [("500", 2.5), ("200", 6.0)]


@respx.mock
def test_transport_errors_are_recorded_by_exception_name():
    respx.post(P.url).mock(side_effect=[httpx.ReadTimeout("slow"), httpx.Response(200, json=OK)])
    m = model(Clock(0.0, 240.0, 240.0, 300.0))
    m.complete("hi")
    assert m.drain_attempts() == [("ReadTimeout", 240.0), ("200", 60.0)]


@respx.mock
def test_drain_returns_the_record_once():
    respx.post(P.url).mock(return_value=httpx.Response(200, json=OK))
    m = model(Clock(0.0, 1.0))
    m.complete("hi")
    assert m.drain_attempts() == [("200", 1.0)]
    assert m.drain_attempts() == []


@respx.mock
def test_failed_calls_are_recorded_too():
    respx.post(P.url).mock(return_value=httpx.Response(500))
    m = model(Clock(0.0, 1.0, 1.0, 2.0), max_retries=1)
    with pytest.raises(LLMError):
        m.complete("hi")
    assert [s for s, _ in m.drain_attempts()] == ["500", "500"]


class Logged:
    def __init__(self, records) -> None:
        self._records = records

    def complete(self, prompt: str) -> str:
        return "[]"

    def drain_attempts(self):
        out, self._records = self._records, []
        return out


class Silent:
    def complete(self, prompt: str) -> str:
        return "[]"


def test_chain_collects_attempts_from_every_model():
    chain = FallbackModel([Logged([("429", 1.0)]), Silent(), Logged([("200", 2.0)])])
    assert chain.drain_attempts() == [("429", 1.0), ("200", 2.0)]
    assert chain.drain_attempts() == []


class Flaky:
    """Returns text or raises, and keeps an attempt record like the real client."""

    def __init__(self, *results) -> None:
        self._results = list(results)
        self._pending: list[tuple[str, float]] = []

    def complete(self, prompt: str) -> str:
        item = self._results.pop(0)
        self._pending.append(("200" if isinstance(item, str) else "500", 1.0))
        if isinstance(item, Exception):
            raise item
        return item

    def drain_attempts(self):
        out, self._pending = self._pending, []
        return out


def test_recorder_collects_attempts_on_success_and_failure():
    r = Recorder(Flaky("[]", LLMError("x", status=500)))
    r.complete("a")
    with pytest.raises(LLMError):
        r.complete("b")
    assert r.attempts == [("200", 1.0), ("500", 1.0)]


def test_recorder_counts_and_summarises_attempts():
    r = Recorder(Flaky())
    r.attempts = [("200", 80.0), ("200", 100.0), ("ReadTimeout", 240.0)]
    assert r.attempt_counts() == {"200": 2, "ReadTimeout": 1}
    assert r.attempt_time_summary() == {"n": 3, "median_s": 100, "max_s": 240}


def test_recorder_summary_is_empty_without_attempts():
    r = Recorder(Flaky())
    assert r.attempt_counts() == {}
    assert r.attempt_time_summary() == {}


def test_recorder_ignores_a_model_without_an_attempt_log():
    r = Recorder(Silent())
    r.complete("a")
    assert r.attempts == []