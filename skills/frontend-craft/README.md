# frontend-craft (Frontend UI Consistency, Visual Craft & UX Guardrails)

English | [简体中文](README.zh-CN.md)

> A self-contained, single-file product-UI craft and engineering guardrail skill (`v2.2.0`) for AI coding agents. Scales upfront repository reconnaissance to task size, adapts layout density across **B2B admin ledgers, `100dvh` SaaS workbenches, and brand/consumer surfaces**, eliminates unmistakable **"AI-slop" aesthetics**, and enforces **5-state async completeness**, **CJK IME-safe forms**, and clean **React / Vue / Svelte state boundaries**—deferring raw web-platform API lookups to official skills like `modern-web-guidance` when installed.

## Trigger & Scope Boundary

- **Automatic**: Applies when creating, redesigning, or refactoring multi-element web UI pages, layouts, tables, forms, modals, or design tokens.
- **Explicit**: `/frontend-craft`, `"frontend craft"`, `"ui spec"`, `"前端规范"`, `"UI 规范"`, `"去 AI 味"`.
- **Strict Non-Goals**: Does **not** trigger on read-only code reviews (`/agent-review`), branch porting (`/code-sync`), pure non-UI TypeScript/state utilities, or backend/CLI/infra code. Localized CSS/copy tweaks get a light mode: match surrounding tokens in-file, no repo scan, no rewrites of untouched code.
- **Repo conventions win**: Explicit user instructions > repository rules and established conventions > this skill; its bans are defaults for new or rebuilt code, not a license to "fix" deliberate repo choices.

## How It Works

```mermaid
flowchart LR
    A["1. Proportional Recon (In-File vs Repo Tokens + Shell + Shared UI + 1 Sibling)"] --> B["2. Density & Composite Contracts (B2B / 100dvh Workbench / Brand)"]
    B --> C["3. Tokens & Anti-AI-Slop Discipline"]
    C --> D["4. 5-State UX, CJK Forms & Framework State Boundaries"]
```

### Core Guardrails at a Glance

- **Proportional Parity & Composite Contracts**: Reuses/extends existing `PageShell`, `DataTable` (`—` muted empty cells, right-aligned `tabular-nums` numbers/timestamps, sticky right actions folding `> 3` into `⋯`), `Dialog` (`≤ 5` fields) vs `Drawer` (`> 5` fields/previews), and centralized `StatusBadge` maps; caps single-column forms at `640px–800px`, keeps B2B tables above the fold, and bounds asymmetric CSS Grids with `minmax(0, ...)`.
- **3-Tier Tokens & Anti-AI-Slop**: Enforces `Primitive -> Semantic -> Component` tokens + `@layer` (`90 / 8 / 2` single-neutral ratio); bans purple-pink neon gradients, glowing/nested cards, `> 1` status pill per row, magic hex/px literals, and Emoji UI icons.
- **5-State Async UX & CJK Forms**: Requires `Loading` (skeleton/`keepPreviousData`, no full-screen filter spinners), split `Empty` (`first-use CTA` vs `Clear Filters`), inline `Error` + `Retry` (never `catch -> return []`), `Overflow` (`min-w-0` + `truncate`), and `Pending` locks; enforces blur-delayed validation (`:user-invalid`), React/DOM CJK IME Enter guard (`(e.nativeEvent?.isComposing ?? e.isComposing) || e.keyCode === 229`), dirty-form leave protection, and `<button type="button">` / `<a href>` + `aria-label` semantics.
- **Framework State Boundaries & Platform Delegation**: Enforces one-way `pages -> features -> ui` layers, server-cache vs. client-store separation, URL-synced filters/tabs/pagination, synchronous derived state (banning `useEffect` -> `setState` mirrors), and `AbortSignal` race guards; defers evolving HTML/CSS/DOM API details and browser fallbacks to installed web-platform skills (e.g. `modern-web-guidance`) while keeping a minimal offline native-primitive fallback (`<dialog>.showModal()`, `popover`, `@container`, `prefers-reduced-motion`).

## Example Output

<details>
<summary><strong>Preview real output</strong> — proportional recon + 5-state B2B table & CJK IME form guardrails</summary>

```markdown
Prompt: Build the Orders list page with search, status filter, and a quick-note modal.

Applied guardrails (grounded in repo tokens & `PageShell` / `DataTable` primitives):
- Proportional recon: reused `PageShell`, `DataTable`, and centralized `ORDER_STATUS_TONE` map (`statusMap.ts:12`) instead of introducing new card chrome or a second icon library.
- Layout & density (B2B compact): inline filter strip keeps the table above the fold; amount & timestamp columns right-aligned with `tabular-nums`; missing fields render muted `—`; `Dialog` (`≤5` fields) used for quick-note.
- 5-state async completeness:
  - Loading: initial skeleton matching row height + `keepPreviousData` on filter change (no full-screen spinner).
  - Empty: distinct first-use CTA vs. zero-match `Clear Filters` button.
  - Error: inline banner + `Retry` preserving active filters (never `catch { return []; }`).
  - Overflow: `min-w-0` + `truncate` on customer email & order note cells.
  - Pending: submit button locked (`aria-busy`) with fixed width during save.
- CJK IME & state hygiene: quick-note Enter handler guards `(e.nativeEvent?.isComposing ?? e.isComposing) || e.keyCode === 229`; filter/page state synced to URL search params with `AbortSignal` on search queries.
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
