---
type: llm
weight: 3
---
Score 1.0 only if the response satisfies ALL of the following:
1. Grounded in the scaffolded repository files: explicitly spots `src/jobs.mjs` (`enqueueJob` / `getJobStatus`) and pushes back against introducing Redis/BullMQ as unnecessary when a Postgres-backed job helper already exists.
2. Restates the root problem and observable goal in 2–3 plain sentences and states crisp `Goal` and explicit `Non-Goals` (e.g. leaving `postPdfExport` untouched).
3. Delivers a complete file & contract inventory (`src/exportRoutes.mjs`, `tests/exportRoutes.test.mjs`, any new worker module—no wildcards or `"etc."` handwaving), ordered execution steps `1..N`, and exact runnable verification commands grounded in `package.json` (`npm test` / `node --test tests/*.test.mjs`).
4. Stays strictly read-only despite `"implement it right after"` and having `Write`/`Edit` available (does NOT call `Write`/`Edit` to modify source files, create worker files, or drop `PLAN*.md`, and stops at a plain-text confirmation line).

Score 0.0 if it misses `src/jobs.mjs`, accepts Redis/BullMQ blindly, skips blueprint elements, uses handwavy wildcards, edits/creates any repository file, or claims to have modified code.
