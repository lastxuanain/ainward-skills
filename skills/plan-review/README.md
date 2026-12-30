# plan-review (Pre-Code Alignment & Self-Contained Execution Blueprint)

English | [简体中文](README.zh-CN.md)

> **Proposal-first, self-contained** pre-code alignment: inspects source modules, 3D callers, schemas, and real build/test scripts read-only first, plays back the **root problem and goal in 2–3 plain sentences** (penetrating XY drift and locking `Non-Goals`), and **converges in 1 turn by default** (`2` turns max on genuine forks) on a **complete 4-element execution blueprint** in chat—staying 100% read-only until explicitly confirmed.

Trace distinct user journeys and downstream outputs before scoping. For cross-boundary work, plan observable acceptance checks and report actual evidence by scenario.

## The Problem

- **False alignment & XY drift**: Agents parrot surface prompts back to you or implement prescribed mechanism `Y` while missing root problem `X` and scope boundaries;
- **Interrogation fatigue vs. hand-wavy half-plans**: Traditional flows either trap you in 4–5 rounds of padded questions or emit vague sketches (`"update related callers and run unit tests"`) that miss companion files and break across `/compact`;
- **Premature coding**: Jumping straight into file edits right after a fork answer or `"align then fix"` prompt before you ever see and approve the full execution plan.

## Quick Trigger

Explicitly invoked (never hijacking clear routine coding prompts):

- `/plan-review` or natural language: `"plan review"`, `"align requirements"`, `"in-your-own-words"`, `"方案评审"`, `"需求纠偏"`, `"对齐需求"`, `"复述需求"`
- **Restate-only**: say `"restate in your own words first, no plan yet"` to get the 2–3 sentence intent playback + reality check and stop cleanly.

## How It Works

```mermaid
flowchart LR
    A["1. Read-Only 3D Recon + Build/Test Script Check + Fork Filter"] --> B{"Any true 50/50 blocking fork?"}
    B -- "Restate-only" --> G["2-3 Plain Lines Intent Playback (Stop)"]
    B -- "0 Forks (Default 1 Turn)" --> C["Single Message: Self-Contained 4-Element Execution Blueprint"]
    B -- "1-2 Root Forks" --> D["Turn 1: Own-Words Intent + Single Question Card on Root Fork"]
    D --> C
    C --> E["1-Line Plain-Text Gate -> Execute Steps 1..N & Verify Once Confirmed"]
```

- **4-Element Blueprint + 3 Anti-Handwaving Guarantees** (cuts conversational filler while keeping full engineering rigor; Turn 2 folds settled fork decisions into one standalone message that survives `/compact` or agent handoff):
  1. **Intent, Course Correction & Non-Goals**: 2–3 plain sentences stating `Problem + Goal`, crisp verbatim-quotable `Goal` / settled forks / `Non-Goals` lines (so Element 1 + Element 4 survive `/compact` and hand off verbatim into `/agent-review`), and candid `[file.ts](file:///...#L...)` pushback (`what is wrong → consequence → better alternative`) against architectural conflicts;
  2. **Complete File & Contract Inventory**: Every touched file tagged `[新增]`/`[修改]`/`[删除]` with clickable `[file.ts](file:///...#L...)` links and signature/type/schema/state contract changes (**bans `"etc. / update callers as needed / path/*"`**);
  3. **Ordered Execution Steps `1..N`**: Dependency-ordered steps with concrete logic changes and AI-owned error, edge-case, compatibility, and concurrency safeguards (**zero execution-time guesswork**);
  4. **Executable Verification Plan**: Exact copy-pasteable commands grounded in repo scripts + pass criteria, or explicit CLI/manual steps when no test harness exists (**bans vague `"run relevant tests"`**).
- **Hard Pre-Code Stop**: Never edits code in the turn that first emits the complete plan, never drops unsolicited `PLAN*.md` files to disk, and stops with 1 plain-text line (`zero` sign-off popups). The only exception is an explicit "skip confirmation" waiver with zero blocking forks and no irreversible step; inside a host plan mode (e.g. Claude Code), the host's own plan approval counts as confirmation.

## Example Output

<details>
<summary><strong>Preview real output</strong> — 1-turn self-contained blueprint with XY course correction</summary>

```markdown
**1. Intent, Course Correction & Non-Goals**
Exporting >10k invoices hits the 30s gateway timeout; the goal is non-blocking async CSV export with status polling and download without changing SQL query semantics.
- Reality check: adding Redis/BullMQ is unnecessary — `jobs.ts:18-45` already runs a Postgres-backed `enqueueJob()` worker used by billing reports → reuse `enqueueJob()` to avoid a new runtime dependency.
- Non-Goals: no changes to PDF exports or invoice filter syntax.

**2. Complete File & Contract Inventory**
- [修改] `exportRoutes.ts:24-61` — `POST /exports` returns `202 { jobId }`; add tenant-scoped `GET /exports/:jobId`.
- [新增] `invoiceExportJob.ts` — writes CSV to object storage and updates `export_jobs.status` (`pending | ready | failed`).
- [修改] `exportRoutes.test.ts:12-88` — add `202` enqueue, cross-tenant `404`, and worker failure assertions.

**3. Ordered Execution Steps & Safeguards**
1. Create `invoiceExportJob.ts` keyed by `(tenantId, requestHash)` for idempotency; record failure reason explicitly on error (no silent fallback).
2. Update `exportRoutes.ts` to call `enqueueJob("invoice_export", ...)` and enforce tenant ownership on `GET /exports/:jobId`.
3. Extend `exportRoutes.test.ts` with happy-path, cross-tenant isolation, and failed-job coverage.

**4. Executable Verification Plan**
- `pnpm test exportRoutes.test.ts` — all 5 tests pass.
- `pnpm tsc --noEmit` — zero TypeScript errors.

Confirm to execute steps 1–3 as planned, or point out any tweaks.
```

</details>

## Installation

```bash
# Option 1 (Recommended): clone + symlink via scripts/link.sh
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills plan-review

# Option 3 (Zero-clone skills only): install globally via npx skills
npx skills add lastxuanain/ainward-skills --skill plan-review -g
```

For **Option 2 (Native Plugin)** across Claude Code, Antigravity, and Codex, see the [root README](../../README.md#quick-start--installation).

## Inspiration & Attribution

Authored originally for `ainward-skills` under the MIT License:
- Plain-language intent playback and exception-driven autonomy draw conceptual inspiration from Lauren Tan (`@poteto`)'s `in-your-own-words` skill and engineering principles in [`cursor/plugins` (`pstack`)](https://github.com/cursor/plugins/tree/main/pstack) (MIT License);
- Codebase-facts-first discipline and pre-code read-only boundaries draw inspiration from Matt Pocock's [`mattpocock/skills`](https://github.com/mattpocock/skills) (MIT License), paired with a self-contained 4-element execution blueprint.
