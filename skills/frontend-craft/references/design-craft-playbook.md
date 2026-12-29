# Design Craft Playbook (Lazy-Loaded Recipes for `frontend-craft`)

Concrete tables, motion parameters, benchmark URLs, QA checklist, and decision
log template paired with `SKILL.md` (read only on new pages, component/dialog
redesigns, or UI polish—**never on localized tweaks**).

---

## 1. Visual Hierarchy, Emphasis & Table Craft

### Register Density Switch

- **Default (Youthful / Expressive Commercial Software)**: lead with crisp
  visual contrast, an unmistakable dominant focal anchor, confident typographic
  scale jumps, purposeful brand/accent surfaces, and tactile depth. Do **not**
  flatten modern product screens into uniform gray `90 / 8 / 2` templates.
- **Explicit Traditional B2B Back-Office** *(only when the prompt or existing
  repo clearly calls for a dense enterprise ledger/admin style)*: shift visual
  density to compact `13px–14px` body scale, crisp neutral hairlines, and
  inline filter/summary strips that keep tables above the fold.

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
| **Tier 1 — Emphasis** | Dominant focal point | High-contrast solid fill, largest type/weight jump, spatial isolation, accent surface or lively focus cue | Primary CTA, irreversible danger action, active mode/selection, hero metric or focal canvas |
| **Tier 2 — Support** | Working controls & body | Clean primary text, structured inputs, tinted/outline secondary controls (toolbar cap: `1` Primary + `≤ 2` Secondary + `⋯`) | Secondary actions, core form fields, active filters, primary content body |
| **Tier 3 — Quiet Chrome** | Context & metadata | Muted ink, `·`-separated inline metadata, subtle hairlines, ghost icon buttons that brighten on hover/focus | Timestamps, secondary tags, helper dividers, utility icon actions |

---

## 2. Secondary Dialogs & Risk-Graded Confirmation Ladder

Stop putting a generic centered confirm modal behind every button. Match
interruption friction to blast radius:

| Risk / Scope | Pattern | Why & Behavior |
|---|---|---|
| **Reversible / frequent** (archive, pin, favorite, soft-delete, reorder) | **Act immediately + Undo Toast** | Zero modal friction; crisp Undo trigger; pause auto-dismiss on hover/focus |
| **Low-to-medium local confirm** (remove list item, revoke invite, reset filters) | **Anchored Popover or Inline Morphing Confirm Button** | Keeps spatial focus right at the trigger (e.g., button morphs in place from `"Remove"` to `"Confirm remove?"` with brief timeout reset) |
| **High-stakes / irreversible or `≤ 5` fields** (permanent delete, billing change, permission drop) | **Focused Centered `Dialog`** | Explicit consequence framing, unmistakable visual hierarchy, safe keyboard focus |
| **Catastrophic blast radius** (delete workspace/org/production data) | **Centered `Dialog` + Typed Name Guard** | Destructive CTA stays disabled until the user types the exact target name |
| **Complex preview, logs, or `> 5` fields** | **`100dvh` `Drawer` / `Sheet`** | Preserves underlying page anchor instead of cramming a tall modal |

### Commercial Confirmation Dialog Anatomy

1. **Title states object + consequence**: `"Delete project \"Growth Board\"?"` /
   `"删除项目「增长看板」？"` — never `"Notice"`, `"提示"`, or `"Are you sure?"`.
2. **Body states exact blast radius in 1–2 lines**: what disappears, whether it
   is reversible, and an optional compact chip naming the affected entity.
3. **Clear action hierarchy**: quiet ghost/outline `Cancel` separated from a
   high-contrast solid danger/primary verb button—never equal-weight twin
   buttons.
4. **Safe focus & pending lock**: default focus on `Cancel` (or safe control)
   for destructive dialogs and on the first input for creation dialogs; lock
   submit at a fixed width (`disabled` / `aria-busy`) while pending and block
   accidental backdrop/`Esc` close mid-request.

---

## 3. Crisp Commercial Microcopy Rubric

Keep copy direct, human, domain-grounded, and free of AI fluff:

| Surface | Avoid (AI / Generic Slop) | Prefer (Crisp Commercial Copy) |
|---|---|---|
| Destructive title | `"提示"` / `"Are you sure?"` | `"永久删除「增长看板」？"` / `"Delete \"Growth Board\"?"` |
| Confirm button | `"确定"` / `"提交"` / `"OK"` | `"永久删除"` / `"Delete Project"`, `"发送邀请"` / `"Send Invite"` |
| Safe cancel button | `"取消"` (when ambiguous) | `"保留项目"` / `"Keep Project"` or clean `"取消"` / `"Cancel"` |
| First-use empty | `"暂无数据"` | `"还没有协作者 — 邀请成员开始分工"` + Primary CTA |
| Zero filter match | Same as first-use empty | `"没有符合当前筛选的记录"` + 1-click `"清空筛选"` / `"Clear Filters"` |
| Inline error | `"请求失败"` / silent empty list | `"保存失败，当前内容已保留"` + `"重试"` / `"Retry"` |
| Section intro | `"为您打造极致高效的智能体验"` / `"Supercharge your workflow"` | Omit empty slogans; let clear titles and controls speak |

---

## 4. Youthful Trigger Micro-Interaction Catalog

Deploy lively, tactile spring micro-interactions on **focal triggers** so the
interface feels responsive and crafted—never sluggish, never gimmicky.

### Where to Use Expressive Micro-Interactions

- **Segmented controls / mode switches / tabs**: shared-layout sliding active
  pill (`Motion` `layoutId` spring e.g. `stiffness: 420, damping: 30`, or CSS
  `transform` with subtle overshoot `cubic-bezier(0.22, 1.2, 0.36, 1)`).
- **Primary & stateful CTAs**: crisp press compression (`scale(0.97)` on
  `:active`), high-contrast hover feedback, width-stable `Idle -> Pending ->
  Done` morph (spinner/checkmark swap with zero layout shift).
- **Quick confirms, inline edits & selection toolbars**: anchored spring
  `Popover`, inline morphing confirm button, or floating bottom action bar
  entering from the trigger's origin (`scale(0.95 -> 1)` + opacity).
- **Toggles, bookmarks, copy & reactions**: optimistic instant state flip with
  brief tactile spring pop (`1 -> 1.12 -> 1`) or crisp icon morph (`Copy ->
  Check`) + concise feedback.
- **Dialogs, drawers & toasts**: subtle origin-aware scale+fade (`0.96 -> 1`,
  `180ms–240ms`) for dialogs and spring slide-in for drawers/toasts.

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

## 5. Benchmark Sources, Open-Source Components, Live QA & Decision Log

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
2. Verify visual hierarchy (1 clear focal anchor, crisp primary vs. secondary
   contrast, zero awkward wraps/overflows).
3. Exercise core flows: trigger micro-interactions, Undo Toast / anchored
   popover, high-stakes dialog (open, `Esc`, safe focus, pending lock),
   empty/error states, and keyboard navigation (`Tab` / `Enter`).
4. When no live preview or browser tool exists, report
   `Not verified: live browser / viewport check (<reason>)`.

### Compact Design Decision Log Template

```markdown
**Design Decisions**
- **Focal hierarchy**: <what gets Tier 1 emphasis and why> (rejected: <alternative>)
- **Confirmation flow**: <Undo Toast / Popover / Dialog choice> (rejected: <alternative>)
- **Trigger interaction**: <where youthful spring/morph motion is applied> (rejected: <alternative>)
```
