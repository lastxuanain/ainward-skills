#!/usr/bin/env python3
"""Zero-dependency specification, doc-parity, link-integrity, and contract-redline gate.

Validates all skills under skills/ against the Agent Skills spec (agentskills.io),
permanent system-prompt description budgets, trigger non-collision, bilingual README
consistency, relative Markdown links, and core behavioral safety redlines.
"""

from __future__ import annotations

import pathlib
import re
import unittest
from typing import Any, Dict, List, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"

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
            nested: Dict[str, str] = {}
            while i < len(lines) and lines[i].startswith("  "):
                sub = lines[i].strip()
                sm = re.match(r"^([a-zA-Z0-9_-]+):\s*(.*)$", sub)
                if sm:
                    sv = sm.group(2).strip()
                    if len(sv) >= 2 and sv[0] == sv[-1] and sv[0] in ('"', "'"):
                        sv = sv[1:-1]
                    nested[sm.group(1)] = sv
                i += 1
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
                explicit_versions = re.findall(r"`v(\d+\.\d+\.\d+)`", rtext)
                for found_v in explicit_versions:
                    self.assertEqual(
                        found_v,
                        ver,
                        f"{rpath} mentions v{found_v} but SKILL.md metadata.version is {ver}",
                    )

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
                "Contamination-Free Dispatch Packet",
                "--no-optional-locks",
                "[推测]",
            ],
            "code-sync": [
                "scripts/code_sync.py",
                "--no-optional-locks",
                "Zero-edit guard",
                "git stash",
                "git commit",
            ],
            "repo-clean": [
                "scripts/repo_clean.py",
                "git gc --prune=now",
                "never fall back to hand-writing",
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
            text = path.read_text(encoding="utf-8")
            for marker in markers:
                self.assertIn(
                    marker,
                    text,
                    f"Behavioral redline {marker!r} missing from skills/{skill_name}/SKILL.md",
                )


if __name__ == "__main__":
    unittest.main()
