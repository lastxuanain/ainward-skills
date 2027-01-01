---
name: repo-clean
description: >-
  Low-friction Git repository and worktree cleanup for merged branches, stashes,
  and scratch files. Triggers: /repo-clean, "repo clean", "clean workspace",
  "cleanup leftovers", "清理仓库", "清理工作区", "清理 worktree", "清理中间产物".
license: MIT
compatibility: Requires git and python3 (3.9+, standard library only; macOS and Linux)
metadata:
  author: ainward
  version: "3.2.6"
---

# Repo Clean (低心智负担仓库与关联工作区清理)

Clean up leftover worktrees, local branches, stashes, and ephemeral AI
scratch/temp files after PR merges or parallel multi-agent tasks. All
deterministic scanning, hashing, idle-time math, protection-floor checks,
TOCTOU verification, and dependency-ordered deletions run inside
`scripts/repo_clean.py`; the agent focuses purely on semantic digestion of `🟡`
items and clear user confirmation.

## When to use & hard boundaries

- Tidying stale checkouts, merged/squashed branches, stashes, or temporary AI
  planning files after shipping PRs or running parallel agent threads.
- **Script-only deterministic execution (never ad-hoc deletions):** locate
  `scripts/repo_clean.py` next to this `SKILL.md` (`<skill-dir>/scripts/repo_clean.py`)
  and run it with `python3` against the target repo (`--repo <cwd>`). **If
  `python3` is missing or the script fails to start, report the error clearly
  and stop—never fall back to hand-writing `git branch -D`, `git worktree
  remove`, `git stash drop`, or `rm`.**
- Adaptive scope: use `--scope all` (all 4 categories) on `/repo-clean` or
  workspace-wide requests; use `--scope git` (worktrees + local branches only)
  when the user asks specifically to clean branches or worktrees.
- Offline and read-only first: never run `git fetch` or `clean` before the user
  picks an option. Never run `git gc --prune=now`.

## Host adaptation

- `ask_question` below means the host's single-choice question tool
  (`AskUserQuestion` in Claude Code, `ask_question` in Antigravity). Without
  one, print the options as a numbered list and wait for a reply. Never add a
  manual "Other" option when the host adds one natively.
- File links follow the host's own convention (basename as link text). Translate
  the Chinese template labels below into the user's language when replying in
  another language.

---

## Workflow

### Step 1: Deterministic Offline Scan & Semantic Digest on `🟡`

1. Run one read-only scan command:
   ```bash
   python3 "<skill-dir>/scripts/repo_clean.py" scan --repo "<target-repo>" --scope <all|git>
   ```
   The script writes an OS-temp snapshot (`snapshot_path`, never inside the
   repo) and outputs structured JSON (`#1..#N`) with hard safety invariants
   already enforced:
   - **Protection floor**: active/primary/`locked` worktrees, worktrees with
     in-progress Git operations or locks (merge/rebase/cherry-pick/revert/bisect
     /`index.lock`, plus branches under active rebase or bisect), `HEAD`,
     `<base_branch>`, `main`/`master`/`develop`/`dev`/`release/*`, remote
     `origin/*`, tracked files, `.env*` in kept worktrees, active build caches,
     and persistent AI/editor configs are never listed.
     A parent containing any other registered worktree is also protected,
     even under ignored dependency directories. Report the parent and child
     paths in `summary.protected_parent_worktrees`. Never bypass this protection
     by removing, moving or unlocking the child.
   - **Deterministic `🟢` vs. `🟡` split**: requires idle `> 10 min`; puts only
     truly merged branches, clean idle verified `code-sync` temp worktrees
     (`stale_code_sync_worktree` — removes temp dir only, keeping protected
     branches intact), verified idle registrations for missing checkouts,
     and exact-matched/empty stashes in `🟢`. Routes
     patch-equivalent (`git cherry`) unmerged branches, worktrees with unique
     ignored files / submodules / `skip-worktree` flags, legacy unmarked
     `*-sync-*` checkouts, and AI scratch docs (`PLAN*`, `docs/plans/`, etc.)
     to `🟡` with pre-bundled previews.
   - **Missing or moved checkouts**: for `details.prunable`, identify the
     path and suggest reconnecting offline storage or confirming a moved
     checkout's new path for `git worktree repair <new-path>`. Only include
     verified abandoned registrations in cleanup. Always recommend keeping
     worktrees with `details.remove_blockers`. Explain `staged_changes` or
     unreadable private state. For `unreferenced_head`, report
     `preview.head_sha` and suggest preserving it on a branch before rescanning.
     Never repair paths or create refs without approval.
2. **Clean exit (`summary.total_candidates == 0`)**: confirm clean in 2 lines
   (mention optional `git fetch --prune` only if `repo.remotes` is non-empty;
   if any protected worktrees were skipped, name the locked, busy or parent
   worktrees and their reasons in one line. No question card).
3. **Digest `🟡` items**: use each `🟡` item's bundled `preview` fields
   (`commits_ahead`, `diff_stat`, `status_entries`, `unique_ignored_files`,
   scratch file `text` up to 50 lines). Spot-check target files on
   `<base_branch>` only when needed to confirm whether a `🟡` branch already
   landed via squash/semantic port or a `🟡` plan doc is implemented, then
   assign `(推荐：删 — <short reason>)` or `(推荐：留 — <short reason>)`.

### Step 2: Dual-Zone Summary & Single Decision Card

Present one compact numbered report (`#1..#N` matching the script's IDs):

- **Headline (1 line)**:
  `扫描完成：共 X 项可归整（约释放 Y MB）｜ 🟢 确定安全 A 项 ｜ 🟡 需拍板 B 项`
  *(append a 1-line passive tip only when `repo.git_dir_large_tip` is `true`,
  and add 1 brief protection note for any `summary.protected_locked_worktrees`,
  `summary.protected_in_progress_worktrees` or `summary.protected_parent_worktrees`)*.
- **`🟢 确定安全（A 项）`** *(omit if `A = 0`)*: compact bullets (`#ID` + short
  name/link + notable size + 2–4 word reason; for worktrees with
  `details.identical_ignored_paths`, note e.g. `含与主仓一致的 .env`; for
  `details.code_sync_carrier == true`, note `code-sync 临时工作区，仅删目录不删分支`).
- **`🟡 需拍板（B 项）`** *(omit if `B = 0`)*: 1 bullet per item
  (`#ID [类别] 名称 — 1 句内容摘要 → (推荐：删 / 留)`). For worktrees with
  `details.unique_ignored_paths`, name the files that will be preserved to
  Trash/backup before removal.
- **Single `ask_question` card** *(let `K` = count of `🟡` items marked
  `推荐：删`; custom `#ID` picks work via "Other" or chat)*:
  - `(Recommended) 清理全部 🟢 + 推荐删除的 🟡（#...，共 A+K 项）` *(when
    `K > 0`; otherwise `(Recommended) 清理全部 🟢 安全项（共 A 项）`, or
    `(Recommended) 保留全部，暂不清理` when `A = 0, K = 0`)*
  - *(Include when `A > 0` and `K > 0`)* `仅清理全部 🟢（共 A 项），保留全部 🟡`
  - *(Include when `repo.remotes` is non-empty)* `先执行 git fetch --prune 刷新远端状态后再重扫`
  - `暂不清理`

*(If the user chooses `git fetch --prune`, run it and loop back to Step 1.)*

### Step 3: Verified Script Execution & Recovery Receipt

1. Run the script with the exact snapshot path and user-confirmed IDs:
   ```bash
   python3 "<skill-dir>/scripts/repo_clean.py" clean --snapshot "<snapshot_path>" --ids "<comma-separated-ids>"
   ```
   The script deterministically re-verifies the protection floor, live bases,
   and TOCTOU fingerprints, durably backs up unique ignored files before
   mutating/removing any worktree, and executes in `Worktrees → Branches →
   Stashes → Scratch/Temp` order without `--force` or global `git worktree
   prune`. On any error or halted stash drop (`failed` / `agent_guidance`),
   report the exact OID and restoration status transparently—never retry by
   stash number or fall back to raw Git/`rm` commands.
2. **Receipt**: summarize `summary.cleaned` counts + freed space, report any
   `skipped` (e.g. `drifted`) or `failed` items transparently, list
   `retained_yellow` items, and print the copy-pasteable `recovery` block
   whenever anything was deleted or backed up (`git branch ...`,
   `git stash apply --index ...` plus `git stash branch <recovery-branch> <oid>`
   for diverged-branch index conflicts from `recovery.stash_conflict_note`, and
   Trash or fallback backup paths).
