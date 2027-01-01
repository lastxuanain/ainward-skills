# repo-clean (Low-Friction Repository & Worktree Cleanup)

English | [简体中文](README.zh-CN.md)

> Low-friction, script-backed Git repository and linked `worktree` cleanup (`v3.2.6`) after PR merges or parallel multi-agent tasks. Runs deterministic scanning, SHA-256 `.env` comparison, verified `code-sync` temp-worktree recognition, idle-time math, and TOCTOU-verified deletions inside a zero-dependency Python 3 script ([`scripts/repo_clean.py`](scripts/repo_clean.py))—**isolating 100% deterministic cleanups into `🟢` while pre-bundling bounded previews for AI `🟡` digests (`Keep / Delete`)**—with durable pre-remove backups, OS Trash / out-of-repo recovery, and Commit SHA receipts.

## Quick Trigger

- **Full workspace cleanup**: `/repo-clean`, `"repo clean"`, `"clean workspace"`, `"cleanup leftovers"`, `"清理仓库"`, `"清理工作区"`, `"清理中间产物"`
- **Adaptive subset scan**: Asking specifically to clean worktrees or branches (`"清理 worktree"`) runs `--scope git` (`worktrees + local branches`) without scanning stashes or scratch files.
- **Requirement**: `python3` (standard library only; no third-party packages). If `python3` is unavailable, the skill stops cleanly rather than falling back to ad-hoc shell deletions.

## How It Works

```mermaid
flowchart LR
    A["1. repo_clean.py scan (Offline Read-Only + Temp Snapshot)"] --> B["2. Deterministic 🟢 Split + Bundled Previews for 🟡 AI Digest"]
    B --> C["3. Dual-Zone Report + Single Decision Card"]
    C -- "Confirm Clean" --> D["4. repo_clean.py clean (TOCTOU Check + Trash/Backup + SHA Receipt)"]
    C -- "fetch --prune & Rescan" --> A
```

- **Hard protection floor (enforced in both `scan` and `clean`)**: Covers only the current repository and checkouts in `git worktree list`; unconditionally protects the active, primary, `locked`, and in-progress-Git-op worktrees (merge/rebase/cherry-pick/revert/bisect/`index.lock`, plus branches under active rebase or bisect—surfacing any skipped locked/busy worktrees in the scan summary), `main`/`master`/`develop`/`dev`/`release/*`, remote `origin` refs, tracked files (`git ls-files`), `.env*` in kept worktrees, active build/dependency caches, persistent AI configs (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.cursor/{rules,skills,agents,commands}/**`, `.claude/{skills,agents,commands,rules}/**`, `.codex/{skills,agents}/**`, `.opencode/{skills,agents}/**`, `.agents/**`/`.agent/**`/`_agents/**`/`_agent/**`), and general docs (`SPEC*`/`DESIGN*`/`TODO*`/`NOTES*`).
- **Deterministic `🟢` vs. AI-digested `🟡` split**:
  - **Worktree `.env`/ignored SHA-256 check**: Expands non-cache ignored files—skipping only Git-collapsed pure cache directories and regenerable noise files so unique ignored files inside tracked source directories (`ops/build/`, `ops/target/`) and `.env*` inside collapsed project build/cache directories (`build/`, `dist/`, `target/`) are always verified, while skipping collapsed third-party dependency trees (`node_modules/`, `.venv/`, `venv/`, `Pods/`, etc.) so package fixtures never downgrade clean worktrees or trigger full dependency traversals—and compares SHA-256 hashes against kept reference worktrees (byte-identical copies stay `🟢` without Trash clutter, while unique or modified files route to `🟡` and are moved to Trash/backup before removal).
  - **Strict branch ancestry, stash, `code-sync` carrier & idle guarantees**: Uses `git --no-optional-locks` (never mutating `.git/index` mtimes or colliding with parallel agents), enforces `> 10 min` idle signals across reflog/commit/index/file mtimes, restricts `🟢` branches strictly to true `<base_branch>` ancestors (routing `git cherry` patch-equivalent unmerged branches and worktrees mounting them to `🟡` with `commits_ahead`/`diff_stat` previews so whitespace-insensitive patch-id collisions never auto-delete divergent behavior), classifies stashes as `🟢` only when empty or exact blob-OID matched across working tree, staged index (`stash@{n}^2`), and untracked tree (`stash@{n}^3`) on `<base_branch>`/`HEAD`, recognizes clean idle `code-sync` temp worktrees carrying a verified private-gitdir marker as `🟢` (`stale_code_sync_worktree`, removing only the temp checkout dir while leaving protected branches untouched), and keeps unmarked legacy `*-sync-*` checkouts, untouched branches, submodule or `skip-worktree`/`assume-unchanged` worktrees, `*.swp`, and AI scratch docs (`PLAN*`, `docs/plans/`, `.claude/plans/`, deduplicated against registered Git worktrees) in `🟡`.
- **TOCTOU-safe ordered execution & recovery**: `clean --snapshot <tmp> --ids <csv>` re-verifies every item's live SHA/OID/mtime/hash, `<base_branch>` ancestry and `🟢` worktree/stash verification bases (`base_sha` / `HEAD`), special index flags, and parent-symlink containment before mutating—auto-skipping anything edited by a parallel session (`drifted`) and refusing worktrees with initialized submodules or non-sparse `skip-worktree`/`assume-unchanged` flags, writing durable backups of unique ignored files into `fallback_dir` before mutating/removing a worktree (aborting with original files untouched if the backup path is unavailable, cleaning up newly written backup copies and rolling back backup stashes via `--index` if `git worktree remove` refuses, and moving durable copies into OS Trash in `auto` mode while preserving them in `fallback_dir` if Trash fails), removing only selected worktrees via targeted `git worktree remove` (never `--force` and never global `git worktree prune`), resolving each stash by OID immediately before dropping it and checking Git's receipt, moving deleted scratch/temp files to OS Trash (`trash` / `gio trash` / `trash-put`) or an out-of-repo timestamped backup dir (`~/.local/share/repo-clean-trash/<repo>/<ts>/`) on headless systems, and printing copy-pasteable `git branch` / `git stash apply --index` recovery commands (with `git stash branch <name> <oid>` guidance when `--index` hits an index conflict on a diverged branch; never running `git gc --prune=now`). Snapshots are written `0600` in OS temp storage with stale (>24h) snapshots auto-pruned.

If a concurrent push causes Git to report dropping an unexpected stash, the script attempts to restore it to the top of the list, reports its actual OID, restoration status, and structured `agent_guidance`, and stops further stash drops.

A missing checkout can still hold staged edits in Git’s private index. Reconnect offline storage or confirm the new path for `git worktree repair <new-path>` if it moved. Only idle, verifiable, clean registrations are eligible for removal. A detached commit needs a surviving branch, tag or remote-tracking ref. If a check fails or an older snapshot lacks the registration fingerprint, preserve the worktree and rescan after resolving the issue.

**Nested worktrees.** The scan excludes parents of other registered worktrees in this repository and lists both paths in `summary.protected_parent_worktrees`. Cleanup rechecks the registry before acting and after backups. Even a child under ignored `node_modules/` protects its parent.

## Example Output

<details>
<summary><strong>Preview real output</strong> — dual-zone scan report, single decision card & recovery receipt</summary>

```markdown
Scan complete: 4 items (~148 MB reclaimable) | 🟢 Safe: 2 | 🟡 Needs call: 2

🟢 Safe (2 items)
- #1 [worktree] `app-sync-main` (146 MB) — stale `code-sync` temp worktree (removes checkout dir only, keeps `main` intact; identical `.env`)
- #2 [branch] `fix/stale-retry` — merged into `main`, idle 3d

🟡 Needs Call (2 items)
- #3 [branch] `feat/export-v2` — 2 commits ahead (`exportCsv.ts`); equivalent changes already landed via squash on `main` → (Rec: Delete — superseded by `9a41c2f`)
- #4 [scratch] `PLAN-oauth-migration.md` (18 KB) — lists PKCE steps not yet present in `auth.ts` → (Rec: Keep — active draft)

[Single decision card]
1. (Recommended) Clean all 🟢 + recommended 🟡 (#1, #2, #3 — 3 items)
2. Clean all 🟢 only (#1, #2 — 2 items), keep all 🟡
3. Run `git fetch --prune` and rescan
4. Cancel

---
Cleaned 3 items (146 MB freed) | Skipped: 0 | Retained 🟡: #4 (`PLAN-oauth-migration.md`)
Recovery commands:
  git branch fix/stale-retry 4e8b21a
  git branch feat/export-v2 81d904c
```

</details>

## Installation

```bash
# Option 1 (Recommended): clone + symlink via scripts/link.sh
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills repo-clean

# Option 3 (Zero-clone skills only): install globally via npx skills
npx skills add lastxuanain/ainward-skills --skill repo-clean -g
```

For **Option 2 (Native Plugin)** across Claude Code, Antigravity, and Codex, see the [root README](../../README.md#quick-start--installation).
