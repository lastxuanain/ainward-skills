# work-report (One-Screen Change Walkthrough)

English | [简体中文](README.zh-CN.md)

> Candid, low-friction **one-screen code change walkthrough**: groups completed edits by functional boundary with clickable `[file.ts](file:///...#L...)` basename links, **surfaces `⚠️` shortcuts/assumptions and real check status upfront**, and finishes cleanly with zero modal popups.

## The Problem

- **Optimistic prose burying shortcuts**: Verbose summaries hide hardcoded workarounds, implicit assumptions, and skipped checks inside file walls;
- **Popup & drill-down friction**: Clicking through sequential confirmation cards or spending an extra turn just to get clickable source line links;
- **Biased self-reviews**: Asking the authoring session to claim `"no downstream regressions"` suffers from confirmation bias (independent regression audits belong in [`agent-review`](../agent-review/README.md)).

## Quick Trigger

After implementing or modifying code, run in chat:

- `/work-report` or natural language: `"work report"`, `"walk me through the changes"`, `"brief me on the changes"`, `"工作汇报"`, `"向我汇报"`, `"汇报一下这次改动"`
- Scoped walkthrough: `/work-report src/auth/`, `/work-report HEAD~2..HEAD`
- Optional sequential paging: ask explicitly to `"walk through one by one"`

## How It Works

```mermaid
flowchart LR
    A["1. Anchor Scope (Explicit > Session > Diff/HEAD) & Group by Feature"] --> B["2. One Screen: Headline + #1..#N Functional Digest + Clickable File Links"]
    B --> C["Surface ⚠️ Shortcuts/Assumptions + Observed Check Status (Zero Popups)"]
    C -- "Request an edit" --> D["Modify directly & run targeted checks"]
    C -- "Hunt bugs & regressions" --> E["Run /agent-review"]
```

- **Clickable basename links in 0 extra turns**: Groups changes cohesively (`#1..#N`, compressing minor wiring into 1 tight `[配套]` bullet) with compact `[basename.ts](file:///...#L...)` links—clean visual text that jumps straight to exact lines.
- **Upfront candor & honest verification**: Highlights `⚠️` compromises/assumptions once right where they occur (omitted when clean) and reports strictly observed test results vs. `Not verified: <reason>`.
- **Zero modal gates + direct edits**: Stops cleanly without modal popups or robotic footers; ask for tweaks directly in chat to edit and re-verify on the spot.

**Acceptance handoff.** When a confirmed plan or review supplies acceptance checks, keep their IDs and summarize current evidence, failures, outstanding checks and explicit user deferrals in one line. A clean code review can still leave live checks open. Omit the line for ordinary walkthroughs.

> A1 unit tests passed | A2 unverified (rerun E2E when the test database is available) | A3 user deferred cross-tab synchronization

For a joint review, keep the repository versions and open finding IDs. Identify any downstream checks invalidated by a provider change and what still needs a decision after retries stop.

## Example Output

<details>
<summary><strong>Preview real output</strong> — 1-screen functional walkthrough with candid <code>⚠️</code> trade-offs</summary>

```markdown
Completed — 2 modules / 4 files | Checks: `pnpm test auth` passed, E2E not verified | ⚠️ 1 assumption

#1 Token refresh single-flight guard — `tokenClient.ts:34-79`, `authStore.ts:18-41`
- What changed: collapsed concurrent 401 refresh calls into one shared in-flight promise so parallel requests no longer invalidate each other's refresh token.
- ⚠️ Trade-offs & assumptions: lock is tab-local (no cross-tab `BroadcastChannel` sync); simultaneous expiry across two open browser tabs can still race.
- Verification: Ran `pnpm test auth` — 11 passed.

#2 [Wiring] Exported `RefreshState` type & mock fixture (`authTypes.ts:9`, `authMocks.ts:44`) — Not verified: Playwright E2E requires local staging DB.
```

</details>

## Installation

```bash
# Option 1 (Recommended): clone + symlink via scripts/link.sh
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills work-report

# Option 3 (Zero-clone skills only): install globally via npx skills
npx skills add lastxuanain/ainward-skills --skill work-report -g
```

For **Option 2 (Native Plugin)** across Claude Code, Antigravity, and Codex, see the [root README](../../README.md#quick-start--installation).
