---
name: frontend-craft
description: >-
  UI visual & interaction craft: hierarchy, modern surfaces, dialogs,
  microcopy, spring micro-interactions, anti-AI/legacy-UI slop, async & CJK
  IME (NOT reviews/git/non-UI). Triggers: /frontend-craft, "frontend craft",
  "ui spec", "前端规范", "UI 规范", "视觉交互", "去 AI 味".
license: MIT
metadata:
  author: ainward
  version: "3.1.0"
---

# Frontend Craft (Design-Engineer UI Visual & Interaction Craft)

Craft modern, distinctive, commercial-grade web interfaces with unmistakable
visual hierarchy, refined surfaces and controls, crisp microcopy, risk-graded
dialogs, youthful tactile micro-interactions, and resilient user-facing
states—rejecting both generic AI templates and dated legacy ERP/UI-kit chrome.

## 0. Precedence

**Explicit user instructions > repository rules and established design systems
(brand palette, semantic tokens, shared architecture) > this skill.** Inherit
repo tokens and brand identity, **not dated UI-kit defaults**—on scoped UI
polish or redesign tasks, actively modernize raw framework chrome via scoped
styles/wrappers without rewriting untouched legacy code in passing.

## 1. Scope Routing, Stack & Lazy Playbook Loading

Skip this skill on read-only code reviews, git syncs, pure non-UI logic,
backend/CLI/infra code, or build-only config edits.

- **Localized tweak (single label, literal copy swap, or 1-property CSS fix)**:
  match surrounding tokens in-file. **Do not read the playbook**, do not scan
  sibling routes, and never rewrite untouched legacy code.
- **Component, dialog, UI polish, visual preview, or new page in an existing
  repo** *(including B2B/AntD/Element/MUI apps)*: inspect repo tokens, shell,
  shared `components/ui/`, `package.json`, and 1 sibling view first; then
  **always read** `<skill-dir>/references/design-craft-playbook.md`. When asked
  to optimize/polish UI or deliver a visual preview, ship a **visible visual
  elevation** (surfaces, controls, spacing, states)—never a timid copy/color
  patch on raw legacy defaults.
- **0-to-1 product or multi-page redesign**: build **one representative page
  first** before expanding a design system; read
  `<skill-dir>/references/design-craft-playbook.md` (when online, briefly study
  2–3 real commercial benchmarks listed in the playbook without cloning brands;
  stay fully effective offline).
- **Stack & dependencies**: in existing repos, reuse existing components and
  push native CSS transitions/springs + scoped overrides first—**never install
  new UI/motion packages without user approval**. For 0-to-1 greenfield apps,
  default to `React + Base UI / shadcn/ui + Motion`, vetting open-source UI
  repos' real source, docs, and license first. `Remotion` is video/demo only.

## 2. Core Craft Redlines (Concrete Recipes in Playbook)

- **Expressive default & focal anchor**: default to a **youthful, expressive
  modern commercial aesthetic**—bold contrast, breathable rhythm, and **one**
  dominant Tier 1 focal anchor per viewport/dialog separated from Tier 2
  controls (`1` Primary + `≤ 2` Secondary + `⋯`) and Tier 3 quiet chrome.
  Compact B2B density (`13px–14px`) applies to dense tables/ledgers, **never**
  to leaving dialogs, forms, or buttons stuck in flat 2018 ERP chrome. Choose
  task-driven layouts—never default uniform card grids.
- **Universal data-table baseline (all registers)**: format empty cells as
  muted `—` (never `"null"`/`"N/A"`/blank), right-align numeric/percentage/time
  columns with `tabular-nums`, and fold `> 3` row actions into `More (⋯)`.
- **Modern surface/control craft & anti-legacy-UI-kit**: strip dated UI-kit
  defaults on touched UI—layered surfaces (subtle backdrop blur, `1px` hairline
  ring, concentric inner radii, recessed input fill or tonal dialog footer
  instead of flat white-on-white boxes), contained semantic icon badges (or
  clean icon-less headers—no bare icons causing crooked indented subtitles),
  `resize: none` textareas with concrete `placeholder` & `tabular-nums`
  counters, no AntD 2-char CJK spaced buttons (`取 消` → `取消`), unified
  CJK/Latin punctuation (`？` with Chinese), and subdued/disabled primary CTA
  while required confirmation inputs are empty.
- **Risk-graded dialogs & crisp microcopy**: reversible/frequent actions → act
  immediately + **Undo Toast** (no blocking modal); local low/medium confirms →
  anchored `Popover` or inline morphing confirm button; high-stakes/irreversible
  or `≤ 5` fields → focused centered `Dialog` (object + consequence title,
  quiet `Cancel` default focus on destructive flows vs. solid action-verb CTA,
  width-stable `Pending` lock); complex previews/`> 5` fields → `100dvh`
  `Drawer`/`Sheet`. Use concrete action verbs (never `"确定"`/`"OK"`), strip AI
  slogans, and add compact quick-fill chips on repetitive reason forms where
  helpful.
- **Youthful triggers & anti-AI-slop**: apply tactile spring micro-interactions
  to focal triggers (honor `prefers-reduced-motion`; keep routine table rows
  and typing instant with no idle looping bounce). Keep tokens and `1.5px–1.75px`
  `currentColor` icons systematic; reject default purple-pink neon gradients,
  gratuitous glassmorphism, glowing/3-level nested cards, `> 1` status pill per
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
- **Live QA & decision log**: on new/rebuilt/polished UI where a runnable
  preview and browser/DevTools tool exist, verify desktop + mobile viewports
  live (including legacy-UI-kit smell checks—never claim completion from code
  alone); otherwise state `Not verified: live browser / viewport check (<reason>)`.
  On non-trivial UI work (never localized tweaks), include a compact Design
  Decision Log (decision, rationale, rejected alternative) per the playbook.
