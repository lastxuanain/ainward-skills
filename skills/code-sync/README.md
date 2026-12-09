# code-sync (Semantic Cross-Branch Code Porting)

English | [简体中文](README.zh-CN.md)

> Script-backed semantic cross-branch porting (`v3.0.0`): offloads deterministic Git state sensing (`--no-optional-locks`), safe fast-forward/worktree preparation, and allowlist-verified temp-worktree commits to a zero-dependency Python 3 script ([`scripts/code_sync.py`](scripts/code_sync.py)), while the agent focuses on **porting engineering intent**, **bidirectional parallel-session isolation**, and **idiomatic target adaptation** (never hijacking plain `git merge / pull / push`).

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
    E --> F["5. Proportional Summary (+ Optional code_sync.py finish)"]
```

- **Deterministic Git shell + AI semantic porting**: [`scripts/code_sync.py`](scripts/code_sync.py) (zero third-party deps, requires `git` + `python3`) runs `sense` (`--no-optional-locks` so parallel worktree `.git/index` mtimes stay untouched), `prepare` (safe `merge --ff-only` / `git fetch .` fast-forward, dirty mounted worktree protection, stale sibling worktree collision guard, zero unprompted `git stash`), and `finish` (strict `--files` allowlist commit + non-`--force` temp-worktree removal).
- **Strict bidirectional isolation**: Session-scoped syncs extract **only** edits/commits authored in the current conversation (stopping cleanly if zero edits exist instead of scanning `target..source`); target inspection reads only the latest snapshot and direct callers/peers without browsing unrelated parallel commit logs or touching unrelated dirty files.
- **Proportional, clickable delivery**: Scales output length to change size with compact clickable basename links and honest check outcomes—suggesting [`/agent-review`](../agent-review/README.md) in 1 line only when non-trivial semantic rewrites or skipped temp-worktree checks warrant independent verification.

## Installation

```bash
# Option 1: Install globally via npx skills
npx skills add lastxuanain/ainward-skills --skill code-sync -g

# Option 2: Clone + symlink via scripts/link.sh (see root README for all flags)
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills code-sync
```
