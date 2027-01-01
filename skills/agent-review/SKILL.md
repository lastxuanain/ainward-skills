---
name: agent-review
description: >-
  Isolated subagent read-only code and 3D call-graph regression review ("fix A,
  break B"). Triggers: /agent-review, "agent review", "independent review",
  "review my changes", "审查一下", "独立审查", "独立代码审查".
license: MIT
metadata:
  author: ainward
  version: "2.8.0"
  cross-repo-compatibility: git and python3 (3.9+, standard library only)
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
- **The reviewer subagent never modifies the repository.** The main session
  reports findings before making any edits and respects the user's existing
  repair authorization.

## Host adaptation

- `ask_question` means the host's single-choice question tool (`AskUserQuestion`
  in Claude Code, `ask_question` in Antigravity); without one, print a numbered
  list and wait. Never add a manual "Other" option when the host provides one.
- File links follow the host's own convention (basename as link text; no raw
  full-path walls). Translate Chinese template labels below into the requested
  output language.

## Main-Session Dispatch & Delivery

### 1. Prepare the scope and spawn an isolated reviewer

When the change or its required consumers span independent Git repositories,
first follow [Cross-repository review](references/cross-repo.md). Use one
joint review per round. Modules or linked worktrees alone do not trigger it.
Keep the normal single-workspace path lightweight.

Always start a **fresh, unforked subagent with no inherited parent conversation
history** (never `fork` or `resume` prior turns—otherwise the reviewer inherits
the author's implementation rationale and confirmation bias). Prefer an agent
type with no file-edit tools so read-only is host-enforced when possible; where
shell reads require write-enabled tooling, enforce read-only via the reviewer
charter ([references/reviewer-charter.md](references/reviewer-charter.md)) plus
`git status` before/after checks.

Record failed launches separately. If a reviewer demonstrably never started
the audit, use the host fallback for that same round. Count any reviewer
that began inspecting the target, even if interrupted. Never replace a
pending reviewer or silently repeat a partial audit. Report coverage gaps
if no fallback can run.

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
     - **Prior Findings to Verify**: verbatim blocking findings with stable
       IDs and affected acceptance IDs, as open targets. List explicitly
       deferred items separately, never as verified fixes.
     - **Fix Diff Scope**: exact files/commits touched by the approved fix
       (for verifying the fix and its direct 3D regression radius without
       re-opening an exploratory full-repo sweep over untouched areas);
     - **User-Approved Waivers / Deferred**: verbatim list of any non-P0
       findings or out-of-scope edge cases the user explicitly waived or
       deferred (`None` if none). Only explicit user-authored decisions
       qualify—never promote author excuses or unconfirmed shortcuts into
       waivers.
2. **Target Workspace**: exact repo/worktree path on disk (defaults to the
   current workspace). For a joint review supply the **Repository Matrix**
   instead, with one named target per root, pinned revisions, dependency
   edges, and affected checks. Scope all reads and `git -C` calls to the
   corresponding target. Keep inaccessible targets visible.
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
     as criteria. Exclude execution statuses, author assurances and findings
     outside the explicit prior targets.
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
- Track each finding in the conversation by stable ID, trigger, affected
  repos and criteria, severity, disposition, failed attempts and latest
  revision-specific evidence. Keep user/reviewer IDs. Reuse the ID for the
  same failure across rounds and repos. Give a distinct defect a fresh ID.
  Never infer closure from silence, a changed line number or an expired check.
- With no active blockers, stop without a question card. Report `P2` and
  residual risks. For a report-only request, stop after reporting even when
  blocked. Apply only approved fixes. If a decision is still needed on active
  `P0`/`P1` items, open one `ask_question` card below the report:
  - `(Recommended) 一键修复全部 P0/P1 问题并验证`
  - *(Include when multiple blockers exist or non-blocking triage applies)*
    `仅修复确认的核心阻断项，其余显式放行/延后`
  - `连同 P2 建议一并修复`
  - `暂不改代码，我自行处理`
  - When the user chooses selective fixes or explicitly waives/defers specific
    non-P0 items, record the user's verbatim decisions as
    `User-Approved Waivers / Deferred` for any Round 2 `Fix-Verification`
    dispatch and downstream handoff.

### 4. Two-round convergence and handoff

1. The main session makes approved edits inside `<Target Workspace>` for
   each affected repo. Verify the original trigger, affected consumers and
   unchanged controls there. A verified single-file local fix needs no new
   reviewer unless it changes architecture or a cross-repo contract.
   After multi-file, architectural or cross-repo fixes to Round 1 findings,
   dispatch at most one fresh Round 2 in `Mode: Fix-Verification` for the
   affected paths together. Skip it if the user asked to stop.
2. End routine independent dispatch after Round 2. Only a **new confirmed
   P0** or an explicit user request permits another independent round.
   A persistent P0 is the same finding. Never restart Round 1 per repo,
   per fix, or because a reviewer returned `Changes Requested`.
3. Keep **any open or newly confirmed P0/P1** blocking, including a P1
   introduced by the fix. Report `Changes Requested`. For authorized work,
   repair and verify those IDs in the main session with targeted checks.
   Obtain a decision only for work outside the existing approval. Keep the
   independent verdict and subsequent local verification distinct.
4. Count one failed attempt per distinct repair followed by evidence of the
   same failure, including a failed Round 1 repair observed in Round 2.
   The initial finding counts as zero attempts. Repeated checks of the
   same repair count once. After **two consecutive failed attempts** on
   an ID, stop automatic retries and re-dispatch for
   that ID. Report both attempts, evidence, impact and the next decision.
   Do not reset the count on handoff, split a finding or ask the same fix
   question again. If evidence or history is missing, pause that item as
   unverified without inventing an attempt or assuming success.
5. Close an ID only on current evidence. Record an explicit non-P0 waiver
   or deferral separately. Successful convergence requires zero active
   P0/P1 (old and new) and a disposition for every prior blocker. Carry
   open blockers, deferrals and unverified checks with reasons and next
   steps into targeted acceptance and `/work-report`. Distinguish the end
   of independent review, defect closure and business acceptance.
