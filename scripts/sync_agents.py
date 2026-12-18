#!/usr/bin/env python3
"""Generate or verify host-specific read-only agent-review adapters from SSOT.

Single Source of Truth (SSOT):
  skills/agent-review/SKILL.md -> Part 2 (Independent Reviewer Charter)

Generated host adapters:
  - agents/agent-review.md                  (Antigravity native plugin root)
  - hosts/claude/agents/agent-review.md     (Claude Code plugin & ~/.claude/agents/)
  - hosts/codex/agents/agent-review.toml    (Codex ~/.codex/agents/, OS read-only sandbox)
  - hosts/opencode/agents/agent-review.md   (OpenCode V2 ~/.config/opencode/agents/)

Zero third-party dependencies (Python 3.9+ standard library only).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Dict, List, Sequence, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SSOT_SKILL_PATH = REPO_ROOT / "skills" / "agent-review" / "SKILL.md"
PART2_HEADING = "## Part 2: Independent Reviewer Charter (Subagent Specification)"

AGENT_NAME = "agent-review"
AGENT_DESCRIPTION = (
    'Independent read-only full-chain code and 3D call-graph regression reviewer '
    '("fix A, break B"). Never modifies repository files.'
)
AGENT_DESCRIPTION_YAML = (
    "description: >-\n"
    "  Independent read-only full-chain code and 3D call-graph regression reviewer\n"
    '  ("fix A, break B"). Never modifies repository files.'
)


def extract_part2_charter(skill_path: pathlib.Path = SSOT_SKILL_PATH) -> str:
    """Extract the exact Part 2 reviewer charter body from skills/agent-review/SKILL.md."""
    text = skill_path.read_text(encoding="utf-8")
    if PART2_HEADING not in text:
        raise ValueError(f"Missing {PART2_HEADING!r} in {skill_path}")
    charter = text.split(PART2_HEADING, 1)[1].strip()
    if not charter:
        raise ValueError(f"Empty Part 2 charter in {skill_path}")
    return charter


def escape_toml_multiline_basic(value: str) -> str:
    """Escape a string for safe inclusion inside a TOML multiline basic string (\"\"\"...\"\"\")."""
    escaped = value.replace("\\", "\\\\")
    # Escape triple quotes so they never prematurely close the TOML literal.
    escaped = escaped.replace('"""', '""\\"')
    if escaped.endswith('"'):
        escaped = escaped[:-1] + '\\"'
    return escaped


def render_antigravity_agent(charter: str) -> str:
    return (
        "---\n"
        f"name: {AGENT_NAME}\n"
        f"{AGENT_DESCRIPTION_YAML}\n"
        "subagent: true\n"
        "mainAgent: false\n"
        "tools:\n"
        "  - read_file\n"
        "  - run_command\n"
        "  - manage_task\n"
        "---\n\n"
        f"{charter}\n"
    )


def render_claude_agent(charter: str) -> str:
    return (
        "---\n"
        f"name: {AGENT_NAME}\n"
        f"{AGENT_DESCRIPTION_YAML}\n"
        "tools:\n"
        "  - Read\n"
        "  - Grep\n"
        "  - Glob\n"
        "  - Bash\n"
        "disallowedTools:\n"
        "  - Write\n"
        "  - Edit\n"
        "  - NotebookEdit\n"
        "---\n\n"
        f"{charter}\n"
    )


def render_codex_agent(charter: str) -> str:
    desc_toml = json.dumps(AGENT_DESCRIPTION, ensure_ascii=False)
    body_toml = escape_toml_multiline_basic(charter)
    return (
        "# Generated from skills/agent-review/SKILL.md Part 2 via scripts/sync_agents.py.\n"
        "# Do not edit manually; update SKILL.md Part 2 and rerun scripts/sync_agents.py.\n"
        f'name = "{AGENT_NAME}"\n'
        f"description = {desc_toml}\n"
        'sandbox_mode = "read-only"\n'
        'developer_instructions = """\n'
        f"{body_toml}"
        '"""\n'
    )


def render_opencode_agent(charter: str) -> str:
    # OpenCode derives agent ID from filename (`agent-review.md`). Use singular `permission:`
    # map syntax (verified against OpenCode 1.x / current V2 fallback, avoiding V2 array
    # runner-merge regressions) with strictly documented keys only.
    return (
        "---\n"
        f"{AGENT_DESCRIPTION_YAML}\n"
        "mode: subagent\n"
        "permission:\n"
        "  edit: deny\n"
        "  task: deny\n"
        "---\n\n"
        f"{charter}\n"
    )


def expected_outputs(repo_root: pathlib.Path = REPO_ROOT) -> Dict[pathlib.Path, str]:
    charter = extract_part2_charter(repo_root / "skills" / "agent-review" / "SKILL.md")
    return {
        repo_root / "agents" / "agent-review.md": render_antigravity_agent(charter),
        repo_root / "hosts" / "claude" / "agents" / "agent-review.md": render_claude_agent(charter),
        repo_root / "hosts" / "codex" / "agents" / "agent-review.toml": render_codex_agent(charter),
        repo_root / "hosts" / "opencode" / "agents" / "agent-review.md": render_opencode_agent(charter),
    }


def sync_or_check(repo_root: pathlib.Path = REPO_ROOT, *, check_only: bool = False) -> Tuple[List[str], List[str]]:
    """Returns (updated_or_drifted_relpaths, ok_relpaths)."""
    changed: List[str] = []
    ok: List[str] = []
    for path, content in expected_outputs(repo_root).items():
        rel = str(path.relative_to(repo_root))
        existing = path.read_text(encoding="utf-8") if path.is_file() else None
        if existing == content:
            ok.append(rel)
            continue
        changed.append(rel)
        if not check_only:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    return changed, ok


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sync_agents.py",
        description="Sync or check host-specific agent-review adapters against skills/agent-review/SKILL.md Part 2.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify all host adapters match SKILL.md Part 2 without modifying files (exit 1 on drift).",
    )
    args = parser.parse_args(argv)

    changed, ok = sync_or_check(REPO_ROOT, check_only=args.check)
    if args.check:
        if changed:
            print("Drifted or missing host agent adapters (run `python3 scripts/sync_agents.py`):", file=sys.stderr)
            for rel in changed:
                print(f"  - {rel}", file=sys.stderr)
            return 1
        print(f"OK: all {len(ok)} host agent adapters are in sync with skills/agent-review/SKILL.md Part 2.")
        return 0

    for rel in changed:
        print(f"UPDATED {rel}")
    for rel in ok:
        print(f"OK      {rel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
