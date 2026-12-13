# 0024. The evaluation reports every client-level HTTP attempt

Status: decided

## Context
In a 10-run batch with prompt v5, the summary said "call failures: none" while two calls had
dropped at the connection level (a RemoteProtocolError, then in another run a RemoteProtocolError
and a ReadTimeout at the 240s limit) and were retried by the client. They cost about 8 minutes of
a 27-minute batch and were visible only in raw log lines. A probe call later died with the same
error (incomplete chunked read); the probe has no retries.

## Decision
OpenAICompatModel records (status, seconds) for every HTTP attempt, using an injectable clock, and
drain_attempts() returns and clears the record. FallbackModel collects it from every link.
Recorder accumulates it after every call, success or failure. live_eval prints counts by status
(HTTP code or exception class name) and the number, median and maximum attempt time.

## Consequences
- The Anthropic client does not record attempts yet.
- Attempt time includes waiting for the whole response, so it mixes provider speed with reasoning
  length. Tokens per second is not reported.
- Nothing is reported per run, only per batch.
- The cause of the connection drops is still unknown. This only makes them countable.
- First live use (3 runs, same v5 prompt and model): all 3 attempts returned 200, median 64s, maximum 72s. The earlier v5 batch averaged about 99s per call, so most of that slowness was provider speed at the time, not the prompt. Three runs only; no connection drop occurred, so drop counting was verified by unit tests, not live.
