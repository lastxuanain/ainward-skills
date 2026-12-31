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
CODE_SYNC_SCRIPT_PATH = REPO_ROOT / "skills" / "code-sync" / "scripts" / "code_sync.py"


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
        git(self.repo, "config", "user.name", "Tester")
        git(self.repo, "config", "user.email", "tester@example.com")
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
        # Unignore `.claude/` in this test so untracked files under `.claude/{skills,agents,commands,rules}/`
        # actually reach `scan()` and are proven to be shielded by `PERSISTENT_AI_CONFIG_PREFIXES`.
        commit_file(
            self.repo,
            ".gitignore",
            ".DS_Store\n.env\n.env.*\nnode_modules/\nsecrets/\n",
            "chore: unignore .claude for protection-floor test",
        )
        backdate_branch_reflog(self.repo, "main", 7200)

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

        # Protected persistent files, env, caches, general docs.
        # Every persistent AI config prefix uses a scratch-triggering basename (PLAN/REVIEW/ANALYSIS)
        # so removing any prefix from PERSISTENT_AI_CONFIG_PREFIXES causes an immediate test failure.
        protected_files = [
            ".env",
            ".env.local",
            "CLAUDE.md",
            "AGENTS.md",
            "GEMINI.md",
            ".cursorrules",
            ".windsurfrules",
            ".cursor/rules/REVIEW-style.md",
            ".cursor/skills/ui/REVIEW.md",
            ".cursor/agents/PLAN-auditor.md",
            ".cursor/commands/ANALYSIS.md",
            ".claude/settings.local.json",
            ".claude/skills/my-skill/PLAN.md",
            ".claude/agents/REVIEW-helper.md",
            ".claude/commands/PLAN-release.md",
            ".claude/rules/REVIEW.md",
            ".codex/skills/flow/PLAN.md",
            ".codex/agents/REVIEW-bot.toml",
            ".opencode/skills/audit/REVIEW.md",
            ".opencode/agents/PLAN-agent.md",
            ".agents/rules/PLAN.md",
            ".agent/rules/PLAN.md",
            "_agents/skills/audit/REVIEW.md",
            "_agent/rules/ANALYSIS.md",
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

        # Defense-in-depth: even if snapshot JSON is tampered to include main or persistent AI configs, clean refuses.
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
            {
                "id": 93,
                "zone": "yellow",
                "category": "scratch_file",
                "name": ".claude/agents/REVIEW-helper.md",
                "path": str(self.repo / ".claude" / "agents" / "REVIEW-helper.md"),
                "size_bytes": 5,
                "fingerprint": {
                    "worktree_path": str(self.repo),
                    "relpath": ".claude/agents/REVIEW-helper.md",
                    "is_dir": False,
                    "mtime_ns": None,
                    "size_bytes": 5,
                    "sha256": None,
                },
            },
            {
                "id": 94,
                "zone": "yellow",
                "category": "scratch_file",
                "name": ".claude/commands/PLAN-release.md",
                "path": str(self.repo / ".claude" / "commands" / "PLAN-release.md"),
                "size_bytes": 5,
                "fingerprint": {
                    "worktree_path": str(self.repo),
                    "relpath": ".claude/commands/PLAN-release.md",
                    "is_dir": False,
                    "mtime_ns": None,
                    "size_bytes": 5,
                    "sha256": None,
                },
            },
            {
                "id": 95,
                "zone": "yellow",
                "category": "scratch_file",
                "name": ".claude/rules/REVIEW.md",
                "path": str(self.repo / ".claude" / "rules" / "REVIEW.md"),
                "size_bytes": 5,
                "fingerprint": {
                    "worktree_path": str(self.repo),
                    "relpath": ".claude/rules/REVIEW.md",
                    "is_dir": False,
                    "mtime_ns": None,
                    "size_bytes": 5,
                    "sha256": None,
                },
            },
        ]
        snap_path.write_text(json.dumps(tampered), encoding="utf-8")
        cres = self.clean(str(snap_path), [91, 92, 93, 94, 95])
        self.assertEqual(cres["summary"]["cleaned"], 0)
        self.assertEqual(cres["summary"]["skipped"], 5)
        self.assertTrue((self.repo / "CLAUDE.md").exists())
        self.assertTrue((self.repo / ".claude" / "agents" / "REVIEW-helper.md").exists())
        self.assertTrue((self.repo / ".claude" / "commands" / "PLAN-release.md").exists())
        self.assertTrue((self.repo / ".claude" / "rules" / "REVIEW.md").exists())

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

        # 3. Cherry-equivalent idle branch -> MUST be yellow (with preview) so Agent verifies semantics!
        git(self.repo, "checkout", "-b", "feat/cherry")
        cherry_sha = commit_file(self.repo, "cherry.txt", "cherry\n", "feat: cherry", seconds_ago=3600)
        backdate_branch_reflog(self.repo, "feat/cherry", 3600)
        git(self.repo, "checkout", "main")
        git(self.repo, "cherry-pick", cherry_sha)
        backdate_branch_reflog(self.repo, "main", 3600)

        # 3b. Clean idle worktree mounting another cherry-equivalent branch -> ALSO yellow!
        git(self.repo, "checkout", "-b", "feat/cherry-wt")
        cherry_wt_sha = commit_file(self.repo, "cherry_wt.txt", "cherry-wt\n", "feat: cherry wt", seconds_ago=3600)
        backdate_branch_reflog(self.repo, "feat/cherry-wt", 3600)
        git(self.repo, "checkout", "main")
        git(self.repo, "cherry-pick", cherry_wt_sha)
        backdate_branch_reflog(self.repo, "main", 3600)
        wt_cherry = self.tmp_root / "wt-cherry"
        git(self.repo, "worktree", "add", str(wt_cherry), "feat/cherry-wt")
        backdate_worktree_admin(wt_cherry, 3600)

        # 4. Unmerged idle branch -> yellow with preview
        git(self.repo, "checkout", "-b", "feat/wip")
        commit_file(self.repo, "wip_feature.py", "x = 1\n", "feat: wip logic", seconds_ago=3600)
        backdate_branch_reflog(self.repo, "feat/wip", 3600)
        git(self.repo, "checkout", "main")

        res = self.scan()
        it_fresh = self.find_item(res, "branch", "feat/fresh-parallel")
        it_hot = self.find_item(res, "branch", "feat/hot-merged")
        it_cherry = self.find_item(res, "branch", "feat/cherry")
        it_cherry_wt = self.find_item(res, "worktree", "wt-cherry")
        it_wip = self.find_item(res, "branch", "feat/wip")

        self.assertEqual(it_fresh["zone"], "yellow")
        self.assertIn("untouched_branch", it_fresh["reasons"])

        self.assertEqual(it_hot["zone"], "yellow")
        self.assertIn("hot_or_unreadable_signal", it_hot["reasons"])

        self.assertEqual(it_cherry["zone"], "yellow")
        self.assertTrue(it_cherry["details"]["cherry_equivalent"])
        self.assertIn("patch_equivalent_cherry", it_cherry["reasons"])
        self.assertIn("unmerged_commits", it_cherry["reasons"])
        self.assertTrue(it_cherry["preview"]["commits_ahead"])
        self.assertIn("cherry.txt", it_cherry["preview"]["diff_stat"])

        self.assertEqual(it_cherry_wt["zone"], "yellow")
        self.assertIn("patch_equivalent_cherry_branch", it_cherry_wt["reasons"])
        self.assertIn("unmerged_branch", it_cherry_wt["reasons"])

        self.assertEqual(it_wip["zone"], "yellow")
        self.assertTrue(it_wip["preview"]["commits_ahead"])
        self.assertIn("wip_feature.py", it_wip["preview"]["diff_stat"])

        # Explicitly confirmed clean of yellow cherry branch still deletes cleanly and recovery restores it.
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

    def test_detached_head_requires_surviving_reference_even_when_directory_missing(self) -> None:
        wt = self.tmp_root / "detached"
        git(self.repo, "worktree", "add", "--detach", str(wt), "main")
        oid = commit_file(wt, "only.txt", "valuable\n", "unpublished")
        admin = pathlib.Path(git(wt, "rev-parse", "--absolute-git-dir").stdout.strip())
        backdate_worktree_admin(wt)

        for missing in (False, True):
            with self.subTest(missing=missing):
                if missing:
                    wt.rename(self.tmp_root / "moved")
                scan = self.scan(scope="git")
                item = self.find_item(scan, "worktree", wt.name)
                self.assertEqual(item["zone"], "yellow")
                self.assertIn("unreferenced_head", item["details"]["remove_blockers"])
                self.assertEqual(item["preview"]["head_sha"], oid)
                result = self.clean(scan["snapshot_path"], [item["id"]])
                self.assertIn("unreferenced_head", result["skipped"][0]["reason"])
                self.assertTrue(admin.is_dir())
                self.assertEqual(git(admin, "show", "HEAD:only.txt").stdout, "valuable\n")

        # Losing the last tag changes safety without changing HEAD or the index.
        git(self.repo, "tag", "saved", oid)
        safe = self.scan(scope="git")
        item = self.find_item(safe, "worktree", wt.name)
        self.assertEqual(item["zone"], "green")
        git(self.repo, "tag", "-d", "saved")
        result = self.clean(safe["snapshot_path"], [item["id"]])
        self.assertIn("unreferenced_head", result["skipped"][0]["reason"])
        self.assertTrue(admin.is_dir())

        # A branch scheduled for deletion in the same batch cannot protect the commit.
        git(self.repo, "branch", "save/pending", oid)
        batch = self.scan(scope="git")
        worktree = self.find_item(batch, "worktree", wt.name)
        branch = self.find_item(batch, "branch", "save/pending")
        self.assertEqual(worktree["zone"], "green")
        result = self.clean(batch["snapshot_path"], [worktree["id"], branch["id"]], dry_run=True)
        self.assertIn("unreferenced_head", result["skipped"][0]["reason"])

        git(self.repo, "tag", "saved", oid)
        git(self.repo, "update-ref", "-d", "refs/heads/save/pending", oid)
        fresh = self.scan(scope="git")
        result = self.clean(fresh["snapshot_path"], [self.find_item(fresh, "worktree", wt.name)["id"]])
        self.assertEqual(result["cleaned"][0]["action"], "pruned")
        self.assertEqual(git(self.repo, "show", "saved:only.txt").stdout, "valuable\n")

    def test_prunable_rechecks_index_locks_and_admin_identity_before_removal(self) -> None:
        # Match the gitdir back-pointers even when all the checkouts have the same basename.
        for change in ("staged", "lock", "hot", "corrupt", "missing", "head", "legacy", "replaced"):
            with self.subTest(change=change):
                parent = self.tmp_root / change
                parent.mkdir()
                wt, moved = parent / "shared", parent / "moved"
                git(self.repo, "worktree", "add", "--detach", str(wt), "main")
                admin = pathlib.Path(git(wt, "rev-parse", "--absolute-git-dir").stdout.strip())
                backdate_worktree_admin(wt)
                wt.rename(moved)
                scan = self.scan(scope="git")
                item = next(i for i in scan["items"] if i["path"] == str(wt))
                self.assertEqual(item["zone"], "green")
                index = admin / "index"
                if change == "staged":
                    moved.rename(wt)
                    (wt / "app.py").write_text("staged only\n", encoding="utf-8")
                    git(wt, "add", "app.py")
                    backdate_worktree_admin(wt)
                    wt.rename(moved)
                elif change == "lock":
                    (admin / "index.lock").write_bytes(b"busy")
                elif change == "hot":
                    index.touch()
                elif change == "corrupt":
                    index.write_bytes(b"incomplete")
                    backdate_path(index)
                elif change == "missing":
                    index.rename(parent / "saved-index")
                elif change == "head":
                    git(admin, "update-ref", "--no-deref", "HEAD", "main~1")
                elif change == "replaced":
                    # Replacing a clean index with identical bytes is activity too.
                    shutil.copy2(index, parent / "replacement")
                    (parent / "replacement").replace(index)
                else:
                    item["fingerprint"].pop("admin_fingerprint", None)
                    pathlib.Path(scan["snapshot_path"]).write_text(json.dumps(scan), encoding="utf-8")

                for dry_run in (True, False):
                    result = self.clean(scan["snapshot_path"], [item["id"]], dry_run=dry_run)
                    self.assertEqual(result["summary"]["cleaned"], 0, result)
                    self.assertEqual(result["summary"]["skipped"], 1)
                    self.assertTrue(admin.is_dir())
                if change == "staged":
                    self.assertEqual(git(admin, "show", ":app.py").stdout, "staged only\n")
                if change == "lock":
                    self.assertEqual((admin / "index.lock").read_bytes(), b"busy")
                    again = self.scan(scope="git")
                    self.assertNotIn(str(wt), [i["path"] for i in again["items"]])
                    protected = again["summary"]["protected_in_progress_worktrees"]
                    self.assertIn(str(wt), [i["path"] for i in protected])
                if change in ("hot", "corrupt", "missing"):
                    again = self.scan(scope="git")
                    blocked = next(i for i in again["items"] if i["path"] == str(wt))
                    self.assertEqual(blocked["zone"], "yellow")
                    self.assertTrue(blocked["details"]["remove_blockers"])
                    self.assertEqual(self.clean(again["snapshot_path"], [blocked["id"]])["summary"]["skipped"], 1)

    def test_prunable_checkout_path_reused_by_unrelated_files(self) -> None:
        wt = self.tmp_root / "old-location"
        git(self.repo, "worktree", "add", "--detach", str(wt), "main")
        plan = wt / "docs" / "plans" / "PLAN-work.md"
        plan.parent.mkdir(parents=True)
        plan.write_text("draft\n", encoding="utf-8")
        before = self.scan(name="before-move.json")
        item = self.find_item(before, "scratch_file", plan.name)
        moved = self.repo / ".claude" / "worktrees" / "moved"
        moved.parent.mkdir(parents=True)
        wt.rename(moved)
        plan.parent.mkdir(parents=True)
        shutil.copy2(moved / plan.relative_to(wt), plan)
        after = self.scan()
        self.assertNotIn(str(plan), [it["path"] for it in after["items"]])
        self.assertNotIn(str(moved), [it["path"] for it in after["items"]])
        self.assertEqual(self.find_item(after, "worktree", wt.name)["zone"], "yellow")
        result = self.clean(before["snapshot_path"], [item["id"]])
        self.assertEqual(result["summary"]["skipped"], 1)
        self.assertEqual(plan.read_text(encoding="utf-8"), "draft\n")

    def test_missing_worktree_keeps_rebase_branch_protected(self) -> None:
        branch = "feat/rebase-offline"
        git(self.repo, "branch", branch, "main")
        wt = self.tmp_root / "paused-rebase"
        git(self.repo, "worktree", "add", "--detach", str(wt), "main")
        admin = pathlib.Path(git(wt, "rev-parse", "--absolute-git-dir").stdout.strip())
        backdate_worktree_admin(wt)
        wt.rename(self.tmp_root / "offline")
        before = self.scan(scope="git", name="before-lock.json")
        ids = [self.find_item(before, "worktree", wt.name)["id"], self.find_item(before, "branch", branch)["id"]]
        rebase = admin / "rebase-merge"
        rebase.mkdir()
        (rebase / "head-name").write_text(f"refs/heads/{branch}\n", encoding="utf-8")
        after = self.scan(scope="git")
        self.assertEqual(after["summary"]["total_candidates"], 0)
        self.assertEqual(after["summary"]["protected_in_progress_worktrees"][0]["operations"][0]["branch"], branch)
        result = self.clean(before["snapshot_path"], ids)
        self.assertEqual(result["summary"]["skipped"], 2)
        self.assertTrue(rebase.is_dir())
        git(self.repo, "rev-parse", "--verify", f"refs/heads/{branch}")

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

    def test_linked_worktree_deletes_merged_branch_and_base_reset_toctou(self) -> None:
        # 1. Create active linked worktree branched off main BEFORE feat/merged lands
        active_wt = self.tmp_root / "wt-lagging"
        git(self.repo, "worktree", "add", "-b", "feat/lagging", str(active_wt), "main")
        backdate_branch_reflog(self.repo, "feat/lagging", 3600)
        backdate_worktree_admin(active_wt, 3600)

        # 2. Merge feat/merged into main (main advances ahead of feat/lagging!)
        git(self.repo, "checkout", "-b", "feat/merged")
        commit_file(self.repo, "merged.txt", "ok\n", "feat: merged")
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "feat/merged", "-m", "merge feat/merged")
        backdate_branch_reflog(self.repo, "feat/merged", 3600)

        # 3. Merge feat/reset-guard into main too (we will reset main after scan)
        git(self.repo, "checkout", "-b", "feat/reset-guard")
        commit_file(self.repo, "reset_guard.txt", "guard\n", "feat: reset guard")
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "feat/reset-guard", "-m", "merge feat/reset-guard")
        backdate_branch_reflog(self.repo, "feat/reset-guard", 3600)
        backdate_branch_reflog(self.repo, "main", 3600)

        # Scan from lagging linked worktree (HEAD != main)
        res = self.scan(repo=active_wt, name="snap-lagging.json")
        it_merged = self.find_item(res, "branch", "feat/merged")
        it_guard = self.find_item(res, "branch", "feat/reset-guard")
        self.assertEqual(it_merged["zone"], "green")
        self.assertEqual(it_guard["zone"], "green")

        # Reset main back 1 commit so feat/reset-guard is no longer merged into live main,
        # while feat/merged STILL is merged into live main (even though not into active_wt HEAD!).
        git(self.repo, "reset", "--hard", "HEAD~1")

        cres = self.clean(res["snapshot_path"], [it_merged["id"], it_guard["id"]])
        self.assertEqual(cres["summary"]["cleaned"], 1)
        self.assertEqual(cres["summary"]["skipped"], 1)
        self.assertEqual(cres["summary"]["failed"], 0)
        self.assertEqual(git(self.repo, "branch", "--list", "feat/merged").stdout.strip(), "")
        self.assertNotEqual(git(self.repo, "branch", "--list", "feat/reset-guard").stdout.strip(), "")
        self.assertIn("drifted", cres["skipped"][0]["reason"])

    def test_stash_index_only_staged_changes_not_empty_green(self) -> None:
        old_env = {"GIT_AUTHOR_DATE": f"{int(time.time() - 3600)} +0000", "GIT_COMMITTER_DATE": f"{int(time.time() - 3600)} +0000"}

        # Stash 1: staged-only edit where working tree matches HEAD (stash^2 differs from stash^1!)
        (self.repo / "app.py").write_text("print('staged-only-secret')\n", encoding="utf-8")
        git(self.repo, "add", "app.py")
        (self.repo / "app.py").write_text("print('v1')\n", encoding="utf-8")
        git(self.repo, "stash", "push", "-m", "staged-only-stash", env_extra=old_env)

        # Stash 2: normal staged + working tree change later committed identically -> still green
        (self.repo / "app.py").write_text("print('both-match')\n", encoding="utf-8")
        git(self.repo, "add", "app.py")
        git(self.repo, "stash", "push", "-m", "staged-and-wt-match", env_extra=old_env)
        commit_file(self.repo, "app.py", "print('both-match')\n", "feat: both match")

        res = self.scan(name="snap-stash-idx.json")
        stashes = {it["details"]["subject"]: it for it in res["items"] if it["category"] == "stash"}
        it_staged_only = next(v for k, v in stashes.items() if "staged-only-stash" in k)
        it_both_match = next(v for k, v in stashes.items() if "staged-and-wt-match" in k)

        self.assertEqual(it_staged_only["zone"], "yellow")
        self.assertNotIn("empty_stash", it_staged_only["reasons"])
        self.assertIn("app.py", it_staged_only["preview"].get("staged_diff_stat", ""))
        self.assertEqual(it_both_match["zone"], "green")

    def test_worktree_submodule_refused_and_remove_failure_rolls_back(self) -> None:
        # 1. Worktree with initialized submodule must be yellow and refused before mutating
        sub = self.tmp_root / "subrepo"
        sub.mkdir()
        git(sub, "init", "-b", "main")
        commit_file(sub, "sub.txt", "sub\n", "init sub")

        git(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", str(sub), "deps/sub")
        git(self.repo, "commit", "-m", "add submodule")

        wt_sub = self.tmp_root / "wt-sub"
        git(self.repo, "worktree", "add", "-b", "feat/sub", str(wt_sub), "main")
        git(wt_sub, "-c", "protocol.file.allow=always", "submodule", "update", "--init")
        (wt_sub / "app.py").write_text("print('sub-dirty')\n", encoding="utf-8")
        (wt_sub / ".env").write_text("SUB_SECRET=1\n", encoding="utf-8")
        backdate_path(wt_sub / "app.py", 3600)
        backdate_path(wt_sub / ".env", 3600)
        backdate_branch_reflog(self.repo, "feat/sub", 3600)
        backdate_worktree_admin(wt_sub, 3600)

        # 2. Dirty worktree with untracked nested git repo (triggers git worktree remove failure
        #    at 1c, testing rollback of backup stash and intact original .env!)
        wt_nested = self.tmp_root / "wt-nested"
        git(self.repo, "worktree", "add", "-b", "feat/nested", str(wt_nested), "main")
        nested = wt_nested / "nested-repo"
        nested.mkdir()
        git(nested, "init", "-b", "main")
        commit_file(nested, "n.txt", "nested\n", "init nested")
        (wt_nested / "app.py").write_text("print('nested-dirty')\n", encoding="utf-8")
        (wt_nested / ".env").write_text("NESTED_SECRET=1\n", encoding="utf-8")
        backdate_path(wt_nested / "app.py", 3600)
        backdate_path(wt_nested / ".env", 3600)
        backdate_branch_reflog(self.repo, "feat/nested", 3600)
        backdate_worktree_admin(wt_nested, 3600)

        res = self.scan(name="snap-sub.json")
        it_sub = self.find_item(res, "worktree", "wt-sub")
        it_nested = self.find_item(res, "worktree", "wt-nested")
        self.assertEqual(it_sub["zone"], "yellow")
        self.assertIn("contains_submodules", it_sub["reasons"])

        cres_sub = self.clean(res["snapshot_path"], [it_sub["id"]])
        self.assertEqual(cres_sub["summary"]["skipped"], 1)
        self.assertEqual(cres_sub["summary"]["failed"], 0)
        self.assertTrue((wt_sub / ".env").exists())
        self.assertEqual((wt_sub / "app.py").read_text(encoding="utf-8"), "print('sub-dirty')\n")
        self.assertEqual(git(self.repo, "stash", "list").stdout.strip(), "")

        cres_nested = self.clean(res["snapshot_path"], [it_nested["id"]], expect_rc=2)
        self.assertEqual(cres_nested["summary"]["failed"], 1)
        self.assertTrue(wt_nested.exists())
        self.assertTrue((wt_nested / ".env").exists())
        self.assertEqual((wt_nested / ".env").read_text(encoding="utf-8"), "NESTED_SECRET=1\n")
        self.assertEqual((wt_nested / "app.py").read_text(encoding="utf-8"), "print('nested-dirty')\n")
        self.assertEqual(git(self.repo, "stash", "list").stdout.strip(), "")
        self.assertEqual(cres_nested["recovery"]["trashed_files"], [])
        # Rollback must also discard newly written durable backup copies in fallback_dir
        self.assertFalse(any(self.fallback_dir.rglob(".env")) if self.fallback_dir.exists() else False)

    def test_snapshot_permissions_0600_stale_pruning_and_parent_symlink_escape(self) -> None:
        import stat as stat_mod

        custom_tmp = self.tmp_root / "isolated-tmp"
        custom_tmp.mkdir()
        env = os.environ.copy()
        env["TMPDIR"] = str(custom_tmp)

        # Create scratch file under docs/plans/
        plans_dir = self.repo / "docs" / "plans"
        plans_dir.mkdir(parents=True)
        plan_file = plans_dir / "PLAN-secret.md"
        plan_file.write_text("# Top Secret Plan\n", encoding="utf-8")
        backdate_path(plan_file, 3600)

        p1 = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "scan", "--repo", str(self.repo)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            check=True,
        )
        scan1 = json.loads(p1.stdout)
        snap1 = pathlib.Path(scan1["snapshot_path"])
        self.assertEqual(stat_mod.S_IMODE(os.stat(snap1).st_mode), 0o600)

        # Plant one stale (>24h) and one fresh (<24h) snapshot for same repo_hash
        prefix = snap1.name.rsplit("-", 3)[0]
        stale_snap = custom_tmp / f"{prefix}-20200101-000000-1.json"
        fresh_snap = custom_tmp / f"{prefix}-20990101-000000-2.json"
        stale_snap.write_text("{}", encoding="utf-8")
        fresh_snap.write_text("{}", encoding="utf-8")
        backdate_path(stale_snap, 48 * 3600)
        backdate_path(fresh_snap, 300)

        subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "scan", "--repo", str(self.repo)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            check=True,
        )
        self.assertFalse(stale_snap.exists())
        self.assertTrue(fresh_snap.exists())

        # Swap parent dir docs/plans to a symlink pointing outside the worktree (preserving file stat/content)
        outside = self.tmp_root / "outside-target"
        outside.mkdir()
        outside_plan = outside / "PLAN-secret.md"
        shutil.copy2(plan_file, outside_plan)
        shutil.rmtree(plans_dir)
        os.symlink(str(outside), str(plans_dir))

        it_plan = self.find_item(scan1, "scratch_file", "docs/plans/PLAN-secret.md")
        cres = self.clean(str(snap1), [it_plan["id"]])
        self.assertEqual(cres["summary"]["cleaned"], 0)
        self.assertEqual(cres["summary"]["skipped"], 1)
        self.assertIn("escapes worktree via symlink", cres["skipped"][0]["reason"])
        self.assertTrue(outside_plan.exists())

    def test_code_sync_marked_temp_worktree_interop_and_toctou_defense(self) -> None:
        # Prepare a repo where primary is on feat/work, main & develop are unmounted protected branches.
        git(self.repo, "branch", "develop")
        backdate_branch_reflog(self.repo, "develop", 7200)
        git(self.repo, "checkout", "-b", "feat/work")
        commit_file(self.repo, "work.py", "w = 1\n", "feat: work")
        backdate_branch_reflog(self.repo, "feat/work", 7200)
        main_sha_before = git(self.repo, "rev-parse", "refs/heads/main").stdout.strip()

        # 1. Create a real code-sync temp worktree for protected `main` via code_sync.py prepare
        cs_proc = subprocess.run(
            [sys.executable, str(CODE_SYNC_SCRIPT_PATH), "prepare", "--repo", str(self.repo), "--target", "main"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        cs_prep = json.loads(cs_proc.stdout)
        sync_wt = pathlib.Path(cs_prep["landing_path"])
        self.assertTrue(cs_prep["created_temp_worktree"])
        self.assertTrue(cs_prep["sync_marker_present"])
        self.assertEqual(sync_wt.name, "demo-repo-sync-main")

        # Also create an UNMARKED legacy sibling worktree mounting protected `develop`
        legacy_wt = self.tmp_root / "demo-repo-sync-develop"
        git(self.repo, "worktree", "add", str(legacy_wt), "develop")
        backdate_worktree_admin(legacy_wt, 3600)

        # 2. Freshly created (hot) code-sync worktree stays yellow with stale_code_sync_worktree (not protected_branch_mounted)
        scan_hot = self.scan(name="snap-cs-hot.json")
        it_hot = self.find_item(scan_hot, "worktree", "demo-repo-sync-main")
        self.assertEqual(it_hot["zone"], "yellow")
        self.assertIn("stale_code_sync_worktree", it_hot["reasons"])
        self.assertIn("hot_or_unreadable_signal", it_hot["reasons"])
        self.assertNotIn("protected_branch_mounted", it_hot["reasons"])
        self.assertTrue(it_hot["details"]["code_sync_carrier"])

        # Unmarked legacy sibling worktree stays conservatively yellow with protected_branch_mounted
        it_legacy = self.find_item(scan_hot, "worktree", "demo-repo-sync-develop")
        self.assertEqual(it_legacy["zone"], "yellow")
        self.assertIn("protected_branch_mounted", it_legacy["reasons"])
        self.assertFalse(it_legacy["details"]["code_sync_carrier"])

        # 3. Age the marked code-sync worktree (index, HEAD, and private-gitdir marker >10m)
        backdate_worktree_admin(sync_wt, 3600)
        wt_gd_raw = git(sync_wt, "rev-parse", "--git-dir").stdout.strip()
        wt_gd = pathlib.Path(wt_gd_raw) if os.path.isabs(wt_gd_raw) else (sync_wt / wt_gd_raw).resolve()
        marker_path = wt_gd / "ainward-code-sync.json"
        backdate_path(marker_path, 3600)

        # 3a. Dirty marked worktree stays yellow (never silently green)
        (sync_wt / "app.py").write_text("print('wip')\n", encoding="utf-8")
        backdate_path(sync_wt / "app.py", 3600)
        scan_dirty = self.scan(name="snap-cs-dirty.json")
        it_dirty = self.find_item(scan_dirty, "worktree", "demo-repo-sync-main")
        self.assertEqual(it_dirty["zone"], "yellow")
        self.assertIn("stale_code_sync_worktree", it_dirty["reasons"])
        self.assertIn("dirty_worktree", it_dirty["reasons"])
        git(sync_wt, "checkout", "--", "app.py")
        backdate_worktree_admin(sync_wt, 3600)

        # 3b. Clean + idle marked worktree turns GREEN, while protected `main` is NEVER in branch candidates
        scan_green = self.scan(name="snap-cs-green.json")
        it_green = self.find_item(scan_green, "worktree", "demo-repo-sync-main")
        self.assertEqual(it_green["zone"], "green")
        self.assertIn("stale_code_sync_worktree", it_green["reasons"])
        self.assertTrue(it_green["details"]["code_sync_carrier"])
        branch_names = [it["name"] for it in scan_green["items"] if it["category"] == "branch"]
        self.assertNotIn("main", branch_names)
        self.assertNotIn("develop", branch_names)

        # 3c. TOCTOU defense: reusing the sync worktree refreshes marker sha256 + mtime,
        #     so an in-flight clean skips it as drifted and a fresh scan marks it hot (yellow)
        saved_marker = marker_path.read_text(encoding="utf-8")
        subprocess.run(
            [
                sys.executable,
                str(CODE_SYNC_SCRIPT_PATH),
                "prepare",
                "--repo",
                str(self.repo),
                "--target",
                "main",
                "--reuse-temp-worktree",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        cres_reused = self.clean(scan_green["snapshot_path"], [it_green["id"]])
        self.assertEqual(cres_reused["summary"]["cleaned"], 0)
        self.assertEqual(cres_reused["summary"]["skipped"], 1)
        self.assertIn("code-sync marker changed or disappeared", cres_reused["skipped"][0]["reason"])
        scan_after_reuse = self.scan(name="snap-cs-after-reuse.json")
        it_after_reuse = self.find_item(scan_after_reuse, "worktree", "demo-repo-sync-main")
        self.assertEqual(it_after_reuse["zone"], "yellow")
        self.assertIn("hot_or_unreadable_signal", it_after_reuse["reasons"])

        # 3d. TOCTOU defense: removing the marker between scan and clean also skips removal
        marker_path.unlink()
        cres_tamper = self.clean(scan_green["snapshot_path"], [it_green["id"]])
        self.assertEqual(cres_tamper["summary"]["cleaned"], 0)
        self.assertEqual(cres_tamper["summary"]["skipped"], 1)
        self.assertIn("code-sync marker changed or disappeared", cres_tamper["skipped"][0]["reason"])
        self.assertTrue(sync_wt.exists())

        # Restore exact marker bytes & backdate, then clean succeeds and leaves `main` completely intact
        marker_path.write_text(saved_marker, encoding="utf-8")
        backdate_path(marker_path, 3600)
        cres_ok = self.clean(scan_green["snapshot_path"], [it_green["id"]])
        self.assertEqual(cres_ok["summary"]["cleaned"], 1)
        self.assertEqual(cres_ok["summary"]["failed"], 0)
        self.assertFalse(sync_wt.exists())
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main").stdout.strip(), main_sha_before)

        # 4. Repurposed sync worktree (user switches away from target_branch) loses code_sync_carrier status
        cs_proc2 = subprocess.run(
            [sys.executable, str(CODE_SYNC_SCRIPT_PATH), "prepare", "--repo", str(self.repo), "--target", "main"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        sync_wt2 = pathlib.Path(json.loads(cs_proc2.stdout)["landing_path"])
        git(sync_wt2, "checkout", "-b", "feat/repurposed")
        commit_file(sync_wt2, "rep.py", "r = 1\n", "feat: repurposed")
        backdate_branch_reflog(self.repo, "feat/repurposed", 3600)
        backdate_worktree_admin(sync_wt2, 3600)
        wt_gd2_raw = git(sync_wt2, "rev-parse", "--git-dir").stdout.strip()
        wt_gd2 = pathlib.Path(wt_gd2_raw) if os.path.isabs(wt_gd2_raw) else (sync_wt2 / wt_gd2_raw).resolve()
        backdate_path(wt_gd2 / "ainward-code-sync.json", 3600)

        scan_repurposed = self.scan(name="snap-cs-repurposed.json")
        it_rep = self.find_item(scan_repurposed, "worktree", "demo-repo-sync-main")
        self.assertEqual(it_rep["zone"], "yellow")
        self.assertFalse(it_rep["details"]["code_sync_carrier"])
        self.assertIn("unmerged_branch", it_rep["reasons"])

    def test_worktree_backup_unavailable_preserves_original_and_auto_trash_failure_keeps_fallback(self) -> None:
        # Prepare a yellow worktree containing a unique .env.local + dirty edit
        wt_env = self.tmp_root / "wt-unique-env"
        git(self.repo, "worktree", "add", "-b", "feat/unique-env", str(wt_env), "main")
        (wt_env / ".env.local").write_text("SECRET_TOKEN=must-not-lose\n", encoding="utf-8")
        (wt_env / "app.py").write_text("print('dirty-work')\n", encoding="utf-8")
        backdate_path(wt_env / ".env.local", 3600)
        backdate_path(wt_env / "app.py", 3600)
        backdate_branch_reflog(self.repo, "feat/unique-env", 3600)
        backdate_worktree_admin(wt_env, 3600)

        res = self.scan(name="snap-backup-fail.json")
        it_wt = self.find_item(res, "worktree", "wt-unique-env")
        self.assertEqual(it_wt["zone"], "yellow")
        self.assertIn(".env.local", it_wt["details"]["unique_ignored_paths"])

        # 1. Unavailable fallback_dir (regular file blocking backup dir) -> MUST abort BEFORE removing worktree!
        blocking_file = self.tmp_root / "not-a-directory"
        blocking_file.write_text("blocker\n", encoding="utf-8")
        proc_fail = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_PATH),
                "clean",
                "--snapshot",
                res["snapshot_path"],
                "--ids",
                str(it_wt["id"]),
                "--trash-mode",
                "fallback",
                "--fallback-dir",
                str(blocking_file),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(proc_fail.returncode, 2, msg=proc_fail.stderr)
        fail_res = json.loads(proc_fail.stdout)
        self.assertEqual(fail_res["summary"]["cleaned"], 0)
        self.assertEqual(fail_res["summary"]["failed"], 1)
        self.assertEqual(fail_res["recovery"]["trashed_files"], [])
        self.assertEqual(git(self.repo, "stash", "list").stdout.strip(), "")
        # Original worktree + .env.local + dirty edit MUST remain intact on disk!
        self.assertTrue(wt_env.is_dir())
        self.assertEqual((wt_env / ".env.local").read_text(encoding="utf-8"), "SECRET_TOKEN=must-not-lose\n")
        self.assertEqual((wt_env / "app.py").read_text(encoding="utf-8"), "print('dirty-work')\n")
        self.assertTrue(any(r["id"] == it_wt["id"] for r in fail_res["retained_yellow"]))

        # 2. fallback_dir overlapping target worktree itself -> MUST refuse BEFORE removing worktree!
        inside_wt_backup = wt_env / "my-backup"
        proc_overlap = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_PATH),
                "clean",
                "--snapshot",
                res["snapshot_path"],
                "--ids",
                str(it_wt["id"]),
                "--trash-mode",
                "fallback",
                "--fallback-dir",
                str(inside_wt_backup),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(proc_overlap.returncode, 2, msg=proc_overlap.stderr)
        overlap_res = json.loads(proc_overlap.stdout)
        self.assertEqual(overlap_res["summary"]["failed"], 1)
        self.assertTrue(wt_env.is_dir())
        self.assertEqual((wt_env / ".env.local").read_text(encoding="utf-8"), "SECRET_TOKEN=must-not-lose\n")

        # 3. auto mode where OS Trash command fails -> worktree removed, durable fallback copy preserved & reported!
        fake_bin = self.tmp_root / "fake-bin"
        fake_bin.mkdir()
        for tool_name in ("trash", "gio", "trash-put"):
            script = fake_bin / tool_name
            script.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            script.chmod(0o755)
        auto_fallback = self.tmp_root / "auto-durable-fallback"
        env_auto = os.environ.copy()
        env_auto["PATH"] = f"{fake_bin}{os.pathsep}{env_auto.get('PATH', '')}"

        proc_auto = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_PATH),
                "clean",
                "--snapshot",
                res["snapshot_path"],
                "--ids",
                str(it_wt["id"]),
                "--trash-mode",
                "auto",
                "--fallback-dir",
                str(auto_fallback),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env_auto,
        )
        self.assertEqual(proc_auto.returncode, 0, msg=f"STDOUT:{proc_auto.stdout}\nSTDERR:{proc_auto.stderr}")
        auto_res = json.loads(proc_auto.stdout)
        self.assertEqual(auto_res["summary"]["cleaned"], 1)
        self.assertEqual(auto_res["summary"]["failed"], 0)
        self.assertFalse(wt_env.exists())
        # Removed worktree must NOT be listed in retained_yellow
        self.assertFalse(any(r["id"] == it_wt["id"] for r in auto_res["retained_yellow"]))
        # Unique .env.local must be durably preserved in auto_fallback and accurately listed in recovery!
        self.assertEqual(len(auto_res["recovery"]["trashed_files"]), 1)
        rec = auto_res["recovery"]["trashed_files"][0]
        self.assertEqual(rec["method"], "fallback_dir")
        dest_p = pathlib.Path(rec["destination"])
        self.assertTrue(dest_p.is_file())
        self.assertEqual(dest_p.read_text(encoding="utf-8"), "SECRET_TOKEN=must-not-lose\n")

        # 4. Re-running clean on an already_gone yellow item must not list it in retained_yellow
        cres_gone = self.clean(res["snapshot_path"], [it_wt["id"]])
        self.assertEqual(cres_gone["summary"]["skipped"], 1)
        self.assertEqual(cres_gone["skipped"][0]["reason"], "already_gone")
        self.assertFalse(any(r["id"] == it_wt["id"] for r in cres_gone["retained_yellow"]))

    def test_index_special_flags_blocked_and_sparse_checkout_allowed(self) -> None:
        commit_file(self.repo, "sub/only_sparse.txt", "sparse-content\n", "feat: add nested file", seconds_ago=3600)

        # 1. Worktree with --skip-worktree modified file (invisible to `git status`) -> yellow + refused on clean!
        wt_skip = self.tmp_root / "wt-skip-worktree"
        git(self.repo, "worktree", "add", "--detach", str(wt_skip), "main")
        git(wt_skip, "update-index", "--skip-worktree", "app.py")
        (wt_skip / "app.py").write_text("print('hidden-skip-worktree-edit')\n", encoding="utf-8")
        backdate_worktree_admin(wt_skip, 3600)

        # 2. Worktree with --assume-unchanged (even unmodified on disk) -> yellow + refused on clean (strict fail-closed)!
        wt_assume = self.tmp_root / "wt-assume-unchanged"
        git(self.repo, "worktree", "add", "--detach", str(wt_assume), "main")
        git(wt_assume, "update-index", "--assume-unchanged", "app.py")
        backdate_worktree_admin(wt_assume, 3600)

        # 3. Clean worktree at scan time that gets --skip-worktree AFTER scan -> TOCTOU refused on clean!
        wt_toctou = self.tmp_root / "wt-toctou-skip"
        git(self.repo, "worktree", "add", "--detach", str(wt_toctou), "main")
        backdate_worktree_admin(wt_toctou, 3600)

        # 4. Clean idle sparse-checkout worktree (unmaterialized S entry not on disk) -> MUST still be green!
        wt_sparse = self.tmp_root / "wt-sparse"
        git(self.repo, "worktree", "add", "--no-checkout", "--detach", str(wt_sparse), "main")
        git(wt_sparse, "sparse-checkout", "init", "--no-cone")
        git(wt_sparse, "sparse-checkout", "set", "app.py", ".gitignore")
        git(wt_sparse, "checkout", "HEAD")
        backdate_worktree_admin(wt_sparse, 3600)
        self.assertFalse((wt_sparse / "sub" / "only_sparse.txt").exists())

        res = self.scan(scope="git")
        it_skip = self.find_item(res, "worktree", "wt-skip-worktree")
        it_assume = self.find_item(res, "worktree", "wt-assume-unchanged")
        it_toctou = self.find_item(res, "worktree", "wt-toctou-skip")
        it_sparse = self.find_item(res, "worktree", "wt-sparse")

        self.assertEqual(it_skip["zone"], "yellow")
        self.assertIn("index_special_flags", it_skip["reasons"])
        self.assertEqual(it_skip["details"]["index_special_flag_paths"], ["app.py"])
        self.assertEqual(it_skip["details"]["index_special_flags"][0]["flags"], ["skip-worktree"])
        self.assertEqual(it_skip["details"]["index_special_flags"][0]["disk_state"], "modified")

        self.assertEqual(it_assume["zone"], "yellow")
        self.assertIn("index_special_flags", it_assume["reasons"])
        self.assertEqual(it_assume["details"]["index_special_flags"][0]["flags"], ["assume-unchanged"])
        self.assertEqual(it_assume["details"]["index_special_flags"][0]["disk_state"], "identical")

        self.assertEqual(it_toctou["zone"], "green")
        self.assertEqual(it_sparse["zone"], "green")

        # Introduce hidden --assume-unchanged edit AFTER scan on wt_toctou
        git(wt_toctou, "update-index", "--assume-unchanged", "app.py")
        (wt_toctou / "app.py").write_text("print('late-hidden-edit')\n", encoding="utf-8")

        cres = self.clean(res["snapshot_path"], [it_skip["id"], it_assume["id"], it_toctou["id"], it_sparse["id"]])
        self.assertEqual(cres["summary"]["cleaned"], 1)
        self.assertEqual(cres["cleaned"][0]["id"], it_sparse["id"])
        self.assertEqual(cres["summary"]["skipped"], 3)
        for sk in cres["skipped"]:
            self.assertIn("skip-worktree/assume-unchanged", sk["reason"])

        # All 3 flagged worktrees and their hidden local edits must remain completely intact!
        self.assertTrue(wt_skip.is_dir())
        self.assertEqual((wt_skip / "app.py").read_text(encoding="utf-8"), "print('hidden-skip-worktree-edit')\n")
        self.assertTrue(wt_assume.is_dir())
        self.assertTrue(wt_toctou.is_dir())
        self.assertEqual((wt_toctou / "app.py").read_text(encoding="utf-8"), "print('late-hidden-edit')\n")
        self.assertFalse(wt_sparse.exists())

    def test_targeted_worktree_remove_preserves_unselected_prunable_worktrees(self) -> None:
        wt_normal = self.tmp_root / "wt-normal-clean"
        wt_prunable_a = self.tmp_root / "wt-prunable-a"
        wt_prunable_b = self.tmp_root / "wt-prunable-b"

        for wt in (wt_normal, wt_prunable_a, wt_prunable_b):
            git(self.repo, "worktree", "add", "--detach", str(wt), "main")
            backdate_worktree_admin(wt, 3600)

        # Externally delete directories for a and b so both become prunable
        shutil.rmtree(wt_prunable_a)
        shutil.rmtree(wt_prunable_b)

        res = self.scan(scope="git")
        it_normal = self.find_item(res, "worktree", "wt-normal-clean")
        it_pa = self.find_item(res, "worktree", "wt-prunable-a")
        it_pb = self.find_item(res, "worktree", "wt-prunable-b")

        # 1. Removing wt_normal MUST NOT run global `worktree prune` or wipe wt_prunable_a/b
        c1 = self.clean(res["snapshot_path"], [it_normal["id"]])
        self.assertEqual(c1["summary"]["cleaned"], 1)
        wt_list_1 = git(self.repo, "worktree", "list", "--porcelain").stdout
        self.assertNotIn("wt-normal-clean", wt_list_1)
        self.assertIn("wt-prunable-a", wt_list_1)
        self.assertIn("wt-prunable-b", wt_list_1)

        # 2. Removing ONLY wt_prunable_a MUST preserve unselected wt_prunable_b
        c2 = self.clean(res["snapshot_path"], [it_pa["id"]])
        self.assertEqual(c2["summary"]["cleaned"], 1)
        self.assertEqual(c2["cleaned"][0]["action"], "pruned")
        wt_list_2 = git(self.repo, "worktree", "list", "--porcelain").stdout
        self.assertNotIn("wt-prunable-a", wt_list_2)
        self.assertIn("wt-prunable-b", wt_list_2)
        self.assertIsNotNone(it_pb)

    def test_stash_and_worktree_backup_recovery_receipt_replay_restores_index_wt_and_untracked(self) -> None:
        """Actually execute generated recovery receipts and compare index, worktree, and untracked files."""
        import shlex

        old_env = {
            "GIT_AUTHOR_DATE": f"{int(time.time() - 3600)} +0000",
            "GIT_COMMITTER_DATE": f"{int(time.time() - 3600)} +0000",
        }
        commit_file(self.repo, "multi.txt", "line1\nline2\nline3\n", "feat: base multi", seconds_ago=7200)
        base_sha = git(self.repo, "rev-parse", "HEAD").stdout.strip()

        def capture_state(wt: pathlib.Path) -> tuple[str, str, str, dict[str, bytes]]:
            status = git(wt, "status", "--porcelain=v1", "--untracked-files=all").stdout
            staged = git(wt, "diff", "--cached").stdout
            unstaged = git(wt, "diff").stdout
            untracked: dict[str, bytes] = {}
            for line in status.splitlines():
                if line.startswith("?? "):
                    rel = line[3:]
                    untracked[rel] = (wt / rel).read_bytes()
            return status, staged, unstaged, untracked

        def reset_clean(wt: pathlib.Path) -> None:
            git(wt, "reset", "--hard", base_sha)
            git(wt, "clean", "-fd")

        scenarios = []

        # Scenario 1: Staged-only change (working tree reverted to HEAD)
        (self.repo / "multi.txt").write_text("STAGED_ONLY\nline2\nline3\n", encoding="utf-8")
        git(self.repo, "add", "multi.txt")
        (self.repo / "multi.txt").write_text("line1\nline2\nline3\n", encoding="utf-8")
        scenarios.append(("staged-only", capture_state(self.repo)))
        git(self.repo, "stash", "push", "--include-untracked", "-m", "staged-only", env_extra=old_env)

        # Scenario 2: Same file partially staged (different staged vs working tree hunks)
        (self.repo / "multi.txt").write_text("STAGED_L1\nline2\nline3\n", encoding="utf-8")
        git(self.repo, "add", "multi.txt")
        (self.repo / "multi.txt").write_text("STAGED_L1\nline2\nUNSTAGED_L3\n", encoding="utf-8")
        scenarios.append(("partial-same-file", capture_state(self.repo)))
        git(self.repo, "stash", "push", "--include-untracked", "-m", "partial-same-file", env_extra=old_env)

        # Scenario 3: Staged change + untracked file coexisting
        (self.repo / "multi.txt").write_text("STAGED_WITH_U\nline2\nline3\n", encoding="utf-8")
        git(self.repo, "add", "multi.txt")
        (self.repo / "multi.txt").write_text("line1\nline2\nline3\n", encoding="utf-8")
        (self.repo / "untracked_note.txt").write_text("brand new untracked\n", encoding="utf-8")
        scenarios.append(("staged-plus-untracked", capture_state(self.repo)))
        git(self.repo, "stash", "push", "--include-untracked", "-m", "staged-plus-untracked", env_extra=old_env)

        # Scenario 4: Dirty linked worktree with staged-only + partial-staged + untracked edits
        wt_dirty = self.tmp_root / "wt-dirty-staged-recovery"
        git(self.repo, "worktree", "add", "--detach", str(wt_dirty), base_sha)
        (wt_dirty / "app.py").write_text("print('wt-staged-only')\n", encoding="utf-8")
        git(wt_dirty, "add", "app.py")
        (wt_dirty / "app.py").write_text("print('v1')\n", encoding="utf-8")
        (wt_dirty / "multi.txt").write_text("WT_STAGED\nline2\nline3\n", encoding="utf-8")
        git(wt_dirty, "add", "multi.txt")
        (wt_dirty / "multi.txt").write_text("WT_STAGED\nline2\nWT_UNSTAGED\n", encoding="utf-8")
        (wt_dirty / "wt_new.txt").write_text("from removed worktree\n", encoding="utf-8")
        expected_wt_state = capture_state(wt_dirty)
        backdate_worktree_admin(wt_dirty, 3600)

        res = self.scan(name="snap-replay-recovery.json")
        stashes_by_subj = {}
        for it in res["items"]:
            if it["category"] == "stash":
                for label, _ in scenarios:
                    if label in it["details"]["subject"]:
                        stashes_by_subj[label] = it
        it_wt = self.find_item(res, "worktree", "wt-dirty-staged-recovery")
        self.assertEqual(len(stashes_by_subj), 3)

        ids_to_clean = [it_wt["id"]] + [it["id"] for it in stashes_by_subj.values()]
        cres = self.clean(res["snapshot_path"], ids_to_clean)
        self.assertEqual(cres["summary"]["cleaned"], 4)
        self.assertEqual(cres["summary"]["failed"], 0)
        self.assertFalse(wt_dirty.exists())

        # Replay each dropped stash's exact recovery command on base_sha and verify 100% fidelity.
        oid_to_cmd = {}
        for cmd in cres["recovery"]["stashes"]:
            self.assertTrue(cmd.startswith("git stash apply --index "), msg=cmd)
            oid_to_cmd[cmd.split()[-1]] = cmd

        for label, expected_state in scenarios:
            oid = stashes_by_subj[label]["details"]["oid"]
            cmd = oid_to_cmd[oid]
            reset_clean(self.repo)
            git(self.repo, *shlex.split(cmd)[1:])
            self.assertEqual(capture_state(self.repo), expected_state, msg=f"Replay mismatch for {label}")

        # Replay the removed dirty worktree's exact backup recovery command and verify 100% fidelity.
        wt_rec = cres["recovery"]["worktree_backup_stashes"][0]
        self.assertEqual(wt_rec["command"], f"git stash apply --index {wt_rec['oid']}")
        reset_clean(self.repo)
        git(self.repo, *shlex.split(wt_rec["command"])[1:])
        self.assertEqual(capture_state(self.repo), expected_wt_state)

    def test_green_stash_and_green_worktree_toctou_drift_when_base_or_head_moves(self) -> None:
        old_env = {
            "GIT_AUTHOR_DATE": f"{int(time.time() - 3600)} +0000",
            "GIT_COMMITTER_DATE": f"{int(time.time() - 3600)} +0000",
        }

        # 1. Green stash matching main, plus a second green stash that will STILL match after unrelated main edit,
        #    plus a yellow stash explicitly confirmed by user.
        (self.repo / "landed.txt").write_text("v-landed\n", encoding="utf-8")
        git(self.repo, "stash", "push", "--include-untracked", "-m", "green-will-drift", env_extra=old_env)
        commit_file(self.repo, "landed.txt", "v-landed\n", "feat: land landed.txt", seconds_ago=3600)

        (self.repo / "stable.txt").write_text("v-stable\n", encoding="utf-8")
        git(self.repo, "stash", "push", "--include-untracked", "-m", "green-stays-valid", env_extra=old_env)
        commit_file(self.repo, "stable.txt", "v-stable\n", "feat: land stable.txt", seconds_ago=3600)

        (self.repo / "yellow.txt").write_text("v-yellow-unique\n", encoding="utf-8")
        git(self.repo, "stash", "push", "--include-untracked", "-m", "yellow-confirmed", env_extra=old_env)

        # Create a merged branch + worktree AND a detached-at-base worktree (both green at scan time).
        git(self.repo, "checkout", "-b", "feat/merged-wt")
        commit_file(self.repo, "mwt.txt", "merged-wt\n", "feat: merged wt", seconds_ago=3600)
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "feat/merged-wt", "-m", "merge feat/merged-wt")
        backdate_branch_reflog(self.repo, "feat/merged-wt", 3600)
        backdate_branch_reflog(self.repo, "main", 3600)

        wt_merged = self.tmp_root / "wt-green-merged"
        git(self.repo, "worktree", "add", str(wt_merged), "feat/merged-wt")
        backdate_worktree_admin(wt_merged, 3600)

        wt_detached = self.tmp_root / "wt-green-detached"
        git(self.repo, "worktree", "add", "--detach", str(wt_detached), "main")
        backdate_worktree_admin(wt_detached, 3600)

        # Scan while all green conditions hold.
        snap_main = self.scan(name="snap-toctou-main.json")
        st_by_key = {
            k: next(it for it in snap_main["items"] if it["category"] == "stash" and k in it["details"]["subject"])
            for k in ("green-will-drift", "green-stays-valid", "yellow-confirmed")
        }
        it_wt_merged = self.find_item(snap_main, "worktree", "wt-green-merged")
        it_wt_detached = self.find_item(snap_main, "worktree", "wt-green-detached")

        self.assertEqual(st_by_key["green-will-drift"]["zone"], "green")
        self.assertEqual(st_by_key["green-stays-valid"]["zone"], "green")
        self.assertEqual(st_by_key["yellow-confirmed"]["zone"], "yellow")
        self.assertEqual(it_wt_merged["zone"], "green")
        self.assertEqual(it_wt_detached["zone"], "green")

        # Now mutate main: reset back 1 commit (unmerging feat/merged-wt and moving main off detached HEAD),
        # AND change landed.txt on main so green-will-drift no longer matches main (while stable.txt STILL matches!).
        git(self.repo, "reset", "--hard", "HEAD~1")
        commit_file(self.repo, "landed.txt", "v-changed-on-main\n", "fix: change landed.txt")

        # Fresh scan confirms green-will-drift is now yellow.
        rescan = self.scan(name="snap-toctou-rescan.json")
        rescanned_drift = next(
            it for it in rescan["items"] if it["category"] == "stash" and "green-will-drift" in it["details"]["subject"]
        )
        self.assertEqual(rescanned_drift["zone"], "yellow")

        # Executing the stale snapshot MUST skip green-will-drift + both drifted green worktrees,
        # while still cleanly dropping green-stays-valid (still matches main!) and yellow-confirmed!
        cres = self.clean(
            snap_main["snapshot_path"],
            [
                it_wt_merged["id"],
                it_wt_detached["id"],
                st_by_key["green-will-drift"]["id"],
                st_by_key["green-stays-valid"]["id"],
                st_by_key["yellow-confirmed"]["id"],
            ],
        )
        cleaned_ids = {c["id"] for c in cres["cleaned"]}
        skipped_by_id = {s["id"]: s["reason"] for s in cres["skipped"]}

        self.assertEqual(cleaned_ids, {st_by_key["green-stays-valid"]["id"], st_by_key["yellow-confirmed"]["id"]})
        self.assertIn(st_by_key["green-will-drift"]["id"], skipped_by_id)
        self.assertIn("drifted", skipped_by_id[st_by_key["green-will-drift"]["id"]])
        self.assertIn(it_wt_merged["id"], skipped_by_id)
        self.assertIn("drifted", skipped_by_id[it_wt_merged["id"]])
        self.assertIn(it_wt_detached["id"], skipped_by_id)
        self.assertIn("drifted", skipped_by_id[it_wt_detached["id"]])

        # Drifted stash and both drifted worktrees must remain intact!
        self.assertTrue(wt_merged.is_dir())
        self.assertTrue(wt_detached.is_dir())
        live_stashes = git(self.repo, "stash", "list", "--format=%H").stdout.splitlines()
        self.assertEqual(live_stashes, [st_by_key["green-will-drift"]["details"]["oid"]])

        # 2. Green stash matched HEAD (feature branch != main): resetting HEAD must block drop on stale snapshot.
        git(self.repo, "checkout", "-b", "feat/head-match")
        (self.repo / "head_only.txt").write_text("v-head-only\n", encoding="utf-8")
        git(self.repo, "stash", "push", "--include-untracked", "-m", "green-head-match", env_extra=old_env)
        commit_file(self.repo, "head_only.txt", "v-head-only\n", "feat: head only", seconds_ago=3600)

        snap_head = self.scan(name="snap-toctou-head.json")
        it_head_stash = next(
            it for it in snap_head["items"] if it["category"] == "stash" and "green-head-match" in it["details"]["subject"]
        )
        self.assertEqual(it_head_stash["zone"], "green")
        self.assertEqual(it_head_stash["details"]["matched_target"], "HEAD")

        git(self.repo, "reset", "--hard", "HEAD~1")
        cres_head = self.clean(snap_head["snapshot_path"], [it_head_stash["id"]])
        self.assertEqual(cres_head["summary"]["cleaned"], 0)
        self.assertEqual(cres_head["summary"]["skipped"], 1)
        self.assertIn("drifted", cres_head["skipped"][0]["reason"])
        self.assertIn(it_head_stash["details"]["oid"], git(self.repo, "stash", "list", "--format=%H").stdout.splitlines())

    def test_in_progress_git_operations_protected_at_scan_and_clean_toctou(self) -> None:
        # Prepare a real side commit for merge/rebase/bisect and merged branches to guard.
        commit_file(self.repo, "base_a.txt", "v1\n", "feat: base a", seconds_ago=7200)
        commit_file(self.repo, "base_b.txt", "v1\n", "feat: base b", seconds_ago=7000)

        git(self.repo, "checkout", "-b", "side/for-merge")
        commit_file(self.repo, "side_merge.txt", "side\n", "feat: side merge", seconds_ago=6800)
        git(self.repo, "checkout", "main")

        # Create branches for rebase and bisect tests (old enough to be green if unprotected!)
        for bname in ("feat/rebasing-merged", "feat/bisecting-merged"):
            git(self.repo, "branch", bname, "main~1")
            backdate_branch_reflog(self.repo, bname, 3600)

        # Create a real merged idle branch (green!) whose commit touches late_only.txt so
        # a post-scan rebase onto a conflicting branch pauses with rebase-merge/head-name!
        git(self.repo, "checkout", "-b", "feat/late-rebase", "main~1")
        commit_file(self.repo, "late_only.txt", "branch-late\n", "feat: late branch change", seconds_ago=6900)
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "feat/late-rebase", "-m", "merge feat/late-rebase")
        backdate_branch_reflog(self.repo, "feat/late-rebase", 3600)
        backdate_branch_reflog(self.repo, "main", 3600)

        # Create conflict target branch for real paused rebase
        git(self.repo, "checkout", "-b", "rebase-conflict-onto", "main~2")
        commit_file(self.repo, "base_b.txt", "conflict-version\n", "feat: conflict base_b", seconds_ago=6600)
        git(self.repo, "checkout", "main")

        # Worktrees for Case 1 (active operations present at scan time)
        wt_merge_scan = self.tmp_root / "wt-merge-at-scan"
        wt_rebase_scan = self.tmp_root / "wt-rebase-at-scan"
        wt_bisect_scan = self.tmp_root / "wt-bisect-at-scan"
        wt_commit_scan = self.tmp_root / "wt-commit-at-scan"
        wt_clean_orig = self.tmp_root / "wt-clean-with-orig-head"

        git(self.repo, "worktree", "add", "--detach", str(wt_merge_scan), "main")
        git(self.repo, "worktree", "add", str(wt_rebase_scan), "feat/rebasing-merged")
        git(self.repo, "worktree", "add", str(wt_bisect_scan), "feat/bisecting-merged")
        git(self.repo, "worktree", "add", "--detach", str(wt_commit_scan), "main")
        git(self.repo, "worktree", "add", "--detach", str(wt_clean_orig), "main")

        # Worktrees for Case 2 (clean 1h-idle green at scan time, concurrent ops start BEFORE clean!)
        wt_merge_toctou = self.tmp_root / "wt-merge-toctou"
        wt_commit_toctou = self.tmp_root / "wt-commit-toctou"
        git(self.repo, "worktree", "add", "--detach", str(wt_merge_toctou), "main")
        git(self.repo, "worktree", "add", "--detach", str(wt_commit_toctou), "main")

        # Add a commit on feat/rebasing-merged touching base_b.txt so rebase onto rebase-conflict-onto pauses!
        commit_file(wt_rebase_scan, "base_b.txt", "branch-version\n", "feat: branch base_b", seconds_ago=6500)
        # Merge it back into main? Not needed—even as an unmerged/yellow candidate it must stay protected out of items!

        # 1a. Real unfinished merge on wt_merge_scan
        git(wt_merge_scan, "merge", "--no-commit", "--no-ff", "side/for-merge")
        # 1b. Real paused rebase on wt_rebase_scan (HEAD becomes detached; head-name holds feat/rebasing-merged)
        rb_scan = git(wt_rebase_scan, "rebase", "rebase-conflict-onto", check=False)
        self.assertNotEqual(rb_scan.returncode, 0)
        # 1c. Real active bisect on wt_bisect_scan (BISECT_START holds feat/bisecting-merged)
        git(wt_bisect_scan, "bisect", "start", "HEAD", "HEAD~1")
        # 1d. Completed commit/merge leftover files on wt_clean_orig -> must NOT false-positive!
        clean_gd = pathlib.Path(git(wt_clean_orig, "rev-parse", "--git-dir").stdout.strip())
        if not clean_gd.is_absolute():
            clean_gd = (wt_clean_orig / clean_gd).resolve()
        (clean_gd / "ORIG_HEAD").write_text(git(self.repo, "rev-parse", "main").stdout, encoding="utf-8")
        (clean_gd / "COMMIT_EDITMSG").write_text("old commit\n", encoding="utf-8")
        (clean_gd / "MERGE_MSG").write_text("old merge\n", encoding="utf-8")

        for wt in (
            wt_merge_scan,
            wt_rebase_scan,
            wt_bisect_scan,
            wt_commit_scan,
            wt_clean_orig,
            wt_merge_toctou,
            wt_commit_toctou,
        ):
            backdate_worktree_admin(wt, 3600)

        # 1e. Real `git commit -a` waiting on GIT_EDITOR (holding real index.lock!) in wt_commit_scan
        editor_sh = self.tmp_root / "block_editor.sh"
        editor_sh.write_text("#!/bin/sh\ntouch \"$READY_FILE\"\nsleep 30\n", encoding="utf-8")
        editor_sh.chmod(0o755)

        def start_live_commit(wt: pathlib.Path, ready_file: pathlib.Path) -> subprocess.Popen:
            (wt / "base_a.txt").write_text(f"editing-{wt.name}\n", encoding="utf-8")
            env = {**os.environ, "GIT_EDITOR": str(editor_sh), "READY_FILE": str(ready_file)}
            proc = subprocess.Popen(
                ["git", "-C", str(wt), "commit", "-a"],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for _ in range(100):
                if ready_file.exists():
                    break
                time.sleep(0.05)
            self.assertTrue(ready_file.exists(), f"GIT_EDITOR did not start for {wt}")
            return proc

        live_procs: list[subprocess.Popen] = []
        try:
            proc_scan = start_live_commit(wt_commit_scan, self.tmp_root / "ready-scan")
            live_procs.append(proc_scan)
            commit_scan_gd = pathlib.Path(git(wt_commit_scan, "rev-parse", "--git-dir").stdout.strip())
            if not commit_scan_gd.is_absolute():
                commit_scan_gd = (wt_commit_scan / commit_scan_gd).resolve()
            self.assertTrue((commit_scan_gd / "index.lock").exists())

            scan_res = self.scan(scope="git", name="scan-in-progress.json")
            item_wt_names = {it["name"] for it in scan_res["items"] if it["category"] == "worktree"}
            item_br_names = {it["name"] for it in scan_res["items"] if it["category"] == "branch"}

            # All 4 active-op worktrees excluded from items and listed in protected_in_progress_worktrees!
            for busy in (wt_merge_scan, wt_rebase_scan, wt_bisect_scan, wt_commit_scan):
                self.assertNotIn(busy.name, item_wt_names)
            protected_paths = {p["path"] for p in scan_res["summary"]["protected_in_progress_worktrees"]}
            for busy in (wt_merge_scan, wt_rebase_scan, wt_bisect_scan, wt_commit_scan):
                self.assertIn(str(busy.resolve()), protected_paths)

            # Branches under active rebase or bisect must be excluded from branch candidates!
            self.assertNotIn("feat/rebasing-merged", item_br_names)
            self.assertNotIn("feat/bisecting-merged", item_br_names)

            # Clean worktree with ORIG_HEAD/COMMIT_EDITMSG/MERGE_MSG & both TOCTOU worktrees & feat/late-rebase are green!
            it_orig = self.find_item(scan_res, "worktree", wt_clean_orig.name)
            it_merge_toctou = self.find_item(scan_res, "worktree", wt_merge_toctou.name)
            it_commit_toctou = self.find_item(scan_res, "worktree", wt_commit_toctou.name)
            it_late_branch = self.find_item(scan_res, "branch", "feat/late-rebase")
            self.assertEqual(it_orig["zone"], "green")
            self.assertEqual(it_merge_toctou["zone"], "green")
            self.assertEqual(it_commit_toctou["zone"], "green")
            self.assertEqual(it_late_branch["zone"], "green")

            # Case 2: Start real concurrent operations AFTER scan, BEFORE clean!
            # 2a. Unfinished merge on wt_merge_toctou (even with clean working tree / MERGE_HEAD only)
            git(wt_merge_toctou, "merge", "--no-commit", "--no-ff", "side/for-merge")
            wt_merge_toctou_gd = pathlib.Path(git(wt_merge_toctou, "rev-parse", "--git-dir").stdout.strip())
            if not wt_merge_toctou_gd.is_absolute():
                wt_merge_toctou_gd = (wt_merge_toctou / wt_merge_toctou_gd).resolve()

            # 2b. Real `git commit -a` waiting on GIT_EDITOR holding index.lock in wt_commit_toctou
            proc_toctou = start_live_commit(wt_commit_toctou, self.tmp_root / "ready-toctou")
            live_procs.append(proc_toctou)
            wt_commit_toctou_gd = pathlib.Path(git(wt_commit_toctou, "rev-parse", "--git-dir").stdout.strip())
            if not wt_commit_toctou_gd.is_absolute():
                wt_commit_toctou_gd = (wt_commit_toctou / wt_commit_toctou_gd).resolve()
            self.assertTrue((wt_commit_toctou_gd / "index.lock").exists())

            # 2c. Real paused rebase of feat/late-rebase in a new linked worktree AFTER scan!
            wt_late_rb = self.tmp_root / "wt-late-rebase"
            git(self.repo, "worktree", "add", str(wt_late_rb), "feat/late-rebase")
            git(self.repo, "checkout", "-b", "late-conflict-onto", "feat/late-rebase~1")
            commit_file(self.repo, "late_only.txt", "conflicting-late\n", "feat: conflict late_only", seconds_ago=6300)
            git(self.repo, "checkout", "main")
            rb_late = git(wt_late_rb, "rebase", "late-conflict-onto", check=False)
            self.assertNotEqual(rb_late.returncode, 0)

            clean_res = self.clean(
                scan_res["snapshot_path"],
                [it_orig["id"], it_merge_toctou["id"], it_commit_toctou["id"], it_late_branch["id"]],
            )
            self.assertEqual([c["id"] for c in clean_res["cleaned"]], [it_orig["id"]])
            self.assertFalse(wt_clean_orig.exists())

            skipped_by_id = {s["id"]: s["reason"] for s in clean_res["skipped"]}
            self.assertIn("active git operation in progress", skipped_by_id[it_merge_toctou["id"]])
            self.assertIn("MERGE_HEAD", skipped_by_id[it_merge_toctou["id"]])
            self.assertIn("active git operation in progress", skipped_by_id[it_commit_toctou["id"]])
            self.assertIn("index.lock", skipped_by_id[it_commit_toctou["id"]])
            self.assertEqual(skipped_by_id[it_late_branch["id"]], "protected branch")

            # Both worktrees AND their private git admin dirs + the rebasing branch MUST survive completely intact!
            self.assertTrue(wt_merge_toctou.is_dir())
            self.assertTrue(wt_merge_toctou_gd.is_dir())
            self.assertTrue(wt_commit_toctou.is_dir())
            self.assertTrue(wt_commit_toctou_gd.is_dir())
            self.assertTrue((wt_commit_toctou_gd / "index.lock").exists())
            self.assertIsNone(proc_toctou.poll())
            self.assertEqual(
                git(self.repo, "rev-parse", "--verify", "refs/heads/feat/late-rebase").returncode,
                0,
            )
        finally:
            for p in live_procs:
                if p.poll() is None:
                    p.kill()
                p.wait()
                if p.stdout is not None:
                    p.stdout.close()
                if p.stderr is not None:
                    p.stderr.close()
            for wt in (wt_merge_scan, wt_merge_toctou):
                git(wt, "merge", "--abort", check=False)
            for wt in (wt_rebase_scan,):
                git(wt, "rebase", "--abort", check=False)
            git(wt_bisect_scan, "bisect", "reset", check=False)
            if (self.tmp_root / "wt-late-rebase").exists():
                git(self.tmp_root / "wt-late-rebase", "rebase", "--abort", check=False)


if __name__ == "__main__":
    unittest.main()
