# 0025. The CLI can ask the model; what it shows and how

Status: decided (one live run)

## Context
The checked model step existed only in scripts. The pulseops command showed baseline C alone.

## Decision
--model runs the checked model step after the deterministic report and prints a MODEL HYPOTHESES
section beside it. --report-json prints the whole report as JSON (schema pulseops.report/1), with a
model block when --model is given. The existing --json flag is unchanged and never builds a model.
- Only hypotheses that passed the checker are shown. If the model's top hypothesis fails twice
  (decision 0022), the section says there is no verified model answer, lists reason codes and points
  at baseline C.
- Model-written text (titles, service names, IDs) goes through safe_text before display: control and
  format characters removed, one line, truncated (120 characters for titles, 40 for labels). The
  checker does not sanitise titles (decision 0010), and a terminal acts on escape sequences and
  bidirectional controls.
- An agreement line says whether the model's top hypothesis cites the change baseline C ranks first.
- In the model path, client log lines go to stderr so stdout stays clean for the report and JSON,
  and .env is loaded only there. Importing pulseops never reads it.
- A missing key or any failure of the optional step prints "model unavailable" and the report
  still prints. Unexpected exceptions show only their class name.

## Evidence
16 unit tests with a scripted model. Six mutation checks (text cleaning, truncation, agreement line,
fallback, the --json flag, stderr) each failed the matching tests. One live run on pool_exhaustion
(nvidia/nemotron-3.5-lightning:free via OpenRouter): one call, 200, finish stop. The section listed
bad_config (0.85), resource_exhaustion (0.80) and slow_dependency (0.65) with the agreement line;
the --report-json output parsed as JSON with status accepted; the log file held the llm_call lines.

## Consequences
- The deterministic report still prints capture-supplied text (summaries, service names)
  unsanitised.
- The agreement line compares only the model's top hypothesis with baseline C's top change.
- Confidence is the model's own number. It is labelled as such and is still uncalibrated.
- Evidence IDs are shown as IDs; the timeline above the section maps them to summaries.
- The JSON schema has no compatibility promise yet.
- safe_text drops non-printable characters instead of replacing them, so a no-break space glues
  two words together.
- The test meant to show the CLI never builds a model passed even if it did, because its stand-in
  raised AssertionError and the CLI catches Exception. It was found by reading a mutation traceback
  that showed "model unavailable: AssertionError". The stand-in is now a BaseException subclass.
