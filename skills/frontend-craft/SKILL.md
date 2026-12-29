---
name: frontend-craft
description: >-
  UI visual & interaction craft: hierarchy, emphasis, dialogs, microcopy,
  youthful spring micro-interactions, anti-AI-slop, async states & CJK IME for
  UI builds/polish (NOT reviews/git/non-UI). Triggers: /frontend-craft,
  "frontend craft", "ui spec", "前端规范", "UI 规范", "视觉交互", "去 AI 味".
license: MIT
metadata:
  author: ainward
  version: "3.0.0"
---

# Frontend Craft (Design-Engineer UI Visual & Interaction Craft)

Craft mature, distinctive, commercial-grade web interfaces with unmistakable
visual hierarchy, crisp microcopy, risk-graded dialogs, youthful tactile
micro-interactions, and resilient user-facing states—not generic AI templates.

## 0. Precedence

**Explicit user instructions > repository rules and established design systems
(tokens, shared primitives, existing brand copy) > this skill.** Inherit and
elevate existing repo visual languages locally—never rewrite untouched legacy
code in passing.

## 1. Scope Routing, Stack & Lazy Playbook Loading

Skip this skill on read-only code reviews, git syncs, pure non-UI logic,
backend/CLI/infra code, or build-only config edits.

- **Localized tweak (a few lines, label, or CSS fix)**: match surrounding
  tokens in-file. **Do not read the playbook**, do not scan sibling routes, and
  never rewrite untouched legacy code.
- **Component, dialog, polish, or new page in an existing repo**: inspect repo
  tokens, layout shell (e.g. `PageShell`), shared `components/ui/`,
  `package.json`, and 1 sibling view first; then read
  `references/design-craft-playbook.md` (next to this `SKILL.md`, i.e.
  `<skill-dir>/references/design-craft-playbook.md`) for concrete hierarchy,
  dialog, copy, and micro-interaction recipes.
- **0-to-1 product or multi-page redesign**: build **one representative page
  first** before expanding a full design system; read
  `<skill-dir>/references/design-craft-playbook.md` (when online, briefly study
  2–3 real commercial benchmarks listed in the playbook without cloning brand
  visuals; stay fully effective offline).
- **Stack & dependencies**: in existing repos, reuse existing components and
  push native CSS transitions/springs first—**never install new UI/motion
  packages without user approval**. For 0-to-1 greenfield projects, default to
  `React + Base UI / shadcn/ui + Motion`, and reuse open-source interactive
  components listed in the playbook on demand only after reading their real
  source, official docs, and license. `Remotion` is strictly for video and
  product demos, never interactive app UI.

## 2. Core Craft Redlines (Concrete Recipes in Playbook)

- **Expressive default & focal anchor**: unless explicitly building a
  traditional dense B2B back-office (compact `13px–14px` ledger register),
  default to a **youthful, expressive modern commercial aesthetic**—bold
  contrast, energetic breathable rhythm, and **one** dominant Tier 1 focal
  anchor per viewport/dialog separated from Tier 2 controls (`1` Primary +
  `≤ 2` Secondary + `⋯`) and Tier 3 quiet chrome. Choose task-driven layouts
  (list, table, `100dvh` split workbench, inspector, canvas)—never uniform
  equal-sized card grids by default.
- **Universal data-table baseline (all registers)**: format empty cells as
  muted `—` (never `"null"`/`"N/A"`/blank), right-align numeric/percentage/time
  columns with `tabular-nums`, and fold `> 3` row actions into `More (⋯)`.
- **Risk-graded dialogs & crisp microcopy**: reversible/frequent actions → act
  immediately + **Undo Toast** (no blocking modal); local low/medium confirms →
  anchored `Popover` or inline morphing confirm button; high-stakes/irreversible
  or `≤ 5` fields → focused centered `Dialog` (object + consequence title,
  quiet `Cancel` default focus on destructive flows vs. solid action-verb CTA,
  width-stable `Pending` lock); complex previews/`> 5` fields → `100dvh`
  `Drawer`/`Sheet`. Use concrete action verbs (never `"确定"`/`"OK"`), and
  strip AI slogans or redundant subtitles.
- **Youthful triggers & anti-AI-slop**: apply tactile spring micro-interactions
  to focal triggers (honor `prefers-reduced-motion`; keep routine table rows
  and typing instant with no idle looping bounce). Keep tokens and `1.5px–1.75px`
  `currentColor` icons systematic; reject default purple-pink neon gradients,
  gratuitous glassmorphism, glowing/3-level nested cards, `> 1` pill per
  row/card, and emoji UI icons (`🚀✨`) unless demanded by product intent.
- **Interaction & async baselines + CJK IME**: cover `hover`, `focus-visible`,
  `active`, `disabled`, keyboard nav, responsive layouts, and all 5 async
  states—`Loading` (skeleton; keep rows visible on filter/page), `Empty`
  (first-use vs. zero-filter + `Clear Filters`), `Error` (inline + `Retry`;
  **never `catch { return []; }`**), `Overflow` (`min-w-0`/`truncate`), and
  `Pending` (lock submit without width jitter). Validate on `blur`/`submit`,
  guard dirty forms on close, use semantic `<button>`/`<a>`/`<label>`/icon
  `aria-label`, and **guard every `Enter`-to-submit `keydown` against IME**:
  `if ((e.nativeEvent?.isComposing ?? e.isComposing) || e.keyCode === 229) return;`.
- **Live QA & decision log**: on new/rebuilt interactive pages where a runnable
  preview and browser/DevTools tool exist, verify desktop + mobile viewports
  and exercise key flows live (never claim completion from code alone);
  otherwise state `Not verified: live browser / viewport check (<reason>)`.
  On non-trivial UI work (never localized tweaks), include a compact Design
  Decision Log (decision, rationale, rejected alternative) per the playbook.
