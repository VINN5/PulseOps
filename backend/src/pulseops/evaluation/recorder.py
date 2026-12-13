from __future__ import annotations

import statistics
from collections import Counter
from typing import Protocol

from pulseops.ai.llm_client.client import LLMError


class _Completer(Protocol):
    def complete(self, prompt: str) -> str: ...


class Recorder:
    """Wraps a model. Keeps raw replies, failures by status/code, which model answered, why
    generation stopped, and every HTTP attempt the client made (status and seconds)."""

    def __init__(self, inner: _Completer) -> None:
        self._inner = inner
        self.replies: list[str] = []
        self.failures: list[tuple[int | None, str | None]] = []
        self.answered: list[str] = []
        self.finish_reasons: list[str] = []
        self.attempts: list[tuple[str, float]] = []

    def _collect_attempts(self) -> None:
        drain = getattr(self._inner, "drain_attempts", None)
        if callable(drain):
            self.attempts.extend(drain())

    def complete(self, prompt: str) -> str:
        try:
            reply = self._inner.complete(prompt)
        except LLMError as e:
            self.failures.append((e.status, e.code))
            raise
        finally:
            self._collect_attempts()
        self.replies.append(reply)
        name = getattr(self._inner, "answered_by", None) or getattr(
            self._inner, "answered_label", None
        )
        if isinstance(name, str):
            self.answered.append(name)
        finish = getattr(self._inner, "finish_reason", None)
        if isinstance(finish, str):
            self.finish_reasons.append(finish)
        return reply

    def failure_counts(self) -> dict[str, int]:
        keys = [
            f"{status if status is not None else 'none'}" + (f"/{code}" if code else "")
            for status, code in self.failures
        ]
        return dict(Counter(keys))

    def answered_counts(self) -> dict[str, int]:
        return dict(Counter(self.answered))

    def finish_counts(self) -> dict[str, int]:
        return dict(Counter(self.finish_reasons))

    def attempt_counts(self) -> dict[str, int]:
        return dict(Counter(status for status, _ in self.attempts))

    def attempt_time_summary(self) -> dict[str, int]:
        if not self.attempts:
            return {}
        secs = [s for _, s in self.attempts]
        return {
            "n": len(secs),
            "median_s": round(statistics.median(secs)),
            "max_s": round(max(secs)),
        }