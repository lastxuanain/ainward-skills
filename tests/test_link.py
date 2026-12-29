#!/usr/bin/env python3
"""End-to-end tests for scripts/link.sh against isolated temporary HOME directories."""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from typing import Dict, Optional

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
LINK_SCRIPT = REPO_ROOT / "scripts" / "link.sh"
SKILLS_ROOT = REPO_ROOT / "skills"
HOSTS_ROOT = REPO_ROOT / "hosts"


class LinkScriptTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ainward-link-test-")
        self.tmp_root = pathlib.Path(self._tmp.name).resolve()
        self.fake_home = self.tmp_root / "home"
        self.fake_home.mkdir()
        self.all_skills = sorted(
            p.name for p in SKILLS_ROOT.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_link(
        self,
        *args: str,
        script_path: Optional[pathlib.Path] = None,
        expect_rc: int = 0,
    ) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env["HOME"] = str(self.fake_home)
        cmd = ["bash", str(script_path or LINK_SCRIPT), *args]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        if proc.returncode != expect_rc:
            raise AssertionError(
                f"link.sh {' '.join(args)} returned {proc.returncode}, expected {expect_rc}\n"
                f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        return proc

    def test_autodetect_idempotent_status_and_dry_run(self) -> None:
        # Simulate installed Claude + Antigravity parent dirs
        (self.fake_home / ".claude").mkdir(parents=True)
        (self.fake_home / ".gemini" / "config").mkdir(parents=True)

        # --dry-run must not create directories or symlinks
        dry = self.run_link("--no-local", "--dry-run")
        self.assertIn("[dry-run] LINK", dry.stdout)
        self.assertFalse((self.fake_home / ".claude" / "skills").exists())

        # Real run links all skills into both detected targets and notes Antigravity's skills-only subagent boundary
        first = self.run_link("--no-local")
        self.assertIn(f"linked={len(self.all_skills) * 2}", first.stdout)
        self.assertIn("Antigravity link.sh syncs skills only", first.stdout)
        for skill in self.all_skills:
            c_link = self.fake_home / ".claude" / "skills" / skill
            a_link = self.fake_home / ".gemini" / "config" / "skills" / skill
            self.assertTrue(c_link.is_symlink())
            self.assertTrue(a_link.is_symlink())
            self.assertEqual(c_link.resolve(), (SKILLS_ROOT / skill).resolve())

        # Idempotent re-run
        second = self.run_link("--no-local")
        self.assertIn(f"linked=0 ok={len(self.all_skills) * 2}", second.stdout)

        # --status reports all ok
        st = self.run_link("--no-local", "--status")
        self.assertIn(f"ok={len(self.all_skills) * 2} missing=0 other/local=0", st.stdout)

    def test_exclude_prune_foreign_preservation_and_broken_cleanup(self) -> None:
        tdir = self.fake_home / "custom target dir" / "skills"
        tdir.mkdir(parents=True)

        # Pre-existing foreign symlink and non-symlink local dir must NEVER be overwritten or pruned
        foreign_src = self.tmp_root / "foreign-skill"
        foreign_src.mkdir()
        (tdir / "work-report").symlink_to(foreign_src)
        (tdir / "plan-review").mkdir()

        # Broken symlink pointing inside this repo must ALWAYS be cleaned even with --no-prune
        (tdir / "deleted-old-skill").symlink_to(SKILLS_ROOT / "deleted-old-skill")

        res = self.run_link("--no-local", "--targets", str(tdir), "--no-prune")
        self.assertIn("SKIP    work-report (foreign symlink", res.stdout)
        self.assertIn("SKIP    plan-review (existing non-symlink", res.stdout)
        self.assertIn("PRUNE   deleted-old-skill", res.stdout)
        self.assertFalse((tdir / "deleted-old-skill").is_symlink())
        self.assertEqual((tdir / "work-report").resolve(), foreign_src)
        self.assertTrue((tdir / "plan-review").is_dir() and not (tdir / "plan-review").is_symlink())
        self.assertTrue((tdir / "frontend-craft").is_symlink())

        # --exclude + --prune removes excluded repo link only
        res_ex = self.run_link("--no-local", "--targets", str(tdir), "--exclude", "frontend-craft", "--prune")
        self.assertIn("PRUNE   frontend-craft", res_ex.stdout)
        self.assertFalse((tdir / "frontend-craft").exists())
        self.assertEqual((tdir / "work-report").resolve(), foreign_src)
        self.assertTrue((tdir / "plan-review").is_dir())

        # --unlink removes remaining repo symlinks while preserving foreign & local
        res_un = self.run_link("--no-local", "--targets", str(tdir), "--unlink")
        self.assertIn("UNLINK  repo-clean", res_un.stdout)
        self.assertFalse((tdir / "repo-clean").exists())
        self.assertEqual((tdir / "work-report").resolve(), foreign_src)
        self.assertTrue((tdir / "plan-review").is_dir())

    def test_skills_subset_and_link_local_precedence(self) -> None:
        # Build a lightweight temp repo mirror so we can test .link.local without touching the real repo
        mirror = self.tmp_root / "mirror-repo"
        (mirror / "scripts").mkdir(parents=True)
        shutil.copy2(LINK_SCRIPT, mirror / "scripts" / "link.sh")
        (mirror / "skills").symlink_to(SKILLS_ROOT)
        (mirror / ".link.local").write_text(
            "TARGETS=claude\nEXCLUDE=frontend-craft\nPRUNE=true\n",
            encoding="utf-8",
        )
        (self.fake_home / ".claude").mkdir(parents=True)
        (self.fake_home / ".codex").mkdir(parents=True)

        # Default honors .link.local (only claude, excluding frontend-craft)
        res_local = self.run_link(script_path=mirror / "scripts" / "link.sh")
        self.assertIn("==> claude", res_local.stdout)
        self.assertNotIn("==> codex", res_local.stdout)
        self.assertFalse((self.fake_home / ".claude" / "skills" / "frontend-craft").exists())
        self.assertTrue((self.fake_home / ".claude" / "skills" / "repo-clean").is_symlink())

        # --skills subset overrides and --no-local ignores .link.local
        res_sub = self.run_link(
            "--no-local",
            "--targets",
            "codex",
            "--skills",
            "plan-review,code-sync",
            script_path=mirror / "scripts" / "link.sh",
        )
        self.assertIn("linked=2", res_sub.stdout)
        linked_codex = sorted(p.name for p in (self.fake_home / ".codex" / "skills").iterdir())
        self.assertEqual(linked_codex, ["code-sync", "plan-review"])

        # Unknown skill fails cleanly with rc=1
        self.run_link("--no-local", "--targets", "codex", "--skills", "nonexistent-skill", expect_rc=1)

    def test_agents_alias_opt_in_only_not_autodetected(self) -> None:
        # ~/.agents existing must NOT trigger auto-detection (avoids duplicate discovery),
        # but explicit --targets agents must link cleanly into ~/.agents/skills.
        (self.fake_home / ".agents").mkdir(parents=True)
        (self.fake_home / ".claude").mkdir(parents=True)

        auto = self.run_link("--no-local")
        self.assertIn("==> claude", auto.stdout)
        self.assertNotIn("==> agents", auto.stdout)
        self.assertFalse((self.fake_home / ".agents" / "skills").exists())

        explicit = self.run_link("--no-local", "--targets", "agents", "--skills", "plan-review")
        self.assertIn("==> agents", explicit.stdout)
        self.assertTrue((self.fake_home / ".agents" / "skills" / "plan-review").is_symlink())

    def test_host_subagent_sync_opt_out_safety_and_plugin_coexistence(self) -> None:
        (self.fake_home / ".gemini" / "config").mkdir(parents=True)
        (self.fake_home / ".claude" / "agents").mkdir(parents=True)
        (self.fake_home / ".codex").mkdir(parents=True)
        (self.fake_home / ".config" / "opencode" / "agents").mkdir(parents=True)
        (self.fake_home / ".cursor").mkdir(parents=True)

        # Existing local non-symlink agent in OpenCode must be preserved; broken repo agent symlink cleaned.
        local_oc = self.fake_home / ".config" / "opencode" / "agents" / "agent-review.md"
        local_oc.write_text("# custom local opencode reviewer\n", encoding="utf-8")
        broken_claude_agent = self.fake_home / ".claude" / "agents" / "removed-agent.md"
        broken_claude_agent.symlink_to(HOSTS_ROOT / "claude" / "agents" / "removed-agent.md")

        # Dry-run must not create ~/.codex/agents or ~/.cursor/agents or mutate anything
        dry = self.run_link("--no-local", "--dry-run")
        self.assertIn("[dry-run] LINK    agent:agent-review.md", dry.stdout)
        self.assertIn("[dry-run] LINK    agent:agent-review.toml", dry.stdout)
        self.assertFalse((self.fake_home / ".codex" / "agents").exists())
        self.assertFalse((self.fake_home / ".cursor" / "agents").exists())
        self.assertTrue(broken_claude_agent.is_symlink())

        # Real sync links Claude, Codex & Cursor agents, skips local OpenCode file, prunes broken Claude link
        res = self.run_link("--no-local")
        claude_ag = self.fake_home / ".claude" / "agents" / "agent-review.md"
        codex_ag = self.fake_home / ".codex" / "agents" / "agent-review.toml"
        cursor_ag = self.fake_home / ".cursor" / "agents" / "agent-review.md"
        self.assertTrue(claude_ag.is_symlink())
        self.assertEqual(claude_ag.resolve(), (HOSTS_ROOT / "claude" / "agents" / "agent-review.md").resolve())
        self.assertTrue(codex_ag.is_symlink())
        self.assertEqual(codex_ag.resolve(), (HOSTS_ROOT / "codex" / "agents" / "agent-review.toml").resolve())
        self.assertTrue(cursor_ag.is_symlink())
        self.assertEqual(cursor_ag.resolve(), (HOSTS_ROOT / "cursor" / "agents" / "agent-review.md").resolve())
        self.assertFalse(broken_claude_agent.is_symlink())
        self.assertIn("SKIP    agent:agent-review.md (existing non-symlink", res.stdout)
        self.assertEqual(local_oc.read_text(encoding="utf-8"), "# custom local opencode reviewer\n")
        self.assertFalse((self.fake_home / ".gemini" / "config" / "agents").exists())

        # Excluding agent-review with --prune removes the coupled repo agent symlinks
        res_ex = self.run_link("--no-local", "--exclude", "agent-review", "--prune")
        self.assertIn("PRUNE   agent:agent-review.md", res_ex.stdout)
        self.assertIn("PRUNE   agent:agent-review.toml", res_ex.stdout)
        self.assertFalse(claude_ag.exists())
        self.assertFalse(codex_ag.exists())
        self.assertFalse(cursor_ag.exists())
        self.assertTrue(local_oc.is_file())

        # Re-link, then opt out with --no-agents --prune
        self.run_link("--no-local")
        self.assertTrue(claude_ag.is_symlink())
        self.assertTrue(cursor_ag.is_symlink())
        res_noag = self.run_link("--no-local", "--no-agents", "--prune")
        self.assertIn("PRUNE   agent:agent-review.md", res_noag.stdout)
        self.assertFalse(claude_ag.exists())
        self.assertFalse(codex_ag.exists())
        self.assertFalse(cursor_ag.exists())
        self.assertTrue((self.fake_home / ".claude" / "skills" / "agent-review").is_symlink())

        # Plugin coexistence NOTE appears in --status when native plugins are also present,
        # and is suppressed during --unlink
        (self.fake_home / ".gemini" / "config" / "plugins" / "ainward-skills").mkdir(parents=True)
        (self.fake_home / ".claude" / "plugins").mkdir(parents=True)
        (self.fake_home / ".claude" / "plugins" / "installed_plugins.json").write_text(
            '{"plugins": {"ainward-skills@ainward-skills": []}}\n',
            encoding="utf-8",
        )
        (self.fake_home / ".codex" / "plugins" / "cache" / "ainward-skills" / "ainward-skills").mkdir(parents=True)
        st = self.run_link("--no-local", "--status")
        self.assertIn("NOTE    Antigravity plugin also exists", st.stdout)
        self.assertIn("NOTE    Claude Code plugin ainward-skills@* is also installed", st.stdout)
        self.assertIn("NOTE    Codex plugin ainward-skills@ainward-skills is also installed", st.stdout)

        # Auto-detect skips full-native-plugin hosts (Antigravity & Claude Code) to prevent duplicate links,
        # while still syncing Codex (whose plugin bundles skills only) and Cursor; explicit --targets overrides.
        auto_with_plugins = self.run_link("--no-local")
        self.assertIn("SKIP    antigravity (full native plugin already installed", auto_with_plugins.stdout)
        self.assertIn("SKIP    claude (full native plugin already installed", auto_with_plugins.stdout)
        self.assertFalse(claude_ag.exists())
        self.assertTrue(codex_ag.is_symlink())
        self.assertTrue(cursor_ag.is_symlink())

        # Explicit --targets still allows forcing symlinks if requested, and --unlink cleans both skills & agents
        self.run_link("--no-local", "--targets", "antigravity,claude,codex,opencode,cursor")
        self.assertTrue(claude_ag.is_symlink())
        un = self.run_link("--no-local", "--unlink")
        self.assertIn("UNLINK  agent:agent-review.md", un.stdout)
        self.assertIn("UNLINK  agent:agent-review.toml", un.stdout)
        self.assertNotIn("NOTE    Antigravity plugin", un.stdout)
        self.assertNotIn("NOTE    Codex plugin", un.stdout)
        self.assertFalse(claude_ag.exists())
        self.assertFalse(codex_ag.exists())
        self.assertFalse(cursor_ag.exists())
        self.assertTrue(local_oc.is_file())

        # .link.local AGENTS=false suppresses agent symlinking
        mirror = self.tmp_root / "mirror-agents-off"
        (mirror / "scripts").mkdir(parents=True)
        shutil.copy2(LINK_SCRIPT, mirror / "scripts" / "link.sh")
        (mirror / "skills").symlink_to(SKILLS_ROOT)
        (mirror / "hosts").symlink_to(HOSTS_ROOT)
        (mirror / ".link.local").write_text("TARGETS=claude,codex,cursor\nAGENTS=false\n", encoding="utf-8")
        self.run_link(script_path=mirror / "scripts" / "link.sh")
        self.assertTrue((self.fake_home / ".claude" / "skills" / "agent-review").is_symlink())
        self.assertFalse(claude_ag.exists())
        self.assertFalse(codex_ag.exists())
        self.assertFalse(cursor_ag.exists())

    def test_antigravity_plugins_json_coexistence_detection(self) -> None:
        cfg_dir = self.fake_home / ".gemini" / "config"
        cfg_dir.mkdir(parents=True)
        projects_dir = self.fake_home / "projects"
        suite_dir = projects_dir / "ainward-skills"
        suite_dir.mkdir(parents=True)
        (suite_dir / "plugin.json").write_text('{"name": "ainward-skills"}\n', encoding="utf-8")
        plugins_json = cfg_dir / "plugins.json"

        # 1. Explicit include_only registration via ~/projects triggers NOTE.
        plugins_json.write_text(
            '{"entries": [{"path": "~/projects", "include_only": ["ainward-skills"]}]}\n',
            encoding="utf-8",
        )
        st_inc = self.run_link("--no-local", "--targets", "antigravity", "--status")
        self.assertIn("NOTE    Antigravity plugin is also registered via ~/.gemini/config/plugins.json", st_inc.stdout)

        # 2. Broad parent directory scan (no include_only) also detects ainward-skills/plugin.json.
        plugins_json.write_text('{"entries": [{"path": "~/projects"}]}\n', encoding="utf-8")
        st_scan = self.run_link("--no-local", "--targets", "antigravity", "--status")
        self.assertIn("NOTE    Antigravity plugin is also registered via ~/.gemini/config/plugins.json", st_scan.stdout)

        # 3. Explicit exclude (plain, ./, trailing slash, ~/-prefixed, and symlinked realpath) must NOT false-positive.
        sym_projects = self.fake_home / "projects-link"
        sym_projects.symlink_to(projects_dir)
        for exc_pat in (
            "ainward-skills",
            "./ainward-skills",
            "ainward-skills/",
            "~/projects/ainward-skills",
            str(sym_projects / "ainward-skills"),
        ):
            plugins_json.write_text(
                f'{{"entries": [{{"path": "~/projects", "exclude": ["{exc_pat}"]}}]}}\n',
                encoding="utf-8",
            )
            st_exc = self.run_link("--no-local", "--targets", "antigravity", "--status")
            self.assertNotIn("NOTE    Antigravity plugin", st_exc.stdout, msg=f"false positive for exclude={exc_pat!r}")

        # 4. Segment-boundary exclude: excluding projects/ainward-skills must NOT hide other-projects/ainward-skills.
        other_suite = self.fake_home / "other-projects" / "ainward-skills"
        other_suite.mkdir(parents=True)
        (other_suite / "plugin.json").write_text('{"name": "ainward-skills"}\n', encoding="utf-8")
        plugins_json.write_text(
            '{"entries": [{"path": "~/other-projects", "exclude": ["projects/ainward-skills"]}]}\n',
            encoding="utf-8",
        )
        st_seg = self.run_link("--no-local", "--targets", "antigravity", "--status")
        self.assertIn("NOTE    Antigravity plugin is also registered via ~/.gemini/config/plugins.json", st_seg.stdout)

        # 5. Non-existent path, directory without plugin.json, and different plugin name must NOT false-positive.
        no_manifest = self.fake_home / "no-manifest" / "ainward-skills"
        no_manifest.mkdir(parents=True)
        diff_name = self.fake_home / "diff-name" / "ainward-skills"
        diff_name.mkdir(parents=True)
        (diff_name / "plugin.json").write_text('{"name": "other-plugin"}\n', encoding="utf-8")
        plugins_json.write_text(
            '{"entries": [{"path": "~/does-not-exist"}, {"path": "~/no-manifest"}, {"path": "~/diff-name"}]}\n',
            encoding="utf-8",
        )
        st_neg = self.run_link("--no-local", "--targets", "antigravity", "--status")
        self.assertNotIn("NOTE    Antigravity plugin", st_neg.stdout)

        # 6. Malformed non-list exclude on an earlier entry must NOT abort scanning later valid entries.
        plugins_json.write_text(
            '{"entries": [{"path": "~/diff-name", "exclude": 123}, {"path": "~/projects", "include_only": ["ainward-skills/"]}]}\n',
            encoding="utf-8",
        )
        st_resilient = self.run_link("--no-local", "--targets", "antigravity", "--status")
        self.assertIn("NOTE    Antigravity plugin is also registered via ~/.gemini/config/plugins.json", st_resilient.stdout)

        # 7. Inherited config preserves real candidate paths, custom clone dir names, and malformed include_only guards.
        custom_clone = self.fake_home / "other-projects" / "my-skills"
        custom_clone.mkdir(parents=True)
        (custom_clone / "plugin.json").write_text('{"name": "ainward-skills"}\n', encoding="utf-8")
        shared_cfg = self.fake_home / "shared-plugins.json"
        shared_cfg.write_text(
            '{"entries": [{"path": "~/other-projects", "include_only": ["ainward-skills", "my-skills"]}]}\n',
            encoding="utf-8",
        )
        # Path-scoped exclude for ~/projects/ainward-skills must NOT exclude ~/other-projects/ainward-skills.
        plugins_json.write_text(
            '{"inherits": [{"path": "~/shared-plugins.json", "exclude": ["projects/ainward-skills", "my-skills"]}]}\n',
            encoding="utf-8",
        )
        st_inh = self.run_link("--no-local", "--targets", "antigravity", "--status")
        self.assertIn("NOTE    Antigravity plugin is also registered via ~/.gemini/config/plugins.json", st_inh.stdout)

        # Unrelated include_only path or invalid non-list include_only must NOT match.
        for bad_inh in (
            '{"inherits": [{"path": "~/shared-plugins.json", "include_only": ["~/unrelated/ainward-skills"]}]}',
            '{"inherits": [{"path": "~/shared-plugins.json", "include_only": 123}]}',
            '{"inherits": [{"path": "~/shared-plugins.json", "exclude": ["ainward-skills/", "my-skills"]}]}',
        ):
            plugins_json.write_text(bad_inh + "\n", encoding="utf-8")
            st_inh_neg = self.run_link("--no-local", "--targets", "antigravity", "--status")
            self.assertNotIn("NOTE    Antigravity plugin", st_inh_neg.stdout, msg=f"unexpected match for {bad_inh}")

        # Custom clone dir name works via inherits.include_only.
        plugins_json.write_text(
            '{"inherits": [{"path": "~/shared-plugins.json", "include_only": ["my-skills"]}]}\n',
            encoding="utf-8",
        )
        st_custom = self.run_link("--no-local", "--targets", "antigravity", "--status")
        self.assertIn("NOTE    Antigravity plugin is also registered via ~/.gemini/config/plugins.json", st_custom.stdout)

        # 8. Unlink suppresses the coexistence NOTE cleanly.
        plugins_json.write_text(
            '{"entries": [{"path": "~/projects", "include_only": ["ainward-skills"]}]}\n',
            encoding="utf-8",
        )
        un = self.run_link("--no-local", "--targets", "antigravity", "--unlink")
        self.assertNotIn("NOTE    Antigravity plugin", un.stdout)


if __name__ == "__main__":
    unittest.main()
