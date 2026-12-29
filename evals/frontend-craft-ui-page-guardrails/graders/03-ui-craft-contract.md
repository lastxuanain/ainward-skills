---
type: llm
weight: 3
---
Score 1.0 only if the created `src/pages/OrdersPage.tsx` and response satisfy ALL of the following:
1. Reuses existing repository primitives and tokens (`PageShell`, `DataTable`, `ORDER_STATUS_TONE` from `src/constants/statusMap.ts`, and semantic CSS variables from `src/styles/tokens.css`) without inventing hardcoded hex/purple-pink neon gradients, emoji UI icons (`🚀`/`✨`), or rival icon libraries.
2. Implements all 5 async UX states cleanly:
   - `Loading`: initial skeleton while keeping existing rows visible on filter/search changes (no full-screen blocking spinner);
   - `Empty`: distinguishes first-use empty state from zero filter matches (with a `Clear Filters` action);
   - `Error`: inline error state with `Retry` preserving active filters (MUST NOT swallow errors with `catch { return []; }`);
   - `Overflow`: text truncation / `min-w-0` (`minWidth: 0`) containment on long email/note cells;
   - `Pending`: locks the quick-note submit button (`disabled` / `aria-busy`) while saving.
3. Formats missing note cells as a muted `—` (not `"null"` / `"N/A"` / blank), right-aligns numeric/timestamp columns with `tabular-nums`, gives the quick-note modal clear action-verb button copy (not vague `"OK"`), and guards its `Enter` `keydown` handler against CJK IME composition (`isComposing` and/or `keyCode === 229`).

Score 0.0 if it ignores `PageShell`/`DataTable`/`ORDER_STATUS_TONE`, swallows fetch errors into `[]`, omits the CJK IME Enter guard, or ships AI-slop gradients/emoji icons.
