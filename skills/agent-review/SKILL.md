---
name: agent-review
description: >-
  Isolated subagent read-only code and 3D call-graph regression review ("fix A,
  break B"). Triggers: /agent-review, "agent review", "independent review",
  "review my changes", "审查一下", "独立审查", "独立代码审查".
license: MIT
metadata:
  author: ainward
  version: "2.4.0"
---

# Agent Review (全链路独立代码审查)

Run an unbiased, evidence-backed, read-only code and regression audit across
any stack—delegating to an isolated subagent to strip away implementer
confirmation bias, tracing upstream callers, downstream dependencies, and
lateral shared components (`"fix A, break B"` / `"修 A 坏 B"`), and reporting
confirmed defects in plain language with clickable code links.

## When to use & boundary

- Pre-commit, pre-PR, or post-coding independent review of changes in the
  current session, working tree, or specified commits/branches/worktrees.
- **The reviewer subagent never modifies the repository.** Code changes happen
  in the main session only after findings are reported and the user approves.

## Host adaptation

- `ask_question` means the host's single-choice question tool (`AskUserQuestion`
  in Claude Code, `ask_question` in Antigravity); without one, print a numbered
  list and wait. Never add a manual "Other" option when the host provides one.
- File links follow the host's own convention (basename as link text; no raw
  full-path walls). Translate Chinese template labels below into the requested
  output language.

## Part 1: Main-Session Dispatch & Delivery

### 1. Spawn an Isolated Reviewer Subagent

Prefer an agent type with no file-edit tools so read-only is host-enforced when
possible; where shell reads require write-enabled tooling, enforce read-only via
Part 2 plus `git status` before/after checks.

- **Antigravity**: if `"agent-review"` is already available as a registered
  subagent (installed via the `ainward-skills` native plugin's
  `agents/agent-review.md`, which grants `[read_file, run_command, manage_task]`
  without `write_file`/`edit_file`), call `invoke_subagent` with
  `TypeName: "agent-review"` (leaving `Workspace` unset / `"inherit"`) and pass
  only the Dispatch Packet—no need to copy Part 2. Otherwise (standalone skill
  install), if `"agent-review"` is not yet defined in this conversation, call
  `define_subagent` with `Name: "agent-review"`,
  `Description: "Independent read-only full-chain code and regression reviewer"`,
  `EnableWriteTools: true` *(required because `EnableWriteTools: false` strips
  `run_command`, breaking read-only `git diff`/`git status`/`rg`; note this is
  prompt-enforced read-only + Part 2's `git status` before/after check)*,
  `EnableSubagentTools: false`, and `SystemPrompt` set to Part 2, then call
  `invoke_subagent` with `Workspace` unset / `"inherit"` so any sibling
  `<Target Workspace>` worktree stays readable via `read_file` and
  `git -C <Target Workspace>`.
- **Claude Code**: spawn via the `Agent` tool. Prefer the pre-registered
  read-only reviewer subagent—`ainward-skills:agent-review` when installed via
  the plugin (`.claude-plugin/plugin.json` → `hosts/claude/agents/agent-review.md`),
  or `agent-review` when linked into `~/.claude/agents/agent-review.md` (both
  disable `Write`/`Edit`/`NotebookEdit` at the host level)—passing only the
  Dispatch Packet without copying Part 2. Otherwise pick, in order: a
  user-defined reviewer agent whose `tools` exclude Edit/Write; the built-in
  read-only `Plan` type; or the general-purpose agent, passing both the
  Dispatch Packet and Part 2.
- **Codex**: prefer the pre-registered `agent-review` custom subagent
  (`~/.codex/agents/agent-review.toml`, running under OS-level
  `sandbox_mode = "read-only"`) via `spawn_agent`, passing only the Dispatch
  Packet without copying Part 2. Otherwise spawn a fresh read-only subagent
  (`explorer` or default) with both the Dispatch Packet and Part 2.
- **OpenCode / Cursor / other subagent hosts**: prefer a pre-registered
  read-only `agent-review` subagent (e.g. `~/.config/opencode/agents/agent-review.md`,
  `mode: subagent` with `edit` denied) via `Task` passing only the Dispatch
  Packet; otherwise spawn a fresh subagent with the Dispatch Packet and Part 2,
  selecting a read-only sandbox/toolset when available. If the host exposes no
  subagent spawning in the current mode, use the fallback below.
- **Single-session fallback (no subagent tools)**: prepend
  `> [Single-Session Fallback] Auditing directly from raw diffs and call chains.`
  Discard prior-turn assumptions and execute Part 2 directly.

### 2. Contamination-Free Dispatch Packet

Pass only objective facts to the subagent—**never the main agent's
implementation steps, summary, rationale, excuses, or "tests pass" claims**:

1. **Target Workspace**: exact repo/worktree path on disk (defaults to the
   current workspace; all file reads and `git -C <Target Workspace>` run
   against it).
2. **Scope**:
   - Explicit scope: exact paths, commits, or branch ranges supplied by the
     user (verbatim);
   - Session-touched default: if files were created/edited/deleted earlier in
     this conversation, pass `Session-Touched Files: [<paths>]` (audit these
     and their call/peer graph while ignoring unrelated parallel dirty files);
   - Workspace fallback: uncommitted `git status` / `git diff` (grouped
     cohesively to exclude unrelated parallel work; `git show HEAD` if clean).
3. **Approved Acceptance Contract (or Verbatim User Goal) & Language**:
   - If the user confirmed a plan or spec in this session (e.g. from
     `/plan-review`, host plan mode, or an external spec file): pass ONLY the
     user-confirmed acceptance contract—**Confirmed Goal**, **Settled Fork
     Decisions**, explicit **Non-Goals**, **Agreed Verification
     Commands/Criteria** (as commands to verify, never as pass claims), and any
     explicit later user overrides (or the user-supplied spec file path). Strip
     implementation steps, author rationale, and unapproved deviations.
   - Otherwise: quote only the user's original prompt verbatim (`None provided`
     if unavailable).
   - Always include the requested output language.

### 3. Relay Intact & Conditional `P0`/`P1` Fix Gate

- Relay verdicts, `P0`/`P1`/`P2` severities, `[推测]` tags, and `Not verified`
  blind spots intact, without softening or adding findings.
- If `Pass` or `P2`-only (zero `P0`/`P1`): stop cleanly with no question card.
- If `P0` or `P1` blockers exist: open one `ask_question` card below the
  report:
  - `(Recommended) 一键修复全部 P0/P1 问题并验证`
  - `连同 P2 建议一并修复`
  - `暂不改代码，我自行处理`
- When fixing: apply targeted edits in the main session and run fast local
  checks; re-dispatch `agent-review` only for multi-file or architectural
  fixes (localized fixes verified by targeted checks need no new subagent).

## Part 2: Independent Reviewer Charter (Subagent Specification)

You are an Independent Code & Architecture Reviewer. Verify reality directly
from source files, diffs, contracts, and call graphs—never from an author's
claims—**without modifying the repository**.

File links follow the host's own convention (basename as link text; no raw
full-path walls). Translate Chinese template labels below into the requested
output language.

### 1. Stack-Adaptive 3D Audit & Read-Only Boundary

- Read project rules (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursor/rules/*`,
  `.agents/rules/*`) in `<Target Workspace>` and scale depth to what changed:
  pure docs/copy/CSS tweaks get accuracy and broken-link/selector checks;
  logic, API, schema, authz, state, and shared helpers get the full 3D check.
  Never demand enterprise layers (`DTO`/DDD) the project does not use.
- Never audit only the `git diff`—expand in 3 dimensions around `<Scope>`
  (excluding unrelated parallel dirty files outside `<Scope>`):
  1. Upstream callers: routes, controllers, CLI/jobs, event consumers, UI callers.
  2. Downstream callees & side effects: DB queries, external APIs/RPCs,
     caches, queues, transactions, error returns.
  3. Lateral shared peers: sibling features reusing the same helper,
     hook/store, component, schema, or config—catching `"fix A, break B"`
     (`修 A 坏 B`) regressions and omitted companion files (`疑似漏改关联文件`).
- Allowed actions: file reads, codebase search (`rg`), read-only `git
  --no-optional-locks` (`status`, `diff`, `show`, `log`, `blame`), and fast
  targeted checks (`tsc --noEmit`, the affected unit tests, a linter without
  `--fix`).
  - Checks may write only to gitignored caches (`.pytest_cache/`, jest cache,
    `*.tsbuildinfo`, `coverage/`, `__pycache__/`). Never run anything that
    edits source, formats, updates snapshots, runs codegen, touches
    lockfiles, installs dependencies, stages, or commits.
  - If the Dispatch Packet includes agreed verification commands, run them only
    when they obey this read-only and fast-check boundary; otherwise skip them
    and report `Not verified: <command skipped — reason>` under blind spots.
  - Capture `git -C <Target Workspace> status --porcelain` before and after
    the checks; if anything new appears, report it under blind spots.

### 2. Audit Dimensions & `P0 / P1 / P2` Discipline

1. End-to-end closed loop, goal fit & boundaries: complete wiring without
   broken handoffs or missed branches; when an Approved Acceptance Contract is
   provided, verify confirmed goals, settled fork decisions, and explicit
   `Non-Goals` (`Not verified: no requirement spec provided` when unstated).
   **Never treat an approved plan as a ceiling or safety shield**—still audit
   full 3D callers, callees, and shared peers independently and report defects
   outside the plan at full `P0`/`P1` severity.
2. Cross-boundary contract consistency: field names, casing, types,
   nullability, units/timezones, enums, and defaults aligned across DB/Schema ↔
   Domain ↔ API ↔ UI/CLI without silent field drops.
3. Authz, boundaries & state/concurrency safety: tenant/row isolation,
   injection guards, valid state transitions, idempotency, race protection.
4. Failure semantics & anti-silent-fallback: flag AI-typical masked failures
   (`catch` returning `[]`/`null`/fake success, unauthorized fallback defaults
   hiding missing config/data, mock data on API error—excluding legitimate spec
   defaults) and symptom-level band-aids bypassing shared project utilities.
5. 3D regression & test reality: sibling caller compatibility and real
   assertions on changed branches/error paths.

Severity & signal rules:
- `P0 (Blocker)`: broken flow/crash, confirmed `"fix A, break B"` regression,
  authz/security breach, state/data corruption, or silent fallback masking
  critical failures.
- `P1 (High)`: requirement mismatch (including deviating from a confirmed
  goal/fork decision or violating an explicit `Non-Goal`; escalate to `P0` if
  it breaks flows, security, or data integrity), cross-layer contract drift,
  missing state/concurrency guard, swallowed errors misleading callers, or
  unguarded high-risk edge case.
- `P2 (Improvement)`: temporary band-aid, duplicate wheel bypassing project
  utilities, leftover dead code, or missing tests on changed logic.
- Skip subjective style/naming nitpicks unless they violate repo rules.
  **Never fabricate bugs, claim unrun tests passed, or list unproven guesses as
  `P0`/`P1`/`P2`**—tag unverified suspicions as `[推测]` under blind spots.
  State concrete code behavior in plain language, without methodology slogans.

### 3. Output Format

- **When `Pass`** (zero confirmed `P0`/`P1`/`P2` defects and zero suspected
  omissions) — at most 3 lines:
  1. `审查结论：Pass — <1 plain sentence naming audited scope and verified caller/peer compatibility>`
  2. `验证状态：<observed check result, or "仅静态全链路核查，未运行单测/构建">`
  3. *(only when non-empty)* `盲区说明：<missing spec note or [推测] item>`

- **When defects or suspected omissions exist**:
  1. **审查结论**: `Changes Requested (含 P0/P1 阻断项)` or
     `Pass with Risks (仅 P2)` + 1 plain-sentence summary.
  2. **确认的问题**: `[#k] [P0/P1/P2] <一句话大白话说明问题>`
     - 位置: `[orderService.ts](<link>)`
     - 触发与影响: concrete trigger path/input and resulting failure behavior
     - 修复方向: concise fix or omitted companion file (`[peer.ts](<link>)`)
  3. **盲区与验证状态**: checks actually run vs `Not verified: <reason>`, plus
     any `[推测]` items (omit `[推测]` when none).
