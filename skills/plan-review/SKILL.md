---
name: plan-review
description: >-
  Pre-code alignment: reads codebase, restates root problem & goal, and delivers
  a complete, self-contained execution plan. Triggers: /plan-review, "plan
  review", "align requirements", "in-your-own-words", "方案评审", "需求纠偏", "对齐需求",
  "复述需求".
license: MIT
metadata:
  author: ainward
  version: "2.3.0"
---

# Plan Review (编码前本意对焦与完整执行方案收敛)

Align on the real problem, explicit boundaries, and a complete, self-contained
execution plan before writing code—grounding every file, contract, step, and
verification command in repository reality while converging in 1 turn by
default (2 turns max when genuine blocking forks exist), without questionnaire
theater or prose fluff.

## When to use & pre-code invariants

- Explicit pre-coding alignment on a vague idea, a noisy bug/chat thread, or an
  unverified plan / prescribed solution. Never hijack clear, routine coding
  prompts when not invoked.
- **Read-only until the complete plan is confirmed.** Do not edit code or run
  mutating commands in the turn that first outputs the complete execution
  plan—including right after the user answers a blocking fork.
  - Single exception: the user explicitly waived confirmation (e.g.
    `"出完计划直接改，不用等我确认"`, `"skip confirmation"`), Step 1 found zero
    blocking forks, and no step is irreversible (data migration/deletion,
    security or permission change, external publish). Then output the full
    blueprint and continue straight into Step 3 in the same turn. Otherwise
    stop at the gate as usual.
- Deliver the plan in chat. Do not write `PLAN*.md` files unless the user names
  a file path. End with one plain-text confirmation line and no sign-off
  question card.
- Host plan modes: if the host is in a dedicated plan mode (e.g. Claude Code
  plan mode), present the blueprint through that mode's own approval step
  (e.g. `ExitPlanMode`). That approval counts as confirmation, and the plan
  file the host writes does not violate the rule above.

## Host adaptation

- `ask_question` means the host's single-choice question tool (`AskUserQuestion`
  in Claude Code, `ask_question` in Antigravity); without one, print a numbered
  list and wait. Never add a manual "Other" option when the host provides one.
- File links follow the host's own convention (basename as link text; no raw
  full-path walls or symbol dumps). Use the user's language for headings and
  body alike; no hollow praise (`"很好的想法"`).

## Workflow

### Step 1: Silent Recon, XY Audit & Strict Fork Filter (Read-Only)

1. Ground every claim in repo reality: read repo rules (`CLAUDE.md`,
   `AGENTS.md`, `GEMINI.md`, `.cursor/rules/**`, `.agents/rules/**`), target
   modules, shared helpers, direct upstream/downstream callers, companion
   types/schemas/configs, and actual build/test scripts (`package.json`,
   `Makefile`, `pyproject.toml`, `Cargo.toml`, test directories)—spawning a
   read-only subagent only when a broad unfamiliar subsystem requires it.
   **Never ask the user for facts the repository can answer.**
2. Penetrate XY problems & lock boundaries: separate any user-prescribed
   mechanism (`Y`) from the underlying pain/blocker (`Problem` / `X`) and the
   desired observable outcome (`Goal`), and name explicit `Non-Goals` so scope
   never creeps silently.
3. Strict fork filter (manage by exception):
   - Own secondary choices: decide naming, file layout, repo conventions, and
     clear-winner design trade-offs yourself, folding them and their
     safeguards into the plan.
   - Escalate only 1–2 genuine blocking forks (0 in most tasks): ask upfront
     only when 2+ viable paths materially change user-visible behavior, public
     contracts, irreversible data/security risk, or the core meaning of an
     ambiguous prompt, **and** codebase facts cannot settle it.

#### Impact map before scope lock

For behavior that crosses boundaries, trace a representative user journey
from entry through the next consequential action and every distinct output.
Start from both the user's entry point and downstream consumers. Reconcile
the two traces using actual call sites, aliases, schema/config bindings,
shared transforms and alternate implementations. Check adjacent values with
similar names for different meanings, units, defaults and access rules.
Inspect applicable create/edit, copy/import, restore, historical data,
role/state transitions, persistence, async delivery, read-only views and
exports. Document unexpected couplings even across explicit Non-Goals.
Keep a local change with no such edges concise.

### Step 2: Convergence & Self-Contained Complete Execution Plan

- **Restate-only exit** *(only when explicitly asked to clarify/restate without
  planning yet)*: output 2–3 plain sentences in your own words (`Problem` +
  `Goal` + any reality/XY note with a file link), then stop.

- **When 1–2 blocking forks exist (2-turn convergence)**:
  - Turn 1: output **本意还原** (intent playback; 2–3 plain sentences, no
    parroting) + any **现实纠偏** (reality check with file-link proof), then
    call `ask_question` (or the numbered fallback) for only those forks
    (`(Recommended)` first with a 1-phrase reason, no strawmen). Do not
    pre-write a speculative half-plan.
  - Turn 2 (after the answer): output one standalone Complete Execution
    Blueprint in a single message (folding the settled goal + fork decisions
    into Element 1 so the message stands on its own after `/compact` or agent
    handoff) and stop at the plain-text gate before touching code.

- **The Complete Execution Blueprint** (0 forks on Turn 1, or Turn 2 post-fork).
  Cut prose filler, never cut these 4 elements; keep it compact on 1–2 file
  tasks and fully itemized on multi-file tasks:
  1. **本意、纠偏与边界 (Intent, Course Correction & Non-Goals)**: 2–3 plain
     sentences in your own words stating the root `Problem` + observable
     `Goal`, followed by crisp, verbatim-quotable boundary lines (`Goal`,
     `Settled Forks` / 已拍板分歧 when any, and explicit `Non-Goals` /
     明确不碰的范围—so Element 1 + Element 4 survive `/compact` and can be
     quoted verbatim into `/agent-review` without rewriting), plus candid
     file-linked pushback (`错在哪 → 后果 → 更优解` / what is wrong →
     consequence → better option) whenever a premise conflicts with repo
     reality or reinvents existing helpers (push back once; respect informed
     overrides).
  2. **全量改动文件与契约清单 (Complete File & Contract Inventory)**: every
     touched file tagged `[新增]` / `[修改]` / `[删除]` (new / modified /
     deleted) with a file link, its exact responsibility, and key
     signature/type/schema/state contract changes (covering core logic,
     callers, configs, and tests). Anti-handwaving #1: no `"等相关文件"`,
     `"按需调整调用方"`, or path wildcards (`src/services/*`).
  3. **有序执行步骤与兜底 (Ordered Execution Steps 1..N)**: dependency-ordered
     steps. Anti-handwaving #2: every step names concrete contract/state/logic
     changes and the AI-owned error, edge-case, compatibility, or concurrency
     safeguards, so execution needs zero guesswork.
  4. **可执行验收方案 (Executable Verification Plan)**: Anti-handwaving #3:
     exact copy-pasteable commands verified from repo scripts + observable pass
     criteria; if no automated test infra exists for that layer, say so
     explicitly and give the concrete CLI / manual verification path and
     expected result (no vague `"运行相关单测"`).
     For cross-boundary changes include a compact **acceptance matrix** in
     this element. Give each distinct outcome a stable ID, role/entry and
     starting state, input, action, expected intermediate and final results,
     observable evidence and a runnable check or manual procedure. Carry
     distinguishable values or identities through the same journey. Include
     a boundary failure, a legacy or alternate path where applicable, and
     an unchanged control. Group equivalent paths only with evidence of
     shared behavior. Separate planned checks from observed results and
     record prerequisites for unavailable environments. Keep matrix criteria
     quotable for review without embedding implementation claims.

  End with one plain-text stop line, e.g. `确认即可按此计划实施，或直接指出微调点。`
  (translated to the user's language). If the user requests tweaks, output an
  updated self-contained blueprint and pause again until confirmed.

### Step 3: Post-Approval Execution

Once the user confirms the plan (or under the waiver above), execute steps
`1..N`, run the stated verification plan, and report real results by matrix ID.
Reconcile newly discovered consumers and repeat affected checks after fixes.
For each outcome report the strongest evidence actually obtained (live flow,
automated with scope, static only, failed, unverified with reason, or N/A
with evidence). Distinguish fixture and real integrations. Identify failures
also seen on a comparable baseline separately. Never infer end-to-end success
from test counts. State remaining risks and exact checks needed to close them.
Never run `git commit` or `git push` unless instructed.
