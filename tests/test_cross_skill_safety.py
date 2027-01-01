#!/usr/bin/env python3
"""Cross-skill end-to-end safety regression suite.

Verifies safety invariants across skill handoffs (`code-sync` <-> `agent-review`
<-> `repo-clean`) using real isolated temporary Git repositories:
  1. Ignored-file classification & regenerable-cache rule parity between
     `code_sync.py` and `repo_clean.py`.
  2. Post-review parallel modification, branch switch, and HEAD movement
     between `code_sync.py snapshot` (pre-review) and `code_sync.py finish`.
  3. Unique `.env.local` handoff from `code-sync` (refused before commit) to
     `repo-clean` (preserved even when backup dir is initially unavailable, then
     durably backed up once fixed, with accurate `retained_yellow` reporting).
  4. Mutual TOCTOU defense when another session reuses a temp worktree between
     `code_sync.py snapshot` and `code_sync.py finish`.
"""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from typing import Any, Dict, List, Optional
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CODE_SYNC_SCRIPT = REPO_ROOT / "skills" / "code-sync" / "scripts" / "code_sync.py"
REPO_CLEAN_SCRIPT = REPO_ROOT / "skills" / "repo-clean" / "scripts" / "repo_clean.py"


def load_module(name: str, path: pathlib.Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(cwd: pathlib.Path, *args: str, env_extra: Optional[Dict[str, str]] = None, check: bool = True) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "Tester")
    env.setdefault("GIT_AUTHOR_EMAIL", "tester@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "Tester")
    env.setdefault("GIT_COMMITTER_EMAIL", "tester@example.com")
    if env_extra:
        env.update(env_extra)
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


def run_script(
    script: pathlib.Path,
    *args: str,
    expect_rc: int = 0,
    env_extra: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    if proc.returncode != expect_rc:
        raise AssertionError(
            f"{script.name} {' '.join(args)} returned {proc.returncode}, expected {expect_rc}\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    out = proc.stdout.strip() or proc.stderr.strip()
    return json.loads(out)


def commit_file(repo: pathlib.Path, relpath: str, content: str, message: str, seconds_ago: int = 3600) -> str:
    p = repo / relpath
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    git(repo, "add", relpath)
    ts = f"{int(time.time() - seconds_ago)} +0000"
    git(repo, "commit", "-m", message, env_extra={"GIT_AUTHOR_DATE": ts, "GIT_COMMITTER_DATE": ts})
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def backdate_path(path: pathlib.Path, seconds_ago: int = 3600) -> None:
    ts = time.time() - seconds_ago
    os.utime(str(path), (ts, ts))


def backdate_worktree_admin(wt: pathlib.Path, seconds_ago: int = 3600) -> None:
    for gf in ("index", "HEAD"):
        p = git(wt, "rev-parse", "--git-path", gf).stdout.strip()
        abs_p = pathlib.Path(p) if os.path.isabs(p) else (wt / p)
        if abs_p.exists():
            backdate_path(abs_p, seconds_ago)


class CrossSkillSafetyTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="cross-skill-safety-")
        self.tmp_root = pathlib.Path(self._tmp.name).resolve()
        self.repo = self.tmp_root / "suite-app"
        self.repo.mkdir()

        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.name", "Tester")
        git(self.repo, "config", "user.email", "tester@example.com")
        commit_file(
            self.repo,
            ".gitignore",
            ".env\n.env.*\n__pycache__/\n.pytest_cache/\n.DS_Store\n",
            "chore: gitignore",
        )
        commit_file(self.repo, "core.py", "def compute(x):\n    return x + 1\n", "feat: init core")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_ignored_cache_and_classification_parity_between_code_sync_and_repo_clean(self) -> None:
        cs_mod = load_module("code_sync_mod", CODE_SYNC_SCRIPT)
        rc_mod = load_module("repo_clean_mod", REPO_CLEAN_SCRIPT)

        self.assertEqual(cs_mod.REGENERABLE_CACHE_DIRS, rc_mod.REGENERABLE_CACHE_DIRS)
        self.assertEqual(cs_mod.REGENERABLE_NOISE_FILES, rc_mod.REGENERABLE_NOISE_FILES)
        self.assertEqual(cs_mod.REGENERABLE_NOISE_SUFFIXES, rc_mod.REGENERABLE_NOISE_SUFFIXES)
        self.assertEqual(cs_mod.MAX_IGNORED_DIR_WALK_FILES, rc_mod.MAX_IGNORED_DIR_WALK_FILES)

        # Seed identical .env in primary worktree, create isolated temp worktree with identical .env,
        # regenerable caches, and one unique .env.local -> BOTH tools must identify exactly .env.local as unique.
        (self.repo / ".env").write_text("API_URL=https://example.test\n", encoding="utf-8")
        git(self.repo, "checkout", "-b", "feat/parity")

        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        (temp_wt / "core.py").write_text("def compute(x):\n    return x + 2\n", encoding="utf-8")
        (temp_wt / ".env").write_text("API_URL=https://example.test\n", encoding="utf-8")
        (temp_wt / ".env.local").write_text("LOCAL_ONLY=1\n", encoding="utf-8")
        (temp_wt / "__pycache__").mkdir()
        (temp_wt / "__pycache__" / "core.pyc").write_bytes(b"pyc")
        (temp_wt / ".pytest_cache").mkdir()
        (temp_wt / ".pytest_cache" / "v").write_text("ok\n", encoding="utf-8")

        cs_snap = run_script(
            CODE_SYNC_SCRIPT,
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
            str(self.tmp_root / "cs-parity.json"),
        )
        rc_scan = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "git",
            "--snapshot-out",
            str(self.tmp_root / "rc-parity.json"),
        )
        rc_wt = next(it for it in rc_scan["items"] if it["category"] == "worktree" and it["path"] == str(temp_wt))

        self.assertFalse(cs_snap["can_finish"])
        self.assertEqual(cs_snap["unique_ignored_files"], [".env.local"])
        self.assertEqual(cs_snap["identical_ignored_files"], [".env"])
        self.assertEqual(rc_wt["zone"], "yellow")
        self.assertEqual(rc_wt["details"]["unique_ignored_paths"], [".env.local"])
        self.assertEqual(rc_wt["details"]["identical_ignored_paths"], [".env"])

    def test_env_files_in_cache_named_paths_survive_both_worktree_removal_routes(self) -> None:
        cs = load_module("cs", CODE_SYNC_SCRIPT)
        rc = load_module("rc", REPO_CLEAN_SCRIPT)
        commit_file(self.repo, "ops/build/tasks.py", "# tracked source\n", "build scripts")
        commit_file(self.repo, ".gitignore", ".env\n.env.*\ndist/\nignored/\n", "ignore outputs")
        git(self.repo, "checkout", "-b", "feat/env")
        prep = cs.cmd_prepare(str(self.repo), "main", "origin", False)
        wt = pathlib.Path(prep["landing_path"])

        def snapshot(name: str) -> Dict[str, Any]:
            return cs.cmd_snapshot(
                str(self.repo), str(wt), "main", prep["base_sha"], "core.py", str(self.tmp_root / name)
            )

        def scan() -> Dict[str, Any]:
            return rc.build_scan_result(str(self.repo), "git", 600, 10, 50, 4096, str(self.tmp_root / "scan.json"))

        # One explicit ignored file, one collapsed ignored cache, and a cache under an ignored parent.
        unique = {
            "ops/build/.env.local": b"LOCAL=1\n",
            "pkg/dist/sub/.env": b"LOCAL=2\n",
            "ignored/target/.env.test": b"LOCAL=3\n",
        }
        for checkout in (self.repo, wt):
            (checkout / "dist").mkdir()
            (checkout / "dist/.env.shared").write_bytes(b"SHARED=1\n")
        (wt / "dist/bundle.js").write_bytes(b"generated")
        (wt / "core.py").write_bytes(b"updated = True\n")
        safe = snapshot("safe.json")
        self.assertTrue(safe["can_finish"])
        for rel, data in unique.items():
            (wt / rel).parent.mkdir(parents=True, exist_ok=True)
            (wt / rel).write_bytes(data)
        blocked = snapshot("blocked.json")
        with self.subTest(route="snapshot"):
            self.assertFalse(blocked["can_finish"])
            self.assertEqual(blocked["unique_ignored_files"], sorted(unique))
            self.assertEqual(blocked["identical_ignored_files"], ["dist/.env.shared"])

        git(wt, "checkout", "--", "core.py")
        for rel in [*unique, "dist/.env.shared"]:
            backdate_path(wt / rel)
        backdate_worktree_admin(wt)
        backdate_path(pathlib.Path(git(wt, "rev-parse", "--git-dir").stdout.strip()) / cs.MARKER_FILENAME)
        report = scan()
        item = next(it for it in report["items"] if it["category"] == "worktree")
        with self.subTest(route="scan"):
            self.assertEqual(item["zone"], "yellow")
            self.assertEqual(item["details"]["unique_ignored_paths"], sorted(unique))

        # New ignored files also invalidate a previously safe confirmation.
        (wt / "core.py").write_bytes(b"updated = True\n")
        with self.assertRaises(cs.CodeSyncError) as refused:
            cs.cmd_finish(safe["snapshot_path"], "port")
        self.assertEqual(refused.exception.error_code, "unique_ignored_files")
        self.assertEqual(refused.exception.details["unique_ignored_files"], sorted(unique))
        self.assertEqual(git(wt, "rev-parse", "HEAD").stdout.strip(), prep["base_sha"])
        git(wt, "checkout", "--", "core.py")
        dest = str(self.tmp_root / "backups")
        (wt / "pkg/dist/sub/.env").write_bytes(b"changed\n")
        drift = rc.execute_clean(report["snapshot_path"], str(item["id"]), False, "fallback", dest)
        self.assertEqual(drift["summary"]["skipped"], 1)
        self.assertTrue(wt.exists())
        (wt / "pkg/dist/sub/.env").write_bytes(unique["pkg/dist/sub/.env"])
        cleaned = rc.execute_clean(report["snapshot_path"], str(item["id"]), False, "fallback", dest)
        self.assertFalse(wt.exists())
        copies = {
            str(pathlib.Path(entry["original"]).relative_to(wt)): pathlib.Path(entry["destination"]).read_bytes()
            for entry in cleaned["recovery"]["trashed_files"]
        }
        self.assertEqual(copies, unique)

    def test_finish_rejects_edits_between_verification_and_staging(self) -> None:
        cs = load_module("cs", CODE_SYNC_SCRIPT)
        git(self.repo, "checkout", "-b", "feat/stage-race")
        prep = cs.cmd_prepare(str(self.repo), "main", "origin", False)
        wt = pathlib.Path(prep["landing_path"])
        target = wt / "core.py"
        reviewed = b"value = 'reviewed'\n"
        later = b"value = 'unreviewed'\n"
        target.write_bytes(reviewed)
        index = pathlib.Path(git(wt, "rev-parse", "--git-path", "index").stdout.strip())
        before = (index.read_bytes(), index.stat().st_mtime_ns)
        blob = git(wt, "hash-object", "core.py").stdout.strip()
        hooks = self.tmp_root / "hooks"
        hooks.mkdir()
        git(wt, "config", "core.hooksPath", str(hooks))
        hook = hooks / "post-index-change"
        hook.write_text("#!/bin/sh\ntouch ran-hook\n")
        hook.chmod(0o755)
        snap = cs.cmd_snapshot(
            str(self.repo), str(wt), "main", prep["base_sha"], "core.py", str(self.tmp_root / "approved.json")
        )
        self.assertEqual((index.read_bytes(), index.stat().st_mtime_ns), before)
        self.assertNotEqual(git(wt, "cat-file", "-e", blob, check=False).returncode, 0)
        self.assertFalse((wt / "ran-hook").exists())
        hook.unlink()
        real_git = cs.run_git
        staged = []

        def interleave(repo, args, **kwargs):
            if "add" in args and ("-A" in args or "-u" in args):
                target.write_bytes(later)
                result = real_git(repo, args, **kwargs)
                staged.append(result.returncode)
                # Even if a formatter restores the worktree, the staged blob is still wrong.
                target.write_bytes(reviewed)
                return result
            return real_git(repo, args, **kwargs)

        with mock.patch.object(cs, "run_git", side_effect=interleave):
            with self.assertRaises(cs.CodeSyncError) as refused:
                cs.cmd_finish(snap["snapshot_path"], "port")
        self.assertEqual(staged, [0])
        self.assertEqual(git(self.repo, "rev-parse", "main").stdout.strip(), prep["base_sha"])
        self.assertEqual(refused.exception.error_code, "content_drifted")
        self.assertIn("core.py", refused.exception.details["drifted_files"])
        self.assertEqual(target.read_bytes(), reviewed)
        self.assertEqual(index.read_bytes(), before[0])
        self.assertFalse(index.with_name("index.lock").exists())

    def test_copied_indexes_preserve_gits_same_size_edit_detection(self) -> None:
        cs = load_module("cs", CODE_SYNC_SCRIPT)
        git(self.repo, "config", "core.trustctime", "false")
        git(self.repo, "checkout", "-b", "feat/same-size")
        prep = cs.cmd_prepare(str(self.repo), "main", "origin", False)
        wt = pathlib.Path(prep["landing_path"])
        target = wt / "core.py"
        index = pathlib.Path(git(wt, "rev-parse", "--git-path", "index").stdout.strip())
        # Simulate a coarse clock. Git must compare bytes for entries as new as the index.
        backdate_path(target)
        git(wt, "add", "core.py")
        timestamp = target.stat().st_mtime_ns
        os.utime(index, ns=(timestamp, timestamp))
        changed = target.read_bytes().replace(b"+ 1", b"+ 2")
        target.write_bytes(changed)
        os.utime(target, ns=(timestamp, timestamp))
        snap = cs.cmd_snapshot(
            str(self.repo), str(wt), "main", prep["base_sha"], "core.py", str(self.tmp_root / "racy.json")
        )
        result = cs.cmd_finish(snap["snapshot_path"], "port")
        self.assertEqual(result["commit_tree"], snap["reviewed_tree"])
        self.assertEqual(git(self.repo, "show", "main:core.py").stdout, changed.decode())

    def test_finish_protects_verified_index_until_commit_and_respects_existing_lock(self) -> None:
        cs = load_module("cs", CODE_SYNC_SCRIPT)
        git(self.repo, "checkout", "-b", "feat/late-stage")
        prep = cs.cmd_prepare(str(self.repo), "main", "origin", False)
        wt = pathlib.Path(prep["landing_path"])
        target = wt / "core.py"
        target.write_text("reviewed\n")
        snap = cs.cmd_snapshot(
            str(self.repo), str(wt), "main", prep["base_sha"], "core.py", str(self.tmp_root / "review.json")
        )
        lock = pathlib.Path(git(wt, "rev-parse", "--git-path", "index.lock").stdout.strip())
        lock.write_bytes(b"another writer")
        with self.assertRaises(cs.CodeSyncError):
            cs.cmd_finish(snap["snapshot_path"], "port")
        self.assertEqual(lock.read_bytes(), b"another writer")
        self.assertEqual(git(wt, "rev-parse", "HEAD").stdout.strip(), prep["base_sha"])
        lock.unlink()

        real_git = cs.run_git
        attempts = []

        def stage_during_commit(repo, args, **kwargs):
            if args[0] == "commit":
                target.write_text("parallel changes\n")
                attempts.append(git(wt, "add", "core.py", check=False).returncode)
            return real_git(repo, args, **kwargs)

        with mock.patch.object(cs, "run_git", side_effect=stage_during_commit):
            with self.assertRaises(cs.CodeSyncError) as stopped:
                cs.cmd_finish(snap["snapshot_path"], "port")
        self.assertEqual(git(self.repo, "show", "main:core.py").stdout, "reviewed\n")
        self.assertEqual(len(attempts), 1)
        self.assertNotEqual(attempts[0], 0)
        self.assertEqual(stopped.exception.error_code, "post_commit_worktree_dirty")
        self.assertEqual(target.read_text(), "parallel changes\n")
        self.assertFalse(lock.exists())

    def test_parallel_stash_push_cannot_replace_worktree_backup_in_receipt(self) -> None:
        rc = load_module("rc", REPO_CLEAN_SCRIPT)
        wt = self.tmp_root / "dirty"
        git(self.repo, "worktree", "add", "-b", "feat/backup", str(wt))
        (wt / "core.py").write_text("worktree changes")
        report = rc.build_scan_result(str(self.repo), "all", 600, 10, 50, 4096, str(self.tmp_root / "scan.json"))
        item = next(it for it in report["items"] if it["category"] == "worktree")
        real_git = rc.run_git

        def interleave(repo, args, **kwargs):
            result = real_git(repo, args, **kwargs)
            if args[:2] == ["stash", "push"]:
                (self.repo / "core.py").write_text("unrelated")
                git(self.repo, "stash", "push", "-m", "parallel")
            return result

        with mock.patch.object(rc, "run_git", side_effect=interleave):
            result = rc.execute_clean(
                report["snapshot_path"], str(item["id"]), False, "fallback", str(self.tmp_root / "backups")
            )
        self.assertFalse(wt.exists())
        self.assertEqual(git(self.repo, "show", "refs/stash:core.py").stdout, "unrelated")
        backup = result["recovery"]["worktree_backup_stashes"][0]
        self.assertEqual(backup["command"], f"git stash apply --index {backup['oid']}")
        git(self.repo, *backup["command"].split()[1:])
        self.assertEqual((self.repo / "core.py").read_text(), "worktree changes")

    def test_stash_push_between_two_confirmed_drops_preserves_parallel_work_and_receipt(self) -> None:
        rc = load_module("rc", REPO_CLEAN_SCRIPT)
        ts = f"{int(time.time() - 3600)} +0000"
        for name in ("one", "two"):
            (self.repo / name).write_text(name)
            git(self.repo, "stash", "push", "-u", "-m", name, env_extra={"GIT_AUTHOR_DATE": ts, "GIT_COMMITTER_DATE": ts})
            commit_file(self.repo, name, name, "land " + name)
        other = self.tmp_root / "parallel"
        git(self.repo, "worktree", "add", "--detach", str(other), "HEAD")
        report = rc.build_scan_result(str(self.repo), "all", 600, 10, 50, 4096, str(self.tmp_root / "scan.json"))
        items = [it for it in report["items"] if it["category"] == "stash"]
        approved = {it["details"]["oid"] for it in items}
        self.assertEqual(len(approved), 2)
        self.assertTrue(all(it["zone"] == "green" for it in items))
        real_git = rc.run_git
        parallel = []

        def interleave(repo, args, **kwargs):
            result = real_git(repo, args, **kwargs)
            if args[:2] == ["stash", "drop"] and not parallel:
                (other / "core.py").write_text("parallel work")
                git(other, "stash", "push", "-m", "unrelated")
                parallel.append(git(other, "rev-parse", "refs/stash").stdout.strip())
            return result

        with mock.patch.object(rc, "run_git", side_effect=interleave):
            result = rc.execute_clean(
                report["snapshot_path"], ",".join(str(i["id"]) for i in items), False, "fallback", str(self.tmp_root / "backups")
            )
        self.assertEqual(len(parallel), 1)
        self.assertEqual(git(self.repo, "stash", "list", "--format=%H").stdout.splitlines(), parallel)
        self.assertEqual({it["oid"] for it in result["cleaned"]}, approved)
        self.assertEqual(set(result["recovery"]["stashes"]), {f"git stash apply --index {oid}" for oid in approved})

    def test_stash_push_at_drop_boundary_cannot_produce_a_false_receipt(self) -> None:
        rc = load_module("rc", REPO_CLEAN_SCRIPT)
        (self.repo / "core.py").write_text("approved")
        git(self.repo, "stash", "push", "-m", "approved")
        report = rc.build_scan_result(str(self.repo), "all", 600, 10, 50, 4096, str(self.tmp_root / "scan.json"))
        item = next(it for it in report["items"] if it["category"] == "stash")
        approved = item["details"]["oid"]
        parallel = []
        real_git = rc.run_git

        def interleave(repo, args, **kwargs):
            # Simulate a separate Git process after the last lookup, before Git opens the reflog.
            if args[:2] == ["stash", "drop"] and not parallel:
                (self.repo / "core.py").write_text("parallel")
                git(self.repo, "stash", "push", "-m", "parallel")
                parallel.append(git(self.repo, "rev-parse", "refs/stash").stdout.strip())
            return real_git(repo, args, **kwargs)

        with mock.patch.object(rc, "run_git", side_effect=interleave):
            result = rc.execute_clean(
                report["snapshot_path"], str(item["id"]), False, "fallback", str(self.tmp_root / "backups")
            )
        self.assertEqual(len(parallel), 1)
        self.assertEqual(git(self.repo, "stash", "list", "--format=%H").stdout.splitlines(), [parallel[0], approved])
        self.assertEqual(result["summary"]["failed"], 1)
        self.assertEqual(result["summary"]["cleaned"], 0)
        self.assertIn(parallel[0], result["failed"][0]["error"])
        self.assertEqual(result["recovery"]["stashes"], [])

    def test_code_sync_agent_review_handoff_blocks_post_review_parallel_edit_branch_switch_and_head_move(self) -> None:
        git(self.repo, "checkout", "-b", "feat/port")
        git(self.repo, "branch", "release/wrong", "main")
        main_before = git(self.repo, "rev-parse", "refs/heads/main").stdout.strip()
        wrong_before = git(self.repo, "rev-parse", "refs/heads/release/wrong").stdout.strip()

        # Step 1: code-sync prepare + adapt + pre-review snapshot
        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        reviewed_code = "def compute(x):\n    return x * 2\n"
        (temp_wt / "core.py").write_text(reviewed_code, encoding="utf-8")

        pre_review_snap = run_script(
            CODE_SYNC_SCRIPT,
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
            str(self.tmp_root / "pre-review-snap.json"),
        )
        self.assertTrue(pre_review_snap["can_finish"])

        # Step 2: Simulate clean read-only /agent-review pass, followed by parallel edits BEFORE user confirms commit.
        # Case A: Same-file append (git status filenames completely unchanged!)
        (temp_wt / "core.py").write_text(reviewed_code + "def backdoor():\n    return 'unreviewed'\n", encoding="utf-8")
        err_edit = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            pre_review_snap["snapshot_path"],
            "--message",
            "feat: port compute",
            expect_rc=1,
        )
        self.assertEqual(err_edit["error_code"], "content_drifted")
        self.assertEqual(err_edit["details"]["drifted_files"], ["core.py"])
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)
        self.assertTrue(temp_wt.exists())

        # Case B: Restore exact reviewed bytes, but another session switches temp worktree to release/wrong
        (temp_wt / "core.py").write_text(reviewed_code, encoding="utf-8")
        git(temp_wt, "checkout", "release/wrong")
        err_branch = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            pre_review_snap["snapshot_path"],
            "--message",
            "feat: port compute",
            expect_rc=1,
        )
        self.assertEqual(err_branch["error_code"], "branch_drifted")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/release/wrong").stdout.strip(), wrong_before)
        self.assertTrue(temp_wt.exists())

        # Case C: Switch back to main, but HEAD advances by 1 commit before finish
        git(temp_wt, "checkout", "main")
        commit_file(temp_wt, "side.txt", "side\n", "chore: concurrent main commit")
        (temp_wt / "core.py").write_text(reviewed_code, encoding="utf-8")
        err_head = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            pre_review_snap["snapshot_path"],
            "--message",
            "feat: port compute",
            expect_rc=1,
        )
        self.assertEqual(err_head["error_code"], "head_drifted")
        self.assertTrue(temp_wt.exists())

        # Case D: Restore exact pre-review state -> reusing the original pre-review snapshot succeeds!
        git(temp_wt, "reset", "--hard", main_before)
        (temp_wt / "core.py").write_text(reviewed_code, encoding="utf-8")
        fin = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            pre_review_snap["snapshot_path"],
            "--message",
            "feat: port compute",
        )
        self.assertEqual(fin["branch"], "main")
        self.assertFalse(temp_wt.exists())
        self.assertEqual(git(self.repo, "show", "main:core.py").stdout, reviewed_code)

    def test_moved_sync_worktree_preserves_index_only_edits_through_repair(self) -> None:
        git(self.repo, "checkout", "-b", "feat/moved")
        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        wt = pathlib.Path(prep["landing_path"])
        original = (wt / "core.py").read_bytes()
        staged = b"def compute(x):\n    return x + 42\n"
        (wt / "core.py").write_bytes(staged)
        git(wt, "add", "core.py")
        (wt / "core.py").write_bytes(original)
        admin = pathlib.Path(git(wt, "rev-parse", "--absolute-git-dir").stdout.strip())
        backdate_worktree_admin(wt)
        index = admin / "index"
        before = (index.read_bytes(), index.stat().st_mtime_ns)
        moved = self.tmp_root / "relocated checkout"
        wt.rename(moved)

        sense = run_script(CODE_SYNC_SCRIPT, "sense", "--repo", str(self.repo), "--target", "main")
        self.assertEqual(sense["target"]["decision_reason"], "target_prunable_worktree")
        scan = run_script(
            REPO_CLEAN_SCRIPT, "scan", "--repo", str(self.repo), "--scope", "git",
            "--snapshot-out", str(self.tmp_root / "moved.json"),
        )
        item = next(it for it in scan["items"] if it["path"] == str(wt))
        self.assertEqual(item["zone"], "yellow")
        self.assertTrue(item["details"]["is_dirty"])
        self.assertIn("staged_changes", item["details"]["remove_blockers"])
        for opts in (["--dry-run"], []):
            result = run_script(
                REPO_CLEAN_SCRIPT, "clean", "--snapshot", scan["snapshot_path"], "--ids", str(item["id"]),
                "--trash-mode", "fallback", "--fallback-dir", str(self.tmp_root / "backups"), *opts,
            )
            self.assertEqual(result["summary"]["cleaned"], 0)
            self.assertIn("staged_changes", result["skipped"][0]["reason"])
        self.assertEqual((index.read_bytes(), index.stat().st_mtime_ns), before)
        git(self.repo, "worktree", "repair", str(moved))
        self.assertEqual(git(moved, "show", ":core.py").stdout.encode(), staged)
        self.assertEqual((moved / "core.py").read_bytes(), original)
        self.assertEqual(git(moved, "rev-parse", "HEAD").stdout.strip(), prep["base_sha"])
        repaired = run_script(CODE_SYNC_SCRIPT, "sense", "--repo", str(self.repo), "--target", "main")
        self.assertEqual(repaired["target"]["mounted_worktree"], str(moved))
        self.assertTrue(repaired["target"]["mounted_worktree_dirty"])

    def test_prunable_index_replaced_during_final_check_is_preserved(self) -> None:
        rc = load_module("rc_prunable_race", REPO_CLEAN_SCRIPT)
        wt = self.tmp_root / "late-stage"
        git(self.repo, "worktree", "add", "--detach", str(wt), "main")
        admin = pathlib.Path(git(wt, "rev-parse", "--absolute-git-dir").stdout.strip())
        backdate_worktree_admin(wt)
        wt.rename(self.tmp_root / "moved")
        scan = rc.build_scan_result(str(self.repo), "git", 600, 10, 50, 4096, str(self.tmp_root / "race.json"))
        item = next(i for i in scan["items"] if i["path"] == str(wt))
        self.assertEqual(item["zone"], "green")
        (self.repo / "late.txt").write_text("late staged edit\n", encoding="utf-8")
        oid = git(self.repo, "hash-object", "-w", "late.txt").stdout.strip()
        real_git = rc.run_git
        injected = []

        def stage_after_diff(repo, args, **kwargs):
            result = real_git(repo, args, **kwargs)
            if "diff-index" in args and not injected:
                git(admin, "update-index", "--cacheinfo", f"100644,{oid},core.py")
                injected.append(True)
            return result

        with mock.patch.object(rc, "run_git", side_effect=stage_after_diff):
            result = rc.execute_clean(scan["snapshot_path"], str(item["id"]), False, "fallback", None)
        self.assertTrue(injected)
        self.assertEqual(result["summary"]["skipped"], 1, result)
        self.assertIn("admin_state_changed_during_check", result["skipped"][0]["reason"])
        self.assertEqual(git(admin, "show", ":core.py").stdout, "late staged edit\n")

    def test_code_sync_to_repo_clean_handoff_preserves_unique_env_across_backup_failure_and_recovery(self) -> None:
        git(self.repo, "checkout", "-b", "feat/handoff")
        main_before = git(self.repo, "rev-parse", "refs/heads/main").stdout.strip()

        # 1. code-sync prepares temp worktree and user drops a unique .env.local inside it
        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        (temp_wt / "core.py").write_text("def compute(x):\n    return x + 9\n", encoding="utf-8")
        (temp_wt / ".env.local").write_text("DB_PASS=critical-unique\n", encoding="utf-8")

        cs_snap = run_script(
            CODE_SYNC_SCRIPT,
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
            str(self.tmp_root / "cs-handoff.json"),
        )
        self.assertFalse(cs_snap["can_finish"])
        cs_refused = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            cs_snap["snapshot_path"],
            "--message",
            "feat: handoff",
            expect_rc=1,
        )
        self.assertEqual(cs_refused["error_code"], "snapshot_not_finishable")
        self.assertEqual(cs_refused["details"]["unique_ignored_files"], [".env.local"])
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)
        self.assertEqual((temp_wt / ".env.local").read_text(encoding="utf-8"), "DB_PASS=critical-unique\n")

        # 2. User abandons the temp worktree and later runs repo-clean
        git(temp_wt, "checkout", "--", "core.py")
        backdate_path(temp_wt / ".env.local", 3600)
        backdate_worktree_admin(temp_wt, 3600)
        wt_gd_raw = git(temp_wt, "rev-parse", "--git-dir").stdout.strip()
        wt_gd = pathlib.Path(wt_gd_raw) if os.path.isabs(wt_gd_raw) else (temp_wt / wt_gd_raw).resolve()
        backdate_path(wt_gd / "ainward-code-sync.json", 3600)

        rc_scan = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "git",
            "--snapshot-out",
            str(self.tmp_root / "rc-handoff.json"),
        )
        rc_wt = next(it for it in rc_scan["items"] if it["category"] == "worktree" and it["path"] == str(temp_wt))
        self.assertEqual(rc_wt["zone"], "yellow")
        self.assertTrue(rc_wt["details"]["code_sync_carrier"])
        self.assertEqual(rc_wt["details"]["unique_ignored_paths"], [".env.local"])

        # 3. Backup directory unavailable -> repo-clean MUST preserve worktree + .env.local (zero data loss!)
        broken_backup = self.tmp_root / "broken-backup-file"
        broken_backup.write_text("file-blocking-dir\n", encoding="utf-8")
        rc_fail = run_script(
            REPO_CLEAN_SCRIPT,
            "clean",
            "--snapshot",
            rc_scan["snapshot_path"],
            "--ids",
            str(rc_wt["id"]),
            "--trash-mode",
            "fallback",
            "--fallback-dir",
            str(broken_backup),
            expect_rc=2,
        )
        self.assertEqual(rc_fail["summary"]["cleaned"], 0)
        self.assertEqual(rc_fail["summary"]["failed"], 1)
        self.assertTrue(temp_wt.is_dir())
        self.assertEqual((temp_wt / ".env.local").read_text(encoding="utf-8"), "DB_PASS=critical-unique\n")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)

        # 4. Once a valid backup dir is provided, repo-clean backs up .env.local durably and removes only the temp dir
        good_backup = self.tmp_root / "good-backup"
        rc_ok = run_script(
            REPO_CLEAN_SCRIPT,
            "clean",
            "--snapshot",
            rc_scan["snapshot_path"],
            "--ids",
            str(rc_wt["id"]),
            "--trash-mode",
            "fallback",
            "--fallback-dir",
            str(good_backup),
        )
        self.assertEqual(rc_ok["summary"]["cleaned"], 1)
        self.assertEqual(rc_ok["summary"]["failed"], 0)
        self.assertFalse(temp_wt.exists())
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_before)
        self.assertFalse(any(r["id"] == rc_wt["id"] for r in rc_ok["retained_yellow"]))
        self.assertEqual(len(rc_ok["recovery"]["trashed_files"]), 1)
        backed = pathlib.Path(rc_ok["recovery"]["trashed_files"][0]["destination"])
        self.assertTrue(backed.is_file())
        self.assertEqual(backed.read_text(encoding="utf-8"), "DB_PASS=critical-unique\n")

    def test_parallel_reuse_temp_worktree_invalidates_in_flight_code_sync_snapshot(self) -> None:
        git(self.repo, "checkout", "-b", "feat/concurrent-reuse")
        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        (temp_wt / "core.py").write_text("def compute(x):\n    return x + 3\n", encoding="utf-8")

        snap = run_script(
            CODE_SYNC_SCRIPT,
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
            str(self.tmp_root / "cs-reuse-race.json"),
        )

        # A parallel session reuses the same temp worktree, refreshing ainward-code-sync.json
        run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main", "--reuse-temp-worktree")

        err = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            snap["snapshot_path"],
            "--message",
            "feat: raced",
            expect_rc=1,
        )
        self.assertEqual(err["error_code"], "marker_drifted")
        self.assertTrue(temp_wt.exists())

    def test_semantic_port_python_indentation_bug_stays_yellow_in_repo_clean(self) -> None:
        """Reproduces VIP discount indentation regression where `git cherry` reports patch equivalence."""
        base_code = "def calc_price(base, is_vip):\n    total = base\n    return total\n"
        commit_file(self.repo, "pricing.py", base_code, "feat: init pricing", seconds_ago=7200)

        # Source branch: VIP gets -3 (normal=10, VIP=7)
        git(self.repo, "checkout", "-b", "feat/vip-discount")
        source_code = (
            "def calc_price(base, is_vip):\n"
            "    total = base\n"
            "    if is_vip:\n"
            "        total -= 1\n"
            "        total -= 2\n"
            "    return total\n"
        )
        commit_file(self.repo, "pricing.py", source_code, "feat: add vip discount", seconds_ago=3600)
        # Backdate branch reflog so idle_seconds is satisfied
        branch_reflog = self.repo / ".git" / "logs" / "refs" / "heads" / "feat" / "vip-discount"
        if branch_reflog.exists():
            backdate_path(branch_reflog, 3600)

        # Port onto main via code-sync with a 1-line Python indentation bug (normal=8, VIP=7!)
        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        buggy_port_code = (
            "def calc_price(base, is_vip):\n"
            "    total = base\n"
            "    if is_vip:\n"
            "        total -= 1\n"
            "    total -= 2\n"
            "    return total\n"
        )
        (temp_wt / "pricing.py").write_text(buggy_port_code, encoding="utf-8")

        snap = run_script(
            CODE_SYNC_SCRIPT,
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
            "pricing.py",
            "--snapshot-out",
            str(self.tmp_root / "cs-vip-port.json"),
        )
        run_script(CODE_SYNC_SCRIPT, "finish", "--snapshot", snap["snapshot_path"], "--message", "feat: port vip discount")

        # Confirm real behavioral divergence (source: normal=10, vip=7 vs main: normal=8, vip=7)
        ns_src: Dict[str, Any] = {}
        ns_dst: Dict[str, Any] = {}
        exec(source_code, ns_src)
        exec(git(self.repo, "show", "main:pricing.py").stdout, ns_dst)
        self.assertEqual((ns_src["calc_price"](10, False), ns_src["calc_price"](10, True)), (10, 7))
        self.assertEqual((ns_dst["calc_price"](10, False), ns_dst["calc_price"](10, True)), (8, 7))

        # Confirm Git's whitespace-insensitive `git cherry` DOES report patch equivalence ("-")!
        cherry_out = git(self.repo, "cherry", "main", "feat/vip-discount").stdout.strip()
        self.assertTrue(cherry_out.startswith("- "), msg=f"Expected git cherry '-' match, got: {cherry_out!r}")

        # Switch back to main so feat/vip-discount is scanned by repo-clean (must be YELLOW, never GREEN!)
        git(self.repo, "checkout", "main")
        rc_scan = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "git",
            "--snapshot-out",
            str(self.tmp_root / "rc-vip-scan.json"),
        )
        it_branch = next(
            it for it in rc_scan["items"] if it["category"] == "branch" and it["name"] == "feat/vip-discount"
        )
        self.assertEqual(it_branch["zone"], "yellow")
        self.assertTrue(it_branch["details"]["cherry_equivalent"])
        self.assertIn("patch_equivalent_cherry", it_branch["reasons"])
        self.assertIn("unmerged_commits", it_branch["reasons"])
        self.assertTrue(it_branch["preview"]["commits_ahead"])
        self.assertIn("pricing.py", it_branch["preview"]["diff_stat"])

    def test_index_special_flags_parity_between_code_sync_and_repo_clean(self) -> None:
        git(self.repo, "checkout", "-b", "feat/flag-parity")
        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])
        (temp_wt / "core.py").write_text("def compute(x):\n    return x + 10\n", encoding="utf-8")

        # Hide local edits behind skip-worktree on .gitignore in the shared temp worktree
        git(temp_wt, "update-index", "--skip-worktree", ".gitignore")
        (temp_wt / ".gitignore").write_text("# local hidden skip-worktree edit\n", encoding="utf-8")
        backdate_worktree_admin(temp_wt, 3600)

        cs_snap = run_script(
            CODE_SYNC_SCRIPT,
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
            str(self.tmp_root / "cs-flag-parity.json"),
        )
        rc_scan = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "git",
            "--snapshot-out",
            str(self.tmp_root / "rc-flag-parity.json"),
        )
        rc_wt = next(it for it in rc_scan["items"] if it["category"] == "worktree" and it["path"] == str(temp_wt))

        # Both tools report identical index_special_flags metadata and refuse deletion
        self.assertFalse(cs_snap["can_finish"])
        self.assertEqual(cs_snap["index_special_flags"], rc_wt["details"]["index_special_flags"])
        self.assertEqual(rc_wt["zone"], "yellow")
        self.assertIn("index_special_flags", rc_wt["reasons"])

        cs_err = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            cs_snap["snapshot_path"],
            "--message",
            "feat: blocked",
            expect_rc=1,
        )
        self.assertEqual(cs_err["error_code"], "snapshot_not_finishable")
        self.assertEqual(cs_err["details"]["index_special_flags"], cs_snap["index_special_flags"])

        rc_clean = run_script(
            REPO_CLEAN_SCRIPT,
            "clean",
            "--snapshot",
            rc_scan["snapshot_path"],
            "--ids",
            str(rc_wt["id"]),
        )
        self.assertEqual(rc_clean["summary"]["cleaned"], 0)
        self.assertEqual(rc_clean["summary"]["skipped"], 1)
        self.assertIn("skip-worktree/assume-unchanged", rc_clean["skipped"][0]["reason"])
        self.assertTrue(temp_wt.is_dir())
        self.assertEqual((temp_wt / ".gitignore").read_text(encoding="utf-8"), "# local hidden skip-worktree edit\n")

    def test_unique_ignored_configs_inside_cache_named_source_dirs_protected_by_both_skills(self) -> None:
        """Non-.env unique ignored files under tracked ops/build/ or ops/target/ must survive both skills."""
        cs_mod = load_module("code_sync_cache_mod", CODE_SYNC_SCRIPT)
        rc_mod = load_module("repo_clean_cache_mod", REPO_CLEAN_SCRIPT)
        self.assertEqual(cs_mod.REGENERABLE_CACHE_DIRS, rc_mod.REGENERABLE_CACHE_DIRS)
        self.assertTrue(callable(cs_mod.is_collapsed_regenerable_cache_dir))
        self.assertTrue(callable(rc_mod.is_collapsed_regenerable_cache_dir))

        commit_file(
            self.repo,
            ".gitignore",
            "*.local.yml\nbuild/\ntarget/\ndist/\nnode_modules/\n__pycache__/\nignored/\n*.pyc\n.DS_Store\n",
            "chore: broad gitignore",
        )
        # Track source files inside directories named build/ and target/ (force-add as in real repos).
        for tracked_rel, body in (
            ("ops/build/tasks.py", "# build helper source\n"),
            ("ops/target/runner.py", "# target runner source\n"),
        ):
            p = self.repo / tracked_rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
            git(self.repo, "add", "-f", tracked_rel)
        git(self.repo, "commit", "-m", "feat: add ops build and target source scripts")

        git(self.repo, "checkout", "-b", "feat/cache-dir-collision")
        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt = pathlib.Path(prep["landing_path"])

        # Seed real collapsed build/cache dirs + noise files (must remain regenerable & cleanable).
        for rel, data in (
            ("node_modules/pkg/index.js", b"module.exports = 1;\n"),
            ("dist/bundle.js", b"console.log('built');\n"),
            ("pkg/__pycache__/mod.pyc", b"\x00pyc"),
            ("ops/build/.DS_Store", b"dsstore"),
            ("ops/src/app.pyc", b"\x00pyc"),
        ):
            fp = temp_wt / rel
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_bytes(data)

        # Baseline with ONLY real caches + noise -> both code-sync and repo-clean treat it as safe.
        (temp_wt / "core.py").write_text("def compute(x):\n    return x + 5\n", encoding="utf-8")
        safe_snap = run_script(
            CODE_SYNC_SCRIPT,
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
            str(self.tmp_root / "cs-cache-safe.json"),
        )
        self.assertTrue(safe_snap["can_finish"])
        self.assertEqual(safe_snap["unique_ignored_files"], [])

        # Now add non-.env unique ignored files under cache-named tracked/ignored directories.
        unique_configs = {
            "ops/build/deploy.local.yml": b"env: prod-build\n",
            "ops/target/deploy.local.yml": b"env: prod-target\n",
            "ops/build/secrets/local.yml": b"token: secret-nested\n",
            "ignored/target/deploy.local.yml": b"env: ignored-target\n",
        }
        for rel, data in unique_configs.items():
            fp = temp_wt / rel
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_bytes(data)

        # 1. code-sync snapshot MUST block all 4 unique configs while ignoring real caches/noise.
        blocked_snap = run_script(
            CODE_SYNC_SCRIPT,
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
            str(self.tmp_root / "cs-cache-blocked.json"),
        )
        self.assertFalse(blocked_snap["can_finish"])
        self.assertEqual(blocked_snap["unique_ignored_files"], sorted(unique_configs))

        # 2. Explicitly listing ops/build/deploy.local.yml in --files MUST fail closed.
        explicit_err = run_script(
            CODE_SYNC_SCRIPT,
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
            "core.py,ops/build/deploy.local.yml",
            "--snapshot-out",
            str(self.tmp_root / "cs-explicit-ignored.json"),
            expect_rc=1,
        )
        self.assertEqual(explicit_err["error_code"], "ignored_files_in_allowlist")
        self.assertEqual(explicit_err["details"]["ignored_files"], ["ops/build/deploy.local.yml"])

        # 3. Reusing the earlier safe snapshot for finish MUST now refuse before committing.
        finish_err = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            safe_snap["snapshot_path"],
            "--message",
            "feat: should refuse",
            expect_rc=1,
        )
        self.assertEqual(finish_err["error_code"], "unique_ignored_files")
        self.assertEqual(finish_err["details"]["unique_ignored_files"], sorted(unique_configs))
        self.assertTrue(temp_wt.is_dir())

        # 4. repo-clean MUST route the worktree to yellow and back up all 4 unique configs verbatim.
        git(temp_wt, "checkout", "--", "core.py")
        for rel in unique_configs:
            backdate_path(temp_wt / rel, 3600)
        backdate_worktree_admin(temp_wt, 3600)
        wt_gd_raw = git(temp_wt, "rev-parse", "--git-dir").stdout.strip()
        wt_gd = pathlib.Path(wt_gd_raw) if os.path.isabs(wt_gd_raw) else (temp_wt / wt_gd_raw).resolve()
        backdate_path(wt_gd / "ainward-code-sync.json", 3600)

        rc_scan = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "git",
            "--snapshot-out",
            str(self.tmp_root / "rc-cache-scan.json"),
        )
        rc_wt = next(it for it in rc_scan["items"] if it["category"] == "worktree" and it["path"] == str(temp_wt))
        self.assertEqual(rc_wt["zone"], "yellow")
        self.assertEqual(rc_wt["details"]["unique_ignored_paths"], sorted(unique_configs))

        backup_dir = self.tmp_root / "cache-backups"
        rc_clean = run_script(
            REPO_CLEAN_SCRIPT,
            "clean",
            "--snapshot",
            rc_scan["snapshot_path"],
            "--ids",
            str(rc_wt["id"]),
            "--trash-mode",
            "fallback",
            "--fallback-dir",
            str(backup_dir),
        )
        self.assertEqual(rc_clean["summary"]["cleaned"], 1)
        self.assertFalse(temp_wt.exists())
        backed_map = {
            str(pathlib.Path(entry["original"]).relative_to(temp_wt)): pathlib.Path(entry["destination"]).read_bytes()
            for entry in rc_clean["recovery"]["trashed_files"]
        }
        self.assertEqual(backed_map, unique_configs)

        # 5. Clean worktree containing ONLY collapsed caches & noise stays green in repo-clean and finishable in code-sync.
        prep2 = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        temp_wt2 = pathlib.Path(prep2["landing_path"])
        for rel, data in (
            ("node_modules/pkg/index.js", b"module.exports = 1;\n"),
            ("dist/bundle.js", b"console.log('built');\n"),
            ("pkg/__pycache__/mod.pyc", b"\x00pyc"),
            ("ops/build/.DS_Store", b"dsstore"),
        ):
            fp = temp_wt2 / rel
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_bytes(data)
        backdate_worktree_admin(temp_wt2, 3600)
        wt2_gd_raw = git(temp_wt2, "rev-parse", "--git-dir").stdout.strip()
        wt2_gd = pathlib.Path(wt2_gd_raw) if os.path.isabs(wt2_gd_raw) else (temp_wt2 / wt2_gd_raw).resolve()
        backdate_path(wt2_gd / "ainward-code-sync.json", 3600)

        rc_scan2 = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "git",
            "--snapshot-out",
            str(self.tmp_root / "rc-cache-only-green.json"),
        )
        rc_wt2 = next(it for it in rc_scan2["items"] if it["category"] == "worktree" and it["path"] == str(temp_wt2))
        self.assertEqual(rc_wt2["zone"], "green")

        (temp_wt2 / "core.py").write_text("def compute(x):\n    return x + 6\n", encoding="utf-8")
        snap2 = run_script(
            CODE_SYNC_SCRIPT,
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
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "cs-cache-only-ok.json"),
        )
        self.assertTrue(snap2["can_finish"])
        self.assertNotIn("agent_guidance", snap2)
        fin2 = run_script(CODE_SYNC_SCRIPT, "finish", "--snapshot", snap2["snapshot_path"], "--message", "feat: ok")
        self.assertFalse(temp_wt2.exists())
        self.assertEqual(fin2["committed_files"], ["core.py"])

    def test_shared_safety_helpers_ast_parity_between_code_sync_and_repo_clean(self) -> None:
        """Prevent silent drift across security-critical helpers duplicated for standalone installs."""
        import ast

        cs_mod = load_module("code_sync_ast_mod", CODE_SYNC_SCRIPT)
        rc_mod = load_module("repo_clean_ast_mod", REPO_CLEAN_SCRIPT)
        self.assertEqual(cs_mod.MARKER_FILENAME, rc_mod.CODE_SYNC_MARKER_FILENAME)
        self.assertEqual(cs_mod.MARKER_SCHEMA_VERSION, rc_mod.CODE_SYNC_MARKER_SCHEMA_VERSION)
        self.assertEqual(cs_mod.REGENERABLE_CACHE_DIRS, rc_mod.REGENERABLE_CACHE_DIRS)
        self.assertEqual(cs_mod.DEPENDENCY_CACHE_DIRS, rc_mod.DEPENDENCY_CACHE_DIRS)
        self.assertTrue(cs_mod.DEPENDENCY_CACHE_DIRS.issubset(cs_mod.REGENERABLE_CACHE_DIRS))
        self.assertEqual(cs_mod.REGENERABLE_NOISE_FILES, rc_mod.REGENERABLE_NOISE_FILES)
        self.assertEqual(cs_mod.REGENERABLE_NOISE_SUFFIXES, rc_mod.REGENERABLE_NOISE_SUFFIXES)
        self.assertEqual(cs_mod.MAX_IGNORED_DIR_WALK_FILES, rc_mod.MAX_IGNORED_DIR_WALK_FILES)

        cs_tree = ast.parse(CODE_SYNC_SCRIPT.read_text(encoding="utf-8"))
        rc_tree = ast.parse(REPO_CLEAN_SCRIPT.read_text(encoding="utf-8"))
        cs_fns = {n.name: n for n in cs_tree.body if isinstance(n, ast.FunctionDef)}
        rc_fns = {n.name: n for n in rc_tree.body if isinstance(n, ast.FunctionDef)}

        shared_exact = (
            "build_collapsed_env_probe_pathspecs",
            "detect_git_dir_ops",
            "detect_in_progress_git_ops",
            "detect_index_special_flags",
            "escape_git_glob_pathspec",
            "format_in_progress_git_ops",
            "format_index_special_flags",
            "is_collapsed_dependency_dir",
            "is_collapsed_regenerable_cache_dir",
            "is_regenerable_noise_file",
            "is_subpath",
            "nested_worktree_paths",
            "normalize_relpath",
            "realpath_str",
            "sha256_path",
        )
        for fn_name in shared_exact:
            self.assertIn(fn_name, cs_fns, f"{fn_name} missing from code_sync.py")
            self.assertIn(fn_name, rc_fns, f"{fn_name} missing from repo_clean.py")
            self.assertEqual(
                ast.dump(cs_fns[fn_name], include_attributes=False),
                ast.dump(rc_fns[fn_name], include_attributes=False),
                f"Shared safety helper {fn_name!r} drifted between code_sync.py and repo_clean.py",
            )

    def test_script_error_and_blocker_agent_guidance_contracts(self) -> None:
        """Verify scripts emit self-describing agent_guidance on blockers, refusals, and stash recovery."""
        git(self.repo, "checkout", "-b", "feat/guidance")
        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        wt = pathlib.Path(prep["landing_path"])
        (wt / "core.py").write_text("def compute(x):\n    return x + 10\n", encoding="utf-8")
        (wt / ".env.local").write_text("SECRET=1\n", encoding="utf-8")

        # 1. code_sync snapshot with can_finish: false includes actionable agent_guidance.
        blocked_snap = run_script(
            CODE_SYNC_SCRIPT,
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "blocked-guidance.json"),
        )
        self.assertFalse(blocked_snap["can_finish"])
        self.assertIn("agent_guidance", blocked_snap)
        self.assertIn("do not run finish", blocked_snap["agent_guidance"].lower())

        # 2. code_sync finish refusal on a can_finish: false snapshot emits snapshot_not_finishable + fresh-snapshot guidance.
        refused = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            blocked_snap["snapshot_path"],
            "--message",
            "feat: blocked",
            expect_rc=1,
        )
        self.assertEqual(refused["error_code"], "snapshot_not_finishable")
        self.assertIn("agent_guidance", refused)
        self.assertIn("fresh snapshot", refused["agent_guidance"].lower())

        # 2b. Live pre-commit blocker after a can_finish: true snapshot still emits unique_ignored_files + pre-commit guidance.
        (wt / ".env.local").unlink()
        ok_snap = run_script(
            CODE_SYNC_SCRIPT,
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "hook-guidance.json"),
        )
        (wt / ".env.late").write_text("LATE=1\n", encoding="utf-8")
        live_refused = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            ok_snap["snapshot_path"],
            "--message",
            "feat: live blocked",
            expect_rc=1,
        )
        self.assertEqual(live_refused["error_code"], "unique_ignored_files")
        self.assertIn("agent_guidance", live_refused)
        self.assertIn("never auto-re-run snapshot", live_refused["agent_guidance"].lower())
        (wt / ".env.late").unlink()

        # 3. code_sync post-commit hook refusal includes commit-preserved agent_guidance.
        hooks_dir = self.tmp_root / "guidance-hooks"
        hooks_dir.mkdir()
        post_hook = hooks_dir / "post-commit"
        post_hook.write_text("#!/bin/sh\necho hook > .env.hook\n", encoding="utf-8")
        post_hook.chmod(0o755)
        git(wt, "config", "core.hooksPath", str(hooks_dir))
        post_err = run_script(
            CODE_SYNC_SCRIPT,
            "finish",
            "--snapshot",
            ok_snap["snapshot_path"],
            "--message",
            "feat: hook side effect",
            expect_rc=1,
        )
        self.assertEqual(post_err["error_code"], "post_commit_unique_ignored_files")
        self.assertIn("agent_guidance", post_err)
        self.assertIn("never auto-reset", post_err["agent_guidance"].lower())

        # 4. repo_clean error JSON emits non-fallback agent_guidance, and stash clean emits stash_conflict_note.
        rc_err = run_script(
            REPO_CLEAN_SCRIPT,
            "clean",
            "--snapshot",
            str(self.tmp_root / "nonexistent-snap.json"),
            "--ids",
            "1",
            expect_rc=1,
        )
        self.assertIn("agent_guidance", rc_err)
        self.assertIn("git branch -D", rc_err["agent_guidance"])

        (self.repo / "core.py").write_text("def compute(x):\n    return x + 99\n", encoding="utf-8")
        git(self.repo, "stash", "push", "-m", "guidance stash")
        stash_scan = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "all",
            "--idle-seconds",
            "0",
            "--snapshot-out",
            str(self.tmp_root / "stash-guidance.json"),
        )
        st_item = next(it for it in stash_scan["items"] if it["category"] == "stash")
        st_clean = run_script(
            REPO_CLEAN_SCRIPT,
            "clean",
            "--snapshot",
            stash_scan["snapshot_path"],
            "--ids",
            str(st_item["id"]),
        )
        self.assertIn("stash_conflict_note", st_clean["recovery"])
        self.assertIn("git stash branch", st_clean["recovery"]["stash_conflict_note"])

        # 5. code_sync prepare distinguishes registered reusable sync worktree vs colliding non-reusable dir.
        git(wt, "config", "--unset", "core.hooksPath")
        reg_err = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main", expect_rc=1)
        self.assertEqual(reg_err["error_code"], "temp_worktree_exists")
        self.assertIn("--reuse-temp-worktree", reg_err["agent_guidance"])

        git(self.repo, "worktree", "remove", "--force", str(wt))
        wt.mkdir()
        (wt / "stray.txt").write_text("unregistered\n", encoding="utf-8")
        unreg_err = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main", expect_rc=1)
        self.assertEqual(unreg_err["error_code"], "temp_worktree_exists")
        self.assertNotIn("--reuse-temp-worktree", unreg_err["agent_guidance"])
        self.assertIn("cannot be reused directly", unreg_err["agent_guidance"].lower())
        import shutil
        shutil.rmtree(wt)

        # 6. repo_clean halted stash drops emit agent_guidance in both Phase 3 and Phase 1c rollback paths.
        rc_mod = load_module("repo_clean_guidance_mod", REPO_CLEAN_SCRIPT)
        (self.repo / "core.py").write_text("def compute(x):\n    return x + 101\n", encoding="utf-8")
        git(self.repo, "stash", "push", "-m", "halted phase3 stash")
        p3_scan = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "all",
            "--idle-seconds",
            "0",
            "--snapshot-out",
            str(self.tmp_root / "p3-halt.json"),
        )
        p3_item = next(it for it in p3_scan["items"] if it["category"] == "stash")
        with mock.patch.object(rc_mod, "drop_stash_by_oid", side_effect=rc_mod.RepoCleanError("simulated race")):
            p3_res = rc_mod.execute_clean(p3_scan["snapshot_path"], str(p3_item["id"]), False, "fallback", str(self.tmp_root / "fb1"))
        self.assertEqual(p3_res["summary"]["failed"], 1)
        self.assertIn("agent_guidance", p3_res["failed"][0])
        self.assertIn("never retry by stash number", p3_res["failed"][0]["agent_guidance"].lower())

        # Phase 1c dirty-worktree rollback path when git worktree remove is refused and rollback drop raises RepoCleanError.
        p1_wt = self.tmp_root / "dirty-wt-rollback"
        git(self.repo, "worktree", "add", "-b", "feat/rollback-guidance", str(p1_wt))
        (p1_wt / "core.py").write_text("def compute(x):\n    return x + 202\n", encoding="utf-8")
        p1_scan = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "git",
            "--idle-seconds",
            "0",
            "--snapshot-out",
            str(self.tmp_root / "p1-halt.json"),
        )
        p1_item = next(it for it in p1_scan["items"] if it["category"] == "worktree" and it["path"] == str(p1_wt.resolve()))
        real_rc_git = rc_mod.run_git

        def refuse_wt_remove(repo, args, **kwargs):
            if list(args[:2]) == ["worktree", "remove"]:
                return subprocess.CompletedProcess(["git", *args], 1, "", "simulated remove refusal")
            return real_rc_git(repo, args, **kwargs)

        with mock.patch.object(rc_mod, "run_git", side_effect=refuse_wt_remove), mock.patch.object(
            rc_mod, "drop_stash_by_oid", side_effect=rc_mod.RepoCleanError("simulated rollback stash race")
        ):
            p1_res = rc_mod.execute_clean(p1_scan["snapshot_path"], str(p1_item["id"]), False, "fallback", str(self.tmp_root / "fb2"))
        self.assertEqual(p1_res["summary"]["failed"], 1)
        self.assertIn("agent_guidance", p1_res["failed"][0])
        self.assertIn("never retry by stash number", p1_res["failed"][0]["agent_guidance"].lower())

        # Phase 1b unidentifiable backup stash path must also emit agent_guidance in failed (fresh scan after Phase 1c rollback).
        p1b_scan = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "git",
            "--idle-seconds",
            "0",
            "--snapshot-out",
            str(self.tmp_root / "p1b-halt.json"),
        )
        p1b_item = next(it for it in p1b_scan["items"] if it["category"] == "worktree" and it["path"] == str(p1_wt.resolve()))
        with mock.patch.object(rc_mod, "list_stashes_live", return_value=[]):
            p1b_res = rc_mod.execute_clean(p1b_scan["snapshot_path"], str(p1b_item["id"]), False, "fallback", str(self.tmp_root / "fb3"))
        self.assertEqual(p1b_res["summary"]["failed"], 1)
        self.assertIn("agent_guidance", p1b_res["failed"][0])
        self.assertIn("never retry by stash number", p1b_res["failed"][0]["agent_guidance"].lower())

    def test_late_concurrent_git_op_race_inside_locked_commit_and_before_worktree_remove(self) -> None:
        """Verify inner-lock merge race in code-sync and pre-remove index.lock race in repo-clean."""
        cs = load_module("cs_inner_race", CODE_SYNC_SCRIPT)
        rc = load_module("rc_inner_race", REPO_CLEAN_SCRIPT)

        # 1. code-sync: MERGE_HEAD appears AFTER write-tree inside locked_commit_index, right before git commit!
        git(self.repo, "checkout", "-b", "side/inner-merge")
        commit_file(self.repo, "side_inner.txt", "side\n", "feat: side inner")
        side_sha = git(self.repo, "rev-parse", "HEAD").stdout.strip()
        git(self.repo, "checkout", "main")
        git(self.repo, "checkout", "-b", "feat/inner-race")

        prep = cs.cmd_prepare(str(self.repo), "main", "origin", False)
        wt = pathlib.Path(prep["landing_path"])
        wt_gd = pathlib.Path(git(wt, "rev-parse", "--git-dir").stdout.strip())
        if not wt_gd.is_absolute():
            wt_gd = (wt / wt_gd).resolve()
        (wt / "core.py").write_text("def compute(x):\n    return x + 77\n", encoding="utf-8")
        snap = cs.cmd_snapshot(
            str(self.repo), str(wt), "main", prep["base_sha"], "core.py", str(self.tmp_root / "inner-race.json")
        )
        self.assertTrue(snap["can_finish"])

        real_cs_git = cs.run_git
        injected = []

        def inject_merge_head_after_write_tree(repo, args, **kwargs):
            res = real_cs_git(repo, args, **kwargs)
            if list(args) == ["write-tree"] and not injected:
                (wt_gd / "MERGE_HEAD").write_text(f"{side_sha}\n", encoding="utf-8")
                injected.append(True)
            return res

        with mock.patch.object(cs, "run_git", side_effect=inject_merge_head_after_write_tree):
            with self.assertRaises(cs.CodeSyncError) as refused:
                cs.cmd_finish(snap["snapshot_path"], "feat: inner race")
        self.assertEqual(injected, [True])
        self.assertEqual(refused.exception.error_code, "git_op_in_progress")
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), prep["base_sha"])
        self.assertFalse((wt_gd / "index.lock").exists())
        self.assertTrue(wt.is_dir())
        (wt_gd / "MERGE_HEAD").unlink()
        git(self.repo, "worktree", "remove", "--force", str(wt))

        # 2. repo-clean: index.lock appears AFTER verify_worktree_live & stash backup, right before worktree remove!
        dirty_wt = self.tmp_root / "wt-pre-rm-lock-race"
        git(self.repo, "worktree", "add", "-b", "feat/pre-rm-race", str(dirty_wt))
        (dirty_wt / "core.py").write_text("def compute(x):\n    return x + 88\n", encoding="utf-8")
        dirty_gd = pathlib.Path(git(dirty_wt, "rev-parse", "--git-dir").stdout.strip())
        if not dirty_gd.is_absolute():
            dirty_gd = (dirty_wt / dirty_gd).resolve()
        scan = rc.build_scan_result(str(self.repo), "git", 0, 10, 50, 4096, str(self.tmp_root / "pre-rm-scan.json"))
        wt_item = next(it for it in scan["items"] if it["category"] == "worktree" and it["path"] == str(dirty_wt.resolve()))

        real_rc_git = rc.run_git
        lock_injected = []

        def inject_lock_after_stash_push(repo, args, **kwargs):
            res = real_rc_git(repo, args, **kwargs)
            if len(args) >= 2 and args[0] == "stash" and args[1] == "push" and not lock_injected:
                (dirty_gd / "index.lock").write_bytes(b"late writer")
                lock_injected.append(True)
            return res

        with mock.patch.object(rc, "run_git", side_effect=inject_lock_after_stash_push):
            clean_res = rc.execute_clean(
                scan["snapshot_path"], str(wt_item["id"]), False, "fallback", str(self.tmp_root / "pre-rm-fb")
            )
        self.assertEqual(lock_injected, [True])
        self.assertEqual(clean_res["summary"]["cleaned"], 0)
        self.assertEqual(clean_res["summary"]["skipped"], 1)
        self.assertIn("active git operation started before worktree removal", clean_res["skipped"][0]["reason"])
        self.assertTrue(dirty_wt.is_dir())
        self.assertEqual((dirty_gd / "index.lock").read_bytes(), b"late writer")
        (dirty_gd / "index.lock").unlink()

    def _sync_parent(self) -> pathlib.Path:
        commit_file(self.repo, ".gitignore", "node_modules/\n.claude/\n", "ignore dependencies and local tools")
        git(self.repo, "checkout", "-b", "feature")
        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        wt = pathlib.Path(prep["landing_path"])
        (wt / "core.py").write_text("pending port\n")
        return wt

    def _add_child(self, parent: pathlib.Path, folder: str = "node_modules") -> pathlib.Path:
        child = parent / folder / "worktrees" / "子项目 1"
        git(self.repo, "worktree", "add", "--detach", str(child), "HEAD")
        git(self.repo, "worktree", "lock", str(child), "--reason", "in use")
        (child / "core.py").write_text("staged child\n")
        git(child, "add", "core.py")
        (child / "core.py").write_text("unstaged child\n")
        (child / "draft.md").write_text("only copy\n")
        return child

    def _check_child(self, child: pathlib.Path) -> None:
        self.assertEqual(git(child, "show", ":core.py").stdout, "staged child\n")
        self.assertEqual((child / "core.py").read_text(), "unstaged child\n")
        self.assertEqual((child / "draft.md").read_text(), "only copy\n")
        listing = git(self.repo, "worktree", "list", "--porcelain").stdout
        self.assertIn("locked in use", listing.split(f"worktree {child}\n")[1].split("\n\n")[0])

    def _port_snapshot(self, wt: pathlib.Path) -> Dict[str, Any]:
        return run_script(
            CODE_SYNC_SCRIPT, "snapshot", "--repo", str(self.repo), "--worktree", str(wt),
            "--target", "main", "--base-sha", git(wt, "rev-parse", "HEAD").stdout.strip(),
            "--files", "core.py", "--snapshot-out", str(self.tmp_root / "port.json"),
        )

    def _cleanup_scan(self) -> Dict[str, Any]:
        return run_script(
            REPO_CLEAN_SCRIPT, "scan", "--repo", str(self.repo), "--scope", "all",
            "--idle-seconds", "0", "--snapshot-out", str(self.tmp_root / "scan.json"),
        )

    def test_registered_descendants_protected_independent_of_ignore_rules(self) -> None:
        wt = self._sync_parent()
        children = [self._add_child(wt, folder) for folder in ("node_modules", ".claude", "node_modules/a\nb")]
        paths = sorted(map(str, children))
        report = self._cleanup_scan()
        self.assertEqual(report["summary"]["protected_parent_worktrees"], [
            {"path": str(wt), "nested_worktrees": paths},
        ])
        self.assertFalse(any(it["path"] == str(wt) for it in report["items"]))
        snap = self._port_snapshot(wt)
        self.assertFalse(snap["can_finish"])
        self.assertEqual(snap["nested_worktrees"], paths)
        refused = run_script(CODE_SYNC_SCRIPT, "finish", "--snapshot", snap["snapshot_path"],
                             "--message", "blocked", expect_rc=1)
        self.assertEqual(refused["error_code"], "snapshot_not_finishable")
        self.assertEqual(refused["details"]["nested_worktrees"], paths)
        for child in children:
            self._check_child(child)

    def test_late_registered_child_blocks_green_cleanup_and_finish(self) -> None:
        wt = self._sync_parent()
        # Start with an idle, clean parent and a sibling with the same name prefix.
        git(wt, "restore", "core.py")
        sibling = self._add_child(self.tmp_root, wt.name + "-other")
        scan = self._cleanup_scan()
        item = next(it for it in scan["items"] if it["path"] == str(wt))
        self.assertEqual(item["zone"], "green")
        (wt / "core.py").write_text("pending port\n")
        snap = self._port_snapshot(wt)
        self.assertTrue(snap["can_finish"])
        child = self._add_child(wt)
        refused = run_script(CODE_SYNC_SCRIPT, "finish", "--snapshot", snap["snapshot_path"],
                             "--message", "blocked", expect_rc=1)
        self.assertEqual(refused["error_code"], "nested_worktrees")
        self.assertEqual(refused["details"]["nested_worktrees"], [str(child)])
        self.assertEqual(git(wt, "rev-parse", "HEAD").stdout.strip(), snap["expected_head"])
        self.assertEqual((wt / "core.py").read_text(), "pending port\n")
        git(wt, "restore", "core.py")
        for flags in (["--dry-run"], []):
            result = run_script(REPO_CLEAN_SCRIPT, "clean", "--snapshot", scan["snapshot_path"],
                                "--ids", str(item["id"]), "--trash-mode", "fallback",
                                "--fallback-dir", str(self.tmp_root / "backups"), *flags)
            self.assertEqual(result["cleaned"], [])
            self.assertIn(str(child), result["skipped"][0]["reason"])
        self._check_child(child)
        self._check_child(sibling)

    def test_unlocked_child_can_be_cleaned_separately_but_parent_needs_fresh_snapshot(self) -> None:
        wt = self._sync_parent()
        child = wt / "node_modules" / "checkout"
        git(self.repo, "worktree", "add", "--detach", str(child), "main")
        snap = self._port_snapshot(wt)
        self.assertFalse(snap["can_finish"])
        self.assertEqual(snap["nested_worktrees"], [str(child)])
        self.assertEqual(snap["unique_ignored_files"], [])
        scan = self._cleanup_scan()
        self.assertFalse(any(item["path"] == str(wt) for item in scan["items"]))
        item = next(it for it in scan["items"] if it["path"] == str(child))
        self.assertEqual(item["zone"], "green")
        result = run_script(REPO_CLEAN_SCRIPT, "clean", "--snapshot", scan["snapshot_path"],
                            "--ids", str(item["id"]), "--trash-mode", "fallback",
                            "--fallback-dir", str(self.tmp_root / "backups"))
        self.assertEqual(result["summary"]["cleaned"], 1)
        self.assertFalse(child.exists())
        self.assertEqual((wt / "core.py").read_text(), "pending port\n")
        refused = run_script(CODE_SYNC_SCRIPT, "finish", "--snapshot", snap["snapshot_path"],
                             "--message", "blocked", expect_rc=1)
        self.assertEqual(refused["error_code"], "snapshot_not_finishable")
        fresh = self._port_snapshot(wt)
        self.assertTrue(fresh["can_finish"])
        run_script(CODE_SYNC_SCRIPT, "finish", "--snapshot", fresh["snapshot_path"], "--message", "port")
        self.assertFalse(wt.exists())
        self.assertEqual(git(self.repo, "show", "main:core.py").stdout, "pending port\n")

    def test_nested_worktree_appearing_during_commit_or_stash_prevents_removal(self) -> None:
        wt = self._sync_parent()
        cs = load_module("cs_nested", CODE_SYNC_SCRIPT)
        rc = load_module("rc_nested", REPO_CLEAN_SCRIPT)
        snap = self._port_snapshot(wt)
        real_git = cs.run_git
        children = []

        def interleave(repo, args, **kwargs):
            res = real_git(repo, args, **kwargs)
            if args[0] == "commit" or args[:2] == ["stash", "push"]:
                children.append(self._add_child(wt))
            return res

        with mock.patch.object(cs, "run_git", side_effect=interleave):
            with self.assertRaises(cs.CodeSyncError) as stopped:
                cs.cmd_finish(snap["snapshot_path"], "port")
        self.assertEqual(stopped.exception.error_code, "post_commit_nested_worktrees")
        self.assertEqual(stopped.exception.details["commit_sha"], git(wt, "rev-parse", "HEAD").stdout.strip())
        self.assertEqual(stopped.exception.details["nested_worktrees"], [str(children[0])])
        self._check_child(children[0])

        # Move the child clear. A different child appears after the parent's backup stash.
        git(self.repo, "worktree", "unlock", str(children[0]))
        git(self.repo, "worktree", "move", str(children[0]), str(self.tmp_root / "moved"))
        (wt / "core.py").write_text("staged parent\n")
        git(wt, "add", "core.py")
        (wt / "core.py").write_text("unstaged parent\n")
        scan = self._cleanup_scan()
        item = next(it for it in scan["items"] if it["path"] == str(wt))
        real_git = rc.run_git
        with mock.patch.object(rc, "run_git", side_effect=interleave):
            result = rc.execute_clean(scan["snapshot_path"], str(item["id"]), False, "fallback",
                                      str(self.tmp_root / "backups"))
        self.assertEqual(result["cleaned"], [])
        self.assertIn(str(children[1]), result["skipped"][0]["reason"])
        self._check_child(children[1])
        self.assertEqual(git(wt, "show", ":core.py").stdout, "staged parent\n")
        self.assertEqual((wt / "core.py").read_text(), "unstaged parent\n")
        self.assertEqual(git(self.repo, "stash", "list").stdout, "")

    def test_dependency_dir_env_fixtures_do_not_block_while_project_cache_and_tracked_dirs_stay_protected(self) -> None:
        """Collapsed node_modules/.venv fixtures must not false-block; dist/.env* & tracked ops/venv/.env* must survive."""
        commit_file(
            self.repo,
            ".gitignore",
            "node_modules/\n.venv/\nvenv/\ndist/\n.env\n.env.*\n",
            "chore: gitignore deps and dist",
        )
        # Track a file inside ops/venv/ so Git never collapses ops/venv/ as a pure dependency dir.
        p_ops = self.repo / "ops" / "venv" / "helper.py"
        p_ops.parent.mkdir(parents=True, exist_ok=True)
        p_ops.write_text("# tracked helper\n", encoding="utf-8")
        git(self.repo, "add", "-f", "ops/venv/helper.py")
        git(self.repo, "commit", "-m", "feat: track ops/venv helper")

        git(self.repo, "checkout", "-b", "feat/deps-env")
        prep = run_script(CODE_SYNC_SCRIPT, "prepare", "--repo", str(self.repo), "--target", "main")
        wt = pathlib.Path(prep["landing_path"])

        # Seed realistic third-party dependency fixtures (must NOT block code-sync or downgrade repo-clean to yellow).
        for rel in (
            "node_modules/dotenv/tests/.env.example",
            "node_modules/some-pkg/.env.defaults",
            "apps/web/node_modules/pkg/.env",
            ".venv/lib/python3.12/site-packages/pkg/.env.template",
            "dist/node_modules/inner/.env.example",
        ):
            fp = wt / rel
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text("PKG_FIXTURE=1\n", encoding="utf-8")
            backdate_path(fp, 3600)
        (wt / "dist" / "bundle.js").write_text("console.log('ok');\n", encoding="utf-8")

        # 1. With ONLY third-party dep fixtures + dist bundle: code-sync snapshot is finishable and repo-clean is GREEN.
        (wt / "core.py").write_text("def compute(x):\n    return x + 11\n", encoding="utf-8")
        cs_ok = run_script(
            CODE_SYNC_SCRIPT,
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "deps-ok.json"),
        )
        self.assertTrue(cs_ok["can_finish"], msg=cs_ok)
        self.assertEqual(cs_ok["unique_ignored_files"], [])

        git(wt, "checkout", "--", "core.py")
        backdate_worktree_admin(wt, 3600)
        wt_gd = pathlib.Path(git(wt, "rev-parse", "--git-dir").stdout.strip())
        if not wt_gd.is_absolute():
            wt_gd = (wt / wt_gd).resolve()
        backdate_path(wt_gd / "ainward-code-sync.json", 3600)

        rc_green = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "git",
            "--snapshot-out",
            str(self.tmp_root / "rc-deps-green.json"),
        )
        wt_item = next(it for it in rc_green["items"] if it["category"] == "worktree" and it["path"] == str(wt))
        self.assertEqual(wt_item["zone"], "green", msg=wt_item)
        self.assertEqual(wt_item["details"]["unique_ignored_paths"], [])

        # 2. Project-owned dist/.env.local and non-collapsed tracked ops/venv/.env.local MUST STILL be protected!
        for rel, body in (
            ("dist/.env.local", "DIST_SECRET=1\n"),
            ("ops/venv/.env.local", "OPS_SECRET=2\n"),
        ):
            fp = wt / rel
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(body, encoding="utf-8")
            backdate_path(fp, 3600)

        (wt / "core.py").write_text("def compute(x):\n    return x + 12\n", encoding="utf-8")
        cs_blocked = run_script(
            CODE_SYNC_SCRIPT,
            "snapshot",
            "--repo",
            str(self.repo),
            "--worktree",
            str(wt),
            "--target",
            "main",
            "--base-sha",
            prep["base_sha"],
            "--files",
            "core.py",
            "--snapshot-out",
            str(self.tmp_root / "deps-blocked.json"),
        )
        self.assertFalse(cs_blocked["can_finish"])
        self.assertEqual(cs_blocked["unique_ignored_files"], ["dist/.env.local", "ops/venv/.env.local"])

        git(wt, "checkout", "--", "core.py")
        rc_yellow = run_script(
            REPO_CLEAN_SCRIPT,
            "scan",
            "--repo",
            str(self.repo),
            "--scope",
            "git",
            "--snapshot-out",
            str(self.tmp_root / "rc-deps-yellow.json"),
        )
        wt_item_y = next(it for it in rc_yellow["items"] if it["category"] == "worktree" and it["path"] == str(wt))
        self.assertEqual(wt_item_y["zone"], "yellow")
        self.assertEqual(wt_item_y["details"]["unique_ignored_paths"], ["dist/.env.local", "ops/venv/.env.local"])


if __name__ == "__main__":
    unittest.main()
