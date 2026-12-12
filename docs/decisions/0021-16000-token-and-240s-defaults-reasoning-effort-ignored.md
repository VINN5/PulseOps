# 0021. Defaults of 16000 tokens and 240s; reasoning effort is ignored

Status: decided (small samples, one model)

## Context
Under prompt v4 at 8000 tokens, 5 of 15 evaluation calls to nvidia/nemotron-3.5-lightning:free
returned no text because the model spent the whole budget reasoning (decision 0020). Probes with
the same prompt and model: 3 calls with no reasoning setting used about 5700-6200 reasoning tokens;
3 calls with OpenRouter's documented reasoning.effort "low" used about 6600-7400. The request was
accepted (HTTP 200) and the setting made no visible difference. Four probe calls at 16000 finished
with 5656-7274 completion tokens, about 94-95% of them reasoning.

## Decision
Factory defaults are 16000 tokens and 240s (PULSEOPS_MAX_TOKENS and PULSEOPS_TIMEOUT still
override). reasoning.effort is not used. 240s is about 2.4 times the slowest call seen and close to
a full 16000 tokens at the slowest observed speed (about 70 tokens/s, roughly 230s).

## Evidence
Ten runs of decoy_deploy at 16000 / 300s: 10 of 10 accepted, 0 retries, 0 call failures, all 10
calls ended with stop. If the truncation rate had stayed at one in three, none in 10 would happen
about 2% of the time (about 6% counting the 6 earlier probe calls at 8000, which all finished).
Call times were roughly 37-101s by log timestamps. The "65-100s per call" in 0020 reflected a
slower period: probe throughput was about 73-109 tokens/s then and about 150-165 later.
The top hypothesis cited the true cause in 9 of 10 runs, and no unparseable replies occurred.

## Observations from the same batch
- Run 10: the model's best hypothesis (bad_config, 0.85) cited the config change and no metric, and
  was rejected (type_fit, unlinked_change). A weaker slow_dependency hypothesis from one checkout
  metric passed, so partial acceptance skipped the retry and the top accepted claim was the
  downstream effect. This is the consequence 0015 predicted; the fix is a separate change.
- Several accepted hypotheses list the true cause under contradicting. The checker only verifies
  that those IDs exist.
- One of 6 external_or_unknown hypotheses reused the prompt example's title word for word.

## Consequences
- The higher cap costs nothing on calls that finish early, but a stuck connection now waits up to
  240s per attempt, and the client makes up to 3 attempts: a worst case of about 12 minutes.
- 16000 may still be too small for another model or prompt; live_eval shows 200/length when it is.
- effort "low" was tested on one model with 3 calls. Other models may honour it.
