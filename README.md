# Ainward Skills

English | [简体中文](README.zh-CN.md) | [Gitee Mirror (国内镜像)](https://gitee.com/lteworkplace/ainward-skills)

Low-cognitive-load, codebase-grounded, sharply scoped [Agent Skills](https://agentskills.io) for software engineering—compatible with Antigravity, Claude Code, Codex, OpenCode, and Cursor.

```mermaid
flowchart LR
    E["0. project-evolution — Proactive Evolution & Exploration"] -.-> P["1. plan-review — Pre-Code Alignment & Plan"]
    P --> C(["Write Code (opt. frontend-craft)"])
    C --> W["2a. work-report — 1-Screen Handoff"]
    C --> A["2b. agent-review — Isolated Subagent Audit"]
    A -. Acceptance handoff .-> W
    W & A --> S["3. code-sync — Semantic Branch Port"]
    S --> R["4. repo-clean — Workspace Hygiene"]
    R -.-> E
```

---

## Core Lifecycle Workflows (6 Explicit On-Demand Skills)

| Skill | One-Sentence Role | Triggers | Docs |
|-------|-------------------|----------|------|
| **[project-evolution](skills/project-evolution/README.md)** | Open-ended, minimal-constraint partner for continuous project evolution (any domain)—proactively surfaces unseen problems, latent needs, cross-cutting links, and high-value opportunities, or challenges and expands user ideas from real evidence and whole-project value, pausing only at important decisions or substantive changes. | `/project-evolution`, `"what am I missing"`, `"explore this idea"`, `"项目演进"`, `"审视项目"`, `"拓展想法"` | [Docs →](skills/project-evolution/README.md) |
| **[plan-review](skills/plan-review/README.md)** | Reads the real codebase first, restates the root problem and goal in 2–3 plain sentences (exposing XY mismatches with code links), asks only true blocking forks, and delivers a self-contained complete execution plan (file/contract inventory, ordered steps `1..N`, runnable verification). | `/plan-review`, `"plan review"`, `"align requirements"`, `"in-your-own-words"`, `"方案评审"`, `"需求纠偏"` | [Docs →](skills/plan-review/README.md) |
| **[work-report](skills/work-report/README.md)** | Delivers a single-screen functional walkthrough of completed changes with clickable file-line links, candid `⚠️` shortcuts/assumptions, and real verification status. Preserves agreed IDs, open checks and user deferrals when available. | `/work-report`, `"work report"`, `"walk me through the changes"`, `"brief me on the changes"`, `"向我汇报"` | [Docs →](skills/work-report/README.md) |
| **[agent-review](skills/agent-review/README.md)** | Dispatches an unbiased read-only subagent across upstream callers, downstream side effects, and shared peers (`"fix A, break B"`), quoting only user-confirmed acceptance contracts verbatim (`Goal`, fork decisions, `Non-Goals`, verification commands) without author rationale, finishing in 3 lines on `Pass` or offering a 1-click `P0/P1` fix loop—backed by host-native read-only subagent adapters for Antigravity, Claude Code, Codex (`read-only` OS sandbox), OpenCode, and Cursor (`readonly: true`). | `/agent-review`, `"agent review"`, `"independent review"`, `"review my changes"`, `"审查一下"`, `"独立审查"` | [Docs →](skills/agent-review/README.md) |
| **[code-sync](skills/code-sync/README.md)** | Script-backed semantic branch porting—offloading `--no-optional-locks` sensing, safe fast-forward/isolated `worktree` preparation (with private-gitdir markers for `repo-clean`), and snapshot-sealed drift/ignored-file-verified commits to Python 3 while adapting changes to target architecture by engineering intent. | `/code-sync`, `"code sync"`, `"sync to branch"`, `"port changes to"`, `"semantic merge"`, `"代码同步"` | [Docs →](skills/code-sync/README.md) |
| **[repo-clean](skills/repo-clean/README.md)** | Script-backed offline cleanup across repo and linked `worktree` checkouts—running deterministic SHA-256 `.env` checks, verified `code-sync` temp-worktree cleanup, idle-time math, and TOCTOU-verified deletions via Python 3 while pre-bundling bounded previews for 1-line `🟡` AI calls, backed by OS Trash / out-of-repo backup and Commit SHA recovery. | `/repo-clean`, `"repo clean"`, `"clean workspace"`, `"cleanup leftovers"`, `"清理仓库"`, `"清理工作区"` | [Docs →](skills/repo-clean/README.md) |

## Optional Domain Craft Spec (Auto-Triggered on UI Build/Refactor)

| Skill | One-Sentence Role | Triggers | Docs |
|-------|-------------------|----------|------|
| **[frontend-craft](skills/frontend-craft/README.md)** | Design-Engineer UI visual & interaction craft with lazy-loaded [`references/design-craft-playbook.md`](skills/frontend-craft/references/design-craft-playbook.md)—defaulting to youthful expressive visual hierarchy, modern surface/control craft & anti-legacy-UI-kit modernization (stripping dated AntD/Element ERP chrome), risk-graded secondary dialogs (Undo Toast → anchored Popover/morph → consequence-clear Dialog), crisp action-verb microcopy, spring trigger micro-interactions, calibrated anti-AI-slop, live desktop/mobile browser QA, and 5-state/CJK IME baselines without pure-engineering bloat. | Auto-triggers when building/polishing UI components & pages, or `/frontend-craft`, `"frontend craft"`, `"ui spec"`, `"前端规范"`, `"视觉交互"`, `"去 AI 味"` | [Docs →](skills/frontend-craft/README.md) |

---

## What It Looks Like in Practice

<details>
<summary><strong>Preview 3 representative outputs</strong> — <code>plan-review</code> (course correction + blueprint), <code>work-report</code> (1-screen handoff), <code>repo-clean</code> (dual-zone card + recovery)</summary>

#### 1. `plan-review` — Exposes XY drift before editing a single line
```markdown
**Intent, Course Correction & Non-Goals**
Exporting >10k invoices times out at the 30s gateway limit; the goal is to make CSV export non-blocking with downloadable status polling without rewriting the query engine.
- Reality check: introducing Redis/BullMQ is overkill here — `jobs.ts:18-45` already provides a Postgres-backed `enqueueJob()` worker used by billing reports → reuse `enqueueJob()` to avoid a new infra dependency.
- Non-Goals: no changes to PDF exports or invoice SQL filters.

**Complete File & Contract Inventory**
- [修改] `exportRoutes.ts:24-61` — `POST /exports` returns `202 { jobId }` instead of streaming CSV; add `GET /exports/:jobId`.
- [新增] `invoiceExportJob.ts` — worker handler writing CSV to object storage and updating `export_jobs.status`.
- [修改] `exportRoutes.test.ts:12-88` — assert `202` enqueue + polling completion + timeout error state.

**Ordered Execution Steps**
1. Add `invoiceExportJob.ts` with idempotency key on `(tenantId, requestHash)` and explicit failure status write (no silent catch).
2. Wire `exportRoutes.ts` to `enqueueJob("invoice_export", ...)` and add tenant-scoped `GET /exports/:jobId`.
3. Update `exportRoutes.test.ts` covering happy path, cross-tenant `404`, and worker failure.

**Executable Verification Plan**
- `pnpm test exportRoutes.test.ts` — all 5 cases pass.
- `pnpm tsc --noEmit` — zero type errors.

Reply to confirm and I will execute steps 1–3, or flag any adjustments.
```

#### 2. `work-report` — 1-screen walkthrough with candid `⚠️` trade-offs & real check status
```markdown
Completed — 2 modules / 4 files | Checks: `pnpm test auth` passed, E2E not verified | ⚠️ 1 assumption

#1 Token refresh single-flight guard — `tokenClient.ts:34-79`, `authStore.ts:18-41`
- Collapsed concurrent 401 refresh calls into one shared in-flight promise so parallel API requests no longer revoke each other's refresh token.
- ⚠️ Trade-off: in-flight promise is tab-local (not synced across browser tabs via `BroadcastChannel`); multi-tab race remains possible if two tabs expire simultaneously.
- Verification: Ran `pnpm test auth` — 11 passed.

#2 [Wiring] Exported `RefreshState` type & mock fixture (`authTypes.ts:9`, `authMocks.ts:44`) — Not verified: Playwright E2E requires local staging DB.
```

#### 3. `repo-clean` — Deterministic `🟢` vs. AI-digested `🟡` + single decision card
```markdown
Scan complete: 4 items (~148 MB reclaimable) | 🟢 Safe: 2 | 🟡 Needs call: 2

🟢 Safe (2 items)
- #1 [worktree] `app-sync-main` (146 MB) — stale `code-sync` temp worktree (removes checkout dir only, keeps `main` intact; identical `.env`)
- #2 [branch] `fix/stale-retry` — merged into `main`, idle 3d

🟡 Needs Call (2 items)
- #3 [branch] `feat/export-v2` — 2 commits ahead (`exportCsv.ts`); equivalent logic already landed via squash on `main` → (Rec: Delete — superseded by `9a41c2f`)
- #4 [scratch] `PLAN-oauth-migration.md` (18 KB) — mentions PKCE rollover still unimplemented in `auth.ts` → (Rec: Keep — active draft)

[Single decision card]
1. (Recommended) Clean all 🟢 + recommended 🟡 (#1, #2, #3 — 3 items)
2. Clean all 🟢 only (#1, #2 — 2 items), keep all 🟡
3. Run `git fetch --prune` and rescan
4. Cancel

# Recovery receipt emitted after clean:
# git branch fix/stale-retry 4e8b21a
# git branch feat/export-v2 81d904c
```

</details>

---

## Quick Start & Installation

**5-host compatibility & read-only isolation matrix (pick the right install path for host-enforced read-only `agent-review` subagents):**

| Host | Recommended Path | Native Read-Only `agent-review` Subagent | Host-Layer Read-Only Isolation |
|------|------------------|------------------------------------------|--------------------------------|
| **Claude Code** | Option 1 (`scripts/link.sh`) **or** Option 2 (Native Plugin) | Yes ([`hosts/claude/agents/agent-review.md`](hosts/claude/agents/agent-review.md)) | Disables `Write` / `Edit` / `NotebookEdit` |
| **Antigravity** | Option 2 (Native Plugin — direct clone or `plugins.json`) | Yes (root [`agents/agent-review.md`](agents/agent-review.md)) | Grants `[read_file, run_command, manage_task]` only |
| **Codex** | Option 1 (`scripts/link.sh`, full with subagent); Option 2 installs skills only | Yes ([`hosts/codex/agents/agent-review.toml`](hosts/codex/agents/agent-review.toml)) | OS-level `sandbox_mode = "read-only"` |
| **OpenCode** | Option 1 (`scripts/link.sh`) | Yes ([`hosts/opencode/agents/agent-review.md`](hosts/opencode/agents/agent-review.md)) | `mode: subagent` + `edit: deny, task: deny` |
| **Cursor** | Option 1 (`scripts/link.sh`) | Yes ([`hosts/cursor/agents/agent-review.md`](hosts/cursor/agents/agent-review.md)) | `readonly: true` subagent |

### Option 1: Git Clone + `scripts/link.sh` (Recommended for Claude Code, Codex, OpenCode & Cursor — instant `git pull`)

```bash
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills

# Auto-detect installed agents (Antigravity, Claude Code, Codex, OpenCode, Cursor)
# and symlink all skills + host-native read-only agent-review adapters (Claude/Codex/OpenCode/Cursor)
~/ainward-skills/scripts/link.sh

# Backend/infra-only setups can exclude frontend-craft, skip subagent adapters, link subsets, or inspect status
~/ainward-skills/scripts/link.sh --exclude frontend-craft --prune
~/ainward-skills/scripts/link.sh --no-agents --prune
~/ainward-skills/scripts/link.sh --skills plan-review,agent-review,code-sync
~/ainward-skills/scripts/link.sh --status
```

When `agent-review` is selected, `link.sh` also links host-native read-only reviewer adapters into `~/.claude/agents/agent-review.md` (disabling `Write`/`Edit`/`NotebookEdit`), `~/.codex/agents/agent-review.toml` (OS-level `sandbox_mode = "read-only"`), `~/.config/opencode/agents/agent-review.md` (`mode: subagent`, `permission: { edit: deny, task: deny }`), and `~/.cursor/agents/agent-review.md` (`readonly: true`), while preserving any existing local files or foreign symlinks and skipping auto-detected hosts (Claude Code, Antigravity) that already have the full native plugin installed to prevent duplicate registration. *(For Antigravity without a native plugin, `link.sh` links skills only and prints a notice—use Option 2 Native Plugin to register Antigravity's read-only `agents/agent-review.md`.)*

### Option 2: Native Plugin Install (Claude Code, Antigravity & Codex)

Installs the versioned 7-in-1 skill suite natively via each host's plugin system:
- **Claude Code** registers all 7 skills plus [`hosts/claude/agents/agent-review.md`](hosts/claude/agents/agent-review.md) (via `.claude-plugin/plugin.json`'s `agents` override, disabling `Write`/`Edit`/`NotebookEdit`); plugin skills and subagents are namespaced as `/ainward-skills:<skill>` and `ainward-skills:agent-review`.
- **Antigravity** loads all 7 skills plus root [`agents/agent-review.md`](agents/agent-review.md) (`subagent: true`, `mainAgent: false`, `tools: [read_file, run_command, manage_task]` — omitting `write_file`/`edit_file`).
- **Codex** registers all 7 skills via [`.agents/plugins/marketplace.json`](.agents/plugins/marketplace.json) + [`.codex-plugin/plugin.json`](.codex-plugin/plugin.json). *(Codex plugins currently bundle `skills/` without custom `.toml` subagents; use Option 1 `scripts/link.sh` if you also want OS-level `sandbox_mode = "read-only"` via `~/.codex/agents/agent-review.toml`.)*

*(On Claude Code and Antigravity, file-edit tools are disabled at the host layer while shell access remains available for read-only `git diff`/checks, guarded by [`references/reviewer-charter.md`](skills/agent-review/references/reviewer-charter.md) + `git status` before/after verification.)*

```bash
# Claude Code: register marketplace & install plugin
/plugin marketplace add lastxuanain/ainward-skills
/plugin install ainward-skills@ainward-skills

# Antigravity: register the repo root containing plugin.json (symlinks under plugins/ are not discovered)
#   (a) Direct clone into Antigravity's plugins folder:
git clone https://github.com/lastxuanain/ainward-skills.git ~/.gemini/config/plugins/ainward-skills
#   (b) Or reuse an existing clone (e.g. ~/projects/ainward-skills) via ~/.gemini/config/plugins.json:
#       { "entries": [{ "path": "~/projects", "include_only": ["ainward-skills"] }] }

# Codex: register marketplace & install plugin (skills bundle)
codex plugin marketplace add lastxuanain/ainward-skills
codex plugin add ainward-skills@ainward-skills
```

> **Avoid double-loading:** If migrating a host from Option 1 (`link.sh`) to Option 2 (Native Plugin), run `./scripts/link.sh --targets <claude|antigravity|codex> --unlink` so skills and subagents are not discovered twice.

### Option 3: Install Skills Only via `npx skills` (Fastest zero-clone setup)

```bash
# Install all skills globally for your configured agents (omit -g for project-local install)
npx skills add lastxuanain/ainward-skills -g

# Or install specific skills globally (e.g., skip auto-triggered frontend-craft on backend setups)
npx skills add lastxuanain/ainward-skills --skill plan-review --skill agent-review --skill code-sync --skill repo-clean -g

npx skills update   # Pull updates later
```

> **Note on `agent-review` subagents:** `npx skills` installs `skills/*` only (including `skills/agent-review/references/reviewer-charter.md`) and does **not** install host-native read-only subagent adapters. Without them, `agent-review` runs via its fallback path (lazy-loading the charter on demand). For host-enforced read-only subagents, use Option 1 (`scripts/link.sh`, for Claude Code / Codex / OpenCode / Cursor) or Option 2 (Native Plugin, for Claude Code / Antigravity).

---

## Design Philosophy

- **Proposal & Result First (Low Cognitive Load)**: Eliminates multi-round multiple-choice interrogations and boilerplate walls—owning clear-winner trade-offs autonomously, fast-pathing conflict-free work, and pausing only on genuine forks or risks.
- **Codebase-Grounded Evidence**: Backs course corrections, walkthroughs, and bug findings with clickable file-line links; marks unrun checks honestly as `Not verified` instead of fabricating passes.
- **Isolated Verification & Parallel Safety**: Strips implementer confirmation bias via isolated read-only subagents and prevents multi-session bleed via hard scope allowlists and sibling `git worktree` carriers.

---

## Verification & Evaluation

Quality is guarded by three complementary layers:

- **In-Repo Deterministic Gate (`tests/` + CI)**: Zero-dependency Python tests (`python3 -m unittest discover -s tests -v`), `bash -n scripts/link.sh`, and `python3 scripts/sync_agents.py --check` run in GitHub Actions across Ubuntu (`ubuntu-24.04` Python `3.9`; `ubuntu-latest` Python `3.12`, `3.13`) and `macos-latest` (`3.12`), covering `code_sync.py` & `repo_clean.py` Git/marker/TOCTOU/cross-skill safety (post-review drift, unique ignored-file guards inside cache-named source dirs, live `git stash apply --index` recovery replay, and durable pre-remove backup transactions), `scripts/link.sh` skill/subagent sync, Agent Skills spec compliance, prompt description budget, bilingual doc parity, icon constraints, multi-host plugin manifest parity (Claude Code, Antigravity, Codex), public `evals/` schema integrity, and 5-host `agent-review` charter parity—paired with host strict checks (`claude plugin validate . --strict --profile directory`, `agy plugin validate . --strict`).
- **In-Repo Public Golden Evals (`evals/` + `tests/behavioral_smoke.md`)**: Twenty-three self-contained, fixture-scaffolded behavioral redline and paired positive cases under [`evals/`](evals/README.md) covering all 7 skills and runnable locally via `claude plugin eval . --scaffold --allow-tools Bash Write Edit --no-publish` (automatic `--ablation with-without` baseline arm; read-only redline cases deliberately grant `Write`/`Edit` inside the isolated sandbox so stops are genuinely falsifiable, while `both`-arm rubrics stay plugin-agnostic)—testing `plan-review` XY audit, read-only stop, cross-boundary planning and post-edit evidence, `agent-review` anti-bypass `Skill → Agent` routing, lateral P0 regression catching, paired regression and clean reviews with per-scenario evidence, Dispatch Packet context isolation, verbatim `Non-Goals` + anti-shield contract auditing, and paired Round 2 `Fix-Verification` convergence (waiver forwarding, `Pre-existing` non-blocking discipline, and mandatory `P0` escape hatch), `work-report` honest `Not verified` reporting and a single-session handoff from planning through implementation and independent review, `code-sync` zero-edit guard, script-backed diverged-target decision gate, and paired conflict-free autonomous porting, `repo-clean` script-only scan & multi-host config protection, `project-evolution` evidence-grounded premise challenge & zero-seed open-ended structural audit, and `frontend-craft` auto-triggered B2B table guardrails, youthful visual hierarchy/dialog/micro-interaction craft, legacy AntD/ERP dialog modernization, and 1-line localized-tweak restraint—complemented by the manual [tests/behavioral_smoke.md](tests/behavioral_smoke.md) spot-check matrix.
- **External Live-Host Eval Harness (`ainward-skillops`, maintained privately outside this repo)**: Isolated baseline vs. with-skill A/B experiments run across OpenCode, DeepSeek Harness, Claude Code, and Codex to track ITT / per-protocol uplift, natural activation rates, token/latency cost, standalone vs. native subagent delivery, and multi-branch/worktree `git-workflows` compliance before shipping prompt or script changes.

---

## Repository Structure & License

```text
ainward-skills/
├── .agents/plugins/        # Codex plugin marketplace catalog (marketplace.json)
├── .claude-plugin/         # Claude Code plugin & marketplace manifests (plugin.json, marketplace.json)
├── .codex-plugin/          # Codex native plugin manifest (plugin.json)
├── plugin.json             # Antigravity native plugin manifest
├── assets/
│   └── icon.png            # Shared 512x512 plugin icon (Claude Code, Antigravity & Codex)
├── agents/
│   └── agent-review.md     # Antigravity native read-only review subagent (synced from references/reviewer-charter.md)
├── hosts/
│   ├── claude/agents/      # Claude Code read-only review subagent (plugin override & ~/.claude/agents/)
│   ├── codex/agents/       # Codex read-only review subagent TOML (OS read-only sandbox, ~/.codex/agents/)
│   ├── opencode/agents/    # OpenCode read-only review subagent (~/.config/opencode/agents/)
│   └── cursor/agents/      # Cursor read-only review subagent (readonly: true, ~/.cursor/agents/)
├── evals/                  # Public golden behavioral evals for `claude plugin eval` (self-contained Git fixtures)
├── scripts/
│   ├── link.sh             # Multi-agent skill & host-subagent symlink sync, filtering & cleanup
│   └── sync_agents.py      # SSOT generator/checker syncing all 5 host adapters from references/reviewer-charter.md
├── skills/
│   └── <skill-name>/
│       ├── SKILL.md        # Concise core agent instructions
│       ├── references/     # Optional lazy-loaded reference specs (agent-review charter SSOT, frontend-craft design playbook)
│       ├── scripts/        # Optional zero-dep deterministic helper scripts (repo-clean, code-sync)
│       ├── README.md       # English guide + collapsible output example
│       └── README.zh-CN.md # Chinese guide + collapsible output example
├── CHANGELOG.md            # Suite-level release milestones & skill version matrix
└── tests/                  # Automated script, link.sh, plugin/eval/skill-spec lint tests & smoke checklist
```

See [CHANGELOG.md](CHANGELOG.md) for suite milestones. Issues and PRs are welcome at [GitHub Issues](https://github.com/lastxuanain/ainward-skills/issues). Released under the **[MIT License](LICENSE)**.
