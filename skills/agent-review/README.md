# agent-review (Independent Full-Chain Code Review)

English | [简体中文](README.zh-CN.md)

> **Isolated read-only subagent** code and 3D call-graph regression review (`v2.7.0`): strips away implementer confirmation bias, traces upstream callers, downstream side effects, and lateral shared peers (`"fix A, break B"` + omitted companion files), exits in **at most 3 crisp lines on `Pass`**, and provides clickable `[file.ts](file:///...#L...)` evidence plus a 1-click fix gate and two-round convergence protocol when `P0`/`P1` blockers appear. Ships SSOT-synced host-native read-only subagent adapters generated from [`references/reviewer-charter.md`](references/reviewer-charter.md) for Antigravity ([`../../agents/agent-review.md`](../../agents/agent-review.md)), Claude Code ([`../../hosts/claude/agents/agent-review.md`](../../hosts/claude/agents/agent-review.md)), Codex ([`../../hosts/codex/agents/agent-review.toml`](../../hosts/codex/agents/agent-review.toml), OS-level `read-only` sandbox), OpenCode ([`../../hosts/opencode/agents/agent-review.md`](../../hosts/opencode/agents/agent-review.md)), and Cursor ([`../../hosts/cursor/agents/agent-review.md`](../../hosts/cursor/agents/agent-review.md), `readonly: true`).

Review implementation, user journeys and adjacent regressions independently. Detailed acceptance requests include an evidence matrix even on a clean code verdict. Multi-round fixes converge cleanly via **Round 1 `Mode: Full Audit` → at most one Round 2 `Mode: Fix-Verification` (with mandatory `P0` escape hatch and verbatim `User-Approved Waivers / Deferred`) → targeted acceptance & `/work-report` residual-risk handoff**, keeping unrelated `Pre-existing` issues and unrequested low-probability edge hardenings out of the `P1` blocking gate.

## The Problem

- **Confirmation bias & diff tunnel vision**: Self-reviewing `git diff` in the authoring session misses cross-layer field drift, silent `catch` fallbacks returning `[]`, and broken sibling callers reusing shared helpers;
- **Audit-wall fatigue**: Printing bloated multi-section compatible-file inventories and methodology jargon even when zero defects exist;
- **Dead-end blocker reports**: Listing `P0`/`P1` bugs without a clean 1-step path to fix and verify them.

## Quick Trigger

Run before committing, opening a PR, or shipping non-trivial changes:

- `/agent-review` or natural language: `"agent review"`, `"independent review"`, `"review my changes"`, `"审查一下"`, `"独立审查"`, `"独立代码审查"`
- Scoped review: `/agent-review src/order/ focus on authz and state guards`, `/agent-review HEAD~1`

## How It Works

```mermaid
flowchart LR
    A["1. Trigger /agent-review (Strip Author Rationale)"] --> B["2. Spawn Isolated Read-Only Subagent (Stack-Adaptive Depth)"]
    B --> C["3D Graph Expansion (Upstream + Downstream + Lateral) & 5-Dimension Audit"]
    C --> D{"Any P0/P1 blockers?"}
    D -- "Pass / P2 only" --> E["<=3-Line Verdict / P2 List (Zero-Popup Stop)"]
    D -- "P0/P1 found" --> F["Single Action Card: Fix P0/P1 & Verify / Include P2 / Keep As-Is"]
```

- **Contamination-free 3D audit, no-history context isolation, verbatim acceptance contract & read-only sandbox fallback**: Keeps `SKILL.md` focused purely on dispatch while isolating the reviewer persona in [`references/reviewer-charter.md`](references/reviewer-charter.md) (lazy-loaded only on fallback paths), and explicitly requires spawning a fresh, unforked subagent with zero inherited parent history (including Codex `spawn_agent` with `fork_turns: "none"` / `fork_context: false`). Passes only objective scope and—when an approved plan/spec exists (e.g. from `/plan-review`, host plan mode, or an external spec file)—quotes verbatim ONLY the user-confirmed acceptance contract (`Goal`, settled fork decisions, explicit `Non-Goals`, and agreed verification commands/criteria, marking compacted/unrecoverable fields `Unconfirmed (compacted/unavailable)` rather than paraphrasing or including implementation steps/rationale; and stripping author rationale, safety assurances, or `"tests pass"` claims even when embedded inside the user's prompt). Treats the plan as a requirement floor rather than a safety ceiling (flagging `Non-Goal` violations as `P1` while still auditing 3D callers/callees/peers independently), skips mutating commands, and degrades cleanly to `Not verified: <command> — read-only sandbox blocked temp/cache writes` if an OS-level read-only sandbox (e.g. Codex `sandbox_mode = "read-only"`) blocks temp/cache writes.
- **High-signal delivery**: Clean `Pass` finishes in at most 3 lines with zero popups; confirmed `P0/P1/P2` defects include clickable `[file.ts](file:///...#L...)` links, concrete failure triggers, and fix directions while separating `[推测]` suspicions and unrun checks honestly.
- **Two-round convergence & selective fix gate**: Opens a single fix card only when active `P0`/`P1` blockers exist (unrelated `Pre-existing` issues and unrequested low-probability edge hardenings stay non-blocking), supports fixing core blockers while explicitly deferring the rest as verbatim `User-Approved Waivers / Deferred`, verifies localized fixes directly, caps multi-file re-reviews at one `Mode: Fix-Verification` round (keeping a mandatory `P0` escape hatch), and hands off remaining manual checks or deferred risks to targeted acceptance and `/work-report`.

## Example Output

<details>
<summary><strong>Preview real output</strong> — 3-line <code>Pass</code> vs. confirmed <code>P0/P1</code> regression report</summary>

**Clean `Pass` (zero popups, ≤3 lines):**
```markdown
Verdict: Pass — audited `discount.ts` and verified all 3 upstream checkout/invoice callers plus shared currency rounding helpers remain compatible.
Verification: Ran `pnpm test pricing` (18 passed) and `pnpm tsc --noEmit`.
Blind spots: Not verified: no product spec provided for stacked promo-code precedence.
```

**Defect detected (`Changes Requested` + single fix card):**
```markdown
**Verdict**: Changes Requested (contains P0/P1 blockers) — `parseAmount()` now throws on empty string, breaking the batch CSV importer that reuses it.

**Confirmed Issues**
[#1] [P0] Shared helper change breaks sibling CSV import caller ("fix A, break B")
- Location: `money.ts:41-53` → caller `csvImporter.ts:88`
- Trigger & Impact: Blank optional discount cells pass `""` to `parseAmount()`; previously returned `0`, now throws `InvalidAmountError` and aborts the entire batch import.
- Fix Direction: Guard blank optional cells in `csvImporter.ts:88` before calling `parseAmount()`, or accept `{ allowEmpty: true }` on the helper.

**Blind Spots & Verification**
- Ran `pnpm test checkout` (passed); Not verified: `csvImporter.test.ts` has no empty-cell case yet.

[Single fix card: (Recommended) Fix all P0/P1 issues & verify / Include P2 / Keep as-is]
```

</details>

## Installation

```bash
# Option 1 (Recommended for Claude Code / Codex / OpenCode / Cursor): clone + symlink skill & host-native read-only subagent
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills agent-review

# Option 3 (Skills only — lazy-loads references/reviewer-charter.md via fallback without host subagent files):
npx skills add lastxuanain/ainward-skills --skill agent-review -g
```

For **Option 2 (Native Plugin)** — including Antigravity's root `agents/agent-review.md` (`~/.gemini/config/plugins/` or `~/.gemini/config/plugins.json`) and Claude Code's `ainward-skills:agent-review` — see the [root README](../../README.md#quick-start--installation).
