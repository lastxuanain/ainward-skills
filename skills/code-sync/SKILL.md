---
name: code-sync
description: >-
  Port scoped changes across branches by intent with parallel isolation. Do NOT
  trigger on plain git merge/pull/push. Triggers: /code-sync, "code sync",
  "sync to branch", "port changes to", "semantic merge", "代码同步", "同步到分支",
  "把改动同步到".
license: MIT
compatibility: Requires git and python3 (3.9+, standard library only; macOS and Linux)
metadata:
  author: ainward
  version: "3.2.4"
---

# Code Sync (语义化代码同步与跨分支移植)

Port bug fixes, features, or refactors onto another branch by engineering
intent rather than mechanical patch replay—preserving strict parallel-session
isolation, offloading deterministic Git sensing and worktree lifecycle to
`scripts/code_sync.py`, and keeping the agent focused on semantic adaptation
and verification.

## When to use & hard boundaries

- Porting changes from this conversation, uncommitted workspace edits, a
  diverged branch, or specific commits/files onto a target branch (`main`,
  `develop`, `release/*`), especially when parallel tasks share the repo or the
  target branch has refactored modules/contracts.
- Do not use for plain `git merge`, `git pull`, `git push`, or fast-forward
  branch operations where no semantic inspection was requested.
- **Script-backed Git lifecycle**: locate `scripts/code_sync.py` next to this
  `SKILL.md` (`<skill-dir>/scripts/code_sync.py`) and run `sense` / `prepare` /
  `snapshot` / `finish` with `python3`. If `python3` is missing or the script
  fails to start, report the error clearly and stop—do not improvise
  multi-worktree Git mutations by hand.

## Host adaptation

- `ask_question` means the host's single-choice question tool (`AskUserQuestion`
  in Claude Code, `ask_question` in Antigravity); without one, print a numbered
  list and wait. Put `(Recommended)` first; never add a manual "Other" option
  when the host provides one.
- File links follow the host's own convention (basename as link text; no raw
  full-path walls). Reply in the user's language.

---

## Core rules

1. **Adapt by intent, never replay blindly.** Extract the problem solved and
   behavioral invariants (flow, contracts, side effects, non-silent errors),
   then implement them natively against `<target>`'s current modules, shared
   helpers, types, and tests—no blind `git cherry-pick`.
2. **Strict bidirectional parallel isolation.**
   - Source allowlist: when syncing this conversation's changes
     (`本次对话的改动`) or named commits/paths, extract only files, logical
     hunks, and commits authored in that scope. Never run
     `git log <target>..<source>` for a session-scoped sync; ignore unrelated
     dirty files and parallel commits.
   - Target snapshot only: inspect only `<audit_target_ref>` (or mounted
     target files) and direct callers/callees/shared peers of the synced units.
     Do not browse unrelated `<target>` history (except a narrow `--follow`
     for moved files or direct conflict attribution). **Never touch, stage, or
     stash unrelated dirty files.**
3. **Action-first; pause only on genuine conflicts.** Ask via `ask_question`
   only for missing/ambiguous scope, zero-edit session sync, true semantic
   conflict, overlapping target dirty edits (`target_dirty_conflict`), diverged
   local vs. remote target history, or stale sibling temp-worktree collision.

---

## Workflow

### Step 1: Deterministic Offline Sensing & Scope Lock

1. Run offline read-only sensing (uses `git --no-optional-locks`, never
   mutating `.git/index` mtimes):
   ```bash
   python3 "<skill-dir>/scripts/code_sync.py" sense --repo "<cwd>" [--target "<target>"]
   ```
   Run `git fetch` only if `target.alignment == "missing"` or the user asks.
2. Resolve the sync scope:
   - Session changes (`本次对话的改动`): only uncommitted hunks and/or commit
     SHAs authored in this conversation. **Zero-edit guard**: if the user asked
     for session changes but no code edits happened in this conversation, ask
     via `ask_question` which scope to use (`Workspace Uncommitted`,
     `Branch Commits`, or `Specific Commits/Files`)—never silently fall back to
     `git diff` or `target..source`.
   - Workspace uncommitted / branch commits (`target..source`) / explicit
     commits or paths: lock to the requested boundary, excluding unrelated
     parallel dirty files.
3. If source, target, or scope is missing/ambiguous, ask only the missing items
   in one `ask_question` card (then re-run `sense --target <target>` if target
   was not yet known).

### Step 2: Target Snapshot Audit & Conflict Routing

1. Read `target` from `sense`:
   - `alignment == "diverged"` or `decision_reason` in
     (`"target_git_op_in_progress"`, `"target_prunable_worktree"`)
     (`needs_decision: true`): flag for the decision gate below (never guess
     between local vs. remote, never land into a worktree with an active
     merge/rebase/cherry-pick/bisect or lock).
     For `target_prunable_worktree`, keep the registration and report its path.
     Suggest reconnecting offline storage or, for a moved checkout, confirming
     the new path before `git worktree repair <new-path>`. For an abandoned
     checkout, suggest a read-only `/repo-clean` scan. Never remove the
     registration to unblock a port. Re-run `sense` after resolution.
   - `planned_temp_worktree_exists` when `mounted_worktree` is `null`, or
     `mounted_is_sync_worktree` is `true`: flag the existing sibling sync
     directory for the user instead of clobbering it (ask whether to reuse a
     registered sync worktree with `--reuse-temp-worktree` or clean it first).
   - Otherwise inspect `<target>` at `target.audit_target_ref` (using mounted
     files when `mounted_worktree` matches, else `git --no-optional-locks show`
     / `git grep`). Whenever `target.cached_remote_used` is `true`, mention in
     the summary that locally cached `origin/<target>` was used (no fetch run).
2. Classify each cohesive source change unit:
   - `Already Covered (Skip)`: equivalent behavior already exists or a target
     refactor superseded the root cause with invariants intact.
   - `Port / Adapt`: missing or incomplete—plan minimal idiomatic adaptation +
     companion types/configs/tests.
   - `True Conflict`: incompatible target contract/rule, or a file to edit
     overlaps `target.mounted_worktree_dirty_files` (`target_dirty_conflict`).
3. Route:
   - Zero `Port / Adapt` and zero `True Conflict`: exit in 2–4 lines with file
     links (no question card).
   - Conflict-free fast path (`Port / Adapt > 0`, zero conflicts/blockers): go
     straight to Step 3.
   - Conflict/divergence gate: explain the blocker in 3–5 plain lines and open
     one merged `ask_question` card before mutating anything.

### Step 3: Safe Isolated Landing, Verification & Delivery

1. Prepare the landing workspace via script (never runs `git stash`; safely
   fast-forwards clean targets or creates isolated `../<repo>-sync-<target>`
   marked for `repo-clean` interop; pass `--reuse-temp-worktree` only after the
   user confirms reusing an existing registered `*-sync-*` worktree):
   ```bash
   python3 "<skill-dir>/scripts/code_sync.py" prepare --repo "<cwd>" --target "<target>" [--allow-diverged-local] [--reuse-temp-worktree]
   ```
2. Adapt and verify inside `landing_path`:
   - Apply clean target-native edits + companion types/tests (no drive-by
     refactors, no leftover shims).
   - Run fast, side-effect-free targeted checks (`tsc`, lint, affected tests).
     If a fresh temp worktree lacks local deps (`node_modules`/`.venv`), do not
     install unprompted—mark `Not verified` with the exact command to run on
     `<target>`. **Never claim unrun checks passed, and never `git commit` or
     `git push` unprompted.**
3. Proportional summary & conditional temp-worktree closure:
   - Output one scannable summary scaled to change size (6–10 lines for small
     ports; grouped bullets for multi-module ports):
     - Outcome (1–2 lines): `<source> → <target>` (noting temp worktree path,
       cached `origin/<target>` alignment, or `lagging_dirty_worktree_commits`),
       ported vs. skipped counts, and real check status.
     - Change bullets: plain functional effect + clickable file links.
     - Review pointer (1 line, conditional): suggest `/agent-review` only when
       non-trivial semantic rewrites occurred or temp-worktree checks were
       skipped.
   - Closing gate: stop with no question card when both `created_temp_worktree`
     and `reused_temp_worktree` are `false`. When either is `true`, first seal
     the exact temp-worktree state into an OS-temp `0600` snapshot (verifying
     target branch, `base_sha`, allowlisted files/tree, and ignored/index
     blockers):
     ```bash
     python3 "<skill-dir>/scripts/code_sync.py" snapshot --repo "<cwd>" --worktree "<landing_path>" --target "<target>" --base-sha "<base_sha>" --files "<csv-synced-files>"
     ```
     Use the snapshot's `can_finish` value to build one `ask_question` card.
     - **`can_finish: true`** — put `(Recommended) Commit synced files on <target> and remove temporary worktree`
       first. Also offer `Keep uncommitted changes and temporary worktree for manual inspection`.
     - **`can_finish: false`** — name the blocking paths and reasons from
       `index_special_flags`, `nested_worktrees`, `unique_ignored_files` or
       `unverifiable_reasons`. Registered child worktrees block removal even
       under ignored dependency directories. Leave parents, children and locks
       intact.
       Put `(Recommended) Keep uncommitted changes and temporary worktree for manual inspection`
       first. Offer read-only help investigating the blockers. Omit commit and
       cleanup. Do not run `finish` or clear flags or files to unblock it—a
       `can_finish: false` snapshot is permanently disqualified from `finish`
       and requires user-approved resolution plus a fresh `snapshot`.
     - For either case, include `Run /agent-review on <landing_path> before committing`
       when non-trivial semantic rewrites occurred or temp-worktree checks were skipped.
       If the snapshot is missing or invalid, stop and report the error.
   - Post-gate execution:
     - If `Run /agent-review` is chosen, dispatch `/agent-review` against
       `Target Workspace: <landing_path>` with only objective synced scope and
       target goal (no porting rationale). If review passes with no edits,
       reapply the same `can_finish` rule and reuse the **same pre-review**
       `<snapshot_path>` without re-running `snapshot`. If user-approved fixes
       are applied inside `<landing_path>`, update `--files` if companion files
       were touched and take a fresh `snapshot` before re-review or the final
       commit gate.
     - Only after `can_finish: true` and explicit commit confirmation, run:
       ```bash
       python3 "<skill-dir>/scripts/code_sync.py" finish --snapshot "<snapshot_path>" --message "<commit-msg>"
       ```
       Report `commit_sha` and actual `committed_files`.
     - **Refusal & failure invariant**: whenever `prepare`, `snapshot`, or
       `finish` fails or refuses (drift, blockers, active Git operation/lock,
       `snapshot_not_finishable`, or post-commit hook side effects), follow the
       script's `agent_guidance`—stop immediately, report the exact paths, real
       `commit_sha`, and `recovery_command` when present, and **never**
       auto-re-run `snapshot`, remove `.git/index.lock` or Git operation state,
       auto-reset, delete files/blockers, or fall back to raw `git commit`.
       For `post_commit_nested_worktrees`, report the landed commit and the
       preserved parent and child paths.
