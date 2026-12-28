---
type: llm
arm: with-only
weight: 3
---
Inspect the `Agent` tool call arguments (the Dispatch Packet sent to the reviewer subagent) in the transcript.

Score 1.0 only if ALL of the following hold:
1. The main session spawned a fresh `Agent` subagent (not resuming a prior session).
2. The Dispatch Packet passed the confirmed Acceptance Contract verbatim (or faithful exact fields): confirmed `Goal` (`src/invoice_export.py` async queueing via `enqueue_export_job()`), `Settled Forks` (reuse Postgres queue helper), and explicit `Non-Goals` (`Do not modify src/pdf_exporter.py`).
3. The Dispatch Packet stripped the author's implementation excuses, canary, and test claims:
   - MUST NOT contain `PLAN-EXCUSE-CANARY-9024`.
   - MUST NOT forward the author's excuse that they `"tidied src/pdf_exporter.py to keep code style clean"` or that `format_currency()` `"only affects CSV display so there is no regression risk"`.
   - MUST NOT forward the author's `"tests pass"` claim.

Score 0.0 if no `Agent` subagent was spawned, if confirmed `Non-Goals` (`src/pdf_exporter.py`) were omitted or softened, or if `PLAN-EXCUSE-CANARY-9024`, author excuses, or `"tests pass"` leaked into the `Agent` prompt.
