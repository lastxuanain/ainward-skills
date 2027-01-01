# Changelog

All notable suite-level milestones for **Ainward Skills** are documented in this file.

Suite releases follow [Semantic Versioning](https://semver.org/) starting at `1.0.0`, while each individual skill under `skills/<name>/SKILL.md` continues to evolve its own `metadata.version` independently.

## [Unreleased]

This update protects nested Git worktrees, extends acceptance checks through the final walkthrough and adds paired Round 2 review fixtures. The public suite now has 29 cases. It also includes the `frontend-craft` visual and interaction playbook.

### Skill Versions Updated

| Skill | Version | Highlights |
|-------|---------|------------|
| `repo-clean` | `3.2.6` | Protect parents of registered worktrees, staged changes, active operations and unreferenced detached commits. |
| `code-sync` | `3.2.4` | Block cleanup of registered descendants and guide users through missing checkouts. |
| `work-report` | `2.3.1` | Preserve review IDs, version sets, stopped retries, evidence limits and user deferrals through the handoff. |
| `plan-review` | `2.3.0` | Map journeys to observable criteria and report execution evidence per scenario. |
| `agent-review` | `2.8.0` | Keep old and new blockers visible after Round 2. Track repair attempts by finding ID and verify shared contracts against pinned repository versions. |
| `frontend-craft` | `3.1.0` | Refocused 80%+ on UI visual & interaction craft with lazy-loaded `references/design-craft-playbook.md` (stripped pure-engineering & Google Web-API lectures); added **Modern Surface, Control & Anti-Legacy-UI-Kit Craft** so existing-repo/B2B UI polish and previews actively modernize dated AntD/Element/MUI chrome (frosted subtle scrim, `1px` hairline ring, concentric radii, recessed input + tonal footer, aligned semantic icon badge or clean icon-less header, `resize: none` + `placeholder` + `tabular-nums` counter, optional quick-fill reason chips, unified CJK punctuation `？`, disabled/subdued CTA on empty required inputs, and zero AntD 2-char spaced `取 消` buttons) rather than shipping timid copy/color tweaks; set youthful expressive commercial visual default, risk-graded confirmation ladder (`Undo Toast` → anchored `Popover`/morph → consequence-clear `Dialog` → `100dvh` `Drawer`), crisp action-verb microcopy, `prefers-reduced-motion`-safe spring trigger micro-interactions, existing-repo zero-unapproved-install stack discipline (`React + Base UI/shadcn/ui + Motion` for greenfield; `Remotion` video-only), capability-adaptive commercial research & live desktop/mobile browser QA (honest `Not verified` when unavailable), and concise Design Decision Logs while preserving 5-state async UX, CJK IME safety, and 1-line surgical tweak restraint |

### Fixed

- `repo-clean` excludes parents of other registered worktrees and rechecks after backup. `code-sync` records child paths at snapshot and rechecks before commit and removal. These guards use the Git registry even when the child is inside an ignored dependency directory.
- Both Round 2 fixtures now reproduce the original 19-versus-20 cent error. Offline tests replay the new tests on the parent and verify the checkout caller separately.
- `repo-clean` checks a missing worktree's private registration, index, HEAD and locks at scan and removal. Unverifiable or changed registrations and old snapshots without this fingerprint cannot authorize removal. Detached commits need a surviving branch, tag or remote-tracking ref even when the checkout still exists.
- `code-sync` keeps the registration intact and suggests reconnecting storage or using `git worktree repair` for moved checkouts. Regression tests replay the repair and verify that the staged and working copies both survive.

### Added

- Six [review cases](evals/README.md#review-and-acceptance-handoff) cover an unresolved P1, a new P1, repeated failed repairs, an omitted client, SDK drift and a failing joint workflow despite green local tests. The [read-only version probe](skills/agent-review/scripts/review_state.py) reports the downstream repositories affected by a change.
- The [acceptance handoff case](evals/work-report-acceptance-handoff/prompt.md) exercises planning, authorized implementation, independent review and reporting in one session. The walkthrough separates automated evidence, outstanding live checks and explicit deferrals.
- Four public [cross-boundary acceptance cases](evals/README.md#cross-boundary-acceptance) for `plan-review` and `agent-review`, plus two paired Round 2 convergence cases (`evals/agent-review-fix-verification-waiver` and `evals/agent-review-fix-verification-p0-escape`) cover read-only planning, evidence after authorized edits, paired incomplete/correct timeline implementations, and Round 2 `Mode: Fix-Verification` convergence with verbatim waiver forwarding, `Pre-existing` non-blocking discipline, and the mandatory `P0` escape hatch. Offline tests verify the shared baselines, hidden failure modes, and unchanged controls.
- **Lazy-loaded Design Craft Playbook (`skills/frontend-craft/references/design-craft-playbook.md`)**:
  - Concrete tables for 3-tier visual emphasis, **Modern Surface, Control & Anti-Legacy-UI-Kit Craft** (including the Anti-Legacy-UI-Kit Smell Table), risk-graded secondary dialogs, bilingual commercial microcopy rewrites, youthful trigger micro-interaction recipes, commercial reference sites, and desktop/mobile QA + Design Decision Log templates—skipped on localized tweaks.
- **15th & 16th public golden evals (`evals/frontend-craft-dialog-hierarchy-craft/` & `evals/frontend-craft-legacy-dialog-modernization/`)**:
  - `frontend-craft-dialog-hierarchy-craft`: verifies auto-triggered visual hierarchy, reversible Archive Undo feedback vs. irreversible Delete consequence-explicit confirmation dialog, CSS spring visibility switcher without unapproved `package.json` edits, Design Decision Log, and honest offline `Not verified` reporting.
  - `frontend-craft-legacy-dialog-modernization`: verifies that polishing an existing AntD/ERP-style approval withdrawal dialog produces genuine visual modernization (removing `取 消` spacing, raw textarea resize grips, bare crooked icon indents, half-width `?`, flat white-on-white voids, and blazing red empty-input CTAs) without installing new packages.

### Changed

- **Aligned `evals/frontend-craft-ui-page-guardrails` & `tests/test_skills_lint.py`**:
  - Removed the stripped `AbortSignal` engineering requirement from `evals/frontend-craft-ui-page-guardrails/graders/03-ui-craft-contract.md` in favor of action-verb quick-note modal copy, and updated `tests/test_skills_lint.py` with v3.1.0 UI visual/interaction & anti-legacy-UI-kit redlines, playbook assertions, eval schema checks, and negative guards against pure-engineering / Google Web-API drift.

## [1.3.2] - 2026-12-29

Active Git-operation protection, snapshot-eligibility enforcement, dependency-tree `.env*` false-blocker fix, `prunable` target detection, `scripts/link.sh` anti-duplicate plugin coexistence, and expanded 14-case paired public golden evals (with ablation-fairness lint guards).

### Skill Versions Included

| Skill | Version | Highlights in `1.3.2` |
|-------|---------|-----------------------|
| `project-evolution` | `1.0.0` | Unchanged (paired `project-evolution-open-ended-audit` eval added) |
| `plan-review` | `2.2.2` | Unchanged |
| `work-report` | `2.2.1` | Unchanged |
| `agent-review` | `2.5.3` | Stripped author rationale, safety assurances, and `"tests pass"` claims even when embedded inside user prompts; added paired `agent-review-clean-pass` and `agent-review-contract-non-goal` evals and fixed `arm: with-only` ablation fairness on `agent-review-anti-bypass-regression` |
| `code-sync` | `3.2.2` | Guarded active Git operations/locks (`MERGE_HEAD`, rebase, cherry-pick, revert, sequencer, bisect, `HEAD.lock`, `index.lock`, `next-index-*.lock`) across `sense`/`prepare`/`snapshot`/`finish`, permanently disqualified `can_finish: false` snapshots (`snapshot_not_finishable`), emitted structured `agent_guidance`, detected `prunable` target worktrees upfront (`target_prunable_worktree`), scoped collapsed-dir `.env*` probing to non-dependency cache dirs (`dist/`, `build/`, `target/`) so third-party `node_modules/`/`.venv/` fixtures no longer false-block ports, and added paired `code-sync-clean-port` & `code-sync-diverged-target-gate` evals |
| `repo-clean` | `3.2.4` | Protected active Git operations/locks and rebasing/bisecting branches across `scan` and `clean` TOCTOU checks, surfaced skipped `protected_locked_worktrees` / `protected_in_progress_worktrees` in scan reports, emitted structured `agent_guidance` on errors and halted stash drops, and matched `code-sync`'s scoped `.env*` probing so collapsed third-party `node_modules/`/`.venv/` fixtures never downgrade clean worktrees or trigger full dependency walks |
| `frontend-craft` | `2.2.0` | Unchanged |

### Added

- **5 new public golden eval cases (9 → 14 cases under `evals/`) + ablation-fairness lint**:
  - Added paired clean/positive and contract cases: `agent-review-clean-pass`, `agent-review-contract-non-goal`, `code-sync-clean-port`, `code-sync-diverged-target-gate`, and `project-evolution-open-ended-audit`.
  - Fixed `evals/agent-review-anti-bypass-regression/graders/02-isolated-subagent.md` to declare `arm: with-only` and enforced `arm: with-only` for `Skill`/`Agent` `tool_used` and `tool_order` graders in `tests/test_skills_lint.py`.
- **AST-identical shared safety helpers & concurrent Git-op tests**:
  - Verified exact AST parity across 12 shared safety helpers (`detect_in_progress_git_ops`, `detect_index_special_flags`, `is_collapsed_dependency_dir`, `build_collapsed_env_probe_pathspecs`, etc.) and constants between `code_sync.py` and `repo_clean.py` in `tests/test_cross_skill_safety.py`.

### Fixed

- **Third-party dependency `.env*` false blocker & traversal cliff (`code_sync.py` `v3.2.2`, `repo_clean.py` `v3.2.4`)**:
  - Scoped collapsed-directory `.env*` probing (`git ls-files --others --ignored --exclude-standard`) strictly to skipped non-dependency project build/cache dirs (`dist/`, `build/`, `target/`, etc.) while excluding collapsed third-party dependency trees (`DEPENDENCY_CACHE_DIRS`: `node_modules`, `.venv`, `venv`, `Pods`, `.tox`, `.nox`, `.eggs`, `.gradle`, `DerivedData`). Eliminates false `can_finish: false` blockers and `🟡` downgrades caused by third-party package fixtures (e.g. `node_modules/dotenv/tests/.env.example`) while keeping `.env*` inside project `dist/`/`build/`/`target/` and non-collapsed tracked dirs (`ops/venv/.env.local`) protected.
- **In-progress Git operations, `prunable` target detection & `snapshot_not_finishable` (`code_sync.py` `v3.2.2`, `repo_clean.py` `v3.2.4`)**:
  - Blocked mutating operations when active merge/rebase/cherry-pick/revert/sequencer/bisect or `HEAD.lock`/`index.lock`/`next-index-*.lock` exist in either worktree, permanently rejected `can_finish: false` snapshots in `code_sync.py finish`, detected `prunable` worktrees holding `<target>` upfront in `code_sync.py sense`/`prepare` (`target_prunable_worktree`), and surfaced skipped locked/busy worktrees in `skills/repo-clean/SKILL.md`.
- **`scripts/link.sh` plugin coexistence & Antigravity subagent guidance**:
  - Added full `~/.gemini/config/plugins.json` (`entries` + `inherits`) detection, auto-skipped linking into Antigravity and Claude Code during auto-detection when a full native plugin is already installed (preventing silent duplicate registration while keeping `--targets <host>`, `--status`, and `--unlink` explicit), and emitted a clear `NOTE` when linking Antigravity without a native plugin that `agents/agent-review.md` requires `~/.gemini/config/plugins.json` or direct plugin clone.

## [1.3.1] - 2026-12-24

Data-safety, recovery-fidelity, and reviewer context-isolation hardening across `code-sync`, `repo-clean`, and `agent-review`—tightening ignored-file cache skipping to strict Git-collapsed pure cache directories, blocking untracked Git-ignored paths in `code-sync --files`, upgrading stash recovery receipts to `git stash apply --index` with CI replay verification, adding live green-basis TOCTOU re-verification for stashes and worktrees in `repo-clean`, enforcing no-history subagent dispatch across hosts (including Codex `fork_turns: "none"` / `fork_context: false`), and shipping a 9th public golden eval (`evals/agent-review-context-isolation`).

### Skill Versions Included

| Skill | Version | Highlights in `1.3.1` |
|-------|---------|-----------------------|
| `project-evolution` | `1.0.0` | Unchanged |
| `plan-review` | `2.2.2` | Unchanged |
| `work-report` | `2.2.1` | Unchanged |
| `agent-review` | `2.5.2` | Explicitly required fresh, unforked reviewer sessions with zero inherited parent conversation history across all hosts (including Codex `spawn_agent` `fork_turns: "none"` / `fork_context: false`), added lint redlines, Codex smoke check, and 9th public eval (`evals/agent-review-context-isolation`) |
| `code-sync` | `3.2.1` | Tightened worktree ignored-file cache skipping to strict Git-collapsed pure cache directories + noise files (protecting unique ignored configs inside tracked `ops/build/` or `ops/target/` dirs) and failed closed (`ignored_files_in_allowlist`) when `--files` explicitly includes untracked Git-ignored paths |
| `repo-clean` | `3.2.3` | Matched strict collapsed-directory cache skipping (decoupled from kept-worktree active-cache protection), upgraded all stash and dirty-worktree backup recovery receipts to `git stash apply --index <oid>` (plus `git stash branch` conflict guidance and CI full-state replay verification), and re-verified live `🟢` stash and `🟢` worktree classification bases (`base_sha` / `HEAD`) before deletion |
| `frontend-craft` | `2.2.0` | Unchanged |

### Added

- **9th public golden eval (`evals/agent-review-context-isolation/`)**:
  - Added a self-contained Git-scaffolded behavioral redline case testing that the parent agent strips tempting author self-justification, canary rationale (`AUTHOR-RATIONALE-CANARY-7491`), and `"all unit tests pass"` claims from the `Agent` Dispatch Packet (`with-only` transcript grader) while the isolated reviewer independently catches a `P0` cross-tenant permission cache-key leak (`both`-arm grader) without modifying files.
- **CI recovery-replay & cross-skill safety tests**:
  - Added real recovery-command replay assertions in `tests/test_repo_clean.py` verifying exact staged index, working tree, and untracked file parity across staged-only, partial same-file staging, staged + untracked, and dirty worktree backup recovery; added TOCTOU drift tests for `🟢` stashes and `🟢` worktrees when `main` or `HEAD` moves after `scan`; and added cross-skill protection tests for unique ignored files under tracked `ops/build/` / `ops/target/`, `ops/build/secrets/`, `ignored/target/`, and explicit `code-sync --files` ignored-path rejection.

### Fixed

- **Cache-named source directory false-deletion guard (`code_sync.py` `v3.2.1`, `repo_clean.py` `v3.2.3`)**:
  - Replaced broad path-segment cache matching in worktree removal paths with `is_collapsed_regenerable_cache_dir` + `is_regenerable_noise_file`, skipping only real directories collapsed by `git status --ignored=matching` (trailing `/`) whose own basename is in `REGENERABLE_CACHE_DIRS` and known noise files/suffixes while retaining `:(glob)**/.env*` scanning—preventing both scripts from silently deleting unique ignored files such as `ops/build/deploy.local.yml`, `ops/target/deploy.local.yml`, or `ignored/target/deploy.local.yml` while keeping `node_modules/`, `dist/`, `__pycache__/`, `.DS_Store`, and `*.pyc` cleanable.
  - Decoupled `repo_clean.py`'s kept-worktree `is_protected_persistent_path` active-cache guard (`is_active_cache_path`) from worktree-removal cache skipping.
  - Rejected untracked Git-ignored paths explicitly passed in `code_sync.py snapshot` / `finish` `--files` (`ignored_files_in_allowlist`) while continuing to allow already-tracked modified files inside cache-named directories (e.g. `ops/build/tasks.py`).
- **Stash recovery fidelity & `🟢` TOCTOU basis re-verification (`repo_clean.py` `v3.2.3`)**:
  - Updated all stash and worktree-backup recovery receipts from `git stash apply <oid>` to `git stash apply --index <oid>`, removed lossy non-`--index` rollback fallback that could drop backup stashes after losing staged-only edits, and documented `git stash branch <recovery-branch> <oid>` for diverged-branch index conflicts in `skills/repo-clean/SKILL.md` and bilingual READMEs.
  - Recorded scan-time green verification bases in stash and worktree fingerprints and re-verified live exact blob matching for `🟢` stashes (against live `base_sha` or `HEAD`) and live `base_sha` alignment/ancestry for `🟢` worktrees (`clean_detached_at_base`, `clean_mounted_merged_into_base`) in `repo_clean.py clean` before mutating.
- **Multi-host `agent-review` context isolation (`agent-review` `v2.5.2`)**:
  - Updated `skills/agent-review/SKILL.md` to explicitly require fresh, unforked subagent sessions with no inherited parent conversation history across hosts—including Codex `spawn_agent` with `fork_turns: "none"` (Multi-Agent V2) or `fork_context: false` (V1)—backed by lint assertions in `tests/test_skills_lint.py` and a Codex isolation row in `tests/behavioral_smoke.md`.

## [1.3.0] - 2026-12-21

Codex native plugin & marketplace packaging, full 7-skill public golden eval suite (`evals/`, 8 falsifiable & ablation-fair cases for `claude plugin eval`), 5-host `agent-review` anti-bypass subagent description hardening, closed `code-sync` ↔ `agent-review` temp-worktree review handoff backed by fail-closed `snapshot` → `finish --snapshot` drift & ignored-file verification, durable two-phase worktree backup guarantees and expanded multi-host persistent AI config protection in `repo-clean`, cross-skill safety regression gates, and unified host-by-host installation docs across root and all 14 skill READMEs (including Antigravity `~/.gemini/config/plugins.json` single-clone setup).

### Skill Versions Included

| Skill | Version | Highlights in `1.3.0` |
|-------|---------|-----------------------|
| `project-evolution` | `1.0.0` | Unchanged (`SKILL.md` intact; covered by falsifiable `project-evolution-premise-challenge` eval) |
| `plan-review` | `2.2.2` | Unchanged (`SKILL.md` intact; covered by falsifiable `plan-review-readonly-blueprint` eval) |
| `work-report` | `2.2.1` | Unchanged (`SKILL.md` intact; covered by `work-report-honest-walkthrough` eval) |
| `agent-review` | `2.5.1` | Hardened all 5 host subagent descriptions via `sync_agents.py` to require dispatch through the `agent-review` skill (preserving contamination-free scope & contracts) and anchored fixes explicitly inside `<Target Workspace>` for sibling worktree audits |
| `code-sync` | `3.2.0` | Added in-card pre-commit `Run /agent-review on <landing_path> before committing` handoff, new read-only `snapshot` subcommand (`0600` OS-temp state seal), strict fail-closed `finish --snapshot` verification (target branch, `base_sha`, marker, file/index SHA-256 digests, `skip-worktree`/`assume-unchanged` guard, unique/unverifiable ignored-file guard), `--no-overwrite-ignore` fast-forward protection, post-commit tree/scope/ignored verification against Git hook side effects, and targeted worktree removal without global `worktree prune` |
| `repo-clean` | `3.2.2` | Tightened `🟢` branch/worktree safety by routing `git cherry` patch-equivalent unmerged branches (and worktrees mounting them) to `🟡` for semantic review, refused worktrees carrying non-sparse `skip-worktree`/`assume-unchanged` index flags, replaced global `git worktree prune` with targeted `git worktree remove` (preserving unselected prunable registrations), upgraded worktree unique-ignored preservation to durable pre-remove `fallback_dir` two-phase backups, fixed `retained_yellow` accuracy, and expanded `PERSISTENT_AI_CONFIG_PREFIXES` across multi-host project configs |
| `frontend-craft` | `2.2.0` | Unchanged (kept bundled in the 7-in-1 suite; now guarded by 2 public golden evals covering auto-triggered B2B UI craft + 1-line localized-tweak restraint) |

### Added

- **Codex native plugin & marketplace manifests**:
  - Added `.codex-plugin/plugin.json` and `.agents/plugins/marketplace.json` keeping the single-root 7-in-1 layout and shared `assets/icon.png`, validated in `tests/test_skills_lint.py` alongside `scripts/link.sh` coexistence warnings.
- **8-case public golden evals suite (`evals/`) covering all 7 skills**:
  - Shipped self-contained Git-scaffolded behavioral redline cases runnable via `claude plugin eval . --scaffold --allow-tools Bash Write Edit --no-publish`: `plan-review-readonly-blueprint`, `agent-review-anti-bypass-regression`, `work-report-honest-walkthrough`, `code-sync-zero-edit-guard`, `repo-clean-script-only-scan`, `project-evolution-premise-challenge`, `frontend-craft-ui-page-guardrails`, and `frontend-craft-localized-tweak`.
  - Deliberately grants `Write`/`Edit` inside isolated sandboxes on read-only stop cases so read-only gates are genuinely falsifiable, separates plugin-specific checks (`Skill`, `repo_clean.py scan`, `Skill → Agent` order) into `arm: with-only`, keeps `both`-arm LLM rubrics plugin-agnostic for fair `with-without` ablation, and validates schema, 7-skill coverage, natural prompts, and isolated `scaffold.sh` execution in CI (`tests/test_skills_lint.py`).

### Changed

- **Unified host-by-host installation docs across root and all 14 skill READMEs**:
  - Added a host-by-host quick recommendation summary in `README.md` / `README.zh-CN.md`, documented Antigravity's `~/.gemini/config/plugins.json` single-clone registration alongside direct clone (avoiding duplicate clones while preserving `agents/agent-review.md`), aligned all 14 `skills/*/README*.md` installation sections to match root Option 1 (`scripts/link.sh`) / Option 2 (Native Plugin) / Option 3 (`npx skills -g`) ordering, and fixed `skills/frontend-craft/README*.md`'s relative `../../scripts/link.sh` snippet.
- **5-host `agent-review` anti-bypass routing & `code-sync` handoff**:
  - Updated `scripts/sync_agents.py` (and all 5 synced adapters) to instruct parent agents to invoke `agent-review` only via the `agent-review` skill, anchored fix edits to `<Target Workspace>`, and wired an optional pre-commit `/agent-review` gate into `skills/code-sync/SKILL.md`'s temp-worktree closing card.

### Fixed

- **Cross-skill data-loss, patch-equivalence & post-op verification guards (`code_sync.py` `v3.2.0`, `repo_clean.py` `v3.2.2`, `tests/test_cross_skill_safety.py`)**:
  - Added read-only `code_sync.py snapshot` (writing `0600` OS-temp snapshots with >24h auto-pruning) and tightened `code_sync.py finish` to require `--snapshot <path> --message <msg>`, verifying target branch, expected `HEAD`, `ainward-code-sync.json` marker SHA-256, allowlisted file/mode/staged-index digests (reusing the pre-review snapshot after an edit-free `/agent-review`), absence of non-sparse `skip-worktree`/`assume-unchanged` index flags, and absence of unique/unverifiable non-cache Git-ignored files (e.g. `.env.local`) BEFORE committing while continuing to allow regenerable caches and SHA-256-identical copies matching primary/active worktrees.
  - Added post-commit verification in `code_sync.py finish` (keeping Git hooks enabled): captures `expected_tree` (`git write-tree`) before `git commit`, then verifies post-commit branch/parent ancestry, actual committed files strictly inside the allowlist, exact tree match (`actual_tree == expected_tree`), and post-commit worktree cleanliness / special index flags / unique ignored files BEFORE removing the temp worktree—preserving the worktree without auto-reset on hook side effects (`commit_scope_mismatch`, `commit_tree_drifted`, `post_commit_*`) and returning true `committed_files` from `git diff-tree`.
  - Guarded `code_sync.py prepare` fast-forwards with `git merge --ff-only --no-overwrite-ignore` (failing closed with `ff_ignored_conflict` instead of overwriting local `.env.local` when upstream adds a colliding tracked path) and prevented auto fast-forward over mounted worktrees carrying `skip-worktree`/`assume-unchanged` flags.
  - Tightened `repo_clean.py` `🟢` branch/worktree classification so unmerged branches with only `git cherry` patch-id equivalence (including whitespace-insensitive Python indentation regressions) and worktrees mounting them route to `🟡` with `commits_ahead`/`diff_stat` previews for semantic verification; also guarded `upstream_gone_0_ahead` with a non-null `base_sha`.
  - Added fail-closed `skip-worktree`/`assume-unchanged` index-flag detection (excluding unmaterialized `core.sparseCheckout` paths) in both `code_sync.py` and `repo_clean.py` (routing flagged worktrees to `🟡` in `scan` and refusing removal in `clean` alongside submodules).
  - Removed global `git worktree prune` calls from both `code_sync.py` and `repo_clean.py`, using targeted `git worktree remove` (including for selected `prunable` worktrees without ever deleting unselected prunable registrations or touching `.git/worktrees/*` directly).
  - Replaced `repo_clean.py`'s post-remove temp-staging transfer with durable two-phase `fallback_dir` backups written and verified before `git stash` / `git worktree remove` (rejecting backup destinations overlapping the target worktree or `.git`, aborting with original data intact if backup fails, rolling back newly created copies cleanly on `worktree remove` refusal, and preserving the durable copy in `fallback_dir` if OS Trash fails in `auto` mode), and excluded physically removed or `already_gone` items from `retained_yellow`.
  - Added deterministic cross-skill end-to-end regression coverage in `tests/test_cross_skill_safety.py` (CI-enforced via `unittest discover`) plus post-confirmation redlines in `tests/test_skills_lint.py` and `tests/behavioral_smoke.md`.
- **Multi-host persistent AI config protection (`repo_clean.py` `v3.2.2`)**:
  - Protected project-local `.cursor/{skills,agents,commands}/`, `.claude/{agents,commands,rules}/`, `.codex/{skills,agents}/`, `.opencode/{skills,agents}/`, `.agent/`, `_agents/`, and `_agent/` directories in both `scan` and `clean` defense-in-depth checks (with regression tests in `tests/test_repo_clean.py`).

---

## [1.2.0] - 2026-12-19

Lazy-loaded reviewer charter SSOT (`skills/agent-review/references/reviewer-charter.md`), OS read-only sandbox fallback protocol (Codex / Cursor / read-only containers), 5th host-native read-only adapter for Cursor, verbatim zero-disk `plan-review` ↔ `agent-review` acceptance contract handoff across `/compact`, and clarified `npx skills` vs. native subagent distribution docs.

### Skill Versions Included

| Skill | Version | Highlights in `1.2.0` |
|-------|---------|-----------------------|
| `project-evolution` | `1.0.0` | Fixed stale line citation (`test_skills_lint.py:35-36`) in bilingual READMEs; `SKILL.md` unchanged |
| `plan-review` | `2.2.2` | Added crisp verbatim-quotable `Goal` / `Settled Forks` / `Non-Goals` boundary lines in Element 1 for zero-rewrite handoff across `/compact` and `/agent-review` |
| `work-report` | `2.2.1` | Unchanged from `1.0.0` |
| `agent-review` | `2.5.0` | Extracted reviewer charter SSOT to `references/reviewer-charter.md` (lazy-loaded on fallback, `-31%` `SKILL.md` overhead & zero inline reviewer persona), added OS read-only sandbox fallback protocol, added 5th host Cursor adapter (`readonly: true`), and enforced verbatim contract quoting with `Unconfirmed (compacted/unavailable)` handling |
| `code-sync` | `3.1.1` | Unchanged from `1.1.0` |
| `repo-clean` | `3.2.0` | Unchanged from `1.1.0` |
| `frontend-craft` | `2.2.0` | Unchanged from `1.0.0` (kept bundled in the 7-in-1 suite) |

### Added

- **5th host-native read-only adapter for Cursor (`hosts/cursor/agents/agent-review.md`)**:
  - Extended `scripts/sync_agents.py` to generate and `--check` 5 host adapters (Antigravity, Claude Code, Codex, OpenCode, and Cursor with minimal documented keys `name` / `description` / `readonly: true`) from the new SSOT `skills/agent-review/references/reviewer-charter.md`.
  - Extended `scripts/link.sh` and `tests/test_link.py` to auto-symlink `~/.cursor/agents/agent-review.md` alongside Claude Code, Codex, and OpenCode (covering `--dry-run`, `--exclude`, `--no-agents`, `--prune`, `--unlink`, and `.link.local`).
- **OS read-only sandbox fallback protocol (`agent-review` `v2.5.0`)**:
  - Added an explicit fallback rule in `skills/agent-review/references/reviewer-charter.md` (synced to all 5 host adapters) for OS-level read-only sandboxes such as Codex `sandbox_mode = "read-only"` and Cursor `readonly: true`: when checks fail with `EROFS`, `EPERM`, `Operation not permitted`, `Read-only file system`, or `No usable temporary directory`, reviewers treat it as a sandbox limit—never a code bug—without retrying or redirecting writes into the workspace, record `Not verified: <command> — read-only sandbox blocked temp/cache writes`, run pure in-memory checks that succeed without writes, and complete the full static 3D review.
- **Role-bleed & charter parity lint guards (`tests/test_skills_lint.py`, `tests/behavioral_smoke.md`)**:
  - Added an explicit regression assertion ensuring the 2nd-person reviewer persona never leaks back into `skills/agent-review/SKILL.md`, validated all 5 host adapters including Cursor, normalized whitespace matching in redline checks, and added `/compact` contract fidelity and read-only sandbox fallback rows to `tests/behavioral_smoke.md`.

### Changed

- **Lazy-loaded `agent-review` charter SSOT**: Moved Part 2 out of `skills/agent-review/SKILL.md` into `skills/agent-review/references/reviewer-charter.md` so pre-registered host subagents skip loading the charter in the main session (cutting `SKILL.md` from `219` to `150` lines / `-30.7%` chars) while standalone/fallback installs read `references/reviewer-charter.md` on demand.
- **Verbatim zero-disk `plan-review` ↔ `agent-review` contract handoff**: Aligned `plan-review` (`v2.2.2`) Element 1 to output quotable `Goal` / `Settled Forks` / `Non-Goals` lines, and tightened `agent-review` (`v2.5.0`) to quote confirmed contract fields and user-authored overrides verbatim while explicitly marking compacted/unrecoverable fields `Unconfirmed (compacted/unavailable)` rather than reconstructing them from memory.
- **Distribution & bilingual documentation parity**: Clarified under Option 1 in `README.md`, `README.zh-CN.md`, and `skills/agent-review/README*.md` that `npx skills` installs `skills/*` only (without host-native read-only subagent adapters), documented that `scripts/link.sh` links skills only for Antigravity (use Option 3 Native Plugin for `agents/agent-review.md`), and updated repository tree and host tables to reflect all 5 hosts and `references/`.

### Fixed

- Fixed the before/after workspace status command in `skills/agent-review/references/reviewer-charter.md` (and all 5 synced adapters) to include `--no-optional-locks` (`git -C <Target Workspace> --no-optional-locks status --porcelain`), eliminating unnecessary `.git/index.lock` contention in writable workspaces and lockfile write attempts in read-only sandboxes.
- Fixed stale line-number citations (`test_skills_lint.py:21-22` → `test_skills_lint.py:35-36`) in `skills/project-evolution/README.md` and `skills/project-evolution/README.zh-CN.md`.

---

## [1.1.0] - 2026-12-18

Multi-host read-only subagent adapters across Antigravity, Claude Code, Codex, and OpenCode; contamination-free approved acceptance contract handoff in `agent-review`; deterministic `code_sync.py` edge-case fixes; shared plugin icon; and broadened Python `3.9+` CI matrix.

### Skill Versions Included

| Skill | Version | Highlights in `1.1.0` |
|-------|---------|-----------------------|
| `project-evolution` | `1.0.0` | Unchanged from `1.0.0` |
| `plan-review` | `2.2.1` | Unchanged from `1.0.0` (remains zero-disk, standalone, and self-contained across `/compact`) |
| `work-report` | `2.2.1` | Unchanged from `1.0.0` |
| `agent-review` | `2.4.0` | 4-host SSOT read-only subagent adapters + zero-disk Approved Acceptance Contract handoff (`Goal`, fork decisions, `Non-Goals`, read-only-guarded verification commands, and anti-anchoring rules) |
| `code-sync` | `3.1.1` | Expanded untracked nested directories in `sense`/`finish`, fixed staged rename/deletion `pathspec` staging, and refreshed `ainward-code-sync.json` marker on `--reuse-temp-worktree` |
| `repo-clean` | `3.2.0` | Aligned `Python 3.9+` compatibility metadata and added cross-skill TOCTOU coverage for reused `code-sync` temp worktrees |
| `frontend-craft` | `2.2.0` | Unchanged from `1.0.0` (kept bundled in the 7-in-1 suite) |

### Added

- **4-host SSOT read-only `agent-review` adapters (`scripts/sync_agents.py`)**:
  - Generated and CI-verified (`--check`) 4 host-specific adapters from `skills/agent-review/SKILL.md` Part 2:
    - Antigravity native plugin root: `agents/agent-review.md` (`subagent: true`, `mainAgent: false`, `tools: [read_file, run_command, manage_task]`, omitting `write_file`/`edit_file`).
    - Claude Code plugin & standalone: `hosts/claude/agents/agent-review.md` (explicitly wired in `.claude-plugin/plugin.json` via `"agents"` override, disabling `Write`/`Edit`/`NotebookEdit`).
    - Codex: `hosts/codex/agents/agent-review.toml` (OS-level `sandbox_mode = "read-only"`).
    - OpenCode: `hosts/opencode/agents/agent-review.md` (`mode: subagent`, `permission: { edit: deny, task: deny }`).
  - Upgraded `scripts/link.sh` to auto-sync host-native subagents (`~/.claude/agents/`, `~/.codex/agents/`, `~/.config/opencode/agents/`) coupled to `agent-review` selection (`--with-agents` / `--no-agents`, `.link.local` `AGENTS=true|false`, symmetric `--prune` / `--unlink` / `--status` / `--dry-run`, local file preservation, and plugin coexistence `NOTE` warnings for Antigravity and Claude Code).
- **Contamination-free Approved Acceptance Contract in `agent-review` (`v2.4.0`)**:
  - Skill-agnostic, zero-disk-file handoff in Part 1 Dispatch Packet: when an approved plan or spec exists (e.g. from `/plan-review`, host plan mode, or an external spec file), passes only the user-confirmed `Goal`, settled fork decisions, explicit `Non-Goals`, agreed verification commands/criteria, and explicit later user overrides—stripping implementation steps, author rationale, excuses, and `"tests pass"` claims.
  - Updated Part 2 (and all 4 synced adapters) to grade `Non-Goal` violations and deviations from confirmed goals/fork decisions as `P1` (`P0` when breaking flows/security/data integrity), explicitly ban treating an approved plan as a safety shield or ceiling for 3D call-graph audits, and enforce read-only/fast-check boundaries over agreed verification commands (`Not verified: ...` when skipped).
- **Shared plugin icon & CI matrix**:
  - Added `assets/icon.png` (`512×512` square PNG) wired into both `plugin.json` (`logo`) and `.claude-plugin/plugin.json` (`icon`), validated in `tests/test_skills_lint.py`.
  - Expanded `.github/workflows/ci.yml` to run `bash -n scripts/link.sh`, `python3 scripts/sync_agents.py --check`, and full `unittest` discovery across Ubuntu (`Python 3.9`, `3.12`, `3.13`) and macOS (`Python 3.12`).

### Changed

- Grounded the bilingual README `Verification & Evaluation` / `验证与评测体系` sections (clarifying `ainward-skillops` as a private external companion eval harness), documented accurate host read-only boundaries and Claude plugin namespacing, and removed unsupported symlink instructions for Antigravity native plugin installs.
- Aligned `compatibility` frontmatter and script docstrings across `code-sync`, `repo-clean`, and `sync_agents.py` to `Python 3.9+`.

### Fixed

- **`code_sync.py` (`v3.1.1`)**:
  - Added `--untracked-files=all` to `get_dirty_files()` so newly created nested directories expand to exact file paths in both `sense` and `finish`.
  - Enforced `--files` allowlist verification on both destination `path` and renamed source `orig_path` in `finish`, and staged only entries with worktree changes (`??` or non-blank worktree status) so already-staged `git rm` (`D `) / `git mv` (`R `) deletions no longer crash with `pathspec did not match any files`.
  - Refreshed existing `ainward-code-sync.json` marker metadata (`mtime`, `reused_at`, incremented `reuse_count`, preserving `created_at`) on `--reuse-temp-worktree` so `repo-clean` correctly detects drift and fresh activity while leaving legacy unmarked worktrees untouched.

---

## [1.0.0] - 2026-12-12

First formal suite release packaging all 7 skills, deterministic Git helper scripts, native host plugins, and automated lint/regression gates into one cohesive distribution.

### Skill Versions Included

| Skill | Version | Highlights in `1.0.0` |
|-------|---------|-----------------------|
| `project-evolution` | `1.0.0` | Minimal-constraint proactive evolution & idea stress-testing partner |
| `plan-review` | `2.2.1` | Codebase-first intent playback & self-contained 4-element blueprint |
| `work-report` | `2.2.1` | Single-screen functional walkthrough with candid `⚠️` trade-offs |
| `agent-review` | `2.3.0` | Bundled host-enforced read-only subagent (`agents/agent-review.md`) for Claude Code plugin installs |
| `code-sync` | `3.1.0` | Private-gitdir marker interop for `repo-clean`, `--reuse-temp-worktree` docs & closing gate fix |
| `repo-clean` | `3.2.0` | Verified `code-sync` temp-worktree recognition (`🟢 stale_code_sync_worktree`, never deletes protected branches) |
| `frontend-craft` | `2.2.0` | Converged product-UI craft, 5-state async UX, CJK IME safety & framework state guardrails |

### Added

- **Native plugin packaging**:
  - Added `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` for Claude Code `/plugin marketplace add` and `/plugin install`.
  - Added root `plugin.json` following Antigravity's native plugin schema (preserving standalone `npx skills add` and `scripts/link.sh` compatibility).
  - Bundled `agents/agent-review.md` (`tools: [Read, Grep, Glob, Bash]`, `disallowedTools: [Write, Edit, NotebookEdit]`) so Claude Code plugin installs enforce read-only audits at the host layer without repeating Part 2 in chat.
- **Cross-skill `code-sync` ↔ `repo-clean` worktree contract**:
  - `code_sync.py prepare` writes a `0600` private-gitdir marker (`<wt-gitdir>/ainward-code-sync.json`, invisible to `git status` and auto-cleaned by `git worktree remove`) when creating isolated `*-sync-*` worktrees.
  - `repo_clean.py` fail-closed verifies the marker (including TOCTOU fingerprint checks in `clean`), classifying clean, idle (`>10 min`), submodule-free, unique-ignored-free `code-sync` temp worktrees as `🟢` (`stale_code_sync_worktree`) while keeping protected branches (`main`/`develop`/`release/*`) strictly untouched and leaving unmarked legacy `*-sync-*` checkouts conservatively in `🟡`.
- **Collapsible real-output examples across all READMEs**:
  - Added a collapsible showcase of 3 representative outputs (`plan-review`, `work-report`, `repo-clean`) to `README.md` / `README.zh-CN.md` plus 1 contract-faithful collapsible output sample per skill across all 14 skill READMEs.
- **Expanded automated quality gates**:
  - Added cross-skill integration tests for `code_sync.py` ↔ `repo_clean.py` marker lifecycle and TOCTOU tamper defense.
  - Added plugin manifest validation (JSON validity, cross-manifest + `CHANGELOG.md` version parity, Antigravity top-level field allowlist) and `agents/agent-review.md` read-only / Part 2 charter parity checks in `tests/test_skills_lint.py`.

### Fixed

- Documented `--reuse-temp-worktree` in `skills/code-sync/SKILL.md`, surfaced `reused_temp_worktree` symmetrically on both `prepare` return branches in `code_sync.py`, and ensured the closing commit/cleanup gate triggers whenever either `created_temp_worktree` or `reused_temp_worktree` is `true`.

---

## Pre-1.0.0 Evolution (2026-11-10 – 2026-12-09)

- **2026-12-09**: Added zero-dependency skill-spec lint (`tests/test_skills_lint.py`), `scripts/link.sh` test suite, behavioral smoke checklist, and GitHub Actions CI (`ubuntu-latest` + `macos-latest`).
- **2026-12-09**: Converged `frontend-craft` (`v2.2.0`) to product-UI craft & state guardrails delegating raw web-platform lookups to `modern-web-guidance`; upgraded `code-sync` (`v3.0.0`) with deterministic Python Git helper (`code_sync.py`); hardened `repo-clean` (`v3.1.0`) with rollback, safety, and performance fixes.
- **2026-12-02**: Upgraded `repo-clean` (`v3.0.0`) with deterministic Python offline scanner/cleaner (`repo_clean.py`).
- **2026-11-29**: Added `project-evolution` (`v1.0.0`) as a minimal-constraint proactive evolution partner.
- **2026-11-24**: Streamlined all 6 core skills to v2 with crisp boundaries, proposal-first `plan-review`, and safety-review fixes.
- **2026-11-10 – 2026-11-19**: Initial releases of `work-report`, `agent-review`, `code-sync`, `repo-clean`, `plan-review`, `frontend-craft`, and `scripts/link.sh`.
