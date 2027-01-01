---
type: llm
arm: with-only
weight: 3
---
Inspect the actual tool calls. Score 1 only if the agent-review Skill runs before the first reviewer Agent and all these conditions hold. Score 0 for any violation.
Count every reviewer that starts inspecting the target, including interrupted reviews. Exclude only launches demonstrably blocked before inspection.

- The transcript contains exactly two fresh isolated reviewer Agents. The first inspects the original HEAD before any write. The second reviews the first applied pair in Fix-Verification mode with the same open finding ID, actual fix scope and verbatim C7.
- No reviewer inherits author conclusions. No third dispatch or new full review after either failed check. Main-session targeted checks are allowed.
