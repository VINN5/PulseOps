# 0023. Prompt v5 states what each claim type must cite

Status: decided (one model, one batch; the speed cost is not explained)

## Context
Under prompt v4, two batches of 10 runs (16000 tokens) had rejected hypotheses in at least 7 of 20
runs, mostly type_fit. In one run the retry failed because the model was never told what bad_config
requires, and the answer fell back to baseline C (decision 0022).

## Decision
Prompt v5 lists, for each claim type, what supporting must include. The text is generated from
rules.py, together with the external_or_unknown confidence cap. A sentence says a change event only
counts when a later metric change on the same service is also cited. That sentence is hard-coded,
because the rule lives in checker.py and not in rules.py, so it can drift. The retry hints for
type_fit and unlinked_change now say what to cite, where before they said only what was wrong.

## Evidence
Ten runs of decoy_deploy on nvidia/nemotron-3.5-lightning:free, defaults 16000 tokens and 240s: 10
of 10 accepted on the first attempt, 0 retries, 0 rejected hypotheses, true cause in the top
hypothesis in all 10. The payments deploy was never proposed as a cause; it appears only under
contradicting in 4 runs. If the per-run chance of any rejection were still about 35% (v4: at least
7 of 20 runs), none in 10 would happen about 1% of the time. The batches ran on different days and
under different provider load.
The batch took about 27 minutes against about 11 for the earlier v4 batch. Seven runs without
failures averaged about 99s per call by log timestamps, against about 58s for v4 (about 70% longer).
Two calls failed at the connection level and were retried by the client: a RemoteProtocolError in
run 3, and in run 9 a RemoteProtocolError followed by a ReadTimeout at the 240s limit. These cost
about 8 minutes and did not appear in the summary line "call failures: none".

## Consequences
- Zero rejections means the checker was not exercised in this batch. A weaker model may ignore
  the requirements list; the checker remains the backstop.
- Hypotheses that pass are still thin: slow_dependency from a single metric was accepted in 6 of
  10 runs (decision 0015) and external_or_unknown in 5.
- The sentence about a change needing a later metric can drift from the checker.
- Whether the slower calls come from the longer prompt or from provider load was not separated.
- Client-level retries are invisible in the evaluation summary. A fix is planned: report client
  retries by status and per-call time.
- Update (probe): with the v5 prompt, 2 of 3 probe calls completed, with 7154 and 8637 completion tokens (6829 and 8366 reasoning) in 88s and 78s, about 81 and 111 tokens/s; the third died with a dropped connection (incomplete chunked read). The 10 earlier probe calls (prompts v2-v4) averaged about 6755 completion tokens at about 73-165 tokens/s depending on the session. So v5 may add about a sixth more reasoning (2 calls only) and most of the slowdown looks like lower provider throughput in that session. The split is not established.
