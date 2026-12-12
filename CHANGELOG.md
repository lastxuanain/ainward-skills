# Changelog

All notable suite-level milestones for **Ainward Skills** are documented in this file.

Suite releases follow [Semantic Versioning](https://semver.org/) starting at `1.0.0`, while each individual skill under `skills/<name>/SKILL.md` continues to evolve its own `metadata.version` independently.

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
