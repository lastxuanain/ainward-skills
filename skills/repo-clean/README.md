# repo-clean (Low-Friction Repository & Worktree Cleanup)

English | [简体中文](README.zh-CN.md)

> Low-friction, script-backed Git repository and linked `worktree` cleanup (`v3.1.0`) after PR merges or parallel multi-agent tasks. Runs deterministic scanning, SHA-256 `.env` comparison, idle-time math, and TOCTOU-verified deletions inside a zero-dependency Python 3 script ([`scripts/repo_clean.py`](scripts/repo_clean.py))—**isolating 100% deterministic cleanups into `🟢` while pre-bundling bounded previews for AI `🟡` digests (`Keep / Delete`)**—with OS Trash / out-of-repo backup and Commit SHA recovery.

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

- **Hard protection floor (enforced in both `scan` and `clean`)**: Covers only the current repository and checkouts in `git worktree list`; unconditionally protects the active, primary, and `locked` worktrees, `main`/`master`/`develop`/`dev`/`release/*`, remote `origin` refs, tracked files (`git ls-files`), `.env*` in kept worktrees, active build/dependency caches, persistent AI configs (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.cursor/rules/**`, `.claude/skills/**`, `.agents/**`), and general docs (`SPEC*`/`DESIGN*`/`TODO*`/`NOTES*`).
- **Deterministic `🟢` vs. AI-digested `🟡` split**:
  - **Worktree `.env`/ignored SHA-256 check**: Expands non-cache ignored files (including nested paths) and compares SHA-256 hashes against kept reference worktrees—byte-identical copies stay `🟢` (noted transparently without Trash clutter), while unique or modified files route to `🟡` and are moved to Trash/backup before removal.
  - **Strict stash & idle guarantees**: Uses `git --no-optional-locks` (never mutating `.git/index` mtimes or colliding with parallel agents), enforces `> 10 min` idle signals across reflog/commit/index/file mtimes, classifies stashes as `🟢` only when empty or exact blob-OID matched across working tree, staged index (`stash@{n}^2`), and untracked tree (`stash@{n}^3`) on `<base_branch>`/`HEAD`, and keeps untouched branches, submodule worktrees, `*.swp`, and AI scratch docs (`PLAN*`, `docs/plans/`, `.claude/plans/`, deduplicated against registered Git worktrees) in `🟡`.
- **TOCTOU-safe ordered execution & recovery**: `clean --snapshot <tmp> --ids <csv>` re-verifies every item's live SHA/OID/mtime/hash, `<base_branch>` ancestry, and parent-symlink containment before mutating—auto-skipping anything edited by a parallel session (`drifted`), staging copies of unique ignored files and rolling back backup stashes if `git worktree remove` refuses, resolving stashes dynamically by OID in descending order (immune to index shifts), moving all deleted/preserved files to OS Trash (`trash` / `gio trash` / `trash-put`) or an out-of-repo timestamped backup dir (`~/.local/share/repo-clean-trash/<repo>/<ts>/`) on headless systems, and printing copy-pasteable `git branch` / `git stash apply` recovery commands (never running `git gc --prune=now`). Snapshots are written `0600` in OS temp storage with stale (>24h) snapshots auto-pruned.

## Installation

```bash
# Option 1: Install globally via npx skills
npx skills add lastxuanain/ainward-skills --skill repo-clean -g

# Option 2: Clone + symlink via scripts/link.sh (see root README for all flags)
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills repo-clean
```
