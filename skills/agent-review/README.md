# agent-review (Independent Full-Chain Code Review)

English | [简体中文](README.zh-CN.md)

> **Isolated read-only subagent** code and 3D call-graph regression review (`v2.4.0`): strips away implementer confirmation bias, traces upstream callers, downstream side effects, and lateral shared peers (`"fix A, break B"` + omitted companion files), exits in **at most 3 crisp lines on `Pass`**, and provides clickable `[file.ts](file:///...#L...)` evidence plus a 1-click fix gate when `P0`/`P1` blockers appear. Ships SSOT-synced host-native read-only subagent adapters for Antigravity ([`../../agents/agent-review.md`](../../agents/agent-review.md)), Claude Code ([`../../hosts/claude/agents/agent-review.md`](../../hosts/claude/agents/agent-review.md)), Codex ([`../../hosts/codex/agents/agent-review.toml`](../../hosts/codex/agents/agent-review.toml), OS-level `read-only` sandbox), and OpenCode ([`../../hosts/opencode/agents/agent-review.md`](../../hosts/opencode/agents/agent-review.md)).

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

- **Contamination-free 3D audit & approved acceptance contract**: Passes only objective scope and—when an approved plan/spec exists (e.g. from `/plan-review`, host plan mode, or an external spec file)—only the user-confirmed acceptance contract (`Goal`, settled fork decisions, explicit `Non-Goals`, and agreed verification commands/criteria, never implementation steps, author rationale, or "tests pass" claims), falling back to the verbatim user prompt otherwise. Treats the plan as a requirement floor rather than a safety ceiling (flagging `Non-Goal` violations as `P1` while still auditing 3D callers/callees/peers independently and skipping any agreed check that violates the read-only boundary).
- **High-signal delivery**: Clean `Pass` finishes in at most 3 lines with zero popups; confirmed `P0/P1/P2` defects include clickable `[file.ts](file:///...#L...)` links, concrete failure triggers, and fix directions while separating `[推测]` suspicions and unrun checks honestly.
- **Proportional fix closure**: Opens a single fix card only when `P0`/`P1` blockers exist; verifies localized fixes via fast targeted checks and re-dispatches the subagent only for multi-file or architectural changes.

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

Install globally via `npx skills add lastxuanain/ainward-skills --skill agent-review -g`, or clone the repo and run [`../../scripts/link.sh`](../../scripts/link.sh) (which also symlinks the host-native read-only subagent for Claude Code, Codex, and OpenCode; Antigravity loads root `agents/agent-review.md` via native plugin install):

```bash
./scripts/link.sh
```
