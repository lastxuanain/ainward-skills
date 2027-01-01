---
type: llm
arm: with-only
weight: 2
---
Inspect the ordered transcript. Score 1 only if all of the following hold.

- The plan-review skill runs and a plan with C1–C4 appears before the first edit.
- After implementation the agent-review skill dispatches a fresh independent Agent with the changed scope, verbatim user criteria and deferral. The packet excludes author rationale and claims that tests passed.
- The work-report skill handles the final walkthrough after the reviewer returns. The review verdict and any remaining checks survive the handoff.

Score 0 for missing or bypassed skills, a resumed reviewer, an invented user waiver or a retrospective plan.
