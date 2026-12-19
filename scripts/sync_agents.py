#!/usr/bin/env python3
"""Generate or verify host-specific read-only agent-review adapters from SSOT.

Single Source of Truth (SSOT):
  skills/agent-review/references/reviewer-charter.md

Generated host adapters:
  - agents/agent-review.md                  (Antigravity native plugin root)
  - hosts/claude/agents/agent-review.md     (Claude Code plugin & ~/.claude/agents/)
  - hosts/codex/agents/agent-review.toml    (Codex ~/.codex/agents/, OS read-only sandbox)
  - hosts/opencode/agents/agent-review.md   (OpenCode V2 ~/.config/opencode/agents/)
  - hosts/cursor/agents/agent-review.md     (Cursor ~/.cursor/agents/, readonly: true)

Zero third-party dependencies (Python 3.9+ standard library only).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Dict, List, Sequence, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SSOT_CHARTER_PATH = REPO_ROOT / "skills" / "agent-review" / "references" / "reviewer-charter.md"
CHARTER_HEADING = "# Independent Reviewer Charter"

AGENT_NAME = "agent-review"
AGENT_DESCRIPTION = (
    'Read-only 3D call-graph regression reviewer ("fix A, break B"). '
    'Invoke only via the agent-review skill for contamination-free scope & contracts. '
    'Never modifies repository files.'
)
AGENT_DESCRIPTION_YAML = (
    "description: >-\n"
    '  Read-only 3D call-graph regression reviewer ("fix A, break B"). Invoke only\n'
    "  via the agent-review skill for contamination-free scope & contracts. Never\n"
    "  modifies repository files."
)


def load_reviewer_charter(charter_path: pathlib.Path = SSOT_CHARTER_PATH) -> str:
    """Load the exact reviewer charter from skills/agent-review/references/reviewer-charter.md."""
    if not charter_path.is_file():
        raise FileNotFoundError(f"Missing SSOT reviewer charter: {charter_path}")
    charter = charter_path.read_text(encoding="utf-8").strip()
    if not charter:
        raise ValueError(f"Empty reviewer charter in {charter_path}")
    if not charter.startswith(CHARTER_HEADING):
        raise ValueError(f"Reviewer charter in {charter_path} must start with {CHARTER_HEADING!r}")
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
        "# Generated from skills/agent-review/references/reviewer-charter.md via scripts/sync_agents.py.\n"
        "# Do not edit manually; update references/reviewer-charter.md and rerun scripts/sync_agents.py.\n"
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


def render_cursor_agent(charter: str) -> str:
    # Cursor subagents (~/.cursor/agents/<name>.md): minimal strictly documented keys only.
    # `model` defaults to `inherit` and `is_background` defaults to `false`.
    return (
        "---\n"
        f"name: {AGENT_NAME}\n"
        f"{AGENT_DESCRIPTION_YAML}\n"
        "readonly: true\n"
        "---\n\n"
        f"{charter}\n"
    )


def expected_outputs(repo_root: pathlib.Path = REPO_ROOT) -> Dict[pathlib.Path, str]:
    charter = load_reviewer_charter(
        repo_root / "skills" / "agent-review" / "references" / "reviewer-charter.md"
    )
    return {
        repo_root / "agents" / "agent-review.md": render_antigravity_agent(charter),
        repo_root / "hosts" / "claude" / "agents" / "agent-review.md": render_claude_agent(charter),
        repo_root / "hosts" / "codex" / "agents" / "agent-review.toml": render_codex_agent(charter),
        repo_root / "hosts" / "opencode" / "agents" / "agent-review.md": render_opencode_agent(charter),
        repo_root / "hosts" / "cursor" / "agents" / "agent-review.md": render_cursor_agent(charter),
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
        description=(
            "Sync or check host-specific agent-review adapters against "
            "skills/agent-review/references/reviewer-charter.md."
        ),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify all host adapters match references/reviewer-charter.md without modifying files (exit 1 on drift).",
    )
    args = parser.parse_args(argv)

    changed, ok = sync_or_check(REPO_ROOT, check_only=args.check)
    if args.check:
        if changed:
            print("Drifted or missing host agent adapters (run `python3 scripts/sync_agents.py`):", file=sys.stderr)
            for rel in changed:
                print(f"  - {rel}", file=sys.stderr)
            return 1
        print(
            f"OK: all {len(ok)} host agent adapters are in sync with "
            "skills/agent-review/references/reviewer-charter.md."
        )
        return 0

    for rel in changed:
        print(f"UPDATED {rel}")
    for rel in ok:
        print(f"OK      {rel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
