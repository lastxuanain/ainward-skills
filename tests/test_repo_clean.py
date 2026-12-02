#!/usr/bin/env python3
"""End-to-end regression test suite for skills/repo-clean/scripts/repo_clean.py.

Uses real isolated temporary Git repositories and worktrees. Always runs clean
with `--trash-mode fallback` pointing inside each test's temp dir so the host OS
Trash is never touched.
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
from typing import Any, Dict, List, Optional

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "skills" / "repo-clean" / "scripts" / "repo_clean.py"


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


def run_cli(*args: str, expect_rc: int = 0) -> Dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != expect_rc:
        raise AssertionError(
            f"repo_clean.py {' '.join(args)} returned {proc.returncode}, expected {expect_rc}\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    out = proc.stdout.strip() or proc.stderr.strip()
    return json.loads(out)


def backdate_path(path: pathlib.Path, seconds_ago: int = 3600) -> None:
    ts = time.time() - seconds_ago
    os.utime(str(path), (ts, ts))


def backdate_worktree_admin(wt: pathlib.Path, seconds_ago: int = 3600) -> None:
    for gf in ("index", "HEAD"):
        p = git(wt, "rev-parse", "--git-path", gf).stdout.strip()
        abs_p = pathlib.Path(p) if os.path.isabs(p) else (wt / p)
        if abs_p.exists():
            backdate_path(abs_p, seconds_ago)


def backdate_branch_reflog(repo: pathlib.Path, branch: str, seconds_ago: int = 3600) -> None:
    """Rewrite branch reflog timestamps to simulate an idle branch created/updated in the past."""
    old_ts = int(time.time() - seconds_ago)
    common = git(repo, "rev-parse", "--git-common-dir").stdout.strip()
    common_dir = pathlib.Path(common) if os.path.isabs(common) else (repo / common)
    reflog_file = common_dir / "logs" / "refs" / "heads" / branch
    if reflog_file.is_file():
        lines = reflog_file.read_text(encoding="utf-8").splitlines()
        new_lines = []
        for ln in lines:
            # Format: <old> <new> Name <email> <unix_ts> <tz>\t<msg>
            left, sep, msg = ln.partition("\t")
            parts = left.rsplit(" ", 2)
            if len(parts) == 3 and parts[1].isdigit():
                left = f"{parts[0]} {old_ts} {parts[2]}"
            new_lines.append(f"{left}{sep}{msg}")
        reflog_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def commit_file(repo: pathlib.Path, relpath: str, content: str, message: str, seconds_ago: int = 3600) -> str:
    target = repo / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    git(repo, "add", relpath)
    ts = f"{int(time.time() - seconds_ago)} +0000"
    git(repo, "commit", "-m", message, env_extra={"GIT_AUTHOR_DATE": ts, "GIT_COMMITTER_DATE": ts})
    return git(repo, "rev-parse", "HEAD").stdout.strip()


class RepoCleanTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="repo-clean-test-")
        self.tmp_root = pathlib.Path(self._tmp.name).resolve()
        self.repo = self.tmp_root / "demo-repo"
        self.repo.mkdir()
        self.fallback_dir = self.tmp_root / "fallback-trash"
        self.snap_dir = self.tmp_root / "snapshots"
        self.snap_dir.mkdir()

        git(self.repo, "init", "-b", "main")
        (self.repo / ".gitignore").write_text(".DS_Store\n.env\n.env.*\nnode_modules/\nsecrets/\n.claude/\n", encoding="utf-8")
        commit_file(self.repo, ".gitignore", (self.repo / ".gitignore").read_text(encoding="utf-8"), "chore: gitignore")
        commit_file(self.repo, "app.py", "print('v1')\n", "feat: init app")
        backdate_branch_reflog(self.repo, "main", 7200)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def scan(self, repo: Optional[pathlib.Path] = None, scope: str = "all", idle_seconds: int = 600, name: str = "snap.json") -> Dict[str, Any]:
        snap_path = self.snap_dir / name
        return run_cli(
            "scan",
            "--repo",
            str(repo or self.repo),
            "--scope",
            scope,
            "--idle-seconds",
            str(idle_seconds),
            "--snapshot-out",
            str(snap_path),
        )

    def clean(self, snapshot_path: str, ids: List[int], dry_run: bool = False, expect_rc: int = 0) -> Dict[str, Any]:
        args = [
            "clean",
            "--snapshot",
            snapshot_path,
            "--ids",
            ",".join(str(i) for i in ids),
            "--trash-mode",
            "fallback",
            "--fallback-dir",
            str(self.fallback_dir),
        ]
        if dry_run:
            args.append("--dry-run")
        return run_cli(*args, expect_rc=expect_rc)

    def find_item(self, res: Dict[str, Any], category: str, name_substr: str) -> Dict[str, Any]:
        for it in res["items"]:
            if it["category"] == category and name_substr in it["name"]:
                return it
        raise AssertionError(f"Item ({category}, {name_substr!r}) not found in {[(i['category'], i['name'], i['zone']) for i in res['items']]}")

    def test_protection_floor_and_tampered_snapshot_defense(self) -> None:
        # Protected branches
        for b in ("develop", "dev", "release/1.0"):
            git(self.repo, "branch", b, "main")
            backdate_branch_reflog(self.repo, b, 3600)

        # Locked worktree on a branch
        locked_wt = self.tmp_root / "wt-locked"
        git(self.repo, "worktree", "add", "-b", "feat/locked", str(locked_wt), "main")
        git(self.repo, "worktree", "lock", str(locked_wt), "--reason", "keep")
        backdate_branch_reflog(self.repo, "feat/locked", 3600)
        backdate_worktree_admin(locked_wt, 3600)

        # Protected persistent files, env, caches, general docs
        protected_files = [
            ".env",
            ".env.local",
            "CLAUDE.md",
            "AGENTS.md",
            "GEMINI.md",
            ".cursorrules",
            ".cursor/rules/style.md",
            ".claude/settings.local.json",
            ".claude/skills/my-skill/SKILL.md",
            ".agents/rules/r.md",
            "node_modules/pkg/index.js",
            "SPEC-auth.md",
            "DESIGN.md",
            "TODO.md",
            "NOTES.md",
            "plan_service.py",
            "review_controller.ts",
        ]
        for rel in protected_files:
            p = self.repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("keep\n", encoding="utf-8")
            backdate_path(p, 3600)

        res = self.scan()
        self.assertEqual(res["summary"]["total_candidates"], 0, msg=res["items"])
        self.assertEqual(len(res["summary"]["protected_locked_worktrees"]), 1)

        # Defense-in-depth: even if snapshot JSON is tampered to include main or CLAUDE.md, clean refuses.
        snap_path = pathlib.Path(res["snapshot_path"])
        tampered = json.loads(snap_path.read_text(encoding="utf-8"))
        tampered["items"] = [
            {
                "id": 91,
                "zone": "green",
                "category": "branch",
                "name": "main",
                "path": None,
                "size_bytes": 0,
                "fingerprint": {"branch": "main", "tip_sha": res["repo"]["base_sha"], "merged": True, "zone": "green"},
            },
            {
                "id": 92,
                "zone": "green",
                "category": "scratch_file",
                "name": "CLAUDE.md",
                "path": str(self.repo / "CLAUDE.md"),
                "size_bytes": 5,
                "fingerprint": {
                    "worktree_path": str(self.repo),
                    "relpath": "CLAUDE.md",
                    "is_dir": False,
                    "mtime_ns": None,
                    "size_bytes": 5,
                    "sha256": None,
                },
            },
        ]
        snap_path.write_text(json.dumps(tampered), encoding="utf-8")
        cres = self.clean(str(snap_path), [91, 92])
        self.assertEqual(cres["summary"]["cleaned"], 0)
        self.assertEqual(cres["summary"]["skipped"], 2)
        self.assertTrue((self.repo / "CLAUDE.md").exists())

    def test_worktree_env_hash_identical_vs_unique_and_nested_ignored(self) -> None:
        # Reference files in main worktree
        (self.repo / ".env").write_text("API=same\n", encoding="utf-8")
        (self.repo / "secrets").mkdir()
        (self.repo / "secrets" / "shared.key").write_text("SHARED\n", encoding="utf-8")

        # Create merged branch feat/same
        git(self.repo, "checkout", "-b", "feat/same")
        commit_file(self.repo, "same.txt", "same\n", "feat: same")
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "feat/same", "-m", "merge feat/same")
        backdate_branch_reflog(self.repo, "feat/same", 3600)

        wt_same = self.tmp_root / "wt-same"
        git(self.repo, "worktree", "add", str(wt_same), "feat/same")
        (wt_same / ".env").write_text("API=same\n", encoding="utf-8")
        (wt_same / "secrets").mkdir()
        (wt_same / "secrets" / "shared.key").write_text("SHARED\n", encoding="utf-8")
        (wt_same / "node_modules").mkdir()
        (wt_same / "node_modules" / "dep.js").write_text("x\n", encoding="utf-8")
        (wt_same / ".DS_Store").write_text("noise\n", encoding="utf-8")
        for p in (wt_same / ".env", wt_same / "secrets" / "shared.key"):
            backdate_path(p, 3600)
        backdate_worktree_admin(wt_same, 3600)

        # Create merged branch feat/diff with modified .env + nested unique ignored file
        git(self.repo, "checkout", "-b", "feat/diff")
        commit_file(self.repo, "diff.txt", "diff\n", "feat: diff")
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "feat/diff", "-m", "merge feat/diff")
        backdate_branch_reflog(self.repo, "feat/diff", 3600)

        wt_diff = self.tmp_root / "wt-diff"
        git(self.repo, "worktree", "add", str(wt_diff), "feat/diff")
        (wt_diff / ".env").write_text("API=DIFFERENT\n", encoding="utf-8")
        (wt_diff / "secrets").mkdir()
        (wt_diff / "secrets" / "unique.key").write_text("UNIQUE-SECRET\n", encoding="utf-8")
        for p in (wt_diff / ".env", wt_diff / "secrets" / "unique.key"):
            backdate_path(p, 3600)
        backdate_worktree_admin(wt_diff, 3600)

        res = self.scan()
        it_same = self.find_item(res, "worktree", "wt-same")
        it_diff = self.find_item(res, "worktree", "wt-diff")
        b_diff = self.find_item(res, "branch", "feat/diff")

        self.assertEqual(it_same["zone"], "green")
        self.assertEqual(sorted(it_same["details"]["identical_ignored_paths"]), [".env", "secrets/shared.key"])
        self.assertEqual(it_same["details"]["unique_ignored_paths"], [])

        self.assertEqual(it_diff["zone"], "yellow")
        self.assertEqual(sorted(it_diff["details"]["unique_ignored_paths"]), [".env", "secrets/unique.key"])
        # Branch mounted in yellow worktree must also be yellow so "clean all green" never fails!
        self.assertEqual(b_diff["zone"], "yellow")
        self.assertIn("mounted_in_yellow_worktree", b_diff["reasons"])

        # Clean wt-same (green): no files sent to fallback trash; main .env untouched.
        cres_same = self.clean(res["snapshot_path"], [it_same["id"]])
        self.assertEqual(cres_same["summary"]["cleaned"], 1)
        self.assertFalse(wt_same.exists())
        self.assertEqual(cres_same["recovery"]["trashed_files"], [])
        self.assertEqual((self.repo / ".env").read_text(encoding="utf-8"), "API=same\n")

        # Clean wt-diff + feat/diff: both unique ignored files preserved in fallback dir before worktree removal.
        cres_diff = self.clean(res["snapshot_path"], [it_diff["id"], b_diff["id"]])
        self.assertEqual(cres_diff["summary"]["cleaned"], 2)
        self.assertFalse(wt_diff.exists())
        trashed = {os.path.basename(r["original"]): pathlib.Path(r["destination"]) for r in cres_diff["recovery"]["trashed_files"]}
        self.assertIn(".env", trashed)
        self.assertIn("unique.key", trashed)
        self.assertEqual(trashed[".env"].read_text(encoding="utf-8"), "API=DIFFERENT\n")
        self.assertEqual(trashed["unique.key"].read_text(encoding="utf-8"), "UNIQUE-SECRET\n")

    def test_dirty_worktree_backup_stash_survives_simultaneous_stash_drop(self) -> None:
        # 1. Create an idle green stash (exact blob match with main)
        (self.repo / "app.py").write_text("print('v2')\n", encoding="utf-8")
        ts = f"{int(time.time() - 3600)} +0000"
        git(self.repo, "stash", "push", "-m", "old-green-stash", env_extra={"GIT_AUTHOR_DATE": ts, "GIT_COMMITTER_DATE": ts})
        commit_file(self.repo, "app.py", "print('v2')\n", "feat: v2")
        backdate_branch_reflog(self.repo, "main", 3600)

        # 2. Create a dirty worktree (yellow)
        wt_dirty = self.tmp_root / "wt-dirty"
        git(self.repo, "worktree", "add", "-b", "feat/dirty", str(wt_dirty), "main")
        (wt_dirty / "app.py").write_text("print('dirty-edit')\n", encoding="utf-8")
        (wt_dirty / "wip.txt").write_text("untracked-wip\n", encoding="utf-8")
        backdate_path(wt_dirty / "app.py", 3600)
        backdate_path(wt_dirty / "wip.txt", 3600)
        backdate_branch_reflog(self.repo, "feat/dirty", 3600)
        backdate_worktree_admin(wt_dirty, 3600)

        res = self.scan()
        it_stash = self.find_item(res, "stash", "stash@{0}")
        it_wt = self.find_item(res, "worktree", "wt-dirty")
        self.assertEqual(it_stash["zone"], "green")
        self.assertEqual(it_wt["zone"], "yellow")

        # Clean BOTH dirty worktree AND old green stash in one run:
        # Phase 1 pushes backup stash at stash@{0}, shifting old stash to stash@{1}.
        # Phase 3 must drop ONLY old stash by OID and preserve backup stash!
        cres = self.clean(res["snapshot_path"], [it_wt["id"], it_stash["id"]])
        self.assertEqual(cres["summary"]["cleaned"], 2)
        self.assertEqual(cres["summary"]["failed"], 0)
        self.assertFalse(wt_dirty.exists())
        self.assertEqual(len(cres["recovery"]["worktree_backup_stashes"]), 1)
        backup_oid = cres["recovery"]["worktree_backup_stashes"][0]["oid"]

        remaining = git(self.repo, "stash", "list", "--format=%H %gs").stdout.splitlines()
        self.assertEqual(len(remaining), 1)
        self.assertTrue(remaining[0].startswith(backup_oid))
        self.assertIn("repo-clean backup:", remaining[0])

    def test_branch_classification_untouched_hot_cherry_and_recovery(self) -> None:
        # 1. Untouched branch (tip == main, created in past) -> yellow
        git(self.repo, "branch", "feat/fresh-parallel", "main")
        backdate_branch_reflog(self.repo, "feat/fresh-parallel", 3600)

        # 2. Hot merged branch (just committed now) -> yellow
        git(self.repo, "checkout", "-b", "feat/hot-merged")
        commit_file(self.repo, "hot.txt", "hot\n", "feat: hot", seconds_ago=5)
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "feat/hot-merged", "-m", "merge hot", env_extra={"GIT_AUTHOR_DATE": f"{int(time.time() - 5)} +0000", "GIT_COMMITTER_DATE": f"{int(time.time() - 5)} +0000"})

        # 3. Cherry-equivalent idle branch -> green
        git(self.repo, "checkout", "-b", "feat/cherry")
        cherry_sha = commit_file(self.repo, "cherry.txt", "cherry\n", "feat: cherry", seconds_ago=3600)
        backdate_branch_reflog(self.repo, "feat/cherry", 3600)
        git(self.repo, "checkout", "main")
        git(self.repo, "cherry-pick", cherry_sha)
        backdate_branch_reflog(self.repo, "main", 3600)

        # 4. Unmerged idle branch -> yellow with preview
        git(self.repo, "checkout", "-b", "feat/wip")
        commit_file(self.repo, "wip_feature.py", "x = 1\n", "feat: wip logic", seconds_ago=3600)
        backdate_branch_reflog(self.repo, "feat/wip", 3600)
        git(self.repo, "checkout", "main")

        res = self.scan()
        it_fresh = self.find_item(res, "branch", "feat/fresh-parallel")
        it_hot = self.find_item(res, "branch", "feat/hot-merged")
        it_cherry = self.find_item(res, "branch", "feat/cherry")
        it_wip = self.find_item(res, "branch", "feat/wip")

        self.assertEqual(it_fresh["zone"], "yellow")
        self.assertIn("untouched_branch", it_fresh["reasons"])

        self.assertEqual(it_hot["zone"], "yellow")
        self.assertIn("hot_or_unreadable_signal", it_hot["reasons"])

        self.assertEqual(it_cherry["zone"], "green")
        self.assertIn("patch_equivalent_cherry", it_cherry["reasons"])

        self.assertEqual(it_wip["zone"], "yellow")
        self.assertTrue(it_wip["preview"]["commits_ahead"])
        self.assertIn("wip_feature.py", it_wip["preview"]["diff_stat"])

        # Clean cherry branch and verify recovery command restores it.
        cres = self.clean(res["snapshot_path"], [it_cherry["id"]])
        self.assertEqual(cres["summary"]["cleaned"], 1)
        self.assertEqual(git(self.repo, "branch", "--list", "feat/cherry").stdout.strip(), "")
        rec_cmd = cres["recovery"]["branches"][0].split()
        git(self.repo, *rec_cmd[1:])
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/feat/cherry").stdout.strip(), cherry_sha)

    def test_stash_strict_blob_match_untracked_and_parallel_index_shift(self) -> None:
        old_env = {"GIT_AUTHOR_DATE": f"{int(time.time() - 3600)} +0000", "GIT_COMMITTER_DATE": f"{int(time.time() - 3600)} +0000"}

        # Stash A: tracked + untracked file both later committed identically -> green
        (self.repo / "app.py").write_text("print('exact')\n", encoding="utf-8")
        (self.repo / "extra.txt").write_text("extra-same\n", encoding="utf-8")
        git(self.repo, "stash", "push", "--include-untracked", "-m", "stash-match", env_extra=old_env)
        commit_file(self.repo, "app.py", "print('exact')\n", "feat: exact")
        commit_file(self.repo, "extra.txt", "extra-same\n", "feat: extra")

        # Stash B: tracked matches main, BUT untracked file differs -> MUST be yellow!
        (self.repo / "app.py").write_text("print('exact')\n", encoding="utf-8")
        (self.repo / "extra2.txt").write_text("only-in-stash\n", encoding="utf-8")
        git(self.repo, "stash", "push", "--include-untracked", "-m", "stash-untracked-unique", env_extra=old_env)

        res = self.scan()
        stashes = {it["details"]["subject"]: it for it in res["items"] if it["category"] == "stash"}
        it_match = next(v for k, v in stashes.items() if "stash-match" in k)
        it_unique = next(v for k, v in stashes.items() if "stash-untracked-unique" in k)

        self.assertEqual(it_match["zone"], "green")
        self.assertEqual(it_unique["zone"], "yellow")
        self.assertIn("extra2.txt", it_unique["preview"]["untracked_files"])

        # Simulate a parallel session pushing a brand-new stash AFTER scan (shifts indices by +1!)
        (self.repo / "app.py").write_text("print('brand-new-parallel-work')\n", encoding="utf-8")
        git(self.repo, "stash", "push", "-m", "brand-new-parallel-stash")
        new_oid = git(self.repo, "rev-parse", "stash@{0}").stdout.strip()

        cres = self.clean(res["snapshot_path"], [it_match["id"]])
        self.assertEqual(cres["summary"]["cleaned"], 1)
        remaining_oids = git(self.repo, "stash", "list", "--format=%H").stdout.splitlines()
        self.assertIn(new_oid, remaining_oids)
        self.assertIn(it_unique["details"]["oid"], remaining_oids)
        self.assertNotIn(it_match["details"]["oid"], remaining_oids)

    def test_swp_temp_ai_scratch_and_registered_claude_worktree_dedup(self) -> None:
        # Idle temp files -> green
        for fn in ("conflict.orig", "draft.tmp", "old.bak"):
            p = self.repo / fn
            p.write_text("temp\n", encoding="utf-8")
            backdate_path(p, 3600)

        # Idle .swp -> MUST be yellow
        swp = self.repo / ".app.py.swp"
        swp.write_text("vim-swap\n", encoding="utf-8")
        backdate_path(swp, 3600)

        # AI scratch files (including gitignored .claude/plans/ and CJK name)
        (self.repo / ".claude" / "plans").mkdir(parents=True, exist_ok=True)
        p_claude = self.repo / ".claude" / "plans" / "auth.md"
        p_claude.write_text("# Plan\n" + "\n".join(f"line {i}" for i in range(80)), encoding="utf-8")
        backdate_path(p_claude, 3600)

        p_cjk = self.repo / "认证排查.md"
        p_cjk.write_text("排查记录\n", encoding="utf-8")
        backdate_path(p_cjk, 3600)

        # Registered git worktree inside .claude/worktrees/ vs unregistered orphan dir
        reg_wt = self.repo / ".claude" / "worktrees" / "active-sub"
        reg_wt.parent.mkdir(parents=True, exist_ok=True)
        git(self.repo, "worktree", "add", "-b", "feat/sub", str(reg_wt), "main")
        backdate_branch_reflog(self.repo, "feat/sub", 3600)
        backdate_worktree_admin(reg_wt, 3600)

        orphan_dir = self.repo / ".claude" / "worktrees" / "orphan-leftover"
        orphan_dir.mkdir(parents=True)
        (orphan_dir / "note.txt").write_text("orphan\n", encoding="utf-8")
        backdate_path(orphan_dir / "note.txt", 3600)
        backdate_path(orphan_dir, 3600)

        res = self.scan()
        it_orig = self.find_item(res, "temp_file", "conflict.orig")
        it_swp = self.find_item(res, "temp_file", ".app.py.swp")
        it_claude_plan = self.find_item(res, "scratch_file", ".claude/plans/auth.md")
        it_cjk = self.find_item(res, "scratch_file", "认证排查.md")
        it_orphan = self.find_item(res, "scratch_file", ".claude/worktrees/orphan-leftover")
        it_reg_wt = self.find_item(res, "worktree", "active-sub")

        self.assertEqual(it_orig["zone"], "green")
        self.assertEqual(it_swp["zone"], "yellow")
        self.assertIn("editor_swap_file", it_swp["reasons"])

        self.assertEqual(it_claude_plan["zone"], "yellow")
        self.assertTrue(it_claude_plan["preview"]["truncated"])
        self.assertLessEqual(len(it_claude_plan["preview"]["text"].splitlines()), 50)
        self.assertEqual(it_cjk["zone"], "yellow")
        self.assertIn("排查记录", it_cjk["preview"]["text"])
        self.assertEqual(it_orphan["zone"], "yellow")
        self.assertEqual(it_reg_wt["category"], "worktree")

        # Registered worktree must NEVER appear as a scratch_file!
        scratch_names = [it["name"] for it in res["items"] if it["category"] == "scratch_file"]
        self.assertFalse(any("active-sub" in n for n in scratch_names))

        # Clean green temp file -> moves to fallback dir (never permanent rm!)
        cres = self.clean(res["snapshot_path"], [it_orig["id"], it_orphan["id"]])
        self.assertEqual(cres["summary"]["cleaned"], 2)
        self.assertFalse((self.repo / "conflict.orig").exists())
        self.assertFalse(orphan_dir.exists())
        self.assertEqual(len(cres["recovery"]["trashed_files"]), 2)
        for rec in cres["recovery"]["trashed_files"]:
            self.assertEqual(rec["method"], "fallback_dir")
            self.assertTrue(pathlib.Path(rec["destination"]).exists())

    def test_toctou_drift_skips_mutated_worktree_branch_and_file(self) -> None:
        (self.repo / ".env").write_text("SAME=1\n", encoding="utf-8")

        # 1. Green worktree with identical .env
        git(self.repo, "checkout", "-b", "feat/drifted-wt")
        commit_file(self.repo, "d1.txt", "d1\n", "feat: d1")
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "feat/drifted-wt", "-m", "merge d1")
        backdate_branch_reflog(self.repo, "feat/drifted-wt", 3600)
        wt1 = self.tmp_root / "wt-drift-env"
        git(self.repo, "worktree", "add", str(wt1), "feat/drifted-wt")
        (wt1 / ".env").write_text("SAME=1\n", encoding="utf-8")
        backdate_path(wt1 / ".env", 3600)
        backdate_worktree_admin(wt1, 3600)

        # 2. Already-dirty worktree whose dirty file is edited in-place between scan and clean
        wt2 = self.tmp_root / "wt-drift-dirty"
        git(self.repo, "worktree", "add", "-b", "feat/dirty-drift", str(wt2), "main")
        (wt2 / "app.py").write_text("print('before')\n", encoding="utf-8")
        backdate_path(wt2 / "app.py", 3600)
        backdate_branch_reflog(self.repo, "feat/dirty-drift", 3600)
        backdate_worktree_admin(wt2, 3600)

        # 3. Merged branch that gets a new commit after scan
        git(self.repo, "checkout", "-b", "feat/branch-drift")
        commit_file(self.repo, "b1.txt", "b1\n", "feat: b1")
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "feat/branch-drift", "-m", "merge b1")
        backdate_branch_reflog(self.repo, "feat/branch-drift", 3600)

        # 4. Scratch file modified after scan
        p_plan = self.repo / "PLAN-drift.md"
        p_plan.write_text("v1\n", encoding="utf-8")
        backdate_path(p_plan, 3600)

        res = self.scan()
        it_wt1 = self.find_item(res, "worktree", "wt-drift-env")
        it_wt2 = self.find_item(res, "worktree", "wt-drift-dirty")
        it_b = self.find_item(res, "branch", "feat/branch-drift")
        it_f = self.find_item(res, "scratch_file", "PLAN-drift.md")

        # Mutate all 4 items AFTER scan!
        (wt1 / ".env").write_text("EDITED_AFTER_SCAN=999\n", encoding="utf-8")
        (wt2 / "app.py").write_text("print('edited-in-place-after-scan')\n", encoding="utf-8")
        git(self.repo, "checkout", "feat/branch-drift")
        commit_file(self.repo, "b2.txt", "new commit\n", "feat: after scan", seconds_ago=0)
        git(self.repo, "checkout", "main")
        p_plan.write_text("v2 updated!\n", encoding="utf-8")

        cres = self.clean(res["snapshot_path"], [it_wt1["id"], it_wt2["id"], it_b["id"], it_f["id"]])
        self.assertEqual(cres["summary"]["cleaned"], 0)
        self.assertEqual(cres["summary"]["skipped"], 4)
        for sk in cres["skipped"]:
            self.assertIn("drifted", sk["reason"])
        self.assertTrue(wt1.exists())
        self.assertTrue(wt2.exists())
        self.assertTrue(p_plan.exists())

    def test_scope_git_dry_run_and_prunable_worktree(self) -> None:
        # Add a scratch file and a prunable worktree
        p_tmp = self.repo / "leftover.tmp"
        p_tmp.write_text("tmp\n", encoding="utf-8")
        backdate_path(p_tmp, 3600)

        prunable_wt = self.tmp_root / "wt-prunable"
        git(self.repo, "worktree", "add", "--detach", str(prunable_wt), "main")
        backdate_worktree_admin(prunable_wt, 3600)
        shutil.rmtree(prunable_wt)

        # --scope git excludes temp/scratch files and stashes
        res_git = self.scan(scope="git", name="snap-git.json")
        cats = {it["category"] for it in res_git["items"]}
        self.assertEqual(cats, {"worktree"})
        it_prunable = self.find_item(res_git, "worktree", "wt-prunable")
        self.assertEqual(it_prunable["zone"], "green")

        # --dry-run mutates nothing
        dry = self.clean(res_git["snapshot_path"], [it_prunable["id"]], dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(dry["summary"]["cleaned"], 1)
        self.assertIn("wt-prunable", git(self.repo, "worktree", "list").stdout)

        # Real clean prunes it
        real = self.clean(res_git["snapshot_path"], [it_prunable["id"]], dry_run=False)
        self.assertEqual(real["summary"]["cleaned"], 1)
        self.assertNotIn("wt-prunable", git(self.repo, "worktree", "list").stdout)

    def test_invoked_from_linked_worktree_and_multi_stash_descending_drop(self) -> None:
        # Active linked worktree on feat/active
        active_wt = self.tmp_root / "wt-active"
        git(self.repo, "worktree", "add", "-b", "feat/active", str(active_wt), "main")
        (active_wt / ".env.local").write_text("LOCAL=from-active\n", encoding="utf-8")
        backdate_branch_reflog(self.repo, "feat/active", 3600)
        backdate_worktree_admin(active_wt, 3600)

        # Third merged worktree copying .env.local from active_wt -> green
        git(self.repo, "checkout", "-b", "feat/third")
        commit_file(self.repo, "third.txt", "3\n", "feat: third")
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "feat/third", "-m", "merge third")
        backdate_branch_reflog(self.repo, "feat/third", 3600)
        third_wt = self.tmp_root / "wt-third"
        git(self.repo, "worktree", "add", str(third_wt), "feat/third")
        (third_wt / ".env.local").write_text("LOCAL=from-active\n", encoding="utf-8")
        backdate_path(third_wt / ".env.local", 3600)
        backdate_worktree_admin(third_wt, 3600)

        # Create 4 stashes, drop #1 and #3 simultaneously -> #0 and #2 must survive
        old_env = {"GIT_AUTHOR_DATE": f"{int(time.time() - 3600)} +0000", "GIT_COMMITTER_DATE": f"{int(time.time() - 3600)} +0000"}
        oids = []
        for idx in range(4):
            (self.repo / "app.py").write_text(f"print('s{idx}')\n", encoding="utf-8")
            git(self.repo, "stash", "push", "-m", f"s-{idx}", env_extra=old_env)
            oids.append(git(self.repo, "rev-parse", "stash@{0}").stdout.strip())
        # stash@{0}=s-3, stash@{1}=s-2, stash@{2}=s-1, stash@{3}=s-0

        res = self.scan(repo=active_wt, name="snap-linked.json")
        # Both primary (demo-repo/main) and active (wt-active/feat/active) must be protected!
        names = {(it["category"], it["name"]) for it in res["items"]}
        self.assertNotIn(("worktree", "demo-repo"), names)
        self.assertNotIn(("worktree", "wt-active"), names)
        self.assertNotIn(("branch", "main"), names)
        self.assertNotIn(("branch", "feat/active"), names)

        it_third = self.find_item(res, "worktree", "wt-third")
        self.assertEqual(it_third["zone"], "green")

        st_items = {it["details"]["oid"]: it for it in res["items"] if it["category"] == "stash"}
        # Drop s-2 (stash@{1}) and s-0 (stash@{3}), keeping s-3 (stash@{0}) and s-1 (stash@{2})
        cres = self.clean(res["snapshot_path"], [st_items[oids[2]]["id"], st_items[oids[0]]["id"]])
        self.assertEqual(cres["summary"]["cleaned"], 2)
        remaining = set(git(self.repo, "stash", "list", "--format=%H").stdout.splitlines())
        self.assertEqual(remaining, {oids[3], oids[1]})

    def test_scratch_preview_cap_orphan_dir_drift_and_invalid_ids(self) -> None:
        # 12 scratch docs -> only 10 get preview text, 2 get preview_omitted=True
        for i in range(12):
            p = self.repo / f"PLAN-{i:02d}.md"
            p.write_text(f"# Plan {i}\n", encoding="utf-8")
            backdate_path(p, 3600 + i * 10)

        orphan = self.repo / ".worktrees" / "abandoned"
        orphan.mkdir(parents=True)
        (orphan / "inner.txt").write_text("abc\n", encoding="utf-8")
        backdate_path(orphan / "inner.txt", 3600)
        backdate_path(orphan, 3600)

        res = self.scan(name="snap-cap.json")
        plans = [it for it in res["items"] if it["category"] == "scratch_file" and it["name"].startswith("PLAN-")]
        self.assertEqual(len(plans), 12)
        # Note: orphan dir is also a scratch_file (13 total), so 10 have previews and 3 have preview_omitted.
        all_scratch = [it for it in res["items"] if it["category"] == "scratch_file"]
        omitted = [it for it in all_scratch if it["preview"].get("preview_omitted")]
        self.assertEqual(len(omitted), 3)

        # In-place same-size edit inside orphan dir must trigger TOCTOU drift!
        it_orphan = self.find_item(res, "scratch_file", ".worktrees/abandoned")
        (orphan / "inner.txt").write_text("xyz\n", encoding="utf-8")
        cres = self.clean(res["snapshot_path"], [it_orphan["id"]])
        self.assertEqual(cres["summary"]["cleaned"], 0)
        self.assertEqual(cres["summary"]["skipped"], 1)
        self.assertIn("drifted", cres["skipped"][0]["reason"])
        self.assertTrue(orphan.exists())

        # Invalid ID must fail cleanly with rc=1
        err = self.clean(res["snapshot_path"], [99999], expect_rc=1)
        self.assertIn("error", err)


if __name__ == "__main__":
    unittest.main()
