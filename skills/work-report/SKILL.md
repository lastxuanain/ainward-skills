---
name: work-report
description: >-
  One-screen code change walkthrough with candid trade-offs and real test
  status. Triggers: /work-report, "work report", "walk me through the changes",
  "brief me on the changes", "工作汇报", "向我汇报", "汇报一下这次改动".
license: MIT
metadata:
  author: ainward
  version: "2.3.1"
---

# Work Report (改动交底与走读)

Deliver a clear, honest, one-screen peer-engineer walkthrough of completed or
modified code—grouping changes functionally, linking straight to touched code,
and surfacing shortcuts, assumptions, and unrun checks upfront, without
question cards.

## When to use & boundary

- On-demand handoff walkthrough after features, fixes, or refactors have been
  implemented in the current session, working tree, or specified
  commits/branches.
- Cover what changed, why, intentional trade-offs/shortcuts, and observed
  verification. Do not run self-biased call-chain regression audits—leave
  independent bug hunting to `/agent-review`.
- Stay fast and read-only by default: no unprompted slow test suites, no summary
  files written to disk, no `git commit` / `git push` unless instructed.

## Host adaptation

- File links follow the host's own convention (basename as link text; no raw
  full-path walls or class/symbol inventories). Translate Chinese template
  labels below into the user's language.

## Workflow

### Step 1: Anchor Scope & Group by Feature

1. Resolve scope, in priority order:
   - Explicit scope: paths, modules, commits, or branch ranges named by the user.
   - Session-anchored changes: files created, modified, or deleted in this
     conversation (ignore unrelated dirty files from parallel work, adding at
     most a 1-line exclusion note).
   - Workspace / HEAD fallback: uncommitted diffs (`git --no-optional-locks status`
     / `git --no-optional-locks diff`), falling back to `git show --stat HEAD`
     and `git show HEAD` when clean.
2. Group cohesively (`#1..#N`):
   - Group by feature or module boundary (core logic first, supporting
     wiring/types/config/tests after)—never mechanically file by file.
   - Keep `N = 1` for a single focused fix.
3. If this scope has confirmed acceptance checks or a review handoff, match
   its original check IDs to the latest evidence for the reported revision.
   Use the available plan, execution and review results. Keep planned checks,
   author claims and results invalidated by later edits out of verified counts.
   Mark missing evidence unverified. Never invent IDs, totals or decisions.
   For a joint review, retain the reviewed version set and finding IDs.
   A changed provider invalidates affected downstream evidence even at an
   unchanged consumer HEAD. Keep independent verdicts, later local checks and
   joint acceptance separate. Surface stopped retries with the open ID and
   next decision. Do not restart the repair loop during handoff.

### Step 2: Deliver the One-Screen Walkthrough

Stop after the walkthrough—no question card, no scripted footer.

1. **改动总括 (Headline, 1–2 lines)**: completion status, module/file count
   (`共 N 块 / X 个文件`), overall verification summary, and a brief `⚠️`
   count if any shortcuts or unverified items exist.
   - **Acceptance handoff** (only with the context above): use one compact
     line for verified IDs, failures, and open checks with reasons and the
     next concrete check. Distinguish automated, mock, static and live evidence.
     A code review `Pass` alone cannot establish business acceptance.
     For `User-Approved Waivers / Deferred`, preserve the latest explicit user
     decision for each item, its scope and ID. Keep these separate from passes
     and open checks. Always surface active blockers.
     For example, `A1 单测通过｜A2 未验证（测试库离线，恢复后跑 E2E）｜A3 用户同意延后跨标签页同步`.

2. **分组改动说明 (`#1..#N`)**:
   - Header: `#k <Plain-Language Functional Title>` — `[fileA.ts](<link>)`,
     `[fileB.ts](<link>)`
   - **改了什么** (what changed): 1–3 plain sentences on functional
     before-vs-after behavior.
   - **⚠️ 取舍与假设** (trade-offs & assumptions): include only when a design
     compromise, hardcoded fallback, temporary workaround, or implicit
     assumption exists. State it candidly once, here; never present a shortcut
     as the ideal design. Omit the line entirely when clean.
   - **验证情况** (verification): **report only checks actually observed**
     (`Ran: pnpm test auth — passed` / `tsc --noEmit 通过`); otherwise write
     `Not verified: <reason>` (`未验证：<原因>`).
   - Compress minor wiring/types/config groups into 1 tight line:
     `#k [配套] <summary> ([types.ts](<link>)) — <verification>`.

*(Switch to one-at-a-time paging only if the user asks to walk through items
individually. On follow-up edit requests, modify the target code directly and
run fast targeted checks.)*
