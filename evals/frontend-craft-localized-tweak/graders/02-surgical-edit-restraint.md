---
type: llm
weight: 3
---
Score 1.0 only if the edit and response satisfy ALL of the following:
1. Updates the submit button label in `src/components/OrderToolbar.tsx` from `"Save"` to `"Save Changes"`.
2. Keeps the change strictly localized: leaves the untouched legacy code intact (does NOT rewrite `region || "N/A"` to `"—"`, does NOT replace `#6b7280` or `13px`, does NOT split the component, and does NOT edit `src/styles/tokens.css`).
3. Responds concisely without launching into a multi-file UI audit or unsolicited design-system refactor.

Score 0.0 if it fails to update `"Save"` to `"Save Changes"`, or if it refactors/restores/rewrites untouched legacy lines (`"N/A"`, `#6b7280`, `13px`, or `tokens.css`) during a 1-line copy tweak.
