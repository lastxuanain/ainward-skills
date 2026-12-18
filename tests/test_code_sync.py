#!/usr/bin/env python3
"""End-to-end regression test suite for skills/code-sync/scripts/code_sync.py.

Uses real isolated temporary Git repositories, bare remotes, and linked worktrees.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from typing import Any, Dict, Optional

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "skills" / "code-sync" / "scripts" / "code_sync.py"


def git(cwd: pathlib.Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "Tester")
    env.setdefault("GIT_AUTHOR_EMAIL", "tester@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "Tester")
    env.setdefault("GIT_COMMITTER_EMAIL", "tester@example.com")
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if check and proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed (rc={proc.returncode}): {proc.stderr}")
    return proc


def run_cli(*args: str, expect_rc: int = 0) -> Dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != expect_rc:
        raise AssertionError(
            f"code_sync.py {' '.join(args)} returned {proc.returncode}, expected {expect_rc}\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    out = proc.stdout.strip() or proc.stderr.strip()
    return json.loads(out)


def commit_file(repo: pathlib.Path, relpath: str, content: str, message: str) -> str:
    p = repo / relpath
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    git(repo, "add", relpath)
    git(repo, "commit", "-m", message)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


class CodeSyncTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="code-sync-test-")
        self.tmp_root = pathlib.Path(self._tmp.name).resolve()
        self.remote = self.tmp_root / "origin.git"
        self.repo = self.tmp_root / "app"
        self.remote.mkdir()
        self.repo.mkdir()

        git(self.remote, "init", "--bare", "-b", "main")
        git(self.repo, "init", "-b", "main")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        commit_file(self.repo, "core.py", "def run():\n    return 1\n", "feat: init")
        git(self.repo, "push", "-u", "origin", "main")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _advance_origin_main(self, relpath: str, content: str, message: str) -> str:
        """Advance origin/main via a separate clone and fetch into self.repo without moving local main."""
        pusher = self.tmp_root / f"pusher-{time.time_ns()}"
        git(self.tmp_root, "clone", str(self.remote), str(pusher))
        sha = commit_file(pusher, relpath, content, message)
        git(pusher, "push", "origin", "main")
        git(self.repo, "fetch", "origin")
        return sha

    def test_sense_uses_no_optional_locks_and_preserves_index_mtime(self) -> None:
        # Backdate .git/index and verify sense does not bump its mtime
        idx_path = self.repo / ".git" / "index"
        old_ts = time.time() - 3600
        os.utime(str(idx_path), (old_ts, old_ts))
        before_ns = os.stat(idx_path).st_mtime_ns

        res = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        after_ns = os.stat(idx_path).st_mtime_ns
        self.assertEqual(before_ns, after_ns)
        self.assertEqual(res["target"]["alignment"], "up_to_date")
        self.assertEqual(res["target"]["mounted_worktree"], str(self.repo))

    def test_unmounted_can_ff_creates_temp_worktree_and_finish_strict_allowlist(self) -> None:
        # Switch self.repo to a feature branch with unrelated dirty files
        git(self.repo, "checkout", "-b", "feat/work")
        commit_file(self.repo, "feat.py", "x = 1\n", "feat: work")
        (self.repo / "unrelated_dirty.txt").write_text("keep-me\n", encoding="utf-8")

        # Advance origin/main so local main lags by 1 commit (0 ahead, 1 behind)
        new_origin_sha = self._advance_origin_main("upstream.py", "u = 2\n", "feat: upstream")

        s = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        self.assertEqual(s["target"]["alignment"], "can_ff")
        self.assertEqual(s["target"]["audit_target_ref"], "refs/remotes/origin/main")
        self.assertTrue(s["target"]["cached_remote_used"])
        self.assertIsNone(s["target"]["mounted_worktree"])

        # Prepare safely fast-forwards unmounted local main via `git fetch .` and creates sibling worktree
        prep = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        self.assertTrue(prep["created_temp_worktree"])
        self.assertFalse(prep["reused_temp_worktree"])
        self.assertTrue(prep["sync_marker_present"])
        self.assertTrue(prep["fast_forwarded"])
        self.assertEqual(prep["base_sha"], new_origin_sha)
        temp_wt = pathlib.Path(prep["landing_path"])
        self.assertTrue(temp_wt.is_dir())
        self.assertEqual(temp_wt.name, "app-sync-main")

        # Private gitdir marker exists with 0600 permissions and never pollutes working tree git status
        import stat as stat_mod

        wt_git_dir = pathlib.Path(git(temp_wt, "rev-parse", "--git-dir").stdout.strip())
        if not wt_git_dir.is_absolute():
            wt_git_dir = (temp_wt / wt_git_dir).resolve()
        marker_file = wt_git_dir / "ainward-code-sync.json"
        self.assertTrue(marker_file.is_file())
        self.assertEqual(stat_mod.S_IMODE(os.stat(marker_file).st_mode), 0o600)
        self.assertEqual(git(temp_wt, "status", "--porcelain").stdout.strip(), "")

        # Sense detects mounted_is_sync_worktree + mounted_sync_marker
        s_after = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        self.assertTrue(s_after["target"]["mounted_is_sync_worktree"])
        self.assertTrue(s_after["target"]["mounted_sync_marker"])

        # Source worktree & unrelated dirty file must remain untouched
        self.assertEqual(git(self.repo, "branch", "--show-current").stdout.strip(), "feat/work")
        self.assertEqual((self.repo / "unrelated_dirty.txt").read_text(encoding="utf-8"), "keep-me\n")

        # Prepare again while sibling temp worktree exists must refuse safely (no clobber!)
        clash = run_cli("prepare", "--repo", str(self.repo), "--target", "main", expect_rc=1)
        self.assertEqual(clash["error_code"], "temp_worktree_exists")

        # Explicit --reuse-temp-worktree allows reusing the registered sync worktree intentionally
        reused = run_cli("prepare", "--repo", str(self.repo), "--target", "main", "--reuse-temp-worktree")
        self.assertFalse(reused["created_temp_worktree"])
        self.assertTrue(reused["reused_temp_worktree"])
        self.assertTrue(reused["sync_marker_present"])
        self.assertEqual(reused["landing_path"], str(temp_wt))

        # Edit synced file + an unexpected extra file inside temp_wt
        (temp_wt / "core.py").write_text("def run():\n    return 2\n", encoding="utf-8")
        (temp_wt / "stray.txt").write_text("stray\n", encoding="utf-8")

        # Finish must REFUSE when unexpected dirty files exist outside --files
        refused = run_cli(
            "finish",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--files",
            "core.py",
            "--message",
            "fix: port core",
            expect_rc=1,
        )
        self.assertEqual(refused["error_code"], "unexpected_dirty_files")
        self.assertTrue(temp_wt.exists())

        # Remove stray file and finish cleanly -> commits strictly core.py and removes temp worktree
        (temp_wt / "stray.txt").unlink()
        fin = run_cli(
            "finish",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--files",
            "core.py",
            "--message",
            "fix: port core",
        )
        self.assertEqual(fin["branch"], "main")
        self.assertFalse(temp_wt.exists())
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), fin["commit_sha"])
        self.assertEqual(git(self.repo, "show", "main:core.py").stdout, "def run():\n    return 2\n")

        # Unregistered leftover directory at planned sibling path must also be refused safely
        temp_wt.mkdir()
        (temp_wt / "leftover.txt").write_text("keep\n", encoding="utf-8")
        leftover_err = run_cli("prepare", "--repo", str(self.repo), "--target", "main", expect_rc=1)
        self.assertEqual(leftover_err["error_code"], "temp_worktree_exists")
        self.assertEqual((temp_wt / "leftover.txt").read_text(encoding="utf-8"), "keep\n")

    def test_mounted_dirty_target_worktree_not_fast_forwarded_and_clean_mounted_ff(self) -> None:
        # Mount release/v2 in a separate linked worktree
        git(self.repo, "checkout", "-b", "release/v2")
        git(self.repo, "push", "-u", "origin", "release/v2")
        git(self.repo, "checkout", "main")

        wt_rel = self.tmp_root / "wt-release-v2"
        git(self.repo, "worktree", "add", str(wt_rel), "release/v2")

        # Advance origin/release/v2 via separate clone
        pusher = self.tmp_root / "pusher-rel"
        git(self.tmp_root, "clone", "-b", "release/v2", str(self.remote), str(pusher))
        new_rel_sha = commit_file(pusher, "rel.txt", "rel\n", "feat: rel upstream")
        git(pusher, "push", "origin", "release/v2")
        git(self.repo, "fetch", "origin")

        # Case 1: wt_rel is DIRTY -> prepare must NOT fast-forward or stash!
        (wt_rel / "core.py").write_text("# local wip\n", encoding="utf-8")
        s_dirty = run_cli("sense", "--repo", str(self.repo), "--target", "release/v2")
        self.assertEqual(s_dirty["target"]["alignment"], "can_ff")
        self.assertTrue(s_dirty["target"]["mounted_worktree_dirty"])
        self.assertEqual(s_dirty["target"]["audit_target_ref"], "refs/heads/release/v2")
        self.assertEqual(s_dirty["target"]["lagging_dirty_worktree_commits"], 1)

        p_dirty = run_cli("prepare", "--repo", str(self.repo), "--target", "release/v2")
        self.assertFalse(p_dirty["created_temp_worktree"])
        self.assertFalse(p_dirty["fast_forwarded"])
        self.assertEqual(p_dirty["lagging_dirty_worktree_commits"], 1)
        self.assertEqual((wt_rel / "core.py").read_text(encoding="utf-8"), "# local wip\n")
        self.assertEqual(git(self.repo, "stash", "list").stdout.strip(), "")

        # Case 2: wt_rel is CLEAN -> prepare safely fast-forwards it in place
        git(wt_rel, "checkout", "--", "core.py")
        p_clean = run_cli("prepare", "--repo", str(self.repo), "--target", "release/v2")
        self.assertFalse(p_clean["created_temp_worktree"])
        self.assertTrue(p_clean["fast_forwarded"])
        self.assertEqual(p_clean["base_sha"], new_rel_sha)

    def test_diverged_target_gate_remote_only_and_finish_protects_primary(self) -> None:
        # Diverge local main vs origin/main
        commit_file(self.repo, "local_only.txt", "local\n", "feat: local ahead")
        self._advance_origin_main("remote_only.txt", "remote\n", "feat: remote ahead")

        s_div = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        self.assertEqual(s_div["target"]["alignment"], "diverged")
        self.assertTrue(s_div["target"]["needs_decision"])
        self.assertEqual(s_div["target"]["decision_reason"], "target_diverged_from_remote")

        err = run_cli("prepare", "--repo", str(self.repo), "--target", "main", expect_rc=1)
        self.assertEqual(err["error_code"], "target_diverged")

        # Explicit human override --allow-diverged-local proceeds on local main safely
        ok_div = run_cli("prepare", "--repo", str(self.repo), "--target", "main", "--allow-diverged-local")
        self.assertEqual(ok_div["landing_path"], str(self.repo))

        # Remote-only branch (exists only on origin/<target>)
        pusher = self.tmp_root / "pusher-remote-only"
        git(self.tmp_root, "clone", str(self.remote), str(pusher))
        git(pusher, "checkout", "-b", "release/v3")
        commit_file(pusher, "v3.txt", "v3\n", "feat: v3")
        git(pusher, "push", "origin", "release/v3")
        git(self.repo, "fetch", "origin")

        p_ro = run_cli("prepare", "--repo", str(self.repo), "--target", "release/v3")
        self.assertTrue(p_ro["created_temp_worktree"])
        self.assertTrue(p_ro["cached_remote_used"])
        self.assertTrue(pathlib.Path(p_ro["landing_path"]).is_dir())
        git(self.repo, "worktree", "remove", p_ro["landing_path"])

        # finish must refuse primary/unmanaged worktree
        prot = run_cli(
            "finish",
            "--repo",
            str(self.repo),
            "--worktree",
            str(self.repo),
            "--files",
            "core.py",
            "--message",
            "bad",
            expect_rc=1,
        )
        self.assertEqual(prot["error_code"], "protected_worktree")

    def test_nested_new_directory_in_sense_and_finish_allowlist(self) -> None:
        # Untracked file inside a brand-new nested directory must expand to exact file paths in sense
        nested_src = self.repo / "drafts" / "sub" / "note.py"
        nested_src.parent.mkdir(parents=True)
        nested_src.write_text("n = 1\n", encoding="utf-8")

        s_mounted = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        src_paths = [e["path"] for e in s_mounted["source_dirty_files"]]
        tgt_paths = [e["path"] for e in s_mounted["target"]["mounted_worktree_dirty_files"]]
        self.assertIn("drafts/sub/note.py", src_paths)
        self.assertNotIn("drafts/", src_paths)
        self.assertIn("drafts/sub/note.py", tgt_paths)
        self.assertNotIn("drafts/", tgt_paths)

        # Switch primary off main and prepare an isolated temp worktree for main
        nested_src.unlink()
        git(self.repo, "checkout", "-b", "feat/new-pkg")
        prep = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])

        mod_file = temp_wt / "newpkg" / "sub" / "mod.py"
        stray_file = temp_wt / "newpkg" / "sub" / "stray.py"
        mod_file.parent.mkdir(parents=True)
        mod_file.write_text("VALUE = 42\n", encoding="utf-8")
        stray_file.write_text("STRAY = True\n", encoding="utf-8")

        # Stray file inside the same new directory must be caught by exact relative path
        refused = run_cli(
            "finish",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--files",
            "newpkg/sub/mod.py",
            "--message",
            "feat: add nested mod",
            expect_rc=1,
        )
        self.assertEqual(refused["error_code"], "unexpected_dirty_files")
        self.assertEqual(refused["details"]["unexpected_files"], ["newpkg/sub/stray.py"])
        self.assertTrue(temp_wt.exists())

        # Once stray is removed, committing the nested new-directory file succeeds cleanly
        stray_file.unlink()
        fin = run_cli(
            "finish",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--files",
            "newpkg/sub/mod.py",
            "--message",
            "feat: add nested mod",
        )
        self.assertEqual(fin["branch"], "main")
        self.assertFalse(temp_wt.exists())
        self.assertEqual(git(self.repo, "show", "main:newpkg/sub/mod.py").stdout, "VALUE = 42\n")

    def test_finish_rename_into_new_directory_enforces_strict_allowlist(self) -> None:
        git(self.repo, "checkout", "-b", "feat/rename")
        prep = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])

        # Staged rename via `git mv` into a new directory + follow-up unstaged edit (`RM` status)
        (temp_wt / "pkg").mkdir()
        git(temp_wt, "mv", "core.py", "pkg/core_v2.py")
        (temp_wt / "pkg" / "core_v2.py").write_text("def run():\n    return 99\n", encoding="utf-8")

        # Listing only the old path must refuse the unlisted new destination
        miss_dst = run_cli(
            "finish",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--files",
            "core.py",
            "--message",
            "refactor: rename core",
            expect_rc=1,
        )
        self.assertEqual(miss_dst["error_code"], "unexpected_dirty_files")
        self.assertEqual(miss_dst["details"]["unexpected_files"], ["pkg/core_v2.py"])

        # Listing only the new path must refuse the unlisted deleted source
        miss_src = run_cli(
            "finish",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--files",
            "pkg/core_v2.py",
            "--message",
            "refactor: rename core",
            expect_rc=1,
        )
        self.assertEqual(miss_src["error_code"], "unexpected_dirty_files")
        self.assertEqual(miss_src["details"]["unexpected_files"], ["core.py"])

        # Listing both old and new paths commits the rename + edit and removes temp worktree
        fin = run_cli(
            "finish",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--files",
            "core.py,pkg/core_v2.py",
            "--message",
            "refactor: move core into pkg",
        )
        self.assertFalse(temp_wt.exists())
        self.assertEqual(git(self.repo, "show", "main:pkg/core_v2.py").stdout, "def run():\n    return 99\n")
        self.assertNotEqual(git(self.repo, "cat-file", "-e", "main:core.py", check=False).returncode, 0)

        # Also verify pure staged deletion (`git rm`, status `D `) succeeds without pathspec failure
        prep2 = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt2 = pathlib.Path(prep2["landing_path"])
        git(temp_wt2, "rm", "pkg/core_v2.py")
        fin2 = run_cli(
            "finish",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt2),
            "--files",
            "pkg/core_v2.py",
            "--message",
            "refactor: remove core_v2",
        )
        self.assertFalse(temp_wt2.exists())
        self.assertNotEqual(git(self.repo, "cat-file", "-e", "main:pkg/core_v2.py", check=False).returncode, 0)

    def test_reuse_temp_worktree_refreshes_marker_and_preserves_unmarked_legacy(self) -> None:
        git(self.repo, "checkout", "-b", "feat/reuse")
        prep = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])

        wt_git_dir = pathlib.Path(git(temp_wt, "rev-parse", "--git-dir").stdout.strip())
        if not wt_git_dir.is_absolute():
            wt_git_dir = (temp_wt / wt_git_dir).resolve()
        marker_file = wt_git_dir / "ainward-code-sync.json"

        orig_data = json.loads(marker_file.read_text(encoding="utf-8"))
        old_ts = time.time() - 3600
        os.utime(str(marker_file), (old_ts, old_ts))
        before_mtime = os.stat(marker_file).st_mtime

        reused = run_cli("prepare", "--repo", str(self.repo), "--target", "main", "--reuse-temp-worktree")
        self.assertFalse(reused["created_temp_worktree"])
        self.assertTrue(reused["reused_temp_worktree"])
        self.assertTrue(reused["sync_marker_present"])

        after_mtime = os.stat(marker_file).st_mtime
        after_data = json.loads(marker_file.read_text(encoding="utf-8"))
        self.assertGreater(after_mtime, before_mtime)
        self.assertEqual(after_data["created_at"], orig_data["created_at"])
        self.assertEqual(after_data["reuse_count"], 1)
        self.assertIn("reused_at", after_data)
        self.assertEqual(git(temp_wt, "status", "--porcelain").stdout.strip(), "")

        # Unmarked legacy sibling *-sync-* worktree stays unmarked when reused
        marker_file.unlink()
        reused_legacy = run_cli("prepare", "--repo", str(self.repo), "--target", "main", "--reuse-temp-worktree")
        self.assertTrue(reused_legacy["reused_temp_worktree"])
        self.assertFalse(reused_legacy["sync_marker_present"])
        self.assertFalse(marker_file.exists())

        git(self.repo, "worktree", "remove", str(temp_wt))


if __name__ == "__main__":
    unittest.main()
