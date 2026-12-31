#!/usr/bin/env python3
"""End-to-end regression test suite for skills/code-sync/scripts/code_sync.py.

Uses real isolated temporary Git repositories, bare remotes, and linked worktrees.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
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


def run_cli(*args: str, expect_rc: int = 0, env_extra: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    if proc.returncode != expect_rc:
        raise AssertionError(
            f"code_sync.py {' '.join(args)} returned {proc.returncode}, expected {expect_rc}\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    out = proc.stdout.strip() or proc.stderr.strip()
    if expect_rc == 2:
        return {"stderr": proc.stderr, "stdout": proc.stdout}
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
        git(self.repo, "config", "user.name", "Tester")
        git(self.repo, "config", "user.email", "tester@example.com")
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
        self.assertEqual(json.loads(marker_file.read_text(encoding="utf-8")).get("base_sha"), new_origin_sha)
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

        # Snapshot must REFUSE when unexpected dirty files exist outside --files
        refused = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            reused["base_sha"],
            "--files",
            "core.py",
            expect_rc=1,
        )
        self.assertEqual(refused["error_code"], "unexpected_dirty_files")
        self.assertTrue(temp_wt.exists())

        # Remove stray file, seal snapshot, and finish cleanly -> commits strictly core.py and removes temp worktree
        (temp_wt / "stray.txt").unlink()
        snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            reused["base_sha"],
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-core.json"),
        )
        self.assertTrue(snap["can_finish"])
        self.assertEqual(stat_mod.S_IMODE(os.stat(snap["snapshot_path"]).st_mode), 0o600)

        # Bare legacy finish without --snapshot must be strictly rejected (fail-closed CLI)
        run_cli(
            "finish",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--files",
            "core.py",
            "--message",
            "fix: port core",
            expect_rc=2,
        )

        fin = run_cli(
            "finish",
            "--snapshot",
            snap["snapshot_path"],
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

        # snapshot must refuse primary/unmanaged worktree
        prot = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(self.repo),
            "--target",
            "main",
            "--base-sha",
            ok_div["base_sha"],
            "--files",
            "core.py",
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
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "newpkg/sub/mod.py",
            expect_rc=1,
        )
        self.assertEqual(refused["error_code"], "unexpected_dirty_files")
        self.assertEqual(refused["details"]["unexpected_files"], ["newpkg/sub/stray.py"])
        self.assertTrue(temp_wt.exists())

        # Once stray is removed, snapshotting & committing the nested new-directory file succeeds cleanly
        stray_file.unlink()
        snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "newpkg/sub/mod.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-nested.json"),
        )
        fin = run_cli(
            "finish",
            "--snapshot",
            snap["snapshot_path"],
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
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            expect_rc=1,
        )
        self.assertEqual(miss_dst["error_code"], "unexpected_dirty_files")
        self.assertEqual(miss_dst["details"]["unexpected_files"], ["pkg/core_v2.py"])

        # Listing only the new path must refuse the unlisted deleted source
        miss_src = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "pkg/core_v2.py",
            expect_rc=1,
        )
        self.assertEqual(miss_src["error_code"], "unexpected_dirty_files")
        self.assertEqual(miss_src["details"]["unexpected_files"], ["core.py"])

        # Listing both old and new paths commits the rename + edit and removes temp worktree
        snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py,pkg/core_v2.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-rename.json"),
        )
        fin = run_cli(
            "finish",
            "--snapshot",
            snap["snapshot_path"],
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
        snap2 = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt2),
            "--target",
            "main",
            "--base-sha",
            prep2["base_sha"],
            "--files",
            "pkg/core_v2.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-del.json"),
        )
        fin2 = run_cli(
            "finish",
            "--snapshot",
            snap2["snapshot_path"],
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

        # Unmarked legacy sibling *-sync-* worktree stays unmarked when reused and can still snapshot/finish
        marker_file.unlink()
        reused_legacy = run_cli("prepare", "--repo", str(self.repo), "--target", "main", "--reuse-temp-worktree")
        self.assertTrue(reused_legacy["reused_temp_worktree"])
        self.assertFalse(reused_legacy["sync_marker_present"])
        self.assertFalse(marker_file.exists())

        (temp_wt / "core.py").write_text("def run():\n    return 7\n", encoding="utf-8")
        legacy_snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            reused_legacy["base_sha"],
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-legacy.json"),
        )
        self.assertFalse(legacy_snap["marker_present"])
        fin_legacy = run_cli("finish", "--snapshot", legacy_snap["snapshot_path"], "--message", "fix: legacy port")
        self.assertEqual(fin_legacy["branch"], "main")
        self.assertFalse(temp_wt.exists())

    def test_finish_rejects_unique_ignored_files_before_commit_but_allows_caches_and_identical_copies(self) -> None:
        commit_file(
            self.repo,
            ".gitignore",
            ".env\n.env.*\n__pycache__/\n.pytest_cache/\n.DS_Store\nignored_bulk/\n",
            "chore: add gitignore",
        )
        # Keep a shared .env in primary worktree
        (self.repo / ".env").write_text("SHARED=1\n", encoding="utf-8")
        git(self.repo, "checkout", "-b", "feat/ignored-guard")
        main_before = git(self.repo, "rev-parse", "refs/heads/main").stdout.strip()

        prep = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        (temp_wt / "core.py").write_text("def run():\n    return 10\n", encoding="utf-8")

        # 1. Unique .env.local in temp worktree -> snapshot surfaces it (can_finish=False) and finish permanently refuses
        (temp_wt / ".env.local").write_text("LOCAL_SECRET=keep\n", encoding="utf-8")
        snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-ignored.json"),
        )
        self.assertFalse(snap["can_finish"])
        self.assertEqual(snap["unique_ignored_files"], [".env.local"])

        refused = run_cli("finish", "--snapshot", snap["snapshot_path"], "--message", "fix: guarded", expect_rc=1)
        self.assertEqual(refused["error_code"], "snapshot_not_finishable")
        self.assertEqual(refused["details"]["unique_ignored_files"], [".env.local"])
        self.assertTrue(temp_wt.exists())
        self.assertEqual((temp_wt / ".env.local").read_text(encoding="utf-8"), "LOCAL_SECRET=keep\n")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)

        # 2. Even if an identical .env.local appears in main OR .env.local is deleted, the blocked snapshot stays disqualified
        (self.repo / ".env.local").write_text("LOCAL_SECRET=keep\n", encoding="utf-8")
        refused_after_copy = run_cli("finish", "--snapshot", snap["snapshot_path"], "--message", "fix: stale copy", expect_rc=1)
        self.assertEqual(refused_after_copy["error_code"], "snapshot_not_finishable")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)
        (self.repo / ".env.local").unlink()

        (temp_wt / ".env.local").unlink()
        refused_after_unlink = run_cli("finish", "--snapshot", snap["snapshot_path"], "--message", "fix: stale unlink", expect_rc=1)
        self.assertEqual(refused_after_unlink["error_code"], "snapshot_not_finishable")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)

        # 3. Take a fresh clean snapshot (with regenerable caches + identical .env copy), then verify live TOCTOU blockers
        (temp_wt / ".env").write_text("SHARED=1\n", encoding="utf-8")
        (temp_wt / "__pycache__").mkdir()
        (temp_wt / "__pycache__" / "core.cpython-312.pyc").write_bytes(b"\x00pyc")
        (temp_wt / ".pytest_cache").mkdir()
        (temp_wt / ".pytest_cache" / "README.md").write_text("cache\n", encoding="utf-8")
        (temp_wt / ".DS_Store").write_bytes(b"ds")

        fresh_snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-ignored-fresh.json"),
        )
        self.assertTrue(fresh_snap["can_finish"])

        bulk_dir = temp_wt / "ignored_bulk"
        bulk_dir.mkdir()
        for idx in range(505):
            (bulk_dir / f"f-{idx}.txt").write_text("x", encoding="utf-8")
        refused_unv = run_cli("finish", "--snapshot", fresh_snap["snapshot_path"], "--message", "fix: bulk", expect_rc=1)
        self.assertEqual(refused_unv["error_code"], "unverifiable_ignored_files")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)

        import shutil as shutil_mod

        shutil_mod.rmtree(bulk_dir)
        (temp_wt / ".env.late").write_text("LATE_SECRET=1\n", encoding="utf-8")
        refused_late = run_cli("finish", "--snapshot", fresh_snap["snapshot_path"], "--message", "fix: late env", expect_rc=1)
        self.assertEqual(refused_late["error_code"], "unique_ignored_files")
        self.assertEqual(refused_late["details"]["unique_ignored_files"], [".env.late"])
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)

        # 4. Once late blockers are removed, caches + identical .env are allowed and the clean snapshot commits cleanly
        (temp_wt / ".env.late").unlink()
        fin = run_cli("finish", "--snapshot", fresh_snap["snapshot_path"], "--message", "fix: guarded ok")
        self.assertEqual(fin["branch"], "main")
        self.assertFalse(temp_wt.exists())
        self.assertEqual(git(self.repo, "show", "main:core.py").stdout, "def run():\n    return 10\n")

    def test_finish_rejects_content_index_branch_head_marker_drift_and_prunes_stale_snapshots(self) -> None:
        import stat as stat_mod

        custom_tmp = self.tmp_root / "isolated-tmp"
        custom_tmp.mkdir()
        env_tmp = {"TMPDIR": str(custom_tmp)}

        git(self.repo, "checkout", "-b", "feat/drift")
        git(self.repo, "branch", "other-target", "main")
        main_before = git(self.repo, "rev-parse", "refs/heads/main").stdout.strip()
        other_before = git(self.repo, "rev-parse", "refs/heads/other-target").stdout.strip()

        prep = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        reviewed_body = "def run():\n    return 42\n"
        (temp_wt / "core.py").write_text(reviewed_body, encoding="utf-8")

        snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            env_extra=env_tmp,
        )
        snap_path = pathlib.Path(snap["snapshot_path"])
        self.assertEqual(snap_path.parent, custom_tmp)
        self.assertEqual(stat_mod.S_IMODE(os.stat(snap_path).st_mode), 0o600)

        # Plant stale (>24h) and fresh snapshots and confirm next snapshot prunes only the stale one
        prefix = snap_path.name.rsplit("-", 3)[0]
        stale_snap = custom_tmp / f"{prefix}-20200101-000000-1.json"
        fresh_snap = custom_tmp / f"{prefix}-20990101-000000-2.json"
        stale_snap.write_text("{}", encoding="utf-8")
        fresh_snap.write_text("{}", encoding="utf-8")
        old_ts = time.time() - 48 * 3600
        os.utime(str(stale_snap), (old_ts, old_ts))
        run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            env_extra=env_tmp,
        )
        self.assertFalse(stale_snap.exists())
        self.assertTrue(fresh_snap.exists())

        # 1. Same-file parallel edit (git status path unchanged) -> content_drifted
        (temp_wt / "core.py").write_text(reviewed_body + "# sneaky parallel edit\n", encoding="utf-8")
        err_content = run_cli("finish", "--snapshot", str(snap_path), "--message", "fix: core", expect_rc=1)
        self.assertEqual(err_content["error_code"], "content_drifted")
        self.assertEqual(err_content["details"]["drifted_files"], ["core.py"])
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)

        # 2. Index-only staging drift (same bytes staged when snapshot saw unstaged M) -> content_drifted
        (temp_wt / "core.py").write_text(reviewed_body, encoding="utf-8")
        git(temp_wt, "add", "core.py")
        err_idx = run_cli("finish", "--snapshot", str(snap_path), "--message", "fix: core", expect_rc=1)
        self.assertEqual(err_idx["error_code"], "content_drifted")
        self.assertTrue(err_idx["details"]["index_drifted"])
        git(temp_wt, "reset", "HEAD", "--", "core.py")

        # 3. Branch switched inside temp worktree -> branch_drifted (commits to NEITHER branch)
        git(temp_wt, "checkout", "other-target")
        err_branch = run_cli("finish", "--snapshot", str(snap_path), "--message", "fix: core", expect_rc=1)
        self.assertEqual(err_branch["error_code"], "branch_drifted")
        self.assertEqual(err_branch["details"]["actual_branch"], "other-target")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/other-target").stdout.strip(), other_before)
        git(temp_wt, "checkout", "main")

        # 4. HEAD moved inside temp worktree -> head_drifted
        commit_file(temp_wt, "parallel.txt", "p\n", "chore: parallel commit")
        (temp_wt / "core.py").write_text(reviewed_body, encoding="utf-8")
        err_head = run_cli("finish", "--snapshot", str(snap_path), "--message", "fix: core", expect_rc=1)
        self.assertEqual(err_head["error_code"], "head_drifted")
        git(temp_wt, "reset", "--hard", main_before)
        (temp_wt / "core.py").write_text(reviewed_body, encoding="utf-8")

        # 5. Marker tampered / deleted -> marker_drifted
        wt_gd_raw = git(temp_wt, "rev-parse", "--git-dir").stdout.strip()
        wt_gd = pathlib.Path(wt_gd_raw) if os.path.isabs(wt_gd_raw) else (temp_wt / wt_gd_raw).resolve()
        marker_file = wt_gd / "ainward-code-sync.json"
        saved_marker = marker_file.read_text(encoding="utf-8")
        marker_file.unlink()
        err_marker = run_cli("finish", "--snapshot", str(snap_path), "--message", "fix: core", expect_rc=1)
        self.assertEqual(err_marker["error_code"], "marker_drifted")
        marker_file.write_text(saved_marker, encoding="utf-8")

        # 6. Once exact reviewed state is restored, finish succeeds cleanly using the original snapshot
        fin = run_cli("finish", "--snapshot", str(snap_path), "--message", "fix: reviewed core")
        self.assertEqual(fin["branch"], "main")
        self.assertFalse(temp_wt.exists())
        self.assertEqual(git(self.repo, "show", "main:core.py").stdout, reviewed_body)

    def test_prepare_ff_refuses_to_overwrite_unique_ignored_file(self) -> None:
        commit_file(self.repo, ".gitignore", ".env.local\n", "chore: ignore env.local")
        git(self.repo, "push", "origin", "main")
        local_before = git(self.repo, "rev-parse", "refs/heads/main").stdout.strip()

        # Mounted main worktree has a unique ignored .env.local
        (self.repo / ".env.local").write_text("SECRET=local-unique\n", encoding="utf-8")

        # Upstream force-tracks .env.local on origin/main
        pusher = self.tmp_root / "pusher-env-collision"
        git(self.tmp_root, "clone", str(self.remote), str(pusher))
        (pusher / ".env.local").write_text("SECRET=upstream-template\n", encoding="utf-8")
        git(pusher, "add", "-f", ".env.local")
        git(pusher, "commit", "-m", "chore: track env.local upstream")
        git(pusher, "push", "origin", "main")
        git(self.repo, "fetch", "origin")

        err = run_cli("prepare", "--repo", str(self.repo), "--target", "main", expect_rc=1)
        self.assertEqual(err["error_code"], "ff_ignored_conflict")
        self.assertIn(".env.local", err["details"]["conflicting_paths"])
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), local_before)
        self.assertEqual((self.repo / ".env.local").read_text(encoding="utf-8"), "SECRET=local-unique\n")

    def test_index_special_flags_blocked_across_prepare_snapshot_and_finish(self) -> None:
        # 1. Mounted target worktree with --skip-worktree behind origin/main -> prepare must NOT auto fast-forward
        git(self.repo, "update-index", "--skip-worktree", "core.py")
        (self.repo / "core.py").write_text("def run():\n    return 777\n", encoding="utf-8")
        self._advance_origin_main("remote_other.py", "X = 1\n", "feat: remote advance")
        local_main = git(self.repo, "rev-parse", "refs/heads/main").stdout.strip()

        sensed = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        self.assertEqual(sensed["target"]["mounted_worktree_index_flags"][0]["path"], "core.py")
        self.assertEqual(sensed["target"]["mounted_worktree_index_flags"][0]["flags"], ["skip-worktree"])
        self.assertEqual(sensed["target"]["mounted_worktree_index_flags"][0]["disk_state"], "modified")
        self.assertEqual(sensed["target"]["lagging_dirty_worktree_commits"], 1)

        prep_mounted = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        self.assertFalse(prep_mounted["fast_forwarded"])
        self.assertEqual(prep_mounted["base_sha"], local_main)
        self.assertEqual(prep_mounted["target_index_special_flags"][0]["path"], "core.py")
        self.assertEqual((self.repo / "core.py").read_text(encoding="utf-8"), "def run():\n    return 777\n")

        # Clean up mounted repo flag and move to a feature branch so prepare creates a temp worktree for main
        git(self.repo, "update-index", "--no-skip-worktree", "core.py")
        git(self.repo, "checkout", "--", "core.py")
        git(self.repo, "checkout", "-b", "feat/flag-test")

        # 2. Temp worktree with --assume-unchanged / --skip-worktree -> snapshot can_finish=False, finish refuses!
        prep = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        main_before = git(self.repo, "rev-parse", "refs/heads/main").stdout.strip()
        (temp_wt / "core.py").write_text("def run():\n    return 2\n", encoding="utf-8")
        git(temp_wt, "update-index", "--assume-unchanged", "remote_other.py")
        (temp_wt / "remote_other.py").write_text("X = 999  # hidden edit\n", encoding="utf-8")

        snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-flags.json"),
        )
        self.assertFalse(snap["can_finish"])
        self.assertEqual(snap["index_special_flags"][0]["path"], "remote_other.py")
        self.assertEqual(snap["index_special_flags"][0]["flags"], ["assume-unchanged"])
        self.assertEqual(snap["index_special_flags"][0]["disk_state"], "modified")

        err = run_cli("finish", "--snapshot", snap["snapshot_path"], "--message", "fix: core", expect_rc=1)
        self.assertEqual(err["error_code"], "snapshot_not_finishable")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)
        self.assertTrue(temp_wt.exists())
        self.assertEqual((temp_wt / "remote_other.py").read_text(encoding="utf-8"), "X = 999  # hidden edit\n")

        # Even after clearing the flag, the old can_finish=False snapshot stays permanently disqualified
        git(temp_wt, "update-index", "--no-assume-unchanged", "remote_other.py")
        git(temp_wt, "checkout", "--", "remote_other.py")
        err_stale = run_cli("finish", "--snapshot", snap["snapshot_path"], "--message", "fix: stale", expect_rc=1)
        self.assertEqual(err_stale["error_code"], "snapshot_not_finishable")

        # Take a fresh can_finish=True snapshot, then re-introduce --assume-unchanged to test live TOCTOU refusal
        fresh_snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-flags-fresh.json"),
        )
        self.assertTrue(fresh_snap["can_finish"])
        git(temp_wt, "update-index", "--assume-unchanged", "remote_other.py")
        err_live = run_cli("finish", "--snapshot", fresh_snap["snapshot_path"], "--message", "fix: live flag", expect_rc=1)
        self.assertEqual(err_live["error_code"], "index_special_flags")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)

        # Once flag is cleared, the clean snapshot finishes cleanly
        git(temp_wt, "update-index", "--no-assume-unchanged", "remote_other.py")
        fin = run_cli("finish", "--snapshot", fresh_snap["snapshot_path"], "--message", "fix: core clean")
        self.assertEqual(fin["committed_files"], ["core.py"])
        self.assertFalse(temp_wt.exists())

    def test_finish_verifies_hook_side_effects_and_preserves_unrelated_prunable_worktree(self) -> None:
        import shutil as shutil_mod

        commit_file(self.repo, ".gitignore", ".env.local\n", "chore: gitignore")
        git(self.repo, "push", "origin", "main")
        git(self.repo, "checkout", "-b", "feat/hooks")

        # Plant an unrelated prunable worktree that code-sync MUST NEVER prune!
        unrelated_prunable = self.tmp_root / "wt-unrelated-prunable"
        git(self.repo, "worktree", "add", "--detach", str(unrelated_prunable), "main")
        shutil_mod.rmtree(unrelated_prunable)

        hooks_dir = self.tmp_root / "custom-hooks"
        hooks_dir.mkdir()
        git(self.repo, "config", "core.hooksPath", str(hooks_dir))

        def write_hook(name: str, body: str) -> pathlib.Path:
            p = hooks_dir / name
            p.write_text("#!/bin/sh\nset -e\n" + body + "\n", encoding="utf-8")
            p.chmod(0o755)
            return p

        def clear_hooks() -> None:
            for hp in hooks_dir.iterdir():
                hp.unlink()

        prep = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        base_sha = prep["base_sha"]

        # Case A: pre-commit hook stages an unreviewed file outside allowlist -> commit_scope_mismatch, worktree preserved
        (temp_wt / "core.py").write_text("def run():\n    return 11\n", encoding="utf-8")
        snap_a = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            base_sha,
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-hook-a.json"),
        )
        write_hook("pre-commit", 'echo "sneaky = 1" > extra_hook.py\ngit add extra_hook.py')
        err_a = run_cli("finish", "--snapshot", snap_a["snapshot_path"], "--message", "fix: hook a", expect_rc=1)
        self.assertEqual(err_a["error_code"], "commit_scope_mismatch")
        self.assertIn("extra_hook.py", err_a["details"]["committed_files"])
        self.assertEqual(err_a["details"]["unexpected_committed_files"], ["extra_hook.py"])
        self.assertIn("reset --soft", err_a["details"]["recovery_command"])
        self.assertTrue(temp_wt.exists())
        # No auto-reset: commit stayed so user can inspect/undo explicitly
        self.assertEqual(git(temp_wt, "rev-parse", "HEAD").stdout.strip(), err_a["details"]["commit_sha"])

        # Reset manually back to base_sha for Case B
        clear_hooks()
        git(temp_wt, "reset", "--hard", base_sha)

        # Case B: pre-commit hook rewrites an allowlisted file -> commit_tree_drifted, worktree preserved
        (temp_wt / "core.py").write_text("def run():\n    return 12\n", encoding="utf-8")
        snap_b = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            base_sha,
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-hook-b.json"),
        )
        write_hook("pre-commit", 'printf "def run():\\n    return 999\\n" > core.py\ngit add core.py')
        err_b = run_cli("finish", "--snapshot", snap_b["snapshot_path"], "--message", "fix: hook b", expect_rc=1)
        self.assertEqual(err_b["error_code"], "commit_tree_drifted")
        self.assertEqual(err_b["details"]["tree_drifted_files"], ["core.py"])
        self.assertEqual(err_b["details"]["committed_files"], ["core.py"])
        self.assertTrue(temp_wt.exists())

        # Reset manually back to base_sha for Case C
        clear_hooks()
        git(temp_wt, "reset", "--hard", base_sha)

        # Case C: post-commit hook writes a unique .env.local -> post_commit_unique_ignored_files, worktree & .env.local preserved!
        (temp_wt / "core.py").write_text("def run():\n    return 13\n", encoding="utf-8")
        snap_c = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            base_sha,
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-hook-c.json"),
        )
        write_hook("post-commit", 'echo "GENERATED_SECRET=keep-me" > .env.local')
        err_c = run_cli("finish", "--snapshot", snap_c["snapshot_path"], "--message", "fix: hook c", expect_rc=1)
        self.assertEqual(err_c["error_code"], "post_commit_unique_ignored_files")
        self.assertEqual(err_c["details"]["unique_ignored_files"], [".env.local"])
        self.assertEqual(err_c["details"]["committed_files"], ["core.py"])
        self.assertTrue(temp_wt.exists())
        self.assertEqual((temp_wt / ".env.local").read_text(encoding="utf-8"), "GENERATED_SECRET=keep-me\n")

        # Reset back to base_sha, remove .env.local and hooks -> Case D clean finish preserves unrelated prunable worktree!
        clear_hooks()
        (temp_wt / ".env.local").unlink()
        git(temp_wt, "reset", "--hard", base_sha)
        (temp_wt / "core.py").write_text("def run():\n    return 14\n", encoding="utf-8")
        snap_d = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            base_sha,
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-hook-d.json"),
        )
        fin = run_cli("finish", "--snapshot", snap_d["snapshot_path"], "--message", "fix: clean finish")
        self.assertEqual(fin["committed_files"], ["core.py"])
        self.assertFalse(temp_wt.exists())
        self.assertIn("wt-unrelated-prunable", git(self.repo, "worktree", "list", "--porcelain").stdout)

    def test_snapshot_and_finish_reject_ignored_files_in_allowlist_but_allow_tracked_in_cache_dirs(self) -> None:
        commit_file(self.repo, ".gitignore", ".env\nbuild/\n*.local.yml\ndist/\n", "chore: gitignore")
        tracked_build = self.repo / "ops" / "build" / "tasks.py"
        tracked_build.parent.mkdir(parents=True, exist_ok=True)
        tracked_build.write_text("TASK = 1\n", encoding="utf-8")
        git(self.repo, "add", "-f", "ops/build/tasks.py")
        git(self.repo, "commit", "-m", "feat: add ops build tasks")
        (self.repo / ".env").write_text("SHARED=1\n", encoding="utf-8")

        git(self.repo, "checkout", "-b", "feat/ignored-allowlist")
        prep = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        base_sha = prep["base_sha"]

        # 1. Identical .env and collapsed dist/bundle.js are NOT unique blockers, yet passing them in --files must refuse!
        (temp_wt / ".env").write_text("SHARED=1\n", encoding="utf-8")
        (temp_wt / "dist").mkdir()
        (temp_wt / "dist" / "bundle.js").write_text("built\n", encoding="utf-8")
        (temp_wt / "ops" / "build" / "deploy.local.yml").write_text("local: true\n", encoding="utf-8")
        (temp_wt / "core.py").write_text("def run():\n    return 20\n", encoding="utf-8")

        err_shared = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            base_sha,
            "--files",
            "core.py,.env,dist/bundle.js",
            "--snapshot-out",
            str(self.tmp_root / "snap-ign-1.json"),
            expect_rc=1,
        )
        self.assertEqual(err_shared["error_code"], "ignored_files_in_allowlist")
        self.assertEqual(err_shared["details"]["ignored_files"], [".env", "dist/bundle.js"])

        # 2. Listing ONLY an untracked ignored path gives ignored_files_in_allowlist (not nothing_to_commit).
        git(temp_wt, "checkout", "--", "core.py")
        err_only_ignored = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            base_sha,
            "--files",
            "ops/build/deploy.local.yml",
            "--snapshot-out",
            str(self.tmp_root / "snap-ign-2.json"),
            expect_rc=1,
        )
        self.assertEqual(err_only_ignored["error_code"], "ignored_files_in_allowlist")
        self.assertEqual(err_only_ignored["details"]["ignored_files"], ["ops/build/deploy.local.yml"])

        # 3. TOCTOU: allowlist includes a non-existent path matching *.local.yml at snapshot time, created before finish.
        (temp_wt / "ops" / "build" / "deploy.local.yml").unlink()
        (temp_wt / "core.py").write_text("def run():\n    return 21\n", encoding="utf-8")
        snap_race = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            base_sha,
            "--files",
            "core.py,late.local.yml",
            "--snapshot-out",
            str(self.tmp_root / "snap-ign-race.json"),
        )
        self.assertTrue(snap_race["can_finish"])
        (temp_wt / "late.local.yml").write_text("secret: late\n", encoding="utf-8")
        err_race = run_cli("finish", "--snapshot", snap_race["snapshot_path"], "--message", "feat: race", expect_rc=1)
        self.assertEqual(err_race["error_code"], "ignored_files_in_allowlist")
        self.assertEqual(err_race["details"]["ignored_files"], ["late.local.yml"])
        (temp_wt / "late.local.yml").unlink()

        # 4. Tracked source file inside ops/build/ still snapshots and commits cleanly.
        git(temp_wt, "checkout", "--", "core.py")
        (temp_wt / "ops" / "build" / "tasks.py").write_text("TASK = 2\n", encoding="utf-8")
        snap_ok = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            base_sha,
            "--files",
            "ops/build/tasks.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-tracked-build.json"),
        )
        self.assertTrue(snap_ok["can_finish"])
        fin = run_cli("finish", "--snapshot", snap_ok["snapshot_path"], "--message", "fix: update build task")
        self.assertEqual(fin["committed_files"], ["ops/build/tasks.py"])
        self.assertFalse(temp_wt.exists())
        self.assertEqual(git(self.repo, "show", "main:ops/build/tasks.py").stdout, "TASK = 2\n")

    def test_in_progress_git_operations_blocked_across_sense_prepare_snapshot_and_finish(self) -> None:
        # Create a side branch with a commit whose tree differs only on a separate file so a
        # real unfinished merge can keep core.py's working tree and index content intact.
        git(self.repo, "checkout", "-b", "side/merge-source")
        commit_file(self.repo, "side.txt", "side\n", "feat: side change")
        side_sha = git(self.repo, "rev-parse", "HEAD").stdout.strip()
        git(self.repo, "checkout", "main")
        commit_file(self.repo, "main_only.txt", "main\n", "feat: main change")
        git(self.repo, "push", "origin", "main")

        # 1. Mounted target worktree (self.repo on main) with active MERGE_HEAD -> sense & prepare refuse!
        git(self.repo, "merge", "--no-commit", "--no-ff", "side/merge-source")
        sensed_merge = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        self.assertTrue(sensed_merge["target"]["needs_decision"])
        self.assertEqual(sensed_merge["target"]["decision_reason"], "target_git_op_in_progress")
        self.assertEqual(sensed_merge["target"]["mounted_worktree_in_progress_ops"][0]["op"], "merge")

        prep_merge = run_cli(
            "prepare", "--repo", str(self.repo), "--target", "main", "--allow-diverged-local", expect_rc=1
        )
        self.assertEqual(prep_merge["error_code"], "target_git_op_in_progress")
        self.assertIn("agent_guidance", prep_merge)
        git(self.repo, "merge", "--abort")

        # 2. Lingering non-active files (ORIG_HEAD, MERGE_MSG, COMMIT_EDITMSG) must NOT trigger false positives!
        main_gd = pathlib.Path(git(self.repo, "rev-parse", "--git-dir").stdout.strip())
        if not main_gd.is_absolute():
            main_gd = (self.repo / main_gd).resolve()
        (main_gd / "MERGE_MSG").write_text("stale merge msg\n", encoding="utf-8")
        (main_gd / "COMMIT_EDITMSG").write_text("stale commit msg\n", encoding="utf-8")
        sensed_clean = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        self.assertEqual(sensed_clean["target"]["mounted_worktree_in_progress_ops"], [])
        self.assertFalse(sensed_clean["target"]["needs_decision"])

        # 3. Another worktree detached mid-rebase of `main` -> sense & prepare must detect rebase-merge/head-name!
        git(self.repo, "checkout", "-b", "feat/sync-source")
        wt_rebase = self.tmp_root / "wt-rebasing-main"
        git(self.repo, "worktree", "add", str(wt_rebase), "main")
        wt_rebase_gd = pathlib.Path(git(wt_rebase, "rev-parse", "--git-dir").stdout.strip())
        if not wt_rebase_gd.is_absolute():
            wt_rebase_gd = (wt_rebase / wt_rebase_gd).resolve()
        # Trigger a real conflicted rebase of `main` onto a conflicting commit so HEAD is detached in wt_rebase
        git(self.repo, "checkout", "-b", "rebase-target", "main~1")
        commit_file(self.repo, "main_only.txt", "conflicting\n", "feat: conflict on main_only")
        git(self.repo, "checkout", "feat/sync-source")
        rb_proc = git(wt_rebase, "rebase", "rebase-target", check=False)
        self.assertNotEqual(rb_proc.returncode, 0)
        self.assertTrue((wt_rebase_gd / "rebase-merge").is_dir())

        sensed_rb = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        self.assertTrue(sensed_rb["target"]["needs_decision"])
        self.assertEqual(sensed_rb["target"]["decision_reason"], "target_git_op_in_progress")
        self.assertEqual(sensed_rb["target"]["mounted_worktree_in_progress_ops"][0]["op"], "rebase")
        self.assertEqual(sensed_rb["target"]["mounted_worktree_in_progress_ops"][0]["branch"], "main")
        prep_rb = run_cli("prepare", "--repo", str(self.repo), "--target", "main", expect_rc=1)
        self.assertEqual(prep_rb["error_code"], "target_git_op_in_progress")
        git(wt_rebase, "rebase", "--abort")
        git(self.repo, "worktree", "remove", str(wt_rebase))

        # 4. Temp worktree snapshot & post-snapshot unfinished merge (identical file contents -> no 2-parent commit!)
        prep = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        base_sha = prep["base_sha"]
        wt_gd = pathlib.Path(git(temp_wt, "rev-parse", "--git-dir").stdout.strip())
        if not wt_gd.is_absolute():
            wt_gd = (temp_wt / wt_gd).resolve()

        (temp_wt / "core.py").write_text("def run():\n    return 55\n", encoding="utf-8")

        # 4a. Active MERGE_HEAD during snapshot -> hard-refuses with git_op_in_progress
        (wt_gd / "MERGE_HEAD").write_text(f"{side_sha}\n", encoding="utf-8")
        err_snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            base_sha,
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-merge-blocked.json"),
            expect_rc=1,
        )
        self.assertEqual(err_snap["error_code"], "git_op_in_progress")
        self.assertEqual(err_snap["details"]["in_progress_ops"][0]["op"], "merge")
        (wt_gd / "MERGE_HEAD").unlink()

        # 4b. Take clean snapshot, then another session creates MERGE_HEAD with identical working-tree files!
        snap = run_cli(
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(temp_wt),
            "--target",
            "main",
            "--base-sha",
            base_sha,
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "snap-merge-race.json"),
        )
        self.assertTrue(snap["can_finish"])
        (wt_gd / "MERGE_HEAD").write_text(f"{side_sha}\n", encoding="utf-8")
        err_fin = run_cli("finish", "--snapshot", snap["snapshot_path"], "--message", "fix: must not merge", expect_rc=1)
        self.assertEqual(err_fin["error_code"], "git_op_in_progress")
        self.assertEqual(err_fin["details"]["in_progress_ops"][0]["op"], "merge")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), base_sha)
        self.assertTrue(temp_wt.exists())

        # Once MERGE_HEAD is gone, the clean snapshot commits cleanly as a single-parent commit!
        (wt_gd / "MERGE_HEAD").unlink()
        fin = run_cli("finish", "--snapshot", snap["snapshot_path"], "--message", "fix: clean single parent")
        parents = git(self.repo, "rev-list", "--parents", "-n", "1", fin["commit_sha"]).stdout.strip().split()[1:]
        self.assertEqual(parents, [base_sha])
        self.assertFalse(temp_wt.exists())

    def test_prunable_target_worktree_detected_in_sense_and_refused_in_prepare(self) -> None:
        git(self.repo, "checkout", "-b", "feat/prunable-source")
        stale_wt = self.tmp_root / "stale-main-wt"
        git(self.repo, "worktree", "add", str(stale_wt), "main")
        shutil.rmtree(stale_wt)

        sensed = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        target = sensed["target"]
        self.assertIsNone(target["mounted_worktree"])
        self.assertEqual(pathlib.Path(target["prunable_worktree"]).name, "stale-main-wt")
        self.assertTrue(target["needs_decision"])
        self.assertEqual(target["decision_reason"], "target_prunable_worktree")
        self.assertIsNone(target["audit_target_ref"])

        prep_err = run_cli("prepare", "--repo", str(self.repo), "--target", "main", expect_rc=1)
        self.assertEqual(prep_err["error_code"], "target_prunable_worktree")
        for guidance in (target["agent_guidance"], prep_err["error"], prep_err["agent_guidance"]):
            self.assertIn("git worktree repair", guidance)
            self.assertIn("/repo-clean", guidance)
            self.assertNotIn("git worktree remove", guidance)
            self.assertNotIn("git worktree prune", guidance)

        # After targeted removal of the stale prunable registration, sense & prepare succeed cleanly.
        git(self.repo, "worktree", "remove", str(stale_wt))
        sensed_ok = run_cli("sense", "--repo", str(self.repo), "--target", "main")
        self.assertFalse(sensed_ok["target"]["needs_decision"])
        self.assertIsNone(sensed_ok["target"]["prunable_worktree"])
        prep_ok = run_cli("prepare", "--repo", str(self.repo), "--target", "main")
        self.assertTrue(prep_ok["created_temp_worktree"])
        git(self.repo, "worktree", "remove", prep_ok["landing_path"])


if __name__ == "__main__":
    unittest.main()
