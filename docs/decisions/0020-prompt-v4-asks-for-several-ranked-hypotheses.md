# 0020. Prompt v4 asks for several ranked hypotheses

Status: decided (the reliability cost is real; a follow-up is needed)

## Context
Under prompts v2 and v3 the model (nvidia/nemotron-3.5-lightning:free) gave exactly one hypothesis
per run, so the checker's rejection of a decoy was never exercised on it.

## Decision
Prompt v4 asks for 2 to 4 distinct hypotheses, most likely first, allows external_or_unknown once
(its confidence cap is read from rules.py, so the prompt cannot promise a cap the checker rejects),
and says to use contradicting for changes that did not cause the incident. The example has two
hypotheses and empty verification.

## Evidence
Ten runs of decoy_deploy, 8000 tokens, 120s timeout. 10 of 10 accepted; the true cause was cited
in the top hypothesis in all 10, and the top claim type was bad_config every time (0 of 10 matched
the answer key). The payments deploy was proposed in 7 runs and rejected all 7 times (type_fit and
unlinked_change). In all 7 it was cited without a supporting metric, so type_fit alone would also
have rejected it; the case only unlinked_change catches did not occur. 0 of 10 replies were
unparseable (0 of 21 across v3 and v4, against 6 of 28 under v2).
5 of 15 calls returned HTTP 200 with empty content and finish_reason length: the model spent all
8000 tokens reasoning. Under v3 this was 0 of 11. Each of those 5 consumed the single retry. Calls
took roughly 65-100s by log timestamps (about 15-40s under v3), against a 120s timeout.
external_or_unknown was accepted in 7 of 10 runs at confidence 0.18-0.25. slow_dependency was
accepted from metrics alone in 3 runs.

## Consequences
- A third of calls truncate. If that holds, about 1 run in 9 would exhaust both attempts and fall
  back to baseline C; none was seen in 10 runs, which is consistent with that rate about 3 times in 10.
- Accepted counts are inflated by external_or_unknown and secondary-effect hypotheses. Judge a run
  by its top hypothesis.
- The prompt's example includes an external_or_unknown hypothesis. Whether the model copies its
  title was not checked, because titles were not printed; live_eval now prints them.
- Next: escalate max_tokens when a call is cut off, or cap reasoning effort. OpenRouter documents a
  reasoning.effort parameter; whether this model honours it is not known.
