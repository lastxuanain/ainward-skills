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

        # Real run links all skills into both detected targets
        first = self.run_link("--no-local")
        self.assertIn(f"linked={len(self.all_skills) * 2}", first.stdout)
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


if __name__ == "__main__":
    unittest.main()
