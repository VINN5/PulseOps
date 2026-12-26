# 0026. A second, independent scenario: bad_deploy

Status: open (predictions recorded before the pipeline was first run on this capture)

## Context
Both existing scenarios are one fault (decision 0006). Every result so far (detector, scoring,
checker, prompts) was tuned or measured on it.

## Decision
A new synthetic scenario, bad_deploy, with different services, magnitudes, noise, date and cause
type. A deploy of inventory (v3.8.2) at 09:17:40 raises inventory latency, which propagates to cart
and storefront (alert on storefront latency_p99 at 09:24:00). Topology: storefront -> cart ->
inventory and storefront -> search. Injected metric changes: inventory 09:19:00 (60 -> 330), cart
09:19:45 (140 -> 520), storefront 09:21:30 (310 -> 760), noisier and smaller than pool_exhaustion.
Two decoys: a config change on search at 09:16:50 (about a minute before the deploy; search stays
flat) and a deploy of search at 08:41:30. The answer key says bad_deploy, the name the checker's
vocabulary uses, so there is no bad_config / resource_exhaustion ambiguity.
The generator is deterministic (seed 20260402) and writes the answer key.
Nothing in the detector, scoring, checker or prompt will be changed to make this scenario pass. A
failure is recorded as a finding, and any fix has to be validated on a third scenario.

## Predictions (written before the pipeline was run on this capture)
1. Exactly three metric changes are detected: latency_p99 on inventory, cart and storefront, each
   within 60 seconds of its injected time. None for any request_rate series or for search.
2. The report's upstream line names inventory.
3. Baseline C ranks the inventory deploy (chg-4415) first with a score of at least 0.8.
4. Both decoys (chg-4412, chg-4398) score below external_or_unknown's 0.25.
Anything else counts as a failed prediction.

## Results
(pending)
