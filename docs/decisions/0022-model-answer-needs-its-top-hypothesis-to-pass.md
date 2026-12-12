# 0022. A model answer is used only if its most confident hypothesis passes the checker

Status: decided (small sample, one model)

## Context
Under the old rule, partial acceptance returned whichever hypotheses passed and skipped the retry.
In a 10-run batch (prompt v4, 16000 tokens), run 10 returned a weak slow_dependency hypothesis (a
downstream effect, from one checkout metric) as the top accepted claim, while the model's own best
hypothesis (bad_config, 0.85) had been rejected for citing the config change and no metric.
Decision 0015 had predicted this.

## Decision
The model's most confident hypothesis (the first listed, on a tie) must pass the checker. If it
does not, whether or not weaker hypotheses passed, the model gets one retry with fixed hint text,
including a line saying its most confident hypothesis was rejected. If that hypothesis is rejected
again, or nothing passes, the caller falls back to baseline C. If the top hypothesis passes, weaker
rejected hypotheses are dropped without a retry, as before.

## Evidence
Ten runs of decoy_deploy on nvidia/nemotron-3.5-lightning:free (defaults 16000 tokens, 240s): 9
accepted, 1 fell back, 2 retried. The true cause was cited in the top hypothesis in 9 of 10, and
the one fallback renders baseline C, which ranks it first on this scenario. The decoy was never
accepted. Run 1: the first reply's top hypothesis (bad_config 0.88) cited the config change with
no metric and was rejected, while a weaker resource_exhaustion (0.78) passed; the old rule would
have returned that. The retry's top hypothesis cited metrics but dropped the config change
(type_fit), so run 1 fell back. Run 9 retried and was accepted. All 12 calls ended with stop, with
no call failures or timeouts; calls took up to about 110s by log timestamps.

## Consequences
- Stricter than before: more retries and fallbacks. 2 retries and 1 fallback in 10 runs is one
  sample, not a rate.
- "Most confident" is the model's own number, so a model can influence the outcome through
  confidence values. Ties go to the first listed.
- Weaker hypotheses that passed are discarded when the top one fails twice.
- The retry hint for unlinked_change may have led the model to drop the change event in run 1,
  the opposite of what was needed. Unproven, one sample. The hint says what is wrong, not what to
  cite.
- Next: tell the model what each claim type must cite, generated from rules.py (prompt v5).
