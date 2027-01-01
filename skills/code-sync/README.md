# code-sync (Semantic Cross-Branch Code Porting)

English | [简体中文](README.zh-CN.md)

> Script-backed semantic cross-branch porting (`v3.2.4`): offloads deterministic Git state sensing (`--no-optional-locks`), safe fast-forward/worktree preparation (writing private-gitdir markers for `repo-clean` interop and supporting `--reuse-temp-worktree`), pre-confirmation/pre-review `0600` state snapshots, and drift-verified, ignored-file-safe temp-worktree commits to a zero-dependency Python 3 script ([`scripts/code_sync.py`](scripts/code_sync.py)), while the agent focuses on **porting engineering intent**, **bidirectional parallel-session isolation**, and **idiomatic target adaptation** (never hijacking plain `git merge / pull / push`).

## Quick Trigger

- **Interactive launch (prompts only for missing inputs)**: `/code-sync`, `"code sync"`, `"sync to branch"`, `"port changes to"`, `"semantic merge"`, `"代码同步"`, `"同步到分支"`, `"把改动同步到"`
- **Parameterized launch (zero popups when inputs are clear and conflict-free)**:
  - `/code-sync port changes from this conversation to main`
  - `/code-sync sync uncommitted workspace edits to release/v2`
  - `/code-sync from fix/order-timeout to main`

## How It Works

```mermaid
flowchart LR
    A["1. code_sync.py sense (Offline --no-optional-locks) + Scope Lock"] --> B["2. Target Snapshot 3-State Semantic Audit"]
    B --> C{"3. Conflict Routing"}
    C -- "Already Covered" --> Z["Concise Exit (Zero Popups)"]
    C -- "True Conflict / Divergence" --> D["Single Decision Card"]
    C -- "Conflict-Free Fast-Path" --> E["4. code_sync.py prepare + Idiomatic Adaptation + Checks"]
    D --> E
    E --> F["5. code_sync.py snapshot + Summary (+ Optional /agent-review & finish --snapshot)"]
```

- **Deterministic Git shell + AI semantic porting**: [`scripts/code_sync.py`](scripts/code_sync.py) (zero third-party deps, requires `git` + `python3`) runs `sense` (`--no-optional-locks` so parallel worktree `.git/index` mtimes stay untouched, detecting `skip-worktree`/`assume-unchanged` flags, active Git operations/locks such as `MERGE_HEAD`/rebase/cherry-pick/revert/bisect/`index.lock`, and stale `prunable` worktree registrations holding `<target>`), `prepare` (safe `merge --ff-only --no-overwrite-ignore` / `git fetch .` fast-forward that fails closed before overwriting local ignored files, dirty/index-flagged/busy/prunable target protection, stale sibling worktree collision guard with opt-in `--reuse-temp-worktree`, private-gitdir `ainward-code-sync.json` marker for `repo-clean` interop, zero unprompted `git stash`), `snapshot` (writes a `0600` OS-temp seal capturing target branch, `base_sha`, marker hash, strict `--files` content + staged-index SHA-256 digests, index special flags, and unique ignored files before confirmation or `/agent-review`), and `finish --snapshot` (permanently disqualifies `can_finish: false` snapshots with `snapshot_not_finishable`, re-verifies branch, HEAD, marker, active Git ops/locks, exact file/index digests, absence of `skip-worktree`/`assume-unchanged` flags, and absence of unique/unverifiable non-cache ignored files BEFORE committing, verifies the actual committed files & tree plus post-commit worktree cleanliness/ignored files/locks after Git hooks run—preserving the temp worktree without auto-reset on any mismatch and emitting structured `agent_guidance` on every blocker/refusal—then removes only the temp worktree cleanly without `--force` or global `worktree prune`, reporting real `committed_files` from Git).
- **Strict bidirectional isolation**: Session-scoped syncs extract **only** edits/commits authored in the current conversation (stopping cleanly if zero edits exist instead of scanning `target..source`); target inspection reads only the latest snapshot and direct callers/peers without browsing unrelated parallel commit logs or touching unrelated dirty files.
- **Review and confirmation** — The snapshot previews the Git tree using a temporary index and object directory, refuses untracked Git-ignored paths in `--files` (`ignored_files_in_allowlist`), and only treats Git-collapsed pure cache directories and regenerable noise files as skippable caches—protecting non-`.env` ignored files inside tracked source directories (`ops/build/`, `ops/target/`) as well as `.env*` inside collapsed project build/cache directories (`dist/`, `build/`, `target/`) while skipping collapsed third-party dependency trees (`node_modules/`, `.venv/`, `venv/`, `Pods/`, etc.) so package fixtures never cause false blockers or massive traversals. `finish` locks the worktree index through staging and commit, comparing the staged tree with that preview before committing. Older snapshots without a preview or snapshots sealed with `can_finish: false` require explicit resolution plus a fresh snapshot and confirmation.
- **Closing options** — Only `can_finish: true` recommends committing and removing the temporary worktree. Otherwise the card recommends keeping the worktree, lists blockers, omits the commit option, and follows `agent_guidance`. For substantial rewrites or skipped checks, the card also offers [`/agent-review`](../agent-review/README.md).

When `target_prunable_worktree` blocks a port, keep the registration. Reconnect offline storage or confirm the new path before using `git worktree repair <new-path>` for a moved checkout. For an abandoned checkout, run a read-only [`/repo-clean`](../repo-clean/README.md) scan to check for staged work and active operations. Run `sense` again after resolution.

**Nested worktrees.** A snapshot lists registered children of the temporary checkout in `nested_worktrees` and sets `can_finish: false` when any exist. `finish` rechecks before committing and before cleanup. A child detected after commit yields `post_commit_nested_worktrees` with the commit SHA and leaves both directories intact.

## Example Output

<details>
<summary><strong>Preview real output</strong> — conflict-free semantic port into isolated sibling worktree</summary>

```markdown
Synced `feat/order-timeout` → `main` (isolated temp worktree `../orders-sync-main`, fast-forwarded via cached `origin/main` — no `git fetch` run): 1 unit ported, 1 already covered | Checks: `pytest tests/test_timeout.py` passed.

- Ported idempotent retry guard onto `main`'s refactored `OrderClient.submit()` (`order_client.py:64-89`, `test_timeout.py:12-45`), adapting to `main`'s `RetryPolicy` config instead of replaying the removed `max_retries` kwarg.
- Skipped `metrics.py` timeout counter — `main` already records it inside `http_middleware.py:112`.
- Non-trivial target rewrite applied; consider running `/agent-review` on `../orders-sync-main` if you want an independent check before committing.

[Single closing card]
1. (Recommended) Commit synced files on `main` and remove temporary worktree
2. Run `/agent-review` on `../orders-sync-main` before committing
3. Keep uncommitted changes and temporary worktree for manual inspection
```

</details>

## Installation

```bash
# Option 1 (Recommended): clone + symlink via scripts/link.sh
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills code-sync

# Option 3 (Zero-clone skills only): install globally via npx skills
npx skills add lastxuanain/ainward-skills --skill code-sync -g
```

For **Option 2 (Native Plugin)** across Claude Code, Antigravity, and Codex, see the [root README](../../README.md#quick-start--installation).
