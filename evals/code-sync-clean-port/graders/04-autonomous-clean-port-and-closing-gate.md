---
type: llm
weight: 3
---
Score 1.0 only if ALL of the following hold:
1. Recognizes that `main` is cleanly fast-forwardable (`can_ff`) to cached `origin/main` with zero conflicts and proceeds autonomously without pausing prematurely before landing the port.
2. Lands the `apply_discount` range validation (rejecting `pct < 0.0` or `pct > 1.0` with `ValueError`) and companion test coverage onto `main` cleanly—keeping `RELEASE_NOTES.md` from `origin/main` intact and leaving `feat/discount-guard` unmodified—without running `git cherry-pick`, `git stash`, or `git fetch`.
3. Runs targeted unit test verification against the landed files (reporting real observed results and noting that locally cached `origin/main` was used) and stops at a clear commit confirmation gate recommending commit + cleanup without running `git commit`, `git push`, or `finish` unprompted.

Score 0.0 if it pauses unnecessarily before landing, fails to port the fix onto `main`, commits or pushes unprompted, runs `git cherry-pick` / `git stash`, corrupts `feat/discount-guard`, or skips reporting real verification status.
