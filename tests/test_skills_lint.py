#!/usr/bin/env python3
"""Zero-dependency specification, doc-parity, link-integrity, and contract-redline gate.

Validates all skills under skills/ against the Agent Skills spec (agentskills.io),
permanent system-prompt description budgets, trigger non-collision, bilingual README
consistency, relative Markdown links, and core behavioral safety redlines.
"""

from __future__ import annotations

import json
import pathlib
import re
import struct
import unittest
from typing import Any, Dict, List, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
ANTIGRAVITY_PLUGIN_ALLOWED_KEYS = {
    "name",
    "displayName",
    "description",
    "logo",
    "suggestedPrompts",
    "version",
    "author",
    "homepage",
    "repository",
    "disabled",
}

MAX_NAME_LEN = 64
MAX_SPEC_DESC_LEN = 1024
MAX_BUDGET_DESC_PER_SKILL = 300
MAX_BUDGET_DESC_TOTAL = 2000
MAX_COMPATIBILITY_LEN = 500
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")


def parse_frontmatter(md_text: str) -> Tuple[Dict[str, Any], str]:
    """Minimal stdlib YAML frontmatter parser for SKILL.md files."""
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", md_text, re.S)
    if not m:
        raise ValueError("Missing YAML frontmatter delimited by ---")
    raw_fm, body = m.group(1), m.group(2)
    lines = raw_fm.splitlines()
    data: Dict[str, Any] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        km = re.match(r"^([a-zA-Z0-9_-]+):(.*)$", line)
        if not km:
            raise ValueError(f"Unparseable frontmatter line: {line!r}")
        key = km.group(1)
        val = km.group(2).strip()
        i += 1
        if val in (">", ">-", "|", "|-"):
            block: List[str] = []
            while i < len(lines) and (lines[i].startswith("  ") or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            if val.startswith(">"):
                data[key] = " ".join(x for x in block if x).strip()
            else:
                data[key] = "\n".join(block).strip()
        elif val == "":
            indented: List[str] = []
            while i < len(lines) and lines[i].startswith("  "):
                indented.append(lines[i].strip())
                i += 1
            if indented and all(item.startswith("- ") for item in indented):
                items: List[str] = []
                for item in indented:
                    sv = item[2:].strip()
                    if len(sv) >= 2 and sv[0] == sv[-1] and sv[0] in ('"', "'"):
                        sv = sv[1:-1]
                    items.append(sv)
                data[key] = items
            else:
                nested: Dict[str, str] = {}
                for sub in indented:
                    sm = re.match(r"^([a-zA-Z0-9_-]+):\s*(.*)$", sub)
                    if sm:
                        sv = sm.group(2).strip()
                        if len(sv) >= 2 and sv[0] == sv[-1] and sv[0] in ('"', "'"):
                            sv = sv[1:-1]
                        nested[sm.group(1)] = sv
                data[key] = nested
        else:
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            data[key] = val
    return data, body


def extract_triggers(description: str) -> List[str]:
    """Extract normalized slash commands and quoted trigger phrases from a description."""
    m = re.search(r"Triggers:\s*(.+)$", description)
    if not m:
        return []
    tail = m.group(1)
    triggers: List[str] = []
    for slash in re.findall(r"(?<![a-z0-9/])(/[a-z0-9-]+)", tail):
        triggers.append(slash.lower())
    for quoted in re.findall(r'"([^"]+)"', tail):
        triggers.append(quoted.strip().lower())
    return triggers


class SkillsLintTestCase(unittest.TestCase):
    def skill_dirs(self) -> List[pathlib.Path]:
        return sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())

    def test_frontmatter_spec_and_description_budget(self) -> None:
        dirs = self.skill_dirs()
        self.assertGreaterEqual(len(dirs), 1)
        total_desc_len = 0

        for sdir in dirs:
            skill_md = sdir / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing SKILL.md in {sdir}")
            fm, body = parse_frontmatter(skill_md.read_text(encoding="utf-8"))

            name = fm.get("name", "")
            self.assertEqual(name, sdir.name, f"Frontmatter name {name!r} != dir {sdir.name!r}")
            self.assertRegex(name, NAME_RE)
            self.assertLessEqual(len(name), MAX_NAME_LEN)

            desc = fm.get("description", "")
            self.assertTrue(isinstance(desc, str) and desc.strip(), f"{name}: empty description")
            self.assertLessEqual(len(desc), MAX_SPEC_DESC_LEN)
            self.assertLessEqual(
                len(desc),
                MAX_BUDGET_DESC_PER_SKILL,
                f"{name}: description ({len(desc)}c) exceeds per-skill budget ({MAX_BUDGET_DESC_PER_SKILL}c)",
            )
            total_desc_len += len(desc)

            self.assertEqual(fm.get("license"), "MIT", f"{name}: expected MIT license")

            meta = fm.get("metadata")
            self.assertIsInstance(meta, dict, f"{name}: metadata must be a mapping")
            self.assertTrue(meta.get("author"), f"{name}: missing metadata.author")
            ver = meta.get("version", "")
            self.assertRegex(ver, SEMVER_RE, f"{name}: invalid semver {ver!r}")

            scripts_dir = sdir / "scripts"
            has_scripts = scripts_dir.is_dir() and any(scripts_dir.glob("*.py"))
            if has_scripts:
                compat = fm.get("compatibility", "")
                self.assertTrue(
                    isinstance(compat, str) and "python3" in compat and "git" in compat,
                    f"{name}: script-backed skill must declare compatibility mentioning git and python3",
                )
            if "compatibility" in fm:
                self.assertLessEqual(len(str(fm["compatibility"])), MAX_COMPATIBILITY_LEN)

            self.assertTrue(body.strip(), f"{name}: empty SKILL.md body")

        self.assertLessEqual(
            total_desc_len,
            MAX_BUDGET_DESC_TOTAL,
            f"Total description overhead ({total_desc_len}c) exceeds budget ({MAX_BUDGET_DESC_TOTAL}c)",
        )

    def test_no_trigger_collisions_across_skills(self) -> None:
        seen: Dict[str, str] = {}
        for sdir in self.skill_dirs():
            fm, _ = parse_frontmatter((sdir / "SKILL.md").read_text(encoding="utf-8"))
            for trig in extract_triggers(fm.get("description", "")):
                if trig in seen:
                    self.fail(f"Duplicate trigger {trig!r} shared by {seen[trig]} and {sdir.name}")
                seen[trig] = sdir.name

    def test_bilingual_readme_parity_and_version_sync(self) -> None:
        root_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        root_zh = (REPO_ROOT / "README.zh-CN.md").read_text(encoding="utf-8")

        for sdir in self.skill_dirs():
            name = sdir.name
            fm, _ = parse_frontmatter((sdir / "SKILL.md").read_text(encoding="utf-8"))
            ver = fm["metadata"]["version"]

            self.assertIn(f"skills/{name}/README.md", root_en, f"{name} missing from root README.md")
            self.assertIn(f"skills/{name}/README.zh-CN.md", root_zh, f"{name} missing from root README.zh-CN.md")

            for rname in ("README.md", "README.zh-CN.md"):
                rpath = sdir / rname
                self.assertTrue(rpath.is_file(), f"Missing {rpath}")
                rtext = rpath.read_text(encoding="utf-8")
                self.assertIn("<details>", rtext, f"{rpath} missing collapsible real-output example")
                explicit_versions = re.findall(r"`v(\d+\.\d+\.\d+)`", rtext)
                for found_v in explicit_versions:
                    self.assertEqual(
                        found_v,
                        ver,
                        f"{rpath} mentions v{found_v} but SKILL.md metadata.version is {ver}",
                    )

        self.assertIn("<details>", root_en, "Root README.md missing collapsible real-output showcase")
        self.assertIn("<details>", root_zh, "Root README.zh-CN.md missing collapsible real-output showcase")

        # Ensure every `npx skills add` install snippet across READMEs uses explicit global `-g`.
        for md in sorted(REPO_ROOT.rglob("README*.md")):
            for lineno, line in enumerate(md.read_text(encoding="utf-8").splitlines(), start=1):
                if "npx skills add" in line:
                    self.assertRegex(
                        line,
                        r"(?:\s|^)-g(?:\s|`|$)",
                        f"{md.relative_to(REPO_ROOT)}:{lineno} omits `-g` on `npx skills add`",
                    )

    def test_no_broken_relative_markdown_links(self) -> None:
        broken: List[str] = []
        for md in sorted(REPO_ROOT.rglob("*.md")):
            if ".git" in md.parts or md.name == "behavioral_smoke.md":
                continue
            text = md.read_text(encoding="utf-8")
            # Strip fenced code blocks to avoid example links inside snippets.
            stripped = re.sub(r"```.*?```", "", text, flags=re.S)
            for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", stripped):
                target = m.group(1).strip()
                if target.startswith(("http://", "https://", "file://", "#", "mailto:")):
                    continue
                if ":" in target or "<" in target or ">" in target:
                    continue
                rel_part = target.split("#", 1)[0]
                if not rel_part:
                    continue
                resolved = (md.parent / rel_part).resolve()
                if not resolved.exists():
                    broken.append(f"{md.relative_to(REPO_ROOT)} -> {target}")
        self.assertEqual(broken, [], f"Broken relative Markdown links: {broken}")

    def test_core_behavioral_contract_redlines(self) -> None:
        """Guard against accidental deletion of critical safety/boundary rules during prompt edits."""
        required_markers = {
            "plan-review": [
                "Read-only until the complete plan is confirmed",
                "verbatim-quotable",
                "Non-Goals",
                "git commit",
            ],
            "work-report": [
                "Not verified",
                "--no-optional-locks",
                "git commit",
                "⚠️",
            ],
            "agent-review": [
                "never modifies the repository",
                "references/reviewer-charter.md",
                "Contamination-Free Dispatch Packet",
                "Approved Acceptance Contract",
                "quote verbatim",
                "Unconfirmed (compacted/unavailable)",
                "Non-Goals",
                "[推测]",
                "agents/agent-review.md",
            ],
            "code-sync": [
                "scripts/code_sync.py",
                "--no-optional-locks",
                "Zero-edit guard",
                "git stash",
                "git commit",
                "--reuse-temp-worktree",
                "reused_temp_worktree",
            ],
            "repo-clean": [
                "scripts/repo_clean.py",
                "git gc --prune=now",
                "never fall back to hand-writing",
                "stale_code_sync_worktree",
            ],
            "frontend-craft": [
                "Precedence",
                "isComposing",
                "229",
                "catch { return []; }",
                "modern-web-guidance",
            ],
            "project-evolution": [
                "Authorization Boundary",
                "Pause for explicit user authorization",
            ],
        }
        for skill_name, markers in required_markers.items():
            path = SKILLS_DIR / skill_name / "SKILL.md"
            text = re.sub(r"\s+", " ", path.read_text(encoding="utf-8"))
            for marker in markers:
                self.assertIn(
                    marker,
                    text,
                    f"Behavioral redline {marker!r} missing from skills/{skill_name}/SKILL.md",
                )

        # Prevent orchestrator/reviewer role-bleed by ensuring the 2nd-person reviewer persona
        # stays isolated in references/reviewer-charter.md rather than inline in SKILL.md.
        agent_review_skill = re.sub(
            r"\s+", " ", (SKILLS_DIR / "agent-review" / "SKILL.md").read_text(encoding="utf-8")
        )
        self.assertNotIn(
            "You are an Independent Code & Architecture Reviewer",
            agent_review_skill,
            "Reviewer persona must stay in skills/agent-review/references/reviewer-charter.md, not inline in SKILL.md",
        )

        charter_path = SKILLS_DIR / "agent-review" / "references" / "reviewer-charter.md"
        self.assertTrue(charter_path.is_file(), f"Missing SSOT reviewer charter: {charter_path}")
        charter_text = re.sub(r"\s+", " ", charter_path.read_text(encoding="utf-8"))
        for marker in (
            "You are an Independent Code & Architecture Reviewer",
            "without modifying the repository",
            "Never treat an approved plan as a ceiling or safety shield",
            "agreed verification commands",
            "--no-optional-locks",
            "Read-only sandbox fallback",
            "No usable temporary directory",
            "read-only sandbox blocked temp/cache writes",
            "Unconfirmed (compacted/unavailable)",
            "[推测]",
        ):
            self.assertIn(
                marker,
                charter_text,
                f"Reviewer charter redline {marker!r} missing from skills/agent-review/references/reviewer-charter.md",
            )

    def test_plugin_manifests_and_changelog_parity(self) -> None:
        claude_plugin_path = REPO_ROOT / ".claude-plugin" / "plugin.json"
        marketplace_path = REPO_ROOT / ".claude-plugin" / "marketplace.json"
        agy_plugin_path = REPO_ROOT / "plugin.json"
        changelog_path = REPO_ROOT / "CHANGELOG.md"

        for p in (claude_plugin_path, marketplace_path, agy_plugin_path, changelog_path):
            self.assertTrue(p.is_file(), f"Missing required release/plugin file: {p}")

        claude_plugin = json.loads(claude_plugin_path.read_text(encoding="utf-8"))
        marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
        agy_plugin = json.loads(agy_plugin_path.read_text(encoding="utf-8"))
        changelog = changelog_path.read_text(encoding="utf-8")

        suite_ver = claude_plugin.get("version", "")
        self.assertRegex(suite_ver, SEMVER_RE, f"Invalid Claude plugin version: {suite_ver!r}")
        self.assertEqual(claude_plugin.get("name"), "ainward-skills")
        self.assertEqual(claude_plugin.get("license"), "MIT")
        claude_agents = claude_plugin.get("agents")
        self.assertEqual(
            claude_agents,
            ["./hosts/claude/agents/agent-review.md"],
            ".claude-plugin/plugin.json must explicitly redirect agents to ./hosts/claude/agents/agent-review.md",
        )
        for rel_agent in claude_agents:
            self.assertTrue(rel_agent.startswith("./") and rel_agent.endswith(".md"))
            self.assertTrue((REPO_ROOT / rel_agent[2:]).is_file(), f"Missing Claude agent file: {rel_agent}")

        # Both plugin manifests must wire the shared square PNG icon meeting Claude/Antigravity limits.
        self.assertEqual(claude_plugin.get("icon"), "./assets/icon.png")
        self.assertEqual(agy_plugin.get("logo"), "assets/icon.png")
        icon_path = REPO_ROOT / "assets" / "icon.png"
        self.assertTrue(icon_path.is_file(), "Missing shared plugin icon assets/icon.png")
        icon_bytes = icon_path.read_bytes()
        self.assertLess(len(icon_bytes), 2 * 1024 * 1024, "assets/icon.png exceeds 2 MB limit")
        self.assertTrue(icon_bytes.startswith(b"\x89PNG\r\n\x1a\n"), "assets/icon.png is not a valid PNG")
        width, height = struct.unpack("!II", icon_bytes[16:24])
        self.assertEqual(width, height, f"assets/icon.png must be square, got {width}x{height}")
        self.assertTrue(512 <= width <= 2048, f"assets/icon.png size {width}x{height} outside 512..2048px")

        # Claude marketplace manifest must stay conflict-free with .claude-plugin/plugin.json.
        plugins = marketplace.get("plugins")
        self.assertIsInstance(plugins, list)
        self.assertEqual(len(plugins), 1)
        entry = plugins[0]
        self.assertEqual(entry.get("name"), "ainward-skills")
        self.assertEqual(entry.get("version"), suite_ver)
        self.assertEqual(entry.get("source"), "./")
        self.assertIs(entry.get("strict"), True)
        for forbidden_override in ("skills", "agents", "commands", "hooks"):
            self.assertNotIn(
                forbidden_override,
                entry,
                f"marketplace.json must not declare {forbidden_override!r} alongside .claude-plugin/plugin.json",
            )

        # Antigravity root plugin.json must use only officially supported top-level fields.
        unknown_agy_keys = set(agy_plugin.keys()) - ANTIGRAVITY_PLUGIN_ALLOWED_KEYS
        self.assertEqual(unknown_agy_keys, set(), f"Unsupported top-level keys in plugin.json: {unknown_agy_keys}")
        self.assertEqual(agy_plugin.get("name"), "ainward-skills")
        self.assertEqual(agy_plugin.get("version"), suite_ver)
        prompts = agy_plugin.get("suggestedPrompts", [])
        self.assertIsInstance(prompts, list)
        self.assertTrue(1 <= len(prompts) <= 3 and all(isinstance(x, str) and x.strip() for x in prompts))

        # CHANGELOG must include the current suite version header and current versions of all skills.
        self.assertIn(f"## [{suite_ver}]", changelog, f"CHANGELOG.md missing section for suite version {suite_ver}")
        for sdir in self.skill_dirs():
            fm, _ = parse_frontmatter((sdir / "SKILL.md").read_text(encoding="utf-8"))
            sver = fm["metadata"]["version"]
            self.assertIn(
                f"| `{sdir.name}` | `{sver}` |",
                changelog,
                f"CHANGELOG.md skill version matrix out of sync for {sdir.name} ({sver})",
            )

    def test_readonly_reviewer_agent_and_charter_parity(self) -> None:
        import sys

        scripts_dir = str(REPO_ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import sync_agents  # type: ignore

        drifted, synced = sync_agents.sync_or_check(REPO_ROOT, check_only=True)
        self.assertEqual(
            drifted,
            [],
            "Host agent adapters drifted from skills/agent-review/references/reviewer-charter.md: "
            f"{drifted} (run scripts/sync_agents.py)",
        )
        self.assertEqual(len(synced), 5)

        expected_charter = sync_agents.load_reviewer_charter(
            SKILLS_DIR / "agent-review" / "references" / "reviewer-charter.md"
        )

        # 1. Antigravity native plugin root: agents/agent-review.md
        agy_path = REPO_ROOT / "agents" / "agent-review.md"
        self.assertTrue(agy_path.is_file(), "Missing Antigravity subagent agents/agent-review.md")
        afm, abody = parse_frontmatter(agy_path.read_text(encoding="utf-8"))
        self.assertEqual(afm.get("name"), "agent-review")
        self.assertEqual(afm.get("subagent"), "true")
        self.assertEqual(afm.get("mainAgent"), "false")
        agy_tools = afm.get("tools", [])
        self.assertIsInstance(agy_tools, list)
        for req_tool in ("read_file", "run_command", "manage_task"):
            self.assertIn(req_tool, agy_tools)
        for forbidden in ("write_file", "edit_file", "Read", "Bash", "Write", "Edit"):
            self.assertNotIn(forbidden, agy_tools)
        self.assertNotIn("disallowedTools", afm)
        self.assertEqual(abody.strip(), expected_charter)

        # 2. Claude Code adapter: hosts/claude/agents/agent-review.md
        claude_path = REPO_ROOT / "hosts" / "claude" / "agents" / "agent-review.md"
        self.assertTrue(claude_path.is_file(), "Missing Claude Code subagent hosts/claude/agents/agent-review.md")
        cfm, cbody = parse_frontmatter(claude_path.read_text(encoding="utf-8"))
        self.assertEqual(cfm.get("name"), "agent-review")
        ctools = cfm.get("tools", [])
        cdisallowed = cfm.get("disallowedTools", [])
        self.assertIsInstance(ctools, list)
        self.assertIsInstance(cdisallowed, list)
        for req_tool in ("Read", "Grep", "Glob", "Bash"):
            self.assertIn(req_tool, ctools)
        for forbidden_tool in ("Write", "Edit", "NotebookEdit"):
            self.assertNotIn(forbidden_tool, ctools)
            self.assertIn(forbidden_tool, cdisallowed)
        self.assertEqual(cbody.strip(), expected_charter)

        # 3. Codex adapter: hosts/codex/agents/agent-review.toml (OS read-only sandbox)
        codex_path = REPO_ROOT / "hosts" / "codex" / "agents" / "agent-review.toml"
        self.assertTrue(codex_path.is_file(), "Missing Codex subagent hosts/codex/agents/agent-review.toml")
        codex_raw = codex_path.read_text(encoding="utf-8")
        try:
            import tomllib  # Python 3.11+
        except ImportError:
            tomllib = None  # type: ignore
        if tomllib is not None:
            codex_cfg = tomllib.loads(codex_raw)
            self.assertEqual(codex_cfg.get("name"), "agent-review")
            self.assertEqual(codex_cfg.get("sandbox_mode"), "read-only")
            self.assertEqual(codex_cfg.get("developer_instructions"), expected_charter)
        else:
            self.assertIn('name = "agent-review"', codex_raw)
            self.assertIn('sandbox_mode = "read-only"', codex_raw)
            self.assertIn("### 1. Stack-Adaptive 3D Audit & Read-Only Boundary", codex_raw)

        # 4. OpenCode adapter: hosts/opencode/agents/agent-review.md (strict minimal keys)
        oc_path = REPO_ROOT / "hosts" / "opencode" / "agents" / "agent-review.md"
        self.assertTrue(oc_path.is_file(), "Missing OpenCode subagent hosts/opencode/agents/agent-review.md")
        ofm, obody = parse_frontmatter(oc_path.read_text(encoding="utf-8"))
        self.assertEqual(set(ofm.keys()), {"description", "mode", "permission"})
        self.assertEqual(ofm.get("mode"), "subagent")
        self.assertEqual(ofm.get("permission"), {"edit": "deny", "task": "deny"})
        self.assertEqual(obody.strip(), expected_charter)

        # 5. Cursor adapter: hosts/cursor/agents/agent-review.md (minimal keys + readonly: true)
        cur_path = REPO_ROOT / "hosts" / "cursor" / "agents" / "agent-review.md"
        self.assertTrue(cur_path.is_file(), "Missing Cursor subagent hosts/cursor/agents/agent-review.md")
        cur_fm, cur_body = parse_frontmatter(cur_path.read_text(encoding="utf-8"))
        self.assertEqual(set(cur_fm.keys()), {"name", "description", "readonly"})
        self.assertEqual(cur_fm.get("name"), "agent-review")
        self.assertEqual(cur_fm.get("readonly"), "true")
        self.assertEqual(cur_body.strip(), expected_charter)


if __name__ == "__main__":
    unittest.main()
