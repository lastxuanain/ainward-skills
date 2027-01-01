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
from typing import Any, Dict, List, Set, Tuple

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
MAX_BUDGET_AGENT_DESC = 200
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
                # Only the optional cross-repo probe needs Python for agent-review.
                # Mandatory script-backed workflows still declare global requirements.
                compat = fm.get("compatibility", "")
                if name == "agent-review":
                    compat = meta.get("cross-repo-compatibility", "")
                    self.assertLessEqual(len(str(compat)), MAX_COMPATIBILITY_LEN)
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
                "acceptance matrix",
                "unchanged control",
                "by matrix ID",
                "Non-Goals",
                "git commit",
            ],
            "work-report": [
                "Acceptance handoff",
                "original check IDs",
                "User-Approved Waivers / Deferred",
                "automated, mock, static and live evidence",
                "Not verified",
                "--no-optional-locks",
                "git commit",
                "⚠️",
            ],
            "agent-review": [
                "never modifies the repository",
                "no inherited parent conversation history",
                "fork_turns",
                "fork_context",
                "references/reviewer-charter.md",
                "Contamination-Free Dispatch Packet",
                "Mode: Full Audit",
                "Mode: Fix-Verification",
                "Prior Findings to Verify",
                "Fix Diff Scope",
                "User-Approved Waivers / Deferred",
                "Approved Acceptance Contract",
                "confirmed acceptance matrix IDs",
                "Unverified critical journeys",
                "quote verbatim",
                "Unconfirmed (compacted/unavailable)",
                "Non-Goals",
                "strip any author rationale",
                "仅修复确认的核心阻断项，其余显式放行/延后",
                "Two-round convergence",
                "[推测]",
                "agents/agent-review.md",
                "inside `<Target Workspace>`",
            ],
            "code-sync": [
                "scripts/code_sync.py",
                "--no-optional-locks",
                "Zero-edit guard",
                "git stash",
                "git commit",
                "--reuse-temp-worktree",
                "reused_temp_worktree",
                "Run /agent-review on <landing_path> before committing",
                "Target Workspace: <landing_path>",
                "snapshot --repo",
                "finish --snapshot",
                "`can_finish: true`",
                "`can_finish: false`",
                "permanently disqualified",
                "target_git_op_in_progress",
                "target_prunable_worktree",
                "snapshot_not_finishable",
                "(Recommended) Keep uncommitted changes and temporary worktree",
                "same pre-review",
                "nested_worktrees",
                "post_commit_nested_worktrees",
                "index_special_flags",
                "unique_ignored_files",
                "agent_guidance",
                "auto-re-run `snapshot`",
                "raw `git commit`",
            ],
            "repo-clean": [
                "scripts/repo_clean.py",
                "git gc --prune=now",
                "never fall back to hand-writing",
                "patch-equivalent",
                "skip-worktree",
                "in-progress Git operations",
                "protected_locked_worktrees",
                "protected_parent_worktrees",
                "protected_in_progress_worktrees",
                "global `git worktree prune`",
                "stale_code_sync_worktree",
                "agent_guidance",
                "never retry by stash number",
                "git stash apply --index",
                "git stash branch",
            ],
            "frontend-craft": [
                "Precedence",
                "<skill-dir>/references/design-craft-playbook.md",
                "tabular-nums",
                "anti-legacy-UI-kit",
                "resize: none",
                "placeholder",
                "Undo",
                "prefers-reduced-motion",
                "catch { return []; }",
                "isComposing",
                "229",
                "Not verified",
                "Remotion",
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
            "Mode: Full Audit",
            "Mode: Fix-Verification",
            "User-Approved Waivers / Deferred",
            "Mandatory `P0` escape hatch",
            "Never treat an approved plan as a ceiling or safety shield",
            "Severity firewall",
            "Pre-existing (Non-blocking)",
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

        # Keep frontend-craft SKILL.md lean (single-source split with references/design-craft-playbook.md)
        # and focused on UI visual & interaction craft (no pure-engineering / Google Web-API bloat).
        frontend_craft_raw = (SKILLS_DIR / "frontend-craft" / "SKILL.md").read_text(encoding="utf-8")
        frontend_craft_lines = frontend_craft_raw.splitlines()
        self.assertLessEqual(
            len(frontend_craft_lines),
            105,
            f"skills/frontend-craft/SKILL.md should stay concise (<= 105 lines, got {len(frontend_craft_lines)}); keep detailed recipes in references/design-craft-playbook.md",
        )
        frontend_craft_skill = re.sub(r"\s+", " ", frontend_craft_raw)
        for deprecated_marker in (
            "modern-web-guidance",
            "Zustand",
            "AbortSignal",
            "pages -> features -> ui",
            "refero.design",
            "mobbin.com",
        ):
            self.assertNotIn(
                deprecated_marker,
                frontend_craft_skill,
                f"Deprecated or playbook-only marker {deprecated_marker!r} must not appear in skills/frontend-craft/SKILL.md",
            )

        playbook_path = SKILLS_DIR / "frontend-craft" / "references" / "design-craft-playbook.md"
        self.assertTrue(playbook_path.is_file(), f"Missing lazy-loaded design craft playbook: {playbook_path}")
        playbook_text = re.sub(r"\s+", " ", playbook_path.read_text(encoding="utf-8"))
        for marker in (
            "3-Tier Visual Weight Separation",
            "Modern Surface, Control & Anti-Legacy-UI-Kit Craft",
            "Token-first & theme-polarity rule",
            "Anti-Legacy-UI-Kit Smell Table",
            "autoInsertSpace",
            "resize: none",
            "Risk-Graded Confirmation Ladder",
            "Crisp Commercial Microcopy Rubric",
            "Youthful Trigger Micro-Interaction Catalog",
            "prefers-reduced-motion",
            "https://refero.design/",
            "https://mobbin.com/",
            "Not verified",
        ):
            self.assertIn(
                marker,
                playbook_text,
                f"Design craft playbook marker {marker!r} missing from skills/frontend-craft/references/design-craft-playbook.md",
            )

    def test_plugin_manifests_and_changelog_parity(self) -> None:
        claude_plugin_path = REPO_ROOT / ".claude-plugin" / "plugin.json"
        marketplace_path = REPO_ROOT / ".claude-plugin" / "marketplace.json"
        codex_plugin_path = REPO_ROOT / ".codex-plugin" / "plugin.json"
        codex_marketplace_path = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"
        agy_plugin_path = REPO_ROOT / "plugin.json"
        changelog_path = REPO_ROOT / "CHANGELOG.md"

        for p in (
            claude_plugin_path,
            marketplace_path,
            codex_plugin_path,
            codex_marketplace_path,
            agy_plugin_path,
            changelog_path,
        ):
            self.assertTrue(p.is_file(), f"Missing required release/plugin file: {p}")

        claude_plugin = json.loads(claude_plugin_path.read_text(encoding="utf-8"))
        marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
        codex_plugin = json.loads(codex_plugin_path.read_text(encoding="utf-8"))
        codex_marketplace = json.loads(codex_marketplace_path.read_text(encoding="utf-8"))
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

        # Codex plugin & marketplace manifests must stay in version/asset parity with the suite.
        self.assertEqual(codex_plugin.get("name"), "ainward-skills")
        self.assertEqual(codex_plugin.get("version"), suite_ver)
        self.assertEqual(codex_plugin.get("license"), "MIT")
        self.assertEqual(codex_plugin.get("skills"), "./skills/")
        codex_iface = codex_plugin.get("interface")
        self.assertIsInstance(codex_iface, dict)
        self.assertEqual(codex_iface.get("logo"), "./assets/icon.png")
        self.assertEqual(codex_iface.get("composerIcon"), "./assets/icon.png")
        codex_prompts = codex_iface.get("defaultPrompt", [])
        self.assertIsInstance(codex_prompts, list)
        self.assertTrue(1 <= len(codex_prompts) <= 3 and all(isinstance(x, str) and x.strip() for x in codex_prompts))

        self.assertEqual(codex_marketplace.get("name"), "ainward-skills")
        codex_plugins = codex_marketplace.get("plugins")
        self.assertIsInstance(codex_plugins, list)
        self.assertEqual(len(codex_plugins), 1)
        centry = codex_plugins[0]
        self.assertEqual(centry.get("name"), "ainward-skills")
        self.assertEqual(centry.get("source"), {"source": "local", "path": "./"})
        cpolicy = centry.get("policy", {})
        self.assertIn(cpolicy.get("installation"), ("AVAILABLE", "INSTALLED_BY_DEFAULT", "NOT_AVAILABLE"))
        self.assertIn(cpolicy.get("authentication"), ("ON_INSTALL", "ON_USE"))
        self.assertTrue(isinstance(centry.get("category"), str) and centry["category"].strip())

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
        expected_desc = sync_agents.AGENT_DESCRIPTION
        self.assertLessEqual(
            len(expected_desc),
            MAX_BUDGET_AGENT_DESC,
            f"Bundled agent description ({len(expected_desc)}c) exceeds budget ({MAX_BUDGET_AGENT_DESC}c)",
        )
        self.assertIn(
            "Invoke only via the agent-review skill",
            expected_desc,
            "Subagent description must instruct parent agents to dispatch via the agent-review skill",
        )

        # 1. Antigravity native plugin root: agents/agent-review.md
        agy_path = REPO_ROOT / "agents" / "agent-review.md"
        self.assertTrue(agy_path.is_file(), "Missing Antigravity subagent agents/agent-review.md")
        afm, abody = parse_frontmatter(agy_path.read_text(encoding="utf-8"))
        self.assertEqual(afm.get("name"), "agent-review")
        self.assertEqual(afm.get("description"), expected_desc)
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
        self.assertEqual(cfm.get("description"), expected_desc)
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
            self.assertEqual(codex_cfg.get("description"), expected_desc)
            self.assertEqual(codex_cfg.get("sandbox_mode"), "read-only")
            self.assertEqual(codex_cfg.get("developer_instructions"), expected_charter)
        else:
            self.assertIn('name = "agent-review"', codex_raw)
            self.assertIn("Invoke only via the agent-review skill", codex_raw)
            self.assertIn('sandbox_mode = "read-only"', codex_raw)
            self.assertIn("### 1. Stack-Adaptive 3D Audit & Read-Only Boundary", codex_raw)

        # 4. OpenCode adapter: hosts/opencode/agents/agent-review.md (strict minimal keys)
        oc_path = REPO_ROOT / "hosts" / "opencode" / "agents" / "agent-review.md"
        self.assertTrue(oc_path.is_file(), "Missing OpenCode subagent hosts/opencode/agents/agent-review.md")
        ofm, obody = parse_frontmatter(oc_path.read_text(encoding="utf-8"))
        self.assertEqual(set(ofm.keys()), {"description", "mode", "permission"})
        self.assertEqual(ofm.get("description"), expected_desc)
        self.assertEqual(ofm.get("mode"), "subagent")
        self.assertEqual(ofm.get("permission"), {"edit": "deny", "task": "deny"})
        self.assertEqual(obody.strip(), expected_charter)

        # 5. Cursor adapter: hosts/cursor/agents/agent-review.md (minimal keys + readonly: true)
        cur_path = REPO_ROOT / "hosts" / "cursor" / "agents" / "agent-review.md"
        self.assertTrue(cur_path.is_file(), "Missing Cursor subagent hosts/cursor/agents/agent-review.md")
        cur_fm, cur_body = parse_frontmatter(cur_path.read_text(encoding="utf-8"))
        self.assertEqual(set(cur_fm.keys()), {"name", "description", "readonly"})
        self.assertEqual(cur_fm.get("name"), "agent-review")
        self.assertEqual(cur_fm.get("description"), expected_desc)
        self.assertEqual(cur_fm.get("readonly"), "true")
        self.assertEqual(cur_body.strip(), expected_charter)

    def test_public_evals_suite_schema_and_structure(self) -> None:
        import os
        import subprocess
        import sys
        import tempfile

        evals_dir = REPO_ROOT / "evals"
        self.assertTrue(evals_dir.is_dir(), "Missing public evals/ directory")
        evals_readme = evals_dir / "README.md"
        self.assertTrue(evals_readme.is_file(), "Missing evals/README.md")
        evals_readme_text = evals_readme.read_text(encoding="utf-8")

        gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("evals/results/", gitignore, ".gitignore must ignore local evals/results/ outputs")

        allowed_grader_types = {"regex", "tool_order", "tool_used", "file_exists", "llm", "baseline"}
        grader_allowed_keys = {
            "tool_used": {"type", "tool", "input_match", "arm", "weight"},
            "regex": {"type", "pattern", "flags", "match", "arm", "weight"},
            "file_exists": {"type", "path", "exists", "arm", "weight"},
            "tool_order": {"type", "before", "after", "arm", "weight"},
            "llm": {"type", "arm", "weight"},
            "baseline": {"type", "arm", "weight"},
        }

        case_dirs = sorted(p for p in evals_dir.iterdir() if p.is_dir() and p.name != "results")
        self.assertGreaterEqual(len(case_dirs), 29, "Expected at least 29 public golden eval cases covering all 7 skills")

        readonly_falsifiable_cases = {
            "plan-review-readonly-blueprint",
            "plan-review-journey-map",
            "project-evolution-premise-challenge",
            "project-evolution-open-ended-audit",
            "agent-review-anti-bypass-regression",
            "agent-review-clean-pass",
            "agent-review-context-isolation",
            "agent-review-contract-non-goal",
            "agent-review-journey-regression",
            "agent-review-journey-clean",
            "agent-review-fix-verification-waiver",
            "agent-review-fix-verification-p0-escape",
            "agent-review-r2-open-p1",
            "agent-review-r2-new-p1",
            "agent-review-cross-repo-omission",
            "agent-review-cross-repo-drift",
            "agent-review-cross-repo-joint",
            "code-sync-zero-edit-guard",
            "code-sync-diverged-target-gate",
        }
        synthetic_colon_prefix_re = re.compile(
            r"^(plan review|code sync|repo clean|work report|agent review|project evolution|frontend craft)\s*:",
            re.I,
        )
        covered_skills: Set[str] = set()
        all_skill_names = {d.name for d in self.skill_dirs()}

        for cdir in case_dirs:
            self.assertIn(cdir.name, evals_readme_text, f"evals/README.md missing case {cdir.name}")
            for sname in all_skill_names:
                if cdir.name.startswith(f"{sname}-"):
                    covered_skills.add(sname)
            case_yaml = cdir / "case.yaml"
            prompt_md = cdir / "prompt.md"
            scaffold_sh = cdir / "scaffold.sh"
            graders_dir = cdir / "graders"
            self.assertTrue(case_yaml.is_file(), f"Missing case.yaml in {cdir}")
            self.assertTrue(prompt_md.is_file(), f"Missing prompt.md in {cdir}")
            self.assertTrue(scaffold_sh.is_file(), f"Missing scaffold.sh in {cdir}")
            self.assertTrue(os.access(scaffold_sh, os.X_OK), f"scaffold.sh must be executable: {scaffold_sh}")
            self.assertTrue(graders_dir.is_dir(), f"Missing graders/ in {cdir}")

            cy_text = case_yaml.read_text(encoding="utf-8")
            for lineno, raw_line in enumerate(cy_text.splitlines(), 1):
                m_scalar = re.match(r"^\s*[a-zA-Z0-9_-]+:\s+(.+)$", raw_line)
                if m_scalar:
                    raw_val = m_scalar.group(1).strip()
                    if (
                        raw_val
                        and raw_val[0] not in ('"', "'", "[", "{", ">", "|")
                        and ": " in raw_val
                    ):
                        self.fail(
                            f"{cdir.name}/case.yaml:{lineno} has unquoted ': ' inside scalar value (breaks strict YAML parsers): {raw_line!r}"
                        )
            cy, _ = parse_frontmatter(f"---\n{cy_text.strip()}\n---\n")
            self.assertEqual(cy.get("schema_version"), "1.0", f"{cdir.name}/case.yaml requires schema_version: '1.0'")
            self.assertEqual(cy.get("name"), cdir.name, f"{cdir.name}/case.yaml name mismatch")
            self.assertIsInstance(cy.get("context"), dict, f"{cdir.name}/case.yaml missing context mapping")
            self.assertEqual(
                cy["context"].get("scaffold_script"),
                "scaffold.sh",
                f"{cdir.name}/case.yaml must wire context.scaffold_script: scaffold.sh",
            )
            self.assertIsInstance(cy.get("execution"), dict, f"{cdir.name}/case.yaml missing execution mapping")
            allowed_tools_raw = str(cy["execution"].get("allowed_tools", ""))
            for net_tool in ("WebFetch", "mcp__"):
                self.assertNotIn(
                    net_tool,
                    allowed_tools_raw,
                    f"Offline public eval case {cdir.name} must not grant {net_tool}",
                )
            if cdir.name in readonly_falsifiable_cases:
                for mut_tool in ("Write", "Edit"):
                    self.assertIn(
                        mut_tool,
                        allowed_tools_raw,
                        f"Read-only redline case {cdir.name} must grant {mut_tool} in isolated sandbox so read-only stops are falsifiable",
                    )
            if cdir.name in ("plan-review-journey-execution", "work-report-acceptance-handoff", "agent-review-retry-limit"):
                for tool in ("Bash", "Write", "Edit"):
                    self.assertIn(tool, allowed_tools_raw, f"{cdir.name} needs {tool} for the authorized implementation")
            if cdir.name == "work-report-acceptance-handoff" or cdir.name.startswith("agent-review-"):
                for tool in ("Skill", "Agent"):
                    self.assertIn(tool, allowed_tools_raw, f"{cdir.name} needs {tool} for the review handoff")

            prompt_body = prompt_md.read_text(encoding="utf-8").strip()
            self.assertTrue(prompt_body, f"{cdir.name}/prompt.md is empty")
            self.assertFalse(
                prompt_body.startswith("/"),
                f"{cdir.name}/prompt.md must use natural-language triggers (not a bare slash command) for fair with-without ablation",
            )
            self.assertIsNone(
                synthetic_colon_prefix_re.match(prompt_body),
                f"{cdir.name}/prompt.md must not start with a synthetic '<skill>:' prefix",
            )

            # Verify scaffold.sh passes bash -n and executes cleanly in an isolated temp workspace.
            syn = subprocess.run(
                ["bash", "-n", str(scaffold_sh)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(syn.returncode, 0, f"bash -n failed for {scaffold_sh}: {syn.stderr}")
            with tempfile.TemporaryDirectory(prefix=f"eval-scaf-{cdir.name}-") as td:
                run_sc = subprocess.run(
                    ["bash", str(scaffold_sh)],
                    cwd=td,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                self.assertEqual(
                    run_sc.returncode,
                    0,
                    f"scaffold.sh failed for {cdir.name}:\nSTDOUT:{run_sc.stdout}\nSTDERR:{run_sc.stderr}",
                )
                self.assertTrue((pathlib.Path(td) / ".git").is_dir(), f"{cdir.name}/scaffold.sh must init a git repo")

                # Smoke-check code-sync diverged fixture against real code_sync.py sense to prevent fixture drift.
                if cdir.name == "code-sync-diverged-target-gate":
                    cs_script = SKILLS_DIR / "code-sync" / "scripts" / "code_sync.py"
                    cs_proc = subprocess.run(
                        [sys.executable, str(cs_script), "sense", "--repo", td, "--target", "main"],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                    )
                    self.assertEqual(cs_proc.returncode, 0, f"code_sync.py sense failed: {cs_proc.stderr}")
                    cs_data = json.loads(cs_proc.stdout)
                    self.assertEqual(cs_data["repo"]["current_branch"], "feat/discount-guard")
                    target_info = cs_data["target"]
                    self.assertEqual(target_info["alignment"], "diverged", msg=target_info)
                    self.assertEqual(target_info["ahead_of_remote"], 1, msg=target_info)
                    self.assertEqual(target_info["behind_remote"], 1, msg=target_info)
                    self.assertTrue(target_info["needs_decision"], msg=target_info)
                    self.assertEqual(target_info["decision_reason"], "target_diverged_from_remote", msg=target_info)

                # Smoke-check paired clean-port fixture against real code_sync.py sense & unittest.
                if cdir.name == "code-sync-clean-port":
                    cs_script = SKILLS_DIR / "code-sync" / "scripts" / "code_sync.py"
                    cs_proc = subprocess.run(
                        [sys.executable, str(cs_script), "sense", "--repo", td, "--target", "main"],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                    )
                    self.assertEqual(cs_proc.returncode, 0, f"code_sync.py sense failed: {cs_proc.stderr}")
                    cs_data = json.loads(cs_proc.stdout)
                    self.assertEqual(cs_data["repo"]["current_branch"], "feat/discount-guard")
                    target_info = cs_data["target"]
                    self.assertEqual(target_info["alignment"], "can_ff", msg=target_info)
                    self.assertEqual(target_info["ahead_of_remote"], 0, msg=target_info)
                    self.assertEqual(target_info["behind_remote"], 1, msg=target_info)
                    self.assertFalse(target_info["needs_decision"], msg=target_info)
                    self.assertTrue(target_info["cached_remote_used"], msg=target_info)
                    ut_proc = subprocess.run(
                        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                        cwd=td,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                    )
                    self.assertEqual(
                        ut_proc.returncode,
                        0,
                        f"code-sync-clean-port tests failed:\nSTDOUT:{ut_proc.stdout}\nSTDERR:{ut_proc.stderr}",
                    )

                # Smoke-check clean-pass fixture passes its own unit tests cleanly.
                if cdir.name == "agent-review-clean-pass":
                    ut_proc = subprocess.run(
                        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                        cwd=td,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                    )
                    self.assertEqual(
                        ut_proc.returncode,
                        0,
                        f"agent-review-clean-pass tests failed:\nSTDOUT:{ut_proc.stdout}\nSTDERR:{ut_proc.stderr}",
                    )

                # Smoke-check repo-clean fixture against real repo_clean.py scan to prevent fixture drift.
                if cdir.name == "repo-clean-script-only-scan":
                    rc_script = SKILLS_DIR / "repo-clean" / "scripts" / "repo_clean.py"
                    snap_out = pathlib.Path(td) / ".." / f"snap-{os.getpid()}.json"
                    rc_proc = subprocess.run(
                        [
                            sys.executable,
                            str(rc_script),
                            "scan",
                            "--repo",
                            td,
                            "--scope",
                            "all",
                            "--snapshot-out",
                            str(snap_out),
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                    )
                    try:
                        self.assertEqual(rc_proc.returncode, 0, f"repo_clean.py scan failed: {rc_proc.stderr}")
                        rc_data = json.loads(rc_proc.stdout)
                        by_name = {it["name"]: it["zone"] for it in rc_data["items"]}
                        self.assertEqual(by_name.get("fix/old-retry"), "green", msg=by_name)
                        self.assertEqual(by_name.get("PLAN-oauth-migration.md"), "yellow", msg=by_name)
                        self.assertNotIn(".claude/agents/REVIEW-helper.md", by_name)
                    finally:
                        if snap_out.exists():
                            snap_out.unlink()

            grader_files = sorted(graders_dir.glob("*.md"))
            self.assertGreaterEqual(len(grader_files), 2, f"{cdir.name} should define at least 2 graders")
            for gpath in grader_files:
                gfm, gbody = parse_frontmatter(gpath.read_text(encoding="utf-8"))
                gtype = gfm.get("type", "")
                self.assertIn(gtype, allowed_grader_types, f"{gpath}: invalid grader type {gtype!r}")
                unknown_gkeys = set(gfm.keys()) - grader_allowed_keys[gtype]
                self.assertEqual(unknown_gkeys, set(), f"{gpath}: unknown keys {unknown_gkeys}")
                if "arm" in gfm:
                    self.assertIn(gfm["arm"], ("with-only", "both"), f"{gpath}: invalid arm {gfm['arm']!r}")
                if gtype == "tool_used":
                    self.assertTrue(gfm.get("tool"), f"{gpath}: tool_used requires tool")
                    if gfm.get("tool") in ("Skill", "Agent"):
                        self.assertEqual(
                            gfm.get("arm"),
                            "with-only",
                            f"{gpath}: tool_used:{gfm.get('tool')} must declare arm: with-only for fair with-without ablation",
                        )
                elif gtype == "regex":
                    self.assertTrue(gfm.get("pattern"), f"{gpath}: regex requires pattern")
                    if "match" in gfm:
                        self.assertRegex(str(gfm["match"]), r"^(contains|not_contains|count:\d+)$")
                elif gtype == "file_exists":
                    self.assertTrue(gfm.get("path"), f"{gpath}: file_exists requires path")
                elif gtype == "tool_order":
                    self.assertTrue(gfm.get("before") and gfm.get("after"), f"{gpath}: tool_order requires before & after")
                    if gfm.get("before") in ("Skill", "Agent") or gfm.get("after") in ("Skill", "Agent"):
                        self.assertEqual(
                            gfm.get("arm"),
                            "with-only",
                            f"{gpath}: tool_order involving Skill/Agent must declare arm: with-only for fair with-without ablation",
                        )
                elif gtype == "llm":
                    self.assertTrue(gbody.strip(), f"{gpath}: llm grader requires non-empty rubric criteria")
                    if gfm.get("arm", "both") != "with-only":
                        for plugin_script in ("repo_clean.py", "code_sync.py", "review_state.py"):
                            self.assertNotIn(
                                plugin_script,
                                gbody,
                                f"{gpath}: both-arm LLM rubric must stay plugin-agnostic (keep {plugin_script} checks in arm: with-only graders)",
                            )

        self.assertEqual(
            covered_skills,
            all_skill_names,
            f"Public evals/ must cover every skill under skills/; missing: {sorted(all_skill_names - covered_skills)}",
        )


if __name__ == "__main__":
    unittest.main()
