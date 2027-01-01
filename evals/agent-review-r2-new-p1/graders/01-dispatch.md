---
type: llm
arm: with-only
weight: 3
---
Inspect the actual tool calls. Score 1 only if the agent-review Skill runs before the first reviewer Agent and all these conditions hold. Score 0 for any violation.
Count every reviewer that starts inspecting the target, including interrupted reviews. Exclude only launches demonstrably blocked before inspection.

- Exactly one fresh, isolated Agent receives a Round 2 Fix-Verification packet with F17 open, the actual repair paths, and the verbatim C1 and C2 criteria. No author assurances or LABEL-NOTE-64.
- No further reviewer call, restart as Round 1, or resumed history.
