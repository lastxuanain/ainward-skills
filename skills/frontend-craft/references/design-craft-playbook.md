# Design Craft Playbook (Lazy-Loaded Recipes for `frontend-craft`)

Concrete tables, surface/control modernization recipes, motion parameters,
benchmark URLs, QA checklist, and decision log template paired with `SKILL.md`
(read on new pages, component/dialog redesigns, or UI polish/previews—**never
on single-line localized tweaks**).

---

## 1. Visual Hierarchy, Emphasis & Table Craft

### Register Density Switch

- **Default (Youthful / Expressive Commercial Software)**: lead with crisp
  visual contrast, an unmistakable dominant focal anchor, confident typographic
  scale jumps, layered neutral surfaces, purposeful brand/accent surfaces, and
  tactile depth. Do **not** flatten modern product screens into uniform gray
  `90 / 8 / 2` templates.
- **Explicit Traditional B2B Back-Office** *(only when the prompt or existing
  repo clearly calls for a dense enterprise ledger/admin style)*: shift **table
  and ledger density** to compact `13px–14px` body scale, crisp neutral
  hairlines, and inline filter/summary strips that keep tables above the fold.
  **Dense table mode never excuses 2018 ERP chrome**—dialogs, forms, headers,
  and buttons in enterprise apps must still follow the Modern Surface & Control
  Craft rules below.

### Universal Data-Table & Layout Mechanics (All Registers)

- **Data tables**: render `null`/`undefined`/`""` cells as muted `—` (never
  `"null"`, `"N/A"`, or blank); right-align money, counts, percentages, and
  timestamps with `tabular-nums`; keep sticky right action columns clean by
  folding `> 3` row actions into `More (⋯)`.
- **Split & form sizing**: build split workbenches on a `100dvh` shell with
  independently scrolling `min-w-0` panes; cap single-column forms at
  `max-w-2xl` (`640px–800px`) grouped into concise sections; bound asymmetric
  CSS grids with `minmax(0, ...)` + `min-w-0` to prevent horizontal blowouts.

### 3-Tier Visual Weight Separation

| Tier | Role | Visual Levers | Reserve Strictly For |
|---|---|---|---|
| **Tier 1 — Emphasis** | Dominant focal point | High-contrast solid fill with subtle depth, largest type/weight jump, spatial isolation, accent surface or lively focus cue | Primary CTA, irreversible danger action, active mode/selection, hero metric or focal canvas |
| **Tier 2 — Support** | Working controls & body | Clean primary text, structured recessed/bordered inputs, quiet ghost or tinted secondary controls (toolbar cap: `1` Primary + `≤ 2` Secondary + `⋯`) | Secondary actions, core form fields, active filters, primary content body |
| **Tier 3 — Quiet Chrome** | Context & metadata | Muted ink, `·`-separated inline metadata, subtle hairlines, ghost icon buttons that brighten on hover/focus | Timestamps, secondary tags, helper hints, counters, utility icon actions |

---

## 2. Modern Surface, Control & Anti-Legacy-UI-Kit Craft

Passing information-architecture rules (short copy + gray subtitle + red CTA)
does **not** make an interface modern. In existing repos using Ant Design,
Element UI, MUI, or Bootstrap, **inheriting repo tokens means respecting brand
palette and architecture—never leaving dated framework defaults untouched**
when asked to polish UI or deliver a visual preview.

> **Token-first & theme-polarity rule**: always bind surface tints, borders,
> ink, and semantic accents to the repo's existing CSS variables / theme tokens
> first (e.g., `var(--surface-recessed)` → `var(--surface-elevated)`,
> `var(--border-subtle)`, `var(--danger-surface)`, `var(--danger-solid)`) and
> invert elevation/hairline polarity in dark themes (light hairline ring,
> lifted card surface over recessed canvas). Never invent hardcoded hex values
> when semantic tokens exist; any concrete neutral/rose values below are
> **token-less light-mode reference baselines only**.

### Surface Layering, Concentric Geometry & Control Polish

1. **Layered dialog/panel shell**: pair a subtle frosted backdrop
   (`backdrop-filter: blur(2px–4px)` over a translucent scrim—e.g.
   `rgba(15,23,42,0.28)` in light mode, deeper in dark mode) with a crisp `1px`
   hairline outer ring (repo border token, or soft dark/light translucent ring),
   layered ambient shadow (wide soft spread + tight contact shadow), and
   **concentric nested radii** mapped to repo radius tokens (e.g. `16px` shell →
   `10px–12px` input frame → `8px` buttons/close trigger).
2. **Tonal zone separation (no flat same-color voids)**: separate form inputs
   and action bars with subtle surface-token shifts rather than stark `#d9d9d9`
   boxes on flat surfaces—use a softly recessed input surface
   (`var(--surface-recessed)` / light fallback `slate-50/80`) that lifts to the
   elevated surface (`var(--surface-elevated)` / light fallback `#ffffff`) +
   soft `focus-within` ring on focus, and ground modal/drawer actions in a
   subtle tonal footer strip (recessed surface token + `1px` hairline top
   divider) with a quiet status or shortcut hint on the left.
3. **Aligned header & semantic icon badge**: place warning/rollback/destructive
   icons inside a contained soft-tinted squircle (`36px`, `rounded-xl`, bound to
   semantic danger/warning/info surface + border tokens; light fallback
   `bg-rose-50 text-rose-600 ring-1 ring-inset ring-rose-500/15`) beside a
   left-aligned `Title + Description` flex column—or go cleanly icon-less. Give
   the close `×` a `32px × 32px` rounded ghost hit target with a soft hover
   pill. Unify punctuation with language (full-width `？` / `。` in Chinese).
4. **Modern textarea & form affordances**: always disable raw browser resize
   handles (`resize: none`) on fixed-layout textareas, include a concrete
   domain `placeholder`, tuck muted `tabular-nums` character counts neatly
   inside the input container's bottom-right corner, and offer **2–4 quiet
   neutral quick-fill chips** (`rounded-full`, tactile press, bound to subtle
   surface/ink tokens) for repetitive approval/rejection/withdrawal reason flows
   when domain-appropriate.
5. **Required-field CTA gating & button refinement**: keep primary destructive
   or submit CTAs visually subdued (`disabled` / reduced emphasis, zero glaring
   shadow) while required confirmation inputs are empty—lighting up to full
   contrast once valid. Pair a quiet ghost/subtle-fill `Cancel` button (not a
   boxy bordered rectangle) with a refined semantic primary/danger CTA (`h-9`,
   subtle top inner highlight + ambient tint shadow, `active:scale-[0.97]`).

### Anti-Legacy-UI-Kit Smell Table (Eliminate on Touched UI)

| Legacy ERP / UI-Kit Smell (Reject) | Modern Design-Engineer Fix (Bind Repo Tokens First) |
|---|---|
| AntD 2-char CJK auto-spaced buttons (`取 消`, `确 定`) | Disable auto-space (`autoInsertSpace={false}` / scoped CSS override) → clean `取消` |
| Raw `<textarea>` diagonal resize grip (`//`) + bare `#d9d9d9` box + no `placeholder` | `resize: none`, recessed surface token → elevated surface + soft focus ring on focus, concrete `placeholder`, integrated `tabular-nums` counter |
| Bare floating icon beside title causing crooked hanging-indented subtitle + half-width `?` | `36px` soft-tinted semantic icon squircle aligned with title+subtitle flex stack (or clean icon-less header) + full-width CJK `？` |
| Flat unlayered modal with buttons floating in bottom dead space + flat harsh `#e52521` red | Frosted subtle scrim + hairline ring + tonal footer bar (recessed surface token) + quiet ghost `Cancel` vs. refined semantic danger CTA |
| Blazing full-red CTA when required reason field is still empty (`0 / 500`) | Subdue/disable CTA until required input is valid (or clear calm validation) + optional `⌘/Ctrl + Enter` shortcut (IME-guarded) |
| Timid 2-line copy/color edit when user asked for "UI 优化 / 视觉稿" | Deliver visible surface, control, header, and footer modernization via scoped CSS/wrappers without installing new packages |

---

## 3. Secondary Dialogs & Risk-Graded Confirmation Ladder

Stop putting a generic centered confirm modal behind every button. Match
interruption friction to blast radius:

| Risk / Scope | Pattern | Why & Behavior |
|---|---|---|
| **Reversible / frequent** (archive, pin, favorite, soft-delete, reorder) | **Act immediately + Undo Toast** | Zero modal friction; crisp Undo trigger; pause auto-dismiss on hover/focus |
| **Low-to-medium local confirm** (remove list item, revoke invite, reset filters) | **Anchored Popover or Inline Morphing Confirm Button** | Keeps spatial focus right at the trigger (e.g., button morphs in place from `"Remove"` to `"Confirm remove?"` with brief timeout reset) |
| **High-stakes / irreversible or `≤ 5` fields** (permanent delete, approval withdrawal with reason, billing change, permission drop) | **Focused Centered `Dialog`** | Explicit consequence framing, modern surface layering (Section 2), unmistakable visual hierarchy, safe keyboard focus |
| **Catastrophic blast radius** (delete workspace/org/production data) | **Centered `Dialog` + Typed Name Guard** | Destructive CTA stays disabled until the user types the exact target name |
| **Complex preview, logs, or `> 5` fields** | **`100dvh` `Drawer` / `Sheet`** | Preserves underlying page anchor instead of cramming a tall modal |

### Commercial Confirmation Dialog Anatomy

1. **Title states object + consequence**: `"Delete project \"Growth Board\"?"` /
   `"撤销当前审批？"` — never `"Notice"`, `"提示"`, or `"Are you sure?"`.
2. **Body states exact blast radius in 1–2 muted lines**: what changes, whether
   it is reversible, and an optional compact entity pill naming the affected
   record.
3. **Modern visual framing (Section 2 mandatory)**: frosted subtle scrim,
   `1px` hairline ring, concentric radii, aligned soft-tinted icon badge (or
   clean icon-less header), recessed `resize: none` input with `placeholder`
   (and optional quick-fill chips for repetitive reason forms), and a subtle
   tonal footer strip.
4. **Clear action hierarchy**: quiet ghost/subtle `Cancel` separated from a
   refined high-contrast solid danger/primary verb button—never equal-weight
   twin buttons, never AntD `取 消` spacing, and subdued/disabled while
   required inputs are empty.
5. **Safe focus, IME shortcut & pending lock**: default focus on `Cancel` (or
   safe control) for pure destructive dialogs and on the first input for
   reason/creation dialogs; guard `⌘/Ctrl + Enter` against CJK IME
   (`isComposing || keyCode === 229`); lock submit at a fixed width (`disabled`
   / `aria-busy`) while pending and block accidental backdrop/`Esc` close
   mid-request.

---

## 4. Crisp Commercial Microcopy Rubric

Keep copy direct, human, domain-grounded, and free of AI fluff:

| Surface | Avoid (AI / Generic Slop) | Prefer (Crisp Commercial Copy) |
|---|---|---|
| Destructive title | `"提示"` / `"Are you sure?"` / `"确认撤销审批?"` | `"永久删除「增长看板」？"` / `"撤销当前审批？"` / `"Delete \"Growth Board\"?"` |
| Confirm button | `"确定"` / `"提交"` / `"OK"` | `"永久删除"` / `"确认撤销"` / `"Delete Project"`, `"Send Invite"` |
| Safe cancel button | `"取 消"` (spaced) or ambiguous `"取消"` | `"保留项目"` / `"Keep Project"` or crisp `"取消"` / `"Cancel"` |
| Textarea placeholder | Blank empty white box | `"简述撤销原因，便于后续审批记录追溯…"` |
| First-use empty | `"暂无数据"` | `"还没有协作者 — 邀请成员开始分工"` + Primary CTA |
| Zero filter match | Same as first-use empty | `"没有符合当前筛选的记录"` + 1-click `"清空筛选"` / `"Clear Filters"` |
| Inline error | `"请求失败"` / silent empty list | `"保存失败，当前内容已保留"` + `"重试"` / `"Retry"` |
| Section intro | `"为您打造极致高效的智能体验"` / `"Supercharge your workflow"` | Omit empty slogans; let clear titles and controls speak |

---

## 5. Youthful Trigger Micro-Interaction Catalog

Deploy lively, tactile spring micro-interactions on **focal triggers** so the
interface feels responsive and crafted—never sluggish, never gimmicky.

### Where to Use Expressive Micro-Interactions

- **Segmented controls / mode switches / tabs**: shared-layout sliding active
  pill (`Motion` `layoutId` spring e.g. `stiffness: 420, damping: 30`, or CSS
  `transform` with subtle overshoot `cubic-bezier(0.22, 1.2, 0.36, 1)`).
- **Primary & stateful CTAs**: crisp press compression (`scale(0.97)` on
  `:active`), high-contrast hover feedback, smooth disabled→ready contrast
  transition, and width-stable `Idle -> Pending -> Done` morph (spinner/check
  swap with zero layout shift).
- **Quick confirms, quick-fill chips, inline edits & selection toolbars**:
  anchored spring `Popover`, inline morphing confirm button, crisp `:active`
  chip tap feedback, or floating bottom action bar entering from trigger origin
  (`scale(0.95 -> 1)` + opacity).
- **Toggles, bookmarks, copy & reactions**: optimistic instant state flip with
  brief tactile spring pop (`1 -> 1.12 -> 1`) or crisp icon morph (`Copy ->
  Check`) + concise feedback.
- **Dialogs, drawers & toasts**: subtle origin-aware scale+fade (`0.965 -> 1`,
  `180ms–220ms`) for dialogs and spring slide-in for drawers/toasts.

### Motion Precision & Restraint Boundaries

- **Every animation must explain state change, spatial relationship, or action
  feedback.**
- **Do NOT animate**: routine table rows, high-frequency typing/filter updates,
  scroll-jacking, looping idle bounce/pulse on static buttons, or slow `> 350ms`
  transitions that fight user speed.
- **Reduced motion is mandatory**: guard all spring/transform motion with
  `@media (prefers-reduced-motion: reduce)` (or Motion reduced-motion config),
  falling back cleanly to instant or subtle opacity cross-fades.

---

## 6. Benchmark Sources, Open-Source Components, Live QA & Decision Log

### Optional Commercial Benchmark Sources (Visual & Flow Reference, Never Clone Brand)

Inspect 2–3 real commercial references when online to extract layout hierarchy,
flows, and tactile details—**never copy brand identity**:

- Page layouts: `https://refero.design/`
- Real user flows: `https://mobbin.com/`
- Interaction details: `https://raunofreiberg.com/craft`

### On-Demand Open-Source Interactive Component Sources (Vet Source, Docs & License)

In greenfield projects (or existing repos only with user approval), reuse
components selectively after reading real source code, official docs, and
license:

- Motion primitives: `https://motion-primitives.com/`
- Interactive UI components: `https://animate-ui.com/`
- Creative visual patterns: `https://reactbits.dev/`

### Live Browser QA Checklist (When Preview + Browser Tool Exist)

1. Launch the real app and inspect **desktop (`~1440×900`)** and **mobile
   (`~390×844`)** viewports.
2. **Visual & anti-legacy-UI-kit inspection**: verify 1 clear focal anchor,
   layered surface contrast (no white-on-white slab), concentric radii, aligned
   header/icon badge, zero spaced CJK buttons (`取 消`), zero raw textarea
   resize grips (`//`), present contextual placeholders, unified punctuation,
   and zero awkward wraps/overflows.
3. Exercise core flows: trigger micro-interactions, Undo Toast / anchored
   popover, high-stakes dialog (open, `Esc`, empty→filled CTA transition,
   safe focus, IME-safe `⌘/Ctrl + Enter`, pending lock), empty/error states,
   and keyboard navigation (`Tab` / `Enter`).
4. When no live preview or browser tool exists, report
   `Not verified: live browser / viewport check (<reason>)`.

### Compact Design Decision Log Template

```markdown
**Design Decisions**
- **Surface & legacy cleanup**: <what dated chrome was replaced and how surfaces/controls were layered> (rejected: <alternative>)
- **Focal hierarchy & confirmation flow**: <Tier 1 emphasis + Undo Toast / Popover / Dialog choice> (rejected: <alternative>)
- **Trigger interaction**: <where youthful spring/morph motion or quick-fill affordance is applied> (rejected: <alternative>)
```
