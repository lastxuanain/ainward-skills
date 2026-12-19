# Changelog

All notable suite-level milestones for **Ainward Skills** are documented in this file.

Suite releases follow [Semantic Versioning](https://semver.org/) starting at `1.0.0`, while each individual skill under `skills/<name>/SKILL.md` continues to evolve its own `metadata.version` independently.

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
