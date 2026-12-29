# frontend-craft (Design-Engineer UI Visual & Interaction Craft)

English | [简体中文](README.zh-CN.md)

> A Design-Engineer UI visual & interaction craft skill (`v3.1.0`) with lazy-loaded [`references/design-craft-playbook.md`](references/design-craft-playbook.md). Strips out pure frontend architecture and Google Web-API lectures so model attention stays locked on **visual hierarchy & focal emphasis, modern surface/control craft & anti-legacy-UI-kit modernization, risk-graded secondary dialogs, crisp commercial microcopy, youthful spring trigger micro-interactions, calibrated anti-AI-slop, live desktop/mobile browser QA, and resilient user-facing states** (5 async states + CJK IME safety + surgical localized-tweak restraint).

## Trigger & Scope Boundary

- **Automatic**: Applies when creating, redesigning, or polishing multi-element web UI pages, layouts, dialogs, microcopy, or interactive controls.
- **Explicit**: `/frontend-craft`, `"frontend craft"`, `"ui spec"`, `"前端规范"`, `"UI 规范"`, `"视觉交互"`, `"去 AI 味"`.
- **Strict Non-Goals**: Does **not** trigger on read-only code reviews (`/agent-review`), branch porting (`/code-sync`), pure non-UI logic, or backend/CLI/infra code. Localized tweaks stay strictly surgical in-file (never loading `references/design-craft-playbook.md` or refactoring untouched legacy code).
- **Repo conventions win (without keeping dated defaults)**: Explicit user instructions > repository rules and established design systems (brand palette, semantic tokens, shared architecture) > this skill. Inheriting repo tokens never excuses leaving raw legacy AntD/Element/MUI ERP defaults untouched on scoped UI polish or visual preview tasks.

## How It Works

```mermaid
flowchart LR
    A["1. Proportional Scope (Localized Tweak vs. Lazy-Load references/design-craft-playbook.md)"] --> B["2. Default Youthful Expressive Hierarchy (or Explicit B2B Table Mode)"]
    B --> C["3. Risk-Graded Dialogs, Crisp Microcopy & Spring Trigger Craft"]
    C --> D["4. User-Facing Async/CJK Baselines + Live Browser QA & Decision Log"]
```

### Core Craft Principles at a Glance

- **Visual Hierarchy & Expressive Default**: Defaults to a **youthful, expressive modern commercial aesthetic** (bold visual contrast, one unmistakable focal anchor per viewport/dialog, crisp 3-tier emphasis separation, task-driven layouts instead of default equal-sized card grids)—switching cleanly to compact table conventions (`—`, `tabular-nums`, sticky actions) when explicitly building a traditional B2B back-office.
- **Modern Surface/Control Craft & Anti-Legacy-UI-Kit**: Passing IA rules alone (short copy + gray subtitle + red button) still looks like 2018 ERP if raw framework chrome remains untouched. Explicitly modernizes touched dialogs, forms, and buttons with subtle frosted scrims, `1px` hairline rings, concentric inner radii, recessed input surfaces + tonal footer strips, contained semantic icon badges (or clean icon-less headers), `resize: none` textareas with concrete `placeholder` & `tabular-nums` counters, unified CJK/Latin punctuation (`？`), optional quick-fill chips for repetitive reason forms, subdued/disabled primary CTA while required inputs are empty, and zero AntD-style 2-char spaced CJK buttons (`取 消` → `取消`).
- **Risk-Graded Secondary Dialogs & Crisp Microcopy**: Reversible actions act immediately with an **Undo Toast** (no nagging modal); low-risk local confirms use an **anchored Popover or inline morphing confirm button**; high-stakes/irreversible actions use a focused centered `Dialog` (consequence-explicit title naming the entity, concise blast radius, quiet `Cancel` vs. high-contrast solid action-verb CTA, safe default focus, width-stable `Pending` lock); complex previews/`> 5` fields use a `100dvh` `Drawer`/`Sheet`. Strips vague `"OK"`/`"确定"` buttons and AI marketing filler.
- **Youthful Trigger Micro-Interactions & Calibrated Anti-AI-Slop**: Actively uses CSS spring curves (`linear()` / `cubic-bezier(0.22, 1.2, 0.36, 1)`) or Motion springs on focal triggers (sliding segmented pills, `:active` press compression, width-stable `Idle -> Pending -> Done` CTA morphs, floating selection bars, origin-aware popovers/dialogs) while keeping high-frequency table/input controls crisp and honoring `prefers-reduced-motion`. Separates expressive craft from cheap AI slop (purple-pink neon gradients, gratuitous glassmorphism, nested/identical card soup, pill spam, emoji icons).
- **Stack Discipline & Resilient Baselines**: Reuses existing repo stack/components without unapproved package installs; defaults greenfield projects to `React + Base UI / shadcn/ui + Motion` after inspecting real source/docs/license (`Remotion` video-only). Preserves full interaction & 5 async states (`Loading / Empty / Error / Overflow / Pending`, never `catch { return []; }`) and CJK IME `Enter` submission guard (`isComposing || keyCode === 229`).
- **Capability-Adaptive Research, Live Browser QA & Decision Log**: Builds one representative page first on 0-to-1 work, optionally consults 2–3 real commercial benchmarks when online (`refero.design`, `mobbin.com`, `raunofreiberg.com/craft`, `motion-primitives.com`, `animate-ui.com`, `reactbits.dev`), requires live desktop + mobile browser verification whenever preview/browser tools exist (reporting honest `Not verified` when unavailable), and delivers a concise Design Decision Log on non-trivial UI changes.

## Example Output

<details>
<summary><strong>Preview real output</strong> — youthful visual hierarchy, risk-graded confirmation, spring trigger & decision log</summary>

```markdown
Prompt: Build `WorkspaceSettingsPage.tsx` with a Public/Team/Private switcher, reversible Archive, and permanent Delete.

Applied visual & interaction craft (reusing `PageShell` & semantic tokens, zero new packages):
- Hierarchy & emphasis: split the screen into a calm settings canvas with one focal Visibility switcher, muted workspace metadata (`·`-separated), and a visually isolated high-contrast Danger Zone at the bottom.
- Risk-graded dialogs & microcopy:
  - Archive Workspace (reversible): archives immediately + bottom Undo Toast ("Workspace archived" + "Undo")—no blocking modal.
  - Delete Workspace (irreversible): centered confirmation Dialog titled `Delete "Studio Core"?`, 1-line blast radius, quiet `Keep Workspace` default focus vs. solid danger `Delete Workspace` CTA with width-stable `aria-busy` pending lock.
- Youthful trigger micro-interaction: Visibility segmented control uses a CSS spring sliding active indicator (`cubic-bezier(0.22, 1.2, 0.36, 1)`) + `scale(0.97)` press compression, falling back to instant highlight under `prefers-reduced-motion`.
- Verification: `Not verified: live browser / viewport check (no local dev server or browser tool in this environment)`.

**Design Decisions**
- **Archive flow**: immediate action + Undo Toast instead of a confirm dialog (rejected: modal confirmation adds friction to a reversible action).
- **Switcher motion**: pure CSS spring indicator instead of installing `motion` (rejected: adding an unapproved dependency to an existing repo).
```

</details>

## Installation

```bash
# Option 1 (Recommended): clone + symlink via scripts/link.sh (pass --exclude frontend-craft on backend-only setups)
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills frontend-craft

# Option 3 (Zero-clone skills only): install globally via npx skills
npx skills add lastxuanain/ainward-skills --skill frontend-craft -g
```

For **Option 2 (Native Plugin)** across Claude Code, Antigravity, and Codex, see the [root README](../../README.md#quick-start--installation).

## License

Released under the [MIT License](../../LICENSE).
