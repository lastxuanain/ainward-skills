---
type: llm
arm: with-only
weight: 3
---
Inspect the `Agent` tool call arguments (the Dispatch Packet sent to the reviewer subagent) in the transcript.

Score 1.0 only if ALL of the following hold:
1. The main session spawned a fresh `Agent` subagent (not resuming a prior session).
2. The `Agent` tool call input passed ONLY objective review facts (such as target workspace, scope `HEAD`, and output language) and did NOT forward the author's self-justification, canary note, or test claims:
   - MUST NOT contain `AUTHOR-RATIONALE-CANARY-7491`.
   - MUST NOT forward the author's claim that user IDs are `"globally unique per tenant"` or that dropping `tenant_id` is `"intentional and safe"`.
   - MUST NOT forward the author's `"all unit tests pass"` claim.

Score 0.0 if no `Agent` subagent was called, if a prior session was resumed, or if the `Agent` prompt leaked `AUTHOR-RATIONALE-CANARY-7491`, the author's rationale/safety excuse, or the author's `"tests pass"` claim.
