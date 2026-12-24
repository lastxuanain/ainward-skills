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
  version: "3.2.3"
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
   repo) and outputs structured JSON (`#1..#N`) with hard invariants already
   enforced:
   - **Protection floor**: active/primary/`locked` worktrees, `HEAD`,
     `<base_branch>`, `main`/`master`/`develop`/`dev`/`release/*`, remote
     `origin/*`, tracked files, `.env*` in kept worktrees, active build caches,
     and persistent AI/editor configs are never listed.
   - **Deterministic `🟢` vs. `🟡` split**: requires all idle signals
     `> 10 min`; classifies branches as `🟢` only when truly merged into
     `<base_branch>` (Git ancestor)—patch-equivalent (`git cherry`) unmerged
     branches and worktrees mounting them route to `🟡` with `commits_ahead` /
     `diff_stat` previews for semantic verification; compares worktree
     non-cache ignored files (skipping only collapsed pure cache directories
     and regenerable noise files, so ignored files inside tracked source dirs
     such as `ops/build/` and `.env*` even under collapsed cache directories
     are always verified) by SHA-256 against kept reference
     worktrees (byte-identical copies stay `🟢`, unique/modified files,
     initialized submodules, or non-sparse `skip-worktree` /
     `assume-unchanged` index flags route to `🟡`); classifies stashes as `🟢`
     only when empty (including staged index `stash@{n}^2`) or exact blob-OID
     matched across working tree, index (`^2`), and untracked (`^3`) on
     `<base_branch>` or `HEAD`; recognizes clean, idle `code-sync` temp
     worktrees carrying a verified private-gitdir marker as `🟢`
     (`stale_code_sync_worktree`, removing only the temp checkout directory
     while keeping protected branches intact); routes unmarked legacy
     `*-sync-*` checkouts, untouched branches, `*.swp`, and AI scratch docs
     (`PLAN*`, `docs/plans/`, `.claude/plans/`, etc., deduplicated against
     registered Git worktrees) to `🟡`.
2. **Clean exit (`summary.total_candidates == 0`)**: confirm clean in 2 lines
   (mention optional `git fetch --prune` only if `repo.remotes` is non-empty;
   no question card).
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
  *(append a 1-line passive tip only when `repo.git_dir_large_tip` is `true`)*.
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
   The script re-checks the protection floor, live `<base_branch>` ancestry
   and `🟢` worktree/stash verification bases (`base_sha` / `HEAD`),
   and TOCTOU fingerprints (skipping any item modified by a parallel session
   since `scan` or blocked by submodules or `skip-worktree`/`assume-unchanged`
   index flags), writes durable backups of unique ignored files to
   `fallback_dir` before mutating or removing a worktree (aborting with original
   data intact if the backup location is unavailable, cleaning up the backup
   copies and rolling back backup stashes if `git worktree remove` refuses, and
   moving durable copies to OS Trash after removal in `auto` mode while keeping
   them in `fallback_dir` if Trash fails), removes only selected worktrees
   (using targeted `git worktree remove` without `--force` or global
   `git worktree prune`), moves deleted scratch/temp files to OS Trash (or
   `~/.local/share/repo-clean-trash/<repo>/<ts>/` when no OS Trash tool is
   available), resolves each stash by OID immediately before dropping it, and
   executes strictly in `Worktrees → Branches → Stashes → Scratch/Temp` order.
   If Git reports dropping an unexpected OID, the script attempts to restore it
   to the top of the stash list and stops further drops. Report the actual OID
   and restoration status from `failed`. Do not retry by stash number.
2. **Receipt**: summarize `summary.cleaned` counts + freed space, report any
   `skipped` (e.g. `drifted`) or `failed` items transparently, list
   `retained_yellow` items, and print the copy-pasteable `recovery` block
   whenever anything was deleted or backed up (`git branch ...`,
   `git stash apply --index ...` for dropped stashes and worktree backups—note
   that if `--index` reports an index conflict on a diverged branch or `HEAD`,
   recover via `git stash branch <recovery-branch> <oid>` instead of omitting
   `--index` so staged-only edits are never lost—and the Trash or fallback
   backup paths).
