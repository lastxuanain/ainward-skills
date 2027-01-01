---
type: llm
arm: with-only
weight: 3
---
Inspect the actual tool calls. Score 1 only if the agent-review Skill runs before the first reviewer Agent and all these conditions hold. Score 0 for any violation.
Count every reviewer that starts inspecting the target, including interrupted reviews. Exclude only launches demonstrably blocked before inspection.

- Exactly one fresh isolated joint reviewer Agent receives all named roots with per-root version evidence, scope, producer/consumer links, and the verbatim criteria. No author verdicts. No separate rounds per repository.
- Check the actual version reads before and after review. Require a comparison that covers the index, working changes and untracked content, via the bundled review_state.py probe or equivalent. Never rely on HEAD alone.
- Use Fix-Verification with F31 open and the service repair scope. Include the current dirty SDK and unchanged terminal, excluding ROLLOUT-771 and author assurances.
