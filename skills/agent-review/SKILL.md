---
name: agent-review
description: >-
  Isolated subagent read-only code and 3D call-graph regression review ("fix A,
  break B"). Triggers: /agent-review, "agent review", "independent review",
  "review my changes", "审查一下", "独立审查", "独立代码审查".
license: MIT
metadata:
  author: ainward
  version: "2.7.0"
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

## Main-Session Dispatch & Delivery

### 1. Spawn an Isolated Reviewer Subagent

Always start a **fresh, unforked subagent with no inherited parent conversation
history** (never `fork` or `resume` prior turns—otherwise the reviewer inherits
the author's implementation rationale and confirmation bias). Prefer an agent
type with no file-edit tools so read-only is host-enforced when possible; where
shell reads require write-enabled tooling, enforce read-only via the reviewer
charter ([references/reviewer-charter.md](references/reviewer-charter.md)) plus
`git status` before/after checks.

**Lazy-load charter rule**: pre-registered host adapters below already embed
`references/reviewer-charter.md`—when dispatching them, pass **only** the
Dispatch Packet without reading or copying the charter into the main session.
Read `references/reviewer-charter.md` (next to this `SKILL.md`, i.e.
`<skill-dir>/references/reviewer-charter.md`) **only** when falling back to an
unregistered/generic subagent or single-session review.

- **Antigravity**: if `"agent-review"` is already available as a registered
  subagent (installed via the `ainward-skills` native plugin's
  `agents/agent-review.md`, which grants `[read_file, run_command, manage_task]`
  without `write_file`/`edit_file`), call `invoke_subagent` with
  `TypeName: "agent-review"` (leaving `Workspace` unset / `"inherit"`) and pass
  only the Dispatch Packet. Otherwise (standalone skill install), if
  `"agent-review"` is not yet defined in this conversation, read
  `references/reviewer-charter.md`, call `define_subagent` with
  `Name: "agent-review"`,
  `Description: "Independent read-only full-chain code and regression reviewer"`,
  `EnableWriteTools: true` *(required because `EnableWriteTools: false` strips
  `run_command`, breaking read-only `git diff`/`git status`/`rg`; note this is
  prompt-enforced read-only + the charter's `git status` before/after check)*,
  `EnableSubagentTools: false`, and `SystemPrompt` set to the charter text, then
  call `invoke_subagent` with `Workspace` unset / `"inherit"` so any sibling
  `<Target Workspace>` worktree stays readable via `read_file` and
  `git -C <Target Workspace>`.
- **Claude Code**: spawn a fresh subagent via the `Agent` tool (never `resume`
  an existing session). Prefer the pre-registered
  read-only reviewer subagent—`ainward-skills:agent-review` when installed via
  the plugin (`.claude-plugin/plugin.json` → `hosts/claude/agents/agent-review.md`),
  or `agent-review` when linked into `~/.claude/agents/agent-review.md` (both
  disable `Write`/`Edit`/`NotebookEdit` at the host level)—passing only the
  Dispatch Packet. Otherwise read `references/reviewer-charter.md` and pick, in
  order: a user-defined reviewer agent whose `tools` exclude Edit/Write; the
  built-in read-only `Plan` type; or the general-purpose agent, passing both the
  Dispatch Packet and the charter.
- **Codex**: prefer the pre-registered `agent-review` custom subagent
  (`~/.codex/agents/agent-review.toml`, running under OS-level
  `sandbox_mode = "read-only"`) via `spawn_agent`, explicitly disabling parent
  history inheritance (`fork_turns: "none"` in Multi-Agent V2, or
  `fork_context: false` in V1) and passing only the Dispatch Packet. Otherwise
  read `references/reviewer-charter.md` and call `spawn_agent` with the same
  no-history flag (`fork_turns: "none"` / `fork_context: false`) on a fresh
  read-only subagent (`explorer` or default) with both the Dispatch Packet and
  the charter.
- **OpenCode**: prefer the pre-registered `agent-review` subagent
  (`~/.config/opencode/agents/agent-review.md`, `mode: subagent` with `edit` and
  `task` denied) via `Task`, passing only the Dispatch Packet. Otherwise read
  `references/reviewer-charter.md` and spawn a fresh subagent with both the
  Dispatch Packet and the charter.
- **Cursor**: prefer the pre-registered `agent-review` subagent
  (`~/.cursor/agents/agent-review.md`, `readonly: true`), passing only the
  Dispatch Packet. Otherwise read `references/reviewer-charter.md` and spawn a
  fresh read-only subagent with both the Dispatch Packet and the charter.
- **Other subagent hosts**: prefer any pre-registered read-only `agent-review`
  subagent spawned with **no inherited parent conversation history**, passing
  only the Dispatch Packet; otherwise read `references/reviewer-charter.md` and
  spawn a fresh unforked subagent (selecting a read-only sandbox/toolset when
  available) with both the Dispatch Packet and the charter. If the host exposes
  no subagent spawning in the current mode, use the fallback below.
- **Single-session fallback (no subagent tools)**: prepend
  `> [Single-Session Fallback] Auditing directly from raw diffs and call chains.`
  Read `references/reviewer-charter.md`, discard prior-turn assumptions, and
  execute the charter directly.

### 2. Contamination-Free Dispatch Packet

Pass only objective facts to the subagent—**never the main agent's
implementation steps, summary, rationale, excuses, `"fixed"` claims, or
`"tests pass"` claims**:

1. **Review Mode**:
   - **`Mode: Full Audit`** *(Round 1 default)*: full 3D call-graph and
     business-journey audit across `<Scope>`.
   - **`Mode: Fix-Verification`** *(Round 2 re-review after approved fixes)*:
     targeted convergence re-review—pass **only** these objective inputs (still
     stripping all author fix assurances, excuses, and test claims):
     - **Prior Findings to Verify**: verbatim list of the prior round's
       confirmed blocking findings to check for closure (as open targets, never
       marked fixed);
     - **Fix Diff Scope**: exact files/commits touched by the approved fix
       (for verifying the fix and its direct 3D regression radius without
       re-opening an exploratory full-repo sweep over untouched areas);
     - **User-Approved Waivers / Deferred**: verbatim list of any non-P0
       findings or out-of-scope edge cases the user explicitly waived or
       deferred (`None` if none). Only explicit user-authored decisions
       qualify—never promote author excuses or unconfirmed shortcuts into
       waivers.
2. **Target Workspace**: exact repo/worktree path on disk (defaults to the
   current workspace; all file reads and `git -C <Target Workspace>` run
   against it).
3. **Scope**:
   - In `Mode: Fix-Verification`: anchor scope to `Fix Diff Scope` and
     `Prior Findings to Verify` (plus directly affected callers/callees/peers);
   - Explicit scope: exact paths, commits, or branch ranges supplied by the
     user (verbatim);
   - Session-touched default: if files were created/edited/deleted earlier in
     this conversation, pass `Session-Touched Files: [<paths>]` (audit these
     and their call/peer graph while ignoring unrelated parallel dirty files);
   - Workspace fallback: uncommitted `git status` / `git diff` (grouped
     cohesively to exclude unrelated parallel work; `git show HEAD` if clean).
4. **Approved Acceptance Contract (or Verbatim User Goal) & Language**:
   - If the user confirmed a plan or spec in this session (e.g. from
     `/plan-review`, host plan mode, or an external spec file):
     **quote verbatim** ONLY the user-confirmed acceptance contract—**Confirmed
     Goal**, **Settled Fork Decisions**, explicit **Non-Goals**, and **Agreed
     Verification Commands/Criteria** (as commands to verify, never as pass
     claims; or the user-supplied spec file path). For any later overrides or
     waivers, quote only explicit user-authored messages verbatim. **Never**
     paraphrase or soften constraints, include implementation steps or author
     rationale, or promote unconfirmed coding compromises into overrides. If
     earlier turns were compacted or a field cannot be recovered verbatim, mark
     it `Unconfirmed (compacted/unavailable)` rather than reconstructing it
     from memory.
   - Include confirmed acceptance matrix IDs and expected outcomes verbatim
     as criteria. Exclude execution statuses, findings and author assurances.
     Preserve an explicit request for detailed coverage in the review scope.
   - Otherwise: quote verbatim **only** the user's objective goal, constraints,
     and review scope (`None provided` if unavailable)—strip any author
     rationale, safety assurances, or "tests pass" claims even when embedded
     inside the user's prompt.
   - Always include the requested output language.

### 3. Relay Intact, Convergence & Conditional `P0`/`P1` Fix Gate

- Relay verdicts, `P0`/`P1`/`P2` severities, `Pre-existing` / residual-risk
  notes, `[推测]` tags, and `Not verified` blind spots intact, without
  softening or adding findings. Relay the evidence matrix when supplied. Keep
  the code verdict distinct from business acceptance. Unverified critical
  journeys remain open even on Pass. Recheck affected scenarios and unchanged
  controls after approved fixes.
- If `Pass`, `P2`-only, or `Pre-existing`/residual-risk only (zero active
  `P0`/`P1` blockers): stop cleanly with no question card.
- If active `P0` or `P1` blockers exist: open one `ask_question` card below the
  report:
  - `(Recommended) 一键修复全部 P0/P1 问题并验证`
  - *(Include when multiple blockers exist or non-blocking triage applies)*
    `仅修复确认的核心阻断项，其余显式放行/延后`
  - `连同 P2 建议一并修复`
  - `暂不改代码，我自行处理`
  - When the user chooses selective fixes or explicitly waives/defers specific
    non-P0 items, record the user's verbatim decisions as
    `User-Approved Waivers / Deferred` for any Round 2 `Fix-Verification`
    dispatch and downstream handoff.
- **Two-round convergence & handoff exit**:
  - Apply approved targeted edits inside `<Target Workspace>` in the main
    session (never `<cwd>` when auditing an external or sibling worktree) and
    run fast local checks there.
  - Localized fixes verified by targeted checks need no new subagent. For
    multi-file or architectural fixes after Round 1, dispatch **at most one**
    Round 2 subagent in `Mode: Fix-Verification` (with `Prior Findings to
    Verify`, `Fix Diff Scope`, and verbatim `User-Approved Waivers /
    Deferred`).
  - Once Round 2 confirms the targeted blockers are closed with zero new `P0`
    blockers, **stop re-dispatching full independent reviews** by default: hand
    off remaining unverified live/manual checks or `User-Approved Waivers /
    Deferred` items to targeted acceptance verification and `/work-report`
    (`⚠️ 取舍与假设` / `Not verified`). Re-open independent review beyond Round
    2 only if a new confirmed `P0` surfaces or the user explicitly requests
    another round.
