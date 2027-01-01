#!/usr/bin/env python3
"""Deterministic scanner and safe cleaner for the repo-clean Agent Skill.

Zero third-party dependencies (Python 3.9+ standard library only).
Supports macOS and Linux.

Subcommands:
  scan   Read-only offline scan of worktrees, local branches, stashes, and
         ephemeral temp/AI-scratch files. Writes a snapshot JSON to OS temp
         storage (never inside the target repo) and emits the JSON to stdout.
  clean  Executes deletions for confirmed candidate IDs from a scan snapshot
         with live TOCTOU fingerprint checks, hard protection-floor re-checks,
         dependency-safe ordering, OS Trash / out-of-repo fallback backup, and
         a copy-pasteable recovery receipt.
"""

from __future__ import annotations

import argparse
import datetime
import fnmatch
import hashlib
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

SCHEMA_VERSION = 1
DEFAULT_IDLE_SECONDS = 600
DEFAULT_MAX_SCRATCH_PREVIEWS = 10
DEFAULT_MAX_PREVIEW_LINES = 50
DEFAULT_MAX_PREVIEW_BYTES = 4096
LARGE_GIT_DIR_BYTES = 500 * 1024 * 1024
MAX_IGNORED_DIR_WALK_FILES = 500
MAX_FULL_HASH_BYTES = 16 * 1024 * 1024
STALE_SNAPSHOT_MAX_AGE_SECONDS = 86400
CODE_SYNC_MARKER_FILENAME = "ainward-code-sync.json"
CODE_SYNC_MARKER_SCHEMA_VERSION = 1

PROTECTED_BRANCH_EXACT = {"main", "master", "develop", "dev"}
PROTECTED_BRANCH_GLOBS = ("release/*",)

REGENERABLE_CACHE_DIRS = {
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
    "target",
    ".next",
    ".nuxt",
    "__pycache__",
    ".cache",
    "coverage",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".turbo",
    ".parcel-cache",
    ".svelte-kit",
    ".vite",
    ".tox",
    ".nox",
    ".eggs",
    ".gradle",
    "DerivedData",
    "Pods",
}

# Third-party dependency/toolchain trees (subset of REGENERABLE_CACHE_DIRS) whose collapsed
# ignored trees are never walked for `.env*` fixtures (avoids false blockers on npm/venv packages).
DEPENDENCY_CACHE_DIRS = {
    "node_modules",
    ".venv",
    "venv",
    "Pods",
    ".tox",
    ".nox",
    ".eggs",
    ".gradle",
    "DerivedData",
}

REGENERABLE_NOISE_FILES = {
    ".DS_Store",
    "Thumbs.db",
}

REGENERABLE_NOISE_SUFFIXES = (
    ".tsbuildinfo",
    ".pyc",
    ".pyo",
)

PERSISTENT_AI_CONFIG_EXACT = {
    "CLAUDE.md",
    "AGENTS.md",
    "GEMINI.md",
    ".cursorrules",
    ".windsurfrules",
}

PERSISTENT_AI_CONFIG_PREFIXES = (
    ".cursor/rules/",
    ".cursor/skills/",
    ".cursor/agents/",
    ".cursor/commands/",
    ".claude/skills/",
    ".claude/agents/",
    ".claude/commands/",
    ".claude/rules/",
    ".codex/skills/",
    ".codex/agents/",
    ".opencode/skills/",
    ".opencode/agents/",
    ".agents/",
    ".agent/",
    "_agents/",
    "_agent/",
)

GENERAL_DOC_EXCLUDED_PREFIXES = (
    "SPEC",
    "DESIGN",
    "TODO",
    "NOTES",
)

TEMP_GREEN_SUFFIXES = (".orig", ".rej", ".tmp", ".bak")
SWAP_YELLOW_SUFFIXES = (".swp",)

AI_SCRATCH_DIRS = (
    ".claude/plans",
    ".cursor/plans",
    ".claude/worktrees",
    ".worktrees",
    "docs/plans",
)

AI_SCRATCH_NAME_PREFIXES = (
    "PLAN",
    "ANALYSIS",
    "WALKTHROUGH",
    "REVIEW",
)

AI_SCRATCH_NAME_SUBSTRINGS = (
    "推演",
    "排查",
)


class RepoCleanError(RuntimeError):
    """Controlled user-facing error."""


def run_git(
    repo: str,
    args: Sequence[str],
    *,
    check: bool = False,
    binary: bool = False,
    no_optional_locks: bool = True,
    input_bytes: Optional[bytes] = None,
) -> subprocess.CompletedProcess:
    cmd = ["git"]
    if no_optional_locks:
        cmd.append("--no-optional-locks")
    cmd.extend(["-C", repo, *args])
    proc = subprocess.run(
        cmd,
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=not binary,
        errors=None if binary else "replace",
    )
    if check and proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace") if binary else proc.stderr
        raise RepoCleanError(f"git {' '.join(args)} failed: {err.strip()}")
    return proc


def realpath_str(path: str) -> str:
    return os.path.realpath(path)


def is_subpath(child: str, parent: str) -> bool:
    child_norm = os.path.normpath(child)
    parent_norm = os.path.normpath(parent)
    return child_norm == parent_norm or child_norm.startswith(parent_norm + os.sep)


def nested_worktree_paths(parent: str, worktrees: Sequence[Dict[str, Any]]) -> List[str]:
    """Find registered descendants even under ignored directories. Never block on an ancestor."""
    children = []
    for wt in worktrees:
        # Retain the registered path too, in case a checkout moved or a symlink changed.
        for path in (wt["path"], os.path.normpath(wt["raw_path"])):
            if path != parent and is_subpath(path, parent):
                children.append(path)
                break
    return sorted(children)


def path_overlap(a: str, b: str) -> bool:
    return is_subpath(a, b) or is_subpath(b, a)


def normalize_relpath(relpath: str) -> str:
    s = relpath.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s.lstrip("/")


def sha256_path(abs_path: str) -> str:
    h = hashlib.sha256()
    if os.path.islink(abs_path):
        h.update(b"symlink:")
        h.update(os.readlink(abs_path).encode("utf-8", "surrogateescape"))
        return h.hexdigest()
    with open(abs_path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_sampled_file(abs_path: str, file_size: int) -> str:
    """Fast content digest for large files (> MAX_FULL_HASH_BYTES): sample head/mid/tail 64 KiB."""
    chunk_size = 65536
    h = hashlib.sha256()
    h.update(f"sampled:{file_size}:".encode("ascii"))
    with open(abs_path, "rb") as fh:
        h.update(fh.read(chunk_size))
        mid = max(0, (file_size // 2) - (chunk_size // 2))
        fh.seek(mid)
        h.update(fh.read(chunk_size))
        tail = max(0, file_size - chunk_size)
        fh.seek(tail)
        h.update(fh.read(chunk_size))
    return h.hexdigest()


def fast_dir_size_bytes(path: str) -> int:
    """Fast approximate disk usage for large trees (worktrees, .git), falling back to Python walk."""
    if not os.path.lexists(path):
        return 0
    if os.path.islink(path) or os.path.isfile(path):
        try:
            return os.lstat(path).st_size
        except OSError:
            return 0
    if shutil.which("du"):
        try:
            proc = subprocess.run(
                ["du", "-sk", path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=10,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                first_tok = proc.stdout.strip().split()[0]
                if first_tok.isdigit():
                    return int(first_tok) * 1024
        except (OSError, subprocess.SubprocessError):
            pass
    return dir_size_bytes(path)


def dir_size_bytes(path: str) -> int:
    if not os.path.lexists(path):
        return 0
    if os.path.islink(path) or os.path.isfile(path):
        try:
            return os.lstat(path).st_size
        except OSError:
            return 0
    total = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_symlink() or entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                        elif entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def max_tree_mtime(path: str) -> Optional[float]:
    ns = max_tree_mtime_ns(path)
    return (ns / 1_000_000_000.0) if ns is not None else None


def max_tree_mtime_ns(path: str) -> Optional[int]:
    try:
        newest = os.lstat(path).st_mtime_ns
    except OSError:
        return None
    if os.path.islink(path) or os.path.isfile(path):
        return newest
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        st = entry.stat(follow_symlinks=False)
                        if st.st_mtime_ns > newest:
                            newest = st.st_mtime_ns
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                    except OSError:
                        return None
        except OSError:
            return None
    return newest


def compute_dirty_digest(wt_path: str, non_ignored: Sequence[Tuple[str, str]]) -> str:
    """Hash status entries plus live file content/stat and staged diff to catch in-place TOCTOU edits."""
    h = hashlib.sha256()
    for code, rel in sorted(non_ignored):
        h.update(f"{code}:{rel}\x00".encode("utf-8", "surrogateescape"))
        abs_p = os.path.join(wt_path, rel)
        if os.path.lexists(abs_p):
            try:
                st = os.lstat(abs_p)
                h.update(f"{st.st_mtime_ns}:{st.st_size}:".encode("ascii"))
                if os.path.islink(abs_p) or os.path.isfile(abs_p):
                    if not os.path.islink(abs_p) and st.st_size > MAX_FULL_HASH_BYTES:
                        h.update(sha256_sampled_file(abs_p, st.st_size).encode("ascii"))
                    else:
                        h.update(sha256_path(abs_p).encode("ascii"))
                elif os.path.isdir(abs_p):
                    h.update(f"dir:{max_tree_mtime_ns(abs_p)}:{dir_size_bytes(abs_p)}".encode("ascii"))
            except OSError:
                h.update(b"unreadable")
        else:
            h.update(b"missing")
        h.update(b"\n")
    if non_ignored:
        cached = run_git(wt_path, ["diff", "--cached", "--raw", "-z"], binary=True)
        if cached.returncode == 0:
            h.update(b"__CACHED__\x00")
            h.update(cached.stdout)
    return h.hexdigest()


def parse_worktrees(repo: str, git_common_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    # NUL framing keeps embedded newlines in paths and lock reasons intact.
    args = ["worktree", "list", "--porcelain"]
    proc = run_git(repo, [*args, "-z"], binary=True)
    separator = b"\0"
    if proc.returncode == 129:  # Older Git without worktree list -z.
        proc = run_git(repo, args, binary=True)
        separator = b"\n"
    if proc.returncode or not proc.stdout.startswith(b"worktree "):
        message = "Cannot list registered worktrees: " + os.fsdecode(proc.stderr).strip()
        raise RepoCleanError(message)
    worktrees: List[Dict[str, Any]] = []
    cur: Dict[str, Any] = {}
    for field in proc.stdout.split(separator):
        line = os.fsdecode(field)
        if not line.strip():
            if cur:
                worktrees.append(cur)
                cur = {}
            continue
        if line.startswith("worktree "):
            raw_path = line[len("worktree ") :]
            exists = os.path.exists(raw_path)
            cur = {
                "raw_path": raw_path,
                "path": realpath_str(raw_path) if exists else os.path.normpath(raw_path),
                "exists": exists,
                "head": None,
                "branch": None,
                "detached": False,
                "bare": False,
                "locked": False,
                "locked_reason": None,
                "prunable": False,
                "prunable_reason": None,
            }
        elif line.startswith("HEAD "):
            cur["head"] = line[len("HEAD ") :].strip()
        elif line.startswith("branch "):
            ref = line[len("branch ") :].strip()
            if ref.startswith("refs/heads/"):
                cur["branch"] = ref[len("refs/heads/") :]
            else:
                cur["branch"] = ref
        elif line == "detached":
            cur["detached"] = True
        elif line == "bare":
            cur["bare"] = True
        elif line == "locked" or line.startswith("locked "):
            cur["locked"] = True
            cur["locked_reason"] = line[len("locked") :].strip() or None
        elif line == "prunable" or line.startswith("prunable "):
            cur["prunable"] = True
            cur["prunable_reason"] = line[len("prunable") :].strip() or None
    if cur:
        worktrees.append(cur)
    missing = [wt for wt in worktrees if wt["prunable"] or not wt["exists"]]
    if missing and git_common_dir:
        admins = prunable_git_dirs(git_common_dir)
        for wt in missing:
            wt["admin_dir"] = admins.get(os.path.normpath(os.path.join(wt["raw_path"], ".git")))
    return worktrees


def discover_repo_context(repo_arg: str, *, compute_git_dir_size: bool = True) -> Dict[str, Any]:
    if not os.path.exists(repo_arg):
        raise RepoCleanError(f"Repository path does not exist: {repo_arg}")
    top_proc = run_git(repo_arg, ["rev-parse", "--show-toplevel"])
    if top_proc.returncode != 0:
        raise RepoCleanError(f"Not inside a Git working tree: {repo_arg}")
    active_worktree = realpath_str(top_proc.stdout.strip())

    common_raw = run_git(active_worktree, ["rev-parse", "--git-common-dir"], check=True).stdout.strip()
    git_common_dir = realpath_str(
        common_raw if os.path.isabs(common_raw) else os.path.join(active_worktree, common_raw)
    )
    git_dir_raw = run_git(active_worktree, ["rev-parse", "--git-dir"], check=True).stdout.strip()
    git_dir = realpath_str(
        git_dir_raw if os.path.isabs(git_dir_raw) else os.path.join(active_worktree, git_dir_raw)
    )

    cur_branch_proc = run_git(active_worktree, ["symbolic-ref", "--quiet", "--short", "HEAD"])
    current_branch = cur_branch_proc.stdout.strip() if cur_branch_proc.returncode == 0 else None

    head_proc = run_git(active_worktree, ["rev-parse", "--verify", "--quiet", "HEAD"])
    head_sha = head_proc.stdout.strip() if head_proc.returncode == 0 else None

    remotes_proc = run_git(active_worktree, ["remote"])
    remotes = [r.strip() for r in remotes_proc.stdout.splitlines() if r.strip()]

    worktrees = parse_worktrees(active_worktree, git_common_dir)
    primary_worktree = active_worktree
    for wt in worktrees:
        if not wt["bare"] and wt["exists"]:
            primary_worktree = wt["path"]
            break

    base_branch, base_ref, base_sha = resolve_base_branch(active_worktree, current_branch, head_sha)

    reference_worktrees: List[str] = []
    for p in (primary_worktree, active_worktree):
        if p and os.path.isdir(p) and p not in reference_worktrees:
            reference_worktrees.append(p)

    git_dir_size = fast_dir_size_bytes(git_common_dir) if compute_git_dir_size else 0

    return {
        "active_worktree": active_worktree,
        "primary_worktree": primary_worktree,
        "reference_worktrees": reference_worktrees,
        "git_common_dir": git_common_dir,
        "git_dir": git_dir,
        "git_dir_size_bytes": git_dir_size,
        "git_dir_large_tip": git_dir_size > LARGE_GIT_DIR_BYTES,
        "current_branch": current_branch,
        "head_sha": head_sha,
        "base_branch": base_branch,
        "base_ref": base_ref,
        "base_sha": base_sha,
        "remotes": remotes,
        "worktrees": worktrees,
    }


def resolve_base_branch(
    repo: str, current_branch: Optional[str], head_sha: Optional[str]
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    sym = run_git(repo, ["symbolic-ref", "--quiet", "refs/remotes/origin/HEAD"])
    if sym.returncode == 0:
        ref = sym.stdout.strip()
        if ref.startswith("refs/remotes/origin/"):
            short = ref[len("refs/remotes/origin/") :]
            local_check = run_git(repo, ["rev-parse", "--verify", "--quiet", f"refs/heads/{short}"])
            if local_check.returncode == 0:
                return short, f"refs/heads/{short}", local_check.stdout.strip()
            remote_check = run_git(repo, ["rev-parse", "--verify", "--quiet", ref])
            if remote_check.returncode == 0:
                return short, ref, remote_check.stdout.strip()

    for candidate in ("main", "master", "develop"):
        proc = run_git(repo, ["rev-parse", "--verify", "--quiet", f"refs/heads/{candidate}"])
        if proc.returncode == 0:
            return candidate, f"refs/heads/{candidate}", proc.stdout.strip()

    if current_branch and head_sha:
        return current_branch, f"refs/heads/{current_branch}", head_sha
    return None, "HEAD" if head_sha else None, head_sha


def is_protected_branch_name(
    branch: str,
    base_branch: Optional[str],
    protected_checked_out_branches: Set[str],
) -> bool:
    if not branch:
        return True
    if branch in PROTECTED_BRANCH_EXACT:
        return True
    if base_branch and branch == base_branch:
        return True
    if branch in protected_checked_out_branches:
        return True
    for pat in PROTECTED_BRANCH_GLOBS:
        if fnmatch.fnmatch(branch, pat):
            return True
    return False


def is_regenerable_noise_file(relpath: str) -> bool:
    norm = normalize_relpath(relpath).rstrip("/")
    if not norm:
        return False
    base = norm.split("/")[-1]
    if base.startswith(".env"):
        return False
    if base in REGENERABLE_NOISE_FILES:
        return True
    for suffix in REGENERABLE_NOISE_SUFFIXES:
        if base.endswith(suffix):
            return True
    return False


def is_collapsed_regenerable_cache_dir(raw_relpath: str, wt_path: str) -> bool:
    """True only when Git collapsed an untracked ignored directory whose own name is a cache dir."""
    norm_raw = normalize_relpath(raw_relpath)
    if not norm_raw.endswith("/"):
        return False
    rel = norm_raw.rstrip("/")
    if not rel:
        return False
    base = rel.split("/")[-1]
    if base not in REGENERABLE_CACHE_DIRS:
        return False
    abs_p = os.path.join(wt_path, rel)
    return os.path.isdir(abs_p) and not os.path.islink(abs_p)


def is_collapsed_dependency_dir(raw_relpath: str, wt_path: str) -> bool:
    """True when Git collapsed an untracked ignored third-party dependency/venv directory."""
    norm_raw = normalize_relpath(raw_relpath)
    if not norm_raw.endswith("/"):
        return False
    rel = norm_raw.rstrip("/")
    if not rel:
        return False
    base = rel.split("/")[-1]
    if base not in DEPENDENCY_CACHE_DIRS:
        return False
    abs_p = os.path.join(wt_path, rel)
    return os.path.isdir(abs_p) and not os.path.islink(abs_p)


def escape_git_glob_pathspec(path: str) -> str:
    """Escape Git glob pathspec metacharacters so a literal directory prefix stays exact."""
    return "".join(("\\" + ch if ch in "\\*?[]" else ch) for ch in path)


def build_collapsed_env_probe_pathspecs(probe_dirs: Sequence[str]) -> List[str]:
    """Build scoped Git :(glob) pathspecs probing .env* inside non-dependency cache dirs only."""
    specs: List[str] = []
    for rel_dir in probe_dirs:
        escaped = escape_git_glob_pathspec(rel_dir)
        specs.append(f":(glob){escaped}/.env*")
        specs.append(f":(glob){escaped}/**/.env*")
    for dep in sorted(DEPENDENCY_CACHE_DIRS):
        specs.append(f":(exclude,glob)**/{dep}/**")
        specs.append(f":(exclude,glob){dep}/**")
    return specs


def is_active_cache_path(relpath: str) -> bool:
    """Broad fail-safe filter keeping active build/cache trees out of kept-worktree scratch cleanup."""
    norm = normalize_relpath(relpath).rstrip("/")
    if not norm:
        return False
    parts = norm.split("/")
    for part in parts:
        if part in REGENERABLE_CACHE_DIRS:
            return True
    return is_regenerable_noise_file(norm)


def is_protected_persistent_path(relpath: str) -> bool:
    norm = normalize_relpath(relpath).rstrip("/")
    if not norm:
        return True
    parts = norm.split("/")
    base = parts[-1]
    if base.startswith(".env"):
        return True
    if norm in PERSISTENT_AI_CONFIG_EXACT or base in PERSISTENT_AI_CONFIG_EXACT:
        return True
    for prefix in PERSISTENT_AI_CONFIG_PREFIXES:
        if norm.startswith(prefix) or (norm + "/") == prefix:
            return True
    if fnmatch.fnmatch(norm, ".claude/settings*.json"):
        return True
    if is_active_cache_path(norm):
        return True
    return False


def is_general_excluded_doc(relpath: str) -> bool:
    base = normalize_relpath(relpath).rstrip("/").split("/")[-1]
    upper = base.upper()
    for prefix in GENERAL_DOC_EXCLUDED_PREFIXES:
        if upper.startswith(prefix):
            return True
    return False


def parse_status_porcelain_z(raw: bytes) -> Tuple[List[Tuple[str, str]], List[str]]:
    """Parse `git status --porcelain=v1 -z` into (non_ignored_entries, ignored_paths)."""
    entries: List[Tuple[str, str]] = []
    ignored: List[str] = []
    tokens = raw.split(b"\x00")
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        i += 1
        if not tok:
            continue
        if len(tok) < 3:
            continue
        code = tok[:2].decode("ascii", "replace")
        path = tok[3:].decode("utf-8", "surrogateescape")
        if code[0] in ("R", "C") or code[1] in ("R", "C"):
            # Skip orig_path token following rename/copy entry.
            if i < len(tokens):
                i += 1
        if code == "!!":
            ignored.append(normalize_relpath(path))
        else:
            entries.append((code, normalize_relpath(path)))
    return entries, ignored


def inspect_worktree_ignored_files(
    wt_path: str,
    ignored_relpaths: Sequence[str],
    reference_worktrees: Sequence[str],
) -> Dict[str, Any]:
    """Expand non-cache ignored files in a candidate worktree and hash-compare vs kept refs."""
    identical: List[Dict[str, str]] = []
    unique: List[Dict[str, str]] = []
    unverifiable = False
    unverifiable_reasons: List[str] = []
    newest_mtime: Optional[float] = None
    seen_files: Set[str] = set()

    def record_mtime(p: str) -> None:
        nonlocal newest_mtime
        try:
            mt = os.lstat(p).st_mtime
            if newest_mtime is None or mt > newest_mtime:
                newest_mtime = mt
        except OSError:
            pass

    def evaluate_file(rel: str, abs_p: str) -> None:
        nonlocal unverifiable
        rel_norm = normalize_relpath(rel)
        if rel_norm in seen_files or is_regenerable_noise_file(rel_norm):
            return
        seen_files.add(rel_norm)
        record_mtime(abs_p)
        try:
            if not (os.path.islink(abs_p) or os.path.isfile(abs_p)):
                unverifiable = True
                unverifiable_reasons.append(f"non-regular ignored path: {rel_norm}")
                return
            digest = sha256_path(abs_p)
        except OSError as exc:
            unverifiable = True
            unverifiable_reasons.append(f"unreadable ignored file {rel_norm}: {exc}")
            return

        matched_ref: Optional[str] = None
        any_ref_exists = False
        for ref_wt in reference_worktrees:
            ref_abs = os.path.join(ref_wt, rel_norm)
            if os.path.lexists(ref_abs):
                any_ref_exists = True
                try:
                    if os.path.islink(abs_p) == os.path.islink(ref_abs) and sha256_path(ref_abs) == digest:
                        matched_ref = ref_wt
                        break
                except OSError:
                    continue

        if matched_ref is not None:
            identical.append(
                {
                    "path": rel_norm,
                    "sha256": digest,
                    "matched_ref": matched_ref,
                }
            )
        else:
            unique.append(
                {
                    "path": rel_norm,
                    "sha256": digest,
                    "reason": "differs_from_main" if any_ref_exists else "unique",
                }
            )

    walked_count = 0
    collapsed_env_probe_dirs: List[str] = []
    for raw_rel in ignored_relpaths:
        if is_collapsed_regenerable_cache_dir(raw_rel, wt_path):
            if not is_collapsed_dependency_dir(raw_rel, wt_path):
                rel_dir = normalize_relpath(raw_rel).rstrip("/")
                if rel_dir and rel_dir not in collapsed_env_probe_dirs:
                    collapsed_env_probe_dirs.append(rel_dir)
            continue
        rel = normalize_relpath(raw_rel).rstrip("/")
        if not rel:
            continue
        abs_p = os.path.join(wt_path, rel)
        if not os.path.lexists(abs_p):
            continue
        if os.path.islink(abs_p) or os.path.isfile(abs_p):
            evaluate_file(rel, abs_p)
        elif os.path.isdir(abs_p):
            stack = [(rel, abs_p)]
            while stack:
                cur_rel, cur_abs = stack.pop()
                try:
                    with os.scandir(cur_abs) as it:
                        for entry in it:
                            child_rel = f"{cur_rel}/{entry.name}"
                            if entry.is_symlink() or entry.is_file(follow_symlinks=False):
                                if is_regenerable_noise_file(child_rel):
                                    continue
                                walked_count += 1
                                if walked_count > MAX_IGNORED_DIR_WALK_FILES:
                                    unverifiable = True
                                    unverifiable_reasons.append(
                                        f"non-cache ignored dir exceeds {MAX_IGNORED_DIR_WALK_FILES} files ({rel})"
                                    )
                                    break
                                evaluate_file(child_rel, entry.path)
                            elif entry.is_dir(follow_symlinks=False):
                                stack.append((child_rel, entry.path))
                            else:
                                unverifiable = True
                                unverifiable_reasons.append(f"special file in ignored dir: {child_rel}")
                        if unverifiable and walked_count > MAX_IGNORED_DIR_WALK_FILES:
                            break
                except OSError as exc:
                    unverifiable = True
                    unverifiable_reasons.append(f"cannot scan ignored dir {cur_rel}: {exc}")

    # --ignored=matching may collapse project build/cache dirs like "dist/" or "build/".
    # Probe only those skipped non-dependency cache dirs for .env* without walking node_modules/.venv.
    if collapsed_env_probe_dirs:
        chunk_size = 50
        for i in range(0, len(collapsed_env_probe_dirs), chunk_size):
            specs = build_collapsed_env_probe_pathspecs(collapsed_env_probe_dirs[i : i + chunk_size])
            env_files = run_git(
                wt_path,
                ["ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", *specs],
                binary=True,
            )
            if env_files.returncode != 0 or env_files.stderr.strip():
                unverifiable = True
                unverifiable_reasons.append("cannot enumerate ignored .env files: " + os.fsdecode(env_files.stderr).strip())
            else:
                for raw in env_files.stdout.split(b"\x00"):
                    if not raw:
                        continue
                    rel = os.fsdecode(raw)
                    if rel != normalize_relpath(rel):
                        unverifiable = True
                        unverifiable_reasons.append(f"ambiguous ignored path: {rel}")
                        continue
                    evaluate_file(rel, os.path.join(wt_path, rel))

    identical.sort(key=lambda x: x["path"])
    unique.sort(key=lambda x: x["path"])
    return {
        "identical_ignored": identical,
        "unique_ignored": unique,
        "unverifiable_ignored": unverifiable,
        "unverifiable_reasons": unverifiable_reasons,
        "newest_mtime": newest_mtime,
    }


def get_branch_reflog_info(repo: str, branch: str) -> Dict[str, Any]:
    proc = run_git(
        repo,
        ["reflog", "show", "--date=unix", "-n", "2", "--format=%gd%x00%gs", f"refs/heads/{branch}"],
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {"readable": False, "newest_ts": None, "entry_count": 0, "only_created": False}

    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    newest_ts: Optional[int] = None
    first_msg = ""
    for idx, line in enumerate(lines):
        parts = line.split("\x00", 1)
        gd = parts[0]
        gs = parts[1] if len(parts) > 1 else ""
        if idx == 0:
            first_msg = gs
            m = re.search(r"@\{(\d+)\}", gd)
            if m:
                newest_ts = int(m.group(1))

    only_created = len(lines) == 1 and first_msg.startswith("branch: Created from")
    return {
        "readable": newest_ts is not None,
        "newest_ts": newest_ts,
        "entry_count": len(lines),
        "only_created": only_created,
    }


def evaluate_idle(
    now: float,
    idle_seconds: int,
    signals: Sequence[Tuple[str, Optional[float]]],
) -> Tuple[bool, Optional[int], List[str]]:
    missing: List[str] = []
    ages: List[float] = []
    for name, ts in signals:
        if ts is None:
            missing.append(name)
        else:
            ages.append(now - ts)
    if missing or not ages:
        return False, None, missing
    min_age = min(ages)
    return min_age > idle_seconds, int(min_age), []


def inspect_branch(
    ctx: Dict[str, Any],
    branch: str,
    tip_sha: str,
    upstream_track: str,
    now: float,
    idle_seconds: int,
) -> Dict[str, Any]:
    repo = ctx["active_worktree"]
    base_sha = ctx["base_sha"]

    commit_ct_proc = run_git(repo, ["log", "-1", "--format=%ct", f"refs/heads/{branch}"])
    commit_ct = int(commit_ct_proc.stdout.strip()) if commit_ct_proc.returncode == 0 and commit_ct_proc.stdout.strip().isdigit() else None
    reflog_info = get_branch_reflog_info(repo, branch)

    idle, min_age, missing_signals = evaluate_idle(
        now,
        idle_seconds,
        [("reflog", reflog_info["newest_ts"]), ("commit", commit_ct)],
    )

    is_untouched = (base_sha is not None and tip_sha == base_sha) or reflog_info["only_created"]

    merged = False
    cherry_equivalent = False
    ahead_count = 0
    behind_count = 0
    upstream_gone = "[gone]" in upstream_track

    if base_sha:
        anc = run_git(repo, ["merge-base", "--is-ancestor", tip_sha, base_sha])
        merged = anc.returncode == 0

        lr = run_git(repo, ["rev-list", "--left-right", "--count", f"{base_sha}...{tip_sha}"])
        if lr.returncode == 0:
            parts = lr.stdout.strip().split()
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                behind_count = int(parts[0])
                ahead_count = int(parts[1])

        if not merged and not is_untouched and ahead_count > 0:
            ch = run_git(repo, ["cherry", base_sha, tip_sha])
            if ch.returncode == 0:
                ch_lines = [ln for ln in ch.stdout.splitlines() if ln.strip()]
                if ch_lines and all(ln.startswith("-") for ln in ch_lines):
                    cherry_equivalent = True

    green_reason: Optional[str] = None
    if not is_untouched:
        if merged:
            green_reason = "merged_into_base"
        elif base_sha and upstream_gone and ahead_count == 0:
            green_reason = "upstream_gone_0_ahead"

    qualifies_green = idle and (green_reason is not None)
    reasons: List[str] = []
    if qualifies_green and green_reason:
        reasons.append(green_reason)
    else:
        if is_untouched:
            reasons.append("untouched_branch")
        if not idle:
            reasons.append("hot_or_unreadable_signal")
            for sig in missing_signals:
                reasons.append(f"missing_signal:{sig}")
        if not is_untouched and green_reason is None:
            if cherry_equivalent:
                reasons.append("patch_equivalent_cherry")
            reasons.append("unmerged_commits")

    preview: Dict[str, Any] = {}
    if not qualifies_green and base_sha and ahead_count > 0:
        log_proc = run_git(repo, ["log", "-n", "8", "--oneline", f"{base_sha}..{tip_sha}"])
        diff_proc = run_git(repo, ["diff", "--stat", f"{base_sha}...{tip_sha}"])
        diff_lines = diff_proc.stdout.splitlines() if diff_proc.returncode == 0 else []
        preview = {
            "commits_ahead": [ln for ln in log_proc.stdout.splitlines() if ln.strip()] if log_proc.returncode == 0 else [],
            "diff_stat": "\n".join(diff_lines[:25]),
            "diff_stat_truncated": len(diff_lines) > 25,
        }

    return {
        "branch": branch,
        "tip_sha": tip_sha,
        "upstream_track": upstream_track,
        "upstream_gone": upstream_gone,
        "ahead_count": ahead_count,
        "behind_count": behind_count,
        "merged": merged,
        "cherry_equivalent": cherry_equivalent,
        "is_untouched": is_untouched,
        "idle": idle,
        "min_age_seconds": min_age,
        "missing_signals": missing_signals,
        "reflog_ts": reflog_info["newest_ts"],
        "commit_ct": commit_ct,
        "qualifies_green": qualifies_green,
        "green_reason": green_reason,
        "reasons": reasons,
        "preview": preview,
    }


def list_local_branches(repo: str) -> List[Tuple[str, str, str]]:
    proc = run_git(
        repo,
        [
            "for-each-ref",
            "--format=%(refname:short)%00%(objectname)%00%(upstream:track)",
            "refs/heads",
        ],
        check=True,
    )
    branches: List[Tuple[str, str, str]] = []
    for line in proc.stdout.splitlines():
        if not line:
            continue
        parts = line.split("\x00")
        if len(parts) >= 2:
            branches.append((parts[0], parts[1], parts[2] if len(parts) > 2 else ""))
    branches.sort(key=lambda x: x[0])
    return branches


def detect_worktree_remove_blockers(wt_path: str) -> List[str]:
    """Detect conditions (e.g. initialized submodules) that cause `git worktree remove` to fail."""
    blockers: List[str] = []
    gitmodules = os.path.join(wt_path, ".gitmodules")
    if os.path.isfile(gitmodules):
        proc = run_git(wt_path, ["submodule", "status"])
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                if not line.strip():
                    continue
                # Leading '-' indicates an uninitialized submodule; initialized ones block worktree remove.
                if not line.startswith("-"):
                    parts = line[1:].strip().split()
                    sub_path = parts[1] if len(parts) >= 2 else line.strip()
                    blockers.append(f"initialized_submodule:{sub_path}")
    return blockers


def detect_index_special_flags(wt_path: str) -> List[Dict[str, Any]]:
    """Detect skip-worktree and assume-unchanged index entries (excluding unmaterialized sparse-checkout entries)."""
    proc = run_git(wt_path, ["ls-files", "-v", "-z"], check=True, binary=True)
    sparse_proc = run_git(wt_path, ["config", "--bool", "--get", "core.sparseCheckout"])
    sparse_enabled = sparse_proc.returncode == 0 and sparse_proc.stdout.strip().lower() == "true"

    flagged: List[Tuple[str, List[str]]] = []
    seen_paths: Set[str] = set()
    for raw in proc.stdout.split(b"\x00"):
        if not raw or len(raw) < 3:
            continue
        tag = chr(raw[0])
        if raw[1:2] != b" ":
            continue
        is_skip_worktree = tag in ("S", "s")
        is_assume_unchanged = tag.islower()
        if not is_skip_worktree and not is_assume_unchanged:
            continue
        rel = normalize_relpath(raw[2:].decode("utf-8", "surrogateescape"))
        if not rel or rel in seen_paths:
            continue
        abs_p = os.path.join(wt_path, rel)
        if is_skip_worktree and not is_assume_unchanged and sparse_enabled and not os.path.lexists(abs_p):
            # Standard unmaterialized sparse-checkout path outside the sparse cone.
            continue
        seen_paths.add(rel)
        flags: List[str] = []
        if is_skip_worktree:
            flags.append("skip-worktree")
        if is_assume_unchanged:
            flags.append("assume-unchanged")
        flagged.append((rel, flags))

    if not flagged:
        return []

    index_meta: Dict[str, Tuple[str, str]] = {}
    flagged_paths = [p for p, _ in flagged]
    chunk_size = 200
    for i in range(0, len(flagged_paths), chunk_size):
        chunk = flagged_paths[i : i + chunk_size]
        s_proc = run_git(wt_path, ["ls-files", "-s", "-z", "--", *chunk], binary=True)
        if s_proc.returncode != 0:
            continue
        for entry in s_proc.stdout.split(b"\x00"):
            if not entry:
                continue
            tab_idx = entry.find(b"\t")
            if tab_idx == -1:
                continue
            meta = entry[:tab_idx].decode("ascii", "replace").split()
            rel_p = normalize_relpath(entry[tab_idx + 1 :].decode("utf-8", "surrogateescape"))
            if len(meta) >= 3 and rel_p not in index_meta:
                index_meta[rel_p] = (meta[0], meta[1])

    results: List[Dict[str, Any]] = []
    for rel, flags in sorted(flagged, key=lambda x: x[0]):
        abs_p = os.path.join(wt_path, rel)
        meta = index_meta.get(rel)
        if not os.path.lexists(abs_p):
            disk_state = "deleted"
        elif meta is None:
            disk_state = "unreadable"
        else:
            mode, expected_oid = meta
            try:
                st = os.lstat(abs_p)
                if mode == "160000":
                    disk_state = "submodule"
                elif mode == "120000":
                    if not os.path.islink(abs_p):
                        disk_state = "type_mismatch"
                    else:
                        link_target = os.fsencode(os.readlink(abs_p))
                        h_proc = run_git(wt_path, ["hash-object", "--stdin"], binary=True, input_bytes=link_target)
                        if h_proc.returncode != 0:
                            disk_state = "unreadable"
                        else:
                            actual_oid = h_proc.stdout.decode("ascii", "replace").strip()
                            disk_state = "identical" if actual_oid == expected_oid else "modified"
                elif mode in ("100644", "100755"):
                    if os.path.islink(abs_p) or not os.path.isfile(abs_p):
                        disk_state = "type_mismatch"
                    else:
                        exec_matches = (mode == "100755") == bool(st.st_mode & 0o111)
                        if not exec_matches:
                            disk_state = "modified"
                        else:
                            h_proc = run_git(wt_path, ["hash-object", "--", abs_p])
                            if h_proc.returncode != 0:
                                disk_state = "unreadable"
                            else:
                                actual_oid = h_proc.stdout.strip()
                                disk_state = "identical" if actual_oid == expected_oid else "modified"
                else:
                    disk_state = "unreadable"
            except OSError:
                disk_state = "unreadable"
        results.append({"path": rel, "flags": flags, "disk_state": disk_state})
    return results


def format_index_special_flags(entries: Sequence[Dict[str, Any]]) -> str:
    parts: List[str] = []
    for item in entries:
        flags_txt = "+".join(item.get("flags", []))
        state_txt = item.get("disk_state", "unknown")
        parts.append(f"{item['path']} ({flags_txt}, {state_txt})")
    return ", ".join(parts)


def detect_in_progress_git_ops(wt_path: str, *, include_index_lock: bool = True) -> List[Dict[str, Any]]:
    """Detect active Git operations or locks in a worktree's gitdir (fail-closed if unreadable)."""
    gd_proc = run_git(wt_path, ["rev-parse", "--git-dir"])
    if gd_proc.returncode != 0 or not gd_proc.stdout.strip():
        return [{"op": "unreadable_git_dir", "artifact": ".git", "branch": None}]
    raw_gd = gd_proc.stdout.strip()
    wt_git_dir = realpath_str(raw_gd if os.path.isabs(raw_gd) else os.path.join(wt_path, raw_gd))
    return detect_git_dir_ops(wt_git_dir, include_index_lock=include_index_lock)


def detect_git_dir_ops(wt_git_dir: str, *, include_index_lock: bool = True) -> List[Dict[str, Any]]:
    """Check the private gitdir even when its linked checkout is unavailable."""
    if not os.path.isdir(wt_git_dir):
        return [{"op": "unreadable_git_dir", "artifact": ".git", "branch": None}]

    def read_branch_hint(rel_file: str) -> Optional[str]:
        p = os.path.join(wt_git_dir, rel_file)
        if not os.path.isfile(p) or os.path.islink(p):
            return None
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as fh:
                raw_val = fh.readline().strip()
        except OSError:
            return None
        if not raw_val:
            return None
        if raw_val.startswith("refs/heads/"):
            return raw_val[len("refs/heads/") :]
        if raw_val == "detached HEAD" or raw_val.startswith("refs/"):
            return None
        if re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", raw_val):
            return None
        return raw_val

    ops: List[Dict[str, Any]] = []
    if os.path.lexists(os.path.join(wt_git_dir, "MERGE_HEAD")):
        ops.append({"op": "merge", "artifact": "MERGE_HEAD", "branch": None})

    rebase_merge = os.path.join(wt_git_dir, "rebase-merge")
    if os.path.lexists(rebase_merge):
        ops.append({"op": "rebase", "artifact": "rebase-merge", "branch": read_branch_hint("rebase-merge/head-name")})

    rebase_apply = os.path.join(wt_git_dir, "rebase-apply")
    if os.path.lexists(rebase_apply):
        is_am = os.path.lexists(os.path.join(rebase_apply, "applying")) and not os.path.lexists(
            os.path.join(rebase_apply, "rebasing")
        )
        ops.append(
            {
                "op": "am" if is_am else "rebase",
                "artifact": "rebase-apply",
                "branch": read_branch_hint("rebase-apply/head-name"),
            }
        )

    if os.path.lexists(os.path.join(wt_git_dir, "CHERRY_PICK_HEAD")):
        ops.append({"op": "cherry-pick", "artifact": "CHERRY_PICK_HEAD", "branch": None})

    if os.path.lexists(os.path.join(wt_git_dir, "REVERT_HEAD")):
        ops.append({"op": "revert", "artifact": "REVERT_HEAD", "branch": None})

    sequencer_dir = os.path.join(wt_git_dir, "sequencer")
    if os.path.isdir(sequencer_dir) and (
        os.path.lexists(os.path.join(sequencer_dir, "todo"))
        or os.path.lexists(os.path.join(sequencer_dir, "head"))
        or os.path.lexists(os.path.join(sequencer_dir, "abort-safety"))
    ):
        ops.append({"op": "sequencer", "artifact": "sequencer", "branch": None})

    bisect_log = os.path.join(wt_git_dir, "BISECT_LOG")
    bisect_start = os.path.join(wt_git_dir, "BISECT_START")
    if os.path.lexists(bisect_log) or os.path.lexists(bisect_start):
        bisect_artifact = "BISECT_LOG" if os.path.lexists(bisect_log) else "BISECT_START"
        ops.append({"op": "bisect", "artifact": bisect_artifact, "branch": read_branch_hint("BISECT_START")})

    if os.path.lexists(os.path.join(wt_git_dir, "HEAD.lock")):
        ops.append({"op": "head_lock", "artifact": "HEAD.lock", "branch": None})

    if include_index_lock:
        if os.path.lexists(os.path.join(wt_git_dir, "index.lock")):
            ops.append({"op": "index_lock", "artifact": "index.lock", "branch": None})
        try:
            with os.scandir(wt_git_dir) as it:
                next_locks = sorted(
                    entry.name
                    for entry in it
                    if entry.name.startswith("next-index-") and entry.name.endswith(".lock")
                )
        except OSError:
            ops.append({"op": "unreadable_git_dir", "artifact": ".git", "branch": None})
            next_locks = []
        for lock_name in next_locks:
            ops.append({"op": "index_lock", "artifact": lock_name, "branch": None})

    return ops


def format_in_progress_git_ops(ops: Sequence[Dict[str, Any]]) -> str:
    parts: List[str] = []
    for item in ops:
        op_name = str(item.get("op") or "unknown")
        artifact = str(item.get("artifact") or "")
        branch = item.get("branch")
        label = f"{op_name} on {branch}" if branch else op_name
        parts.append(f"{label} ({artifact})" if artifact else label)
    return ", ".join(parts)


def read_code_sync_marker(wt_path: str, git_common_dir: str) -> Optional[Dict[str, Any]]:
    """Fail-closed reader for a code-sync marker inside a linked worktree's private gitdir."""
    gd_proc = run_git(wt_path, ["rev-parse", "--git-dir"])
    if gd_proc.returncode != 0:
        return None
    raw_gd = gd_proc.stdout.strip()
    if not raw_gd:
        return None
    wt_git_dir = realpath_str(raw_gd if os.path.isabs(raw_gd) else os.path.join(wt_path, raw_gd))
    if wt_git_dir == git_common_dir:
        return None
    worktrees_admin_root = os.path.join(git_common_dir, "worktrees")
    if not is_subpath(wt_git_dir, worktrees_admin_root):
        return None
    marker_path = os.path.join(wt_git_dir, CODE_SYNC_MARKER_FILENAME)
    if not os.path.isfile(marker_path) or os.path.islink(marker_path):
        return None
    try:
        with open(marker_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        marker_sha = sha256_path(marker_path)
        marker_mtime = os.lstat(marker_path).st_mtime
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("schema_version") != CODE_SYNC_MARKER_SCHEMA_VERSION or data.get("created_by") != "code-sync":
        return None
    recorded_path = data.get("worktree_path")
    target_branch = data.get("target_branch")
    if not isinstance(recorded_path, str) or not isinstance(target_branch, str) or not target_branch.strip():
        return None
    if realpath_str(recorded_path) != realpath_str(wt_path):
        return None
    return {
        "path": marker_path,
        "target_branch": target_branch,
        "created_at": data.get("created_at"),
        "sha256": marker_sha,
        "mtime": marker_mtime,
    }


def prunable_git_dirs(git_common_dir: str) -> Dict[str, Optional[str]]:
    """Index exact back-pointers once per listing. Git can suffix duplicate basenames."""
    root = pathlib.Path(git_common_dir) / "worktrees"
    matches: Dict[str, Optional[str]] = {}
    try:
        if root.is_symlink():
            return {}
        for admin in root.iterdir():
            pointer = admin / "gitdir"
            if admin.is_symlink() or not admin.is_dir() or pointer.is_symlink() or not pointer.is_file():
                continue
            # A relative gitdir path is relative to this registration, not to the caller.
            raw = os.fsdecode(pointer.read_bytes()).rstrip("\r\n")
            path = os.path.normpath(admin / raw)
            matches[path] = str(admin) if path not in matches else None
    except OSError:
        return {}
    return matches


def worktree_operations(wt: Dict[str, Any]) -> List[Dict[str, Any]]:
    if wt["bare"]:
        return []
    if wt["prunable"] or not wt["exists"]:
        admin = wt.get("admin_dir")
        return detect_git_dir_ops(admin) if admin else []
    return detect_in_progress_git_ops(wt["path"])


def detached_head_blocker(ctx: Dict[str, Any], wt: Dict[str, Any]) -> Optional[str]:
    """A worktree's own HEAD and reflog disappear on removal. Do not count them as backups."""
    if wt["branch"]:
        return None
    if not wt["detached"] or not wt["head"]:
        return "unverifiable_head"
    proc = run_git(
        ctx["active_worktree"],
        ["--no-replace-objects", "for-each-ref", "--format=%(refname)", f"--contains={wt['head']}",
         "refs/heads", "refs/tags", "refs/remotes"],
    )
    if proc.returncode or proc.stderr.strip():
        return "unverifiable_head"
    if not set(proc.stdout.splitlines()).difference(ctx.get("deleting_refs", ())):
        return "unreferenced_head"
    return None


def admin_file_stamp(st: os.stat_result) -> Tuple[int, ...]:
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def inspect_prunable_worktree(
    ctx: Dict[str, Any], wt: Dict[str, Any], now: float, idle_seconds: int,
) -> Dict[str, Any]:
    """Prove that removing a missing checkout's private Git state is safe."""
    admin = wt.get("admin_dir")
    blockers: List[str] = []
    signals: List[Tuple[str, Optional[float]]] = []
    fingerprint: Dict[str, Any] = {}
    try:
        if not admin or not wt["prunable"] or wt["exists"] or not wt["head"]:
            raise RepoCleanError("unverifiable_registration")
        git_args = ["--no-replace-objects", f"--git-dir={admin}"]
        repo = ctx["active_worktree"]
        identity = run_git(repo, [*git_args, "rev-parse", "--git-common-dir", "--git-path", "index", "HEAD"])
        index = os.path.join(admin, "index")
        if (
            identity.returncode or identity.stderr.strip()
            or identity.stdout.splitlines() != [ctx["git_common_dir"], index, wt["head"]]
        ):
            raise RepoCleanError("unverifiable_registration")

        fingerprint["git_dir"] = admin
        stamps: Dict[str, Tuple[int, ...]] = {}
        for name in ("HEAD", "index", "gitdir", "commondir"):
            path = os.path.join(admin, name)
            st = os.lstat(path)
            if not stat.S_ISREG(st.st_mode):
                raise RepoCleanError("unverifiable_admin_file")
            stamps[path] = admin_file_stamp(st)
            fingerprint[name] = [*stamps[path], sha256_path(path)]
            if name in ("HEAD", "index"):
                signals.append((name, st.st_mtime))

        diff = run_git(
            repo,
            [*git_args, "diff-index", "--cached", "--quiet", "--no-ext-diff",
             "--ignore-submodules=none", wt["head"], "--"],
        )
        if diff.returncode == 1:
            blockers.append("staged_changes")
        elif diff.returncode or diff.stderr.strip():
            blockers.append("unverifiable_index")
        head_blocker = detached_head_blocker(ctx, wt)
        if head_blocker:
            blockers.append(head_blocker)
        ops = detect_git_dir_ops(admin)
        if ops:
            blockers.append(f"active git operation in progress ({format_in_progress_git_ops(ops)})")
        # An index writer can finish and drop its lock while the Git probes are running.
        if any(admin_file_stamp(os.lstat(path)) != before for path, before in stamps.items()):
            raise RepoCleanError("admin_state_changed_during_check")
        # lexists() alone also returns False for inaccessible paths.
        try:
            os.lstat(wt["raw_path"])
        except FileNotFoundError:
            pass
        else:
            raise RepoCleanError("checkout_path_exists")
    except OSError:
        blockers.append("unreadable_admin_state")
    except RepoCleanError as exc:
        blockers.append(str(exc))

    idle, min_age, _ = evaluate_idle(now, idle_seconds, signals)
    if signals and not idle:
        blockers.append("recent_admin_activity")
    zone = "green" if idle and not blockers else "yellow"
    preview = {
        "head_sha": wt["head"],
        "remove_blockers": blockers,
        "agent_guidance": "Reconnect an offline checkout or confirm its new path for git worktree repair before cleanup.",
    }
    return {
        "zone": zone,
        "green_basis": "prunable" if zone == "green" else None,
        "idle": idle,
        "min_age_seconds": min_age,
        "size_bytes": 0,
        "is_dirty": "staged_changes" in blockers,
        "dirty_digest": sha256_bytes(b""),
        "admin_fingerprint": fingerprint,
        "identical_ignored": [],
        "unique_ignored": [],
        "unverifiable_ignored": False,
        "unverifiable_reasons": [],
        "reasons": ["prunable_missing_dir", *blockers],
        "remove_blockers": blockers,
        "index_special_flags": [],
        "code_sync_carrier": False,
        "code_sync_marker_sha256": None,
        "code_sync_target_branch": None,
        "preview": preview,
    }


def inspect_worktree_state(
    ctx: Dict[str, Any],
    wt: Dict[str, Any],
    branch_infos: Dict[str, Dict[str, Any]],
    now: float,
    idle_seconds: int,
) -> Dict[str, Any]:
    wt_path = wt["path"]
    if wt["prunable"] or not wt["exists"]:
        return inspect_prunable_worktree(ctx, wt, now, idle_seconds)

    remove_blockers = detect_worktree_remove_blockers(wt_path)
    head_blocker = detached_head_blocker(ctx, wt)
    if head_blocker:
        remove_blockers.append(head_blocker)
    index_special_flags = detect_index_special_flags(wt_path)
    sync_marker = read_code_sync_marker(wt_path, ctx["git_common_dir"])
    is_code_sync_carrier = bool(
        sync_marker is not None
        and wt["branch"]
        and wt["branch"] == sync_marker["target_branch"]
    )
    status_proc = run_git(
        wt_path,
        ["status", "--porcelain=v1", "-z", "--ignored=matching", "--untracked-files=all"],
        check=True,
        binary=True,
    )
    non_ignored, ignored_paths = parse_status_porcelain_z(status_proc.stdout)
    is_dirty = len(non_ignored) > 0
    dirty_digest = compute_dirty_digest(wt_path, non_ignored)

    ignored_info = inspect_worktree_ignored_files(wt_path, ignored_paths, ctx["reference_worktrees"])

    # Gather idle signals.
    signals: List[Tuple[str, Optional[float]]] = []
    for git_file in ("index", "HEAD"):
        p_proc = run_git(wt_path, ["rev-parse", "--git-path", git_file])
        if p_proc.returncode == 0:
            raw_p = p_proc.stdout.strip()
            abs_gf = raw_p if os.path.isabs(raw_p) else os.path.join(wt_path, raw_p)
            try:
                signals.append((f"wt_{git_file}", os.lstat(abs_gf).st_mtime))
            except OSError:
                signals.append((f"wt_{git_file}", None))
        else:
            signals.append((f"wt_{git_file}", None))

    dirty_newest: Optional[float] = None
    for _, rel in non_ignored:
        abs_f = os.path.join(wt_path, rel)
        if os.path.lexists(abs_f):
            try:
                mt = os.lstat(abs_f).st_mtime
                if dirty_newest is None or mt > dirty_newest:
                    dirty_newest = mt
            except OSError:
                signals.append((f"dirty:{rel}", None))
    if dirty_newest is not None:
        signals.append(("dirty_files", dirty_newest))

    if ignored_info["newest_mtime"] is not None:
        signals.append(("ignored_files", ignored_info["newest_mtime"]))

    branch_name = wt["branch"]
    b_info = branch_infos.get(branch_name) if branch_name else None
    if b_info is not None:
        signals.append(("branch_reflog", b_info["reflog_ts"]))
        signals.append(("branch_commit", b_info["commit_ct"]))
    if is_code_sync_carrier and sync_marker is not None:
        signals.append(("code_sync_marker", sync_marker["mtime"]))

    idle, min_age, missing_signals = evaluate_idle(now, idle_seconds, signals)
    size_bytes = fast_dir_size_bytes(wt_path)

    base_sha = ctx["base_sha"]
    detached_at_base = bool(wt["detached"] and base_sha and wt["head"] == base_sha)
    mounted_branch_green = bool(b_info is not None and b_info["qualifies_green"])

    has_unique_ignored = len(ignored_info["unique_ignored"]) > 0 or ignored_info["unverifiable_ignored"]

    reasons: List[str] = []
    green_basis: Optional[str] = None
    if (
        not is_dirty
        and idle
        and not has_unique_ignored
        and not remove_blockers
        and not index_special_flags
        and (detached_at_base or mounted_branch_green or is_code_sync_carrier)
    ):
        zone = "green"
        if is_code_sync_carrier:
            green_basis = "code_sync_carrier"
            reasons.append("stale_code_sync_worktree")
        elif detached_at_base:
            green_basis = "detached_at_base"
            reasons.append("clean_detached_at_base")
        elif b_info and b_info["green_reason"]:
            green_basis = "mounted_merged"
            reasons.append(f"clean_mounted_{b_info['green_reason']}")
        if ignored_info["identical_ignored"]:
            reasons.append("has_identical_ignored_copies")
    else:
        zone = "yellow"
        if is_code_sync_carrier:
            reasons.append("stale_code_sync_worktree")
        if any(b.startswith("initialized_submodule:") for b in remove_blockers):
            reasons.append("contains_submodules")
        if head_blocker:
            reasons.append(head_blocker)
        if index_special_flags:
            reasons.append("index_special_flags")
        if is_dirty:
            reasons.append("dirty_worktree")
        if not idle:
            reasons.append("hot_or_unreadable_signal")
            for sig in missing_signals:
                reasons.append(f"missing_signal:{sig}")
        if ignored_info["unique_ignored"]:
            reasons.append("unique_or_modified_ignored_files")
        if ignored_info["unverifiable_ignored"]:
            reasons.append("unverifiable_ignored_files")
        if wt["detached"] and not detached_at_base:
            reasons.append("detached_not_at_base")
        if branch_name and not mounted_branch_green and not is_code_sync_carrier:
            if b_info is None:
                reasons.append("protected_branch_mounted")
            else:
                if b_info["is_untouched"]:
                    reasons.append("untouched_branch")
                elif b_info["green_reason"] is None:
                    if b_info["cherry_equivalent"]:
                        reasons.append("patch_equivalent_cherry_branch")
                    reasons.append("unmerged_branch")

    preview: Dict[str, Any] = {}
    if zone == "yellow":
        if is_dirty:
            diff_stat = run_git(wt_path, ["diff", "--stat"]).stdout.splitlines()
            preview["status_entries"] = [f"{c} {p}" for c, p in non_ignored[:20]]
            preview["status_truncated"] = len(non_ignored) > 20
            preview["diff_stat"] = "\n".join(diff_stat[:20])
        if ignored_info["unique_ignored"]:
            preview["unique_ignored_files"] = [
                {"path": x["path"], "reason": x["reason"]} for x in ignored_info["unique_ignored"]
            ]
        if ignored_info["unverifiable_reasons"]:
            preview["unverifiable_reasons"] = ignored_info["unverifiable_reasons"]
        if remove_blockers:
            preview["remove_blockers"] = remove_blockers
        if head_blocker:
            preview["head_sha"] = wt["head"]
        if index_special_flags:
            preview["index_special_flags"] = index_special_flags
        if b_info is not None and b_info["cherry_equivalent"] and b_info["preview"]:
            preview["branch_preview"] = b_info["preview"]

    return {
        "zone": zone,
        "green_basis": green_basis,
        "idle": idle,
        "min_age_seconds": min_age,
        "size_bytes": size_bytes,
        "is_dirty": is_dirty,
        "dirty_digest": dirty_digest,
        "identical_ignored": ignored_info["identical_ignored"],
        "unique_ignored": ignored_info["unique_ignored"],
        "unverifiable_ignored": ignored_info["unverifiable_ignored"],
        "unverifiable_reasons": ignored_info["unverifiable_reasons"],
        "remove_blockers": remove_blockers,
        "index_special_flags": index_special_flags,
        "code_sync_carrier": is_code_sync_carrier,
        "code_sync_marker_sha256": sync_marker["sha256"] if (is_code_sync_carrier and sync_marker) else None,
        "code_sync_target_branch": sync_marker["target_branch"] if (is_code_sync_carrier and sync_marker) else None,
        "reasons": reasons,
        "preview": preview,
    }


def git_tree_blobs(repo: str, tree_ref: str, paths: Sequence[str]) -> Dict[str, Tuple[str, str]]:
    """Return {relpath: (mode, oid)} for the given paths in tree_ref."""
    if not paths:
        return {}
    result: Dict[str, Tuple[str, str]] = {}
    # Chunk paths to avoid OS argv limits.
    chunk_size = 200
    for i in range(0, len(paths), chunk_size):
        chunk = list(paths[i : i + chunk_size])
        proc = run_git(repo, ["ls-tree", "-z", tree_ref, "--", *chunk], binary=True)
        if proc.returncode != 0:
            continue
        for entry in proc.stdout.split(b"\x00"):
            if not entry:
                continue
            tab_idx = entry.find(b"\t")
            if tab_idx == -1:
                continue
            meta = entry[:tab_idx].decode("ascii", "replace").split()
            path = normalize_relpath(entry[tab_idx + 1 :].decode("utf-8", "surrogateescape"))
            if len(meta) >= 3:
                result[path] = (meta[0], meta[2])
    return result


def parse_stash_tracked_diff(repo: str, parent_sha: str, stash_oid: str) -> Optional[List[Tuple[str, str]]]:
    """Return list of (status, path) between stash^1 and stash, or None on error."""
    proc = run_git(repo, ["diff", "--name-status", "-z", "--no-renames", parent_sha, stash_oid], binary=True)
    if proc.returncode != 0:
        return None
    tokens = proc.stdout.split(b"\x00")
    changes: List[Tuple[str, str]] = []
    i = 0
    while i + 1 < len(tokens):
        status_b = tokens[i]
        path_b = tokens[i + 1]
        i += 2
        if not status_b:
            break
        status = status_b.decode("ascii", "replace")
        path = normalize_relpath(path_b.decode("utf-8", "surrogateescape"))
        changes.append((status, path))
    return changes


def list_stash_untracked_tree(repo: str, stash_oid: str) -> Dict[str, Tuple[str, str]]:
    check = run_git(repo, ["rev-parse", "--verify", "--quiet", f"{stash_oid}^3"])
    if check.returncode != 0:
        return {}
    proc = run_git(repo, ["ls-tree", "-r", "-z", f"{stash_oid}^3"], binary=True)
    if proc.returncode != 0:
        return {}
    result: Dict[str, Tuple[str, str]] = {}
    for entry in proc.stdout.split(b"\x00"):
        if not entry:
            continue
        tab_idx = entry.find(b"\t")
        if tab_idx == -1:
            continue
        meta = entry[:tab_idx].decode("ascii", "replace").split()
        path = normalize_relpath(entry[tab_idx + 1 :].decode("utf-8", "surrogateescape"))
        if len(meta) >= 3:
            result[path] = (meta[0], meta[2])
    return result


def stash_exact_matches_target(
    repo: str,
    stash_oid: str,
    tracked_changes: Sequence[Tuple[str, str]],
    index_sha: Optional[str],
    index_changes: Optional[Sequence[Tuple[str, str]]],
    untracked_blobs: Dict[str, Tuple[str, str]],
    target_sha: str,
) -> bool:
    """Strictly prove every working-tree, staged-index (stash^2), and untracked (stash^3) change is identical on target_sha."""
    def split_changes(changes: Sequence[Tuple[str, str]]) -> Optional[Tuple[List[str], List[str]]]:
        present: List[str] = []
        deleted: List[str] = []
        for status, path in changes:
            if status == "D":
                deleted.append(path)
            elif status in ("A", "M", "T"):
                present.append(path)
            else:
                return None
        return present, deleted

    wt_split = split_changes(tracked_changes)
    if wt_split is None:
        return False
    wt_present, wt_deleted = wt_split

    idx_present: List[str] = []
    idx_deleted: List[str] = []
    if index_sha is not None:
        if index_changes is None:
            return False
        idx_split = split_changes(index_changes)
        if idx_split is None:
            return False
        idx_present, idx_deleted = idx_split

    all_paths = sorted(
        set(wt_present) | set(wt_deleted) | set(idx_present) | set(idx_deleted) | set(untracked_blobs.keys())
    )
    if not all_paths:
        return True

    stash_blobs = git_tree_blobs(repo, stash_oid, wt_present)
    index_blobs = git_tree_blobs(repo, index_sha, idx_present) if (index_sha and idx_present) else {}
    target_blobs = git_tree_blobs(repo, target_sha, all_paths)

    for p in wt_present:
        if p not in stash_blobs or target_blobs.get(p) != stash_blobs[p]:
            return False
    for p in wt_deleted:
        if p in target_blobs:
            return False
    for p in idx_present:
        if p not in index_blobs or target_blobs.get(p) != index_blobs[p]:
            return False
    for p in idx_deleted:
        if p in target_blobs:
            return False
    for p, expected in untracked_blobs.items():
        if target_blobs.get(p) != expected:
            return False
    return True


def list_stashes_live(repo: str) -> List[Dict[str, Any]]:
    check = run_git(repo, ["rev-parse", "--verify", "--quiet", "refs/stash"])
    if check.returncode != 0:
        return []
    proc = run_git(repo, ["log", "-g", "--format=%H%x00%gd%x00%ct%x00%gs", "refs/stash"])
    if proc.returncode != 0:
        return []
    stashes: List[Dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\x00")
        if len(parts) < 4:
            continue
        oid, reflog_sel, ct_str, subject = parts[0], parts[1], parts[2], parts[3]
        m = re.search(r"stash@\{(\d+)\}", reflog_sel)
        idx = int(m.group(1)) if m else len(stashes)
        stashes.append(
            {
                "oid": oid,
                "selector": f"stash@{{{idx}}}",
                "index": idx,
                "commit_ct": int(ct_str) if ct_str.isdigit() else None,
                "subject": subject,
            }
        )
    return stashes


def drop_stash_by_oid(repo: str, oid: str, *, dry_run: bool = False) -> Tuple[Optional[str], Optional[str]]:
    """Return the verified selector or a skip reason. Never reuse a previous drop's positions."""
    live = run_git(repo, ["stash", "list", "--format=%H"], check=True).stdout.splitlines()
    if oid not in live:
        return None, "already_gone"
    if live.count(oid) != 1:
        return None, "drifted: ambiguous duplicate stash OID"
    selector = f"stash@{{{live.index(oid)}}}"
    if dry_run:
        return selector, None

    current = run_git(repo, ["rev-parse", "--verify", "--quiet", selector])
    if current.returncode or current.stdout.strip() != oid:
        return None, "drifted: stash position changed before drop"

    # Git accepts a reflog selector, not an expected OID. An independent push
    # can still race the final lookup. Check Git's actual drop receipt before
    # crediting the selection, and put an unexpected object back immediately.
    drop = run_git(repo, ["stash", "drop", selector], check=True)
    reported = re.findall(r"(?<![0-9a-f])(?:[0-9a-f]{40}|[0-9a-f]{64})(?![0-9a-f])", drop.stdout)
    if len(reported) != 1:
        raise RepoCleanError(f"Cannot verify dropped stash for {selector} (expected {oid}): {drop.stdout.strip()}")
    actual = reported[0]
    if actual != oid:
        subject = run_git(repo, ["show", "-s", "--format=%s", actual]).stdout.strip()
        restore = run_git(repo, ["stash", "store", "-m", subject or "repo-clean recovery", actual])
        restored = run_git(repo, ["stash", "list", "--format=%H"])
        if restore.returncode or restored.returncode or actual not in restored.stdout.splitlines():
            raise RepoCleanError(
                f"Stash changed during drop of {oid}. Could not verify restoration of {actual}. "
                f"Check the stash list and recover with git stash store {actual} if missing. {restore.stderr.strip()}"
            )
        raise RepoCleanError(f"Stash changed during drop of {oid}. Restored unexpected stash {actual} to the top.")
    if oid in run_git(repo, ["stash", "list", "--format=%H"], check=True).stdout.splitlines():
        raise RepoCleanError(f"Stash {oid} is still present after drop of {selector}. Inspect the stash list.")
    return selector, None


def scan_stashes(ctx: Dict[str, Any], now: float, idle_seconds: int) -> List[Dict[str, Any]]:
    repo = ctx["active_worktree"]
    targets: List[Tuple[str, str, str]] = []
    if ctx["base_sha"]:
        targets.append(("base", ctx["base_branch"] or "base", ctx["base_sha"]))
    if ctx["head_sha"] and ctx["head_sha"] != ctx["base_sha"]:
        targets.append(("head", "HEAD", ctx["head_sha"]))

    items: List[Dict[str, Any]] = []
    for st in list_stashes_live(repo):
        oid = st["oid"]
        idle, min_age, missing_signals = evaluate_idle(now, idle_seconds, [("stash_commit", st["commit_ct"])])

        parent_proc = run_git(repo, ["rev-parse", "--verify", "--quiet", f"{oid}^1"])
        parent_sha = parent_proc.stdout.strip() if parent_proc.returncode == 0 else None
        index_proc = run_git(repo, ["rev-parse", "--verify", "--quiet", f"{oid}^2"])
        index_sha = index_proc.stdout.strip() if index_proc.returncode == 0 else None
        tracked_changes = parse_stash_tracked_diff(repo, parent_sha, oid) if parent_sha else None
        index_changes = parse_stash_tracked_diff(repo, parent_sha, index_sha) if (parent_sha and index_sha) else ([] if index_sha is None else None)
        untracked_blobs = list_stash_untracked_tree(repo, oid)

        empty_stash = (
            tracked_changes is not None
            and index_changes is not None
            and len(tracked_changes) == 0
            and len(index_changes) == 0
            and len(untracked_blobs) == 0
        )
        matched_target: Optional[str] = None
        matched_target_kind: Optional[str] = None
        matched_target_sha: Optional[str] = None
        if not empty_stash and tracked_changes is not None and index_changes is not None:
            for kind, label, t_sha in targets:
                if stash_exact_matches_target(repo, oid, tracked_changes, index_sha, index_changes, untracked_blobs, t_sha):
                    matched_target = label
                    matched_target_kind = kind
                    matched_target_sha = t_sha
                    break

        reasons: List[str] = []
        if idle and (empty_stash or matched_target is not None):
            zone = "green"
            reasons.append("empty_stash" if empty_stash else f"exact_blob_match:{matched_target}")
        else:
            zone = "yellow"
            if not idle:
                reasons.append("hot_or_unreadable_signal")
                for sig in missing_signals:
                    reasons.append(f"missing_signal:{sig}")
            if not empty_stash and matched_target is None:
                reasons.append("unique_or_diverged_patch")

        preview: Dict[str, Any] = {}
        if zone == "yellow":
            stat_proc = run_git(repo, ["stash", "show", "--stat", oid])
            stat_lines = stat_proc.stdout.splitlines() if stat_proc.returncode == 0 else []
            staged_stat_lines: List[str] = []
            if parent_sha and index_sha and index_changes:
                idx_stat_proc = run_git(repo, ["diff", "--stat", parent_sha, index_sha])
                if idx_stat_proc.returncode == 0:
                    staged_stat_lines = idx_stat_proc.stdout.splitlines()
            preview = {
                "subject": st["subject"],
                "diff_stat": "\n".join(stat_lines[:25]),
                "diff_stat_truncated": len(stat_lines) > 25,
                "staged_diff_stat": "\n".join(staged_stat_lines[:25]) if staged_stat_lines else "",
                "untracked_files": sorted(untracked_blobs.keys())[:20],
                "untracked_truncated": len(untracked_blobs) > 20,
            }

        items.append(
            {
                "zone": zone,
                "category": "stash",
                "name": st["selector"],
                "path": None,
                "size_bytes": 0,
                "idle": idle,
                "min_age_seconds": min_age,
                "reasons": reasons,
                "fingerprint": {
                    "oid": oid,
                    "zone": zone,
                    "empty_stash": empty_stash,
                    "matched_target": matched_target,
                    "matched_target_kind": matched_target_kind,
                    "matched_target_sha": matched_target_sha,
                },
                "details": {
                    "oid": oid,
                    "selector_at_scan": st["selector"],
                    "subject": st["subject"],
                    "tracked_file_count": len(tracked_changes) if tracked_changes is not None else None,
                    "staged_file_count": len(index_changes) if index_changes is not None else None,
                    "untracked_file_count": len(untracked_blobs),
                    "matched_target": matched_target,
                },
                "preview": preview,
            }
        )
    return items


def classify_scratch_or_temp(relpath: str) -> Optional[str]:
    """Return 'temp_green' | 'swap_yellow' | 'scratch_yellow' | None."""
    norm = normalize_relpath(relpath).rstrip("/")
    if not norm or is_protected_persistent_path(norm):
        return None
    base = norm.split("/")[-1]
    lower_base = base.lower()

    for suf in TEMP_GREEN_SUFFIXES:
        if lower_base.endswith(suf):
            return "temp_green"
    for suf in SWAP_YELLOW_SUFFIXES:
        if lower_base.endswith(suf):
            return "swap_yellow"

    for d in AI_SCRATCH_DIRS:
        if norm == d or norm.startswith(d + "/"):
            return "scratch_yellow"

    if is_general_excluded_doc(norm):
        return None

    for prefix in AI_SCRATCH_NAME_PREFIXES:
        if base.startswith(prefix):
            return "scratch_yellow"
    for sub in AI_SCRATCH_NAME_SUBSTRINGS:
        if sub in base:
            return "scratch_yellow"
    return None


def read_bounded_preview(abs_path: str, max_lines: int, max_bytes: int) -> Dict[str, Any]:
    if os.path.isdir(abs_path) and not os.path.islink(abs_path):
        try:
            entries = sorted(os.listdir(abs_path))
        except OSError as exc:
            return {"is_dir": True, "error": str(exc)}
        return {
            "is_dir": True,
            "entries": entries[:20],
            "truncated": len(entries) > 20,
        }
    try:
        with open(abs_path, "rb") as fh:
            raw = fh.read(max_bytes + 1)
    except OSError as exc:
        return {"error": str(exc)}
    truncated_bytes = len(raw) > max_bytes
    raw = raw[:max_bytes]
    if b"\x00" in raw:
        return {"binary": True}
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    truncated_lines = len(lines) > max_lines
    return {
        "binary": False,
        "text": "\n".join(lines[:max_lines]),
        "truncated": truncated_bytes or truncated_lines,
    }


def list_tracked_paths(wt_path: str) -> Set[str]:
    proc = run_git(wt_path, ["ls-files", "-z"], binary=True)
    if proc.returncode != 0:
        return set()
    return {
        normalize_relpath(tok.decode("utf-8", "surrogateescape"))
        for tok in proc.stdout.split(b"\x00")
        if tok
    }


def scan_scratch_and_temp_files(
    ctx: Dict[str, Any],
    kept_worktrees: Sequence[str],
    all_registered_worktree_paths: Sequence[str],
    now: float,
    idle_seconds: int,
    max_scratch_previews: int,
    max_preview_lines: int,
    max_preview_bytes: int,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    seen_abs: Set[str] = set()

    for wt_path in kept_worktrees:
        if not os.path.isdir(wt_path):
            continue
        tracked = list_tracked_paths(wt_path)
        candidate_rels: Set[str] = set()

        other_registered_worktrees = [rw for rw in all_registered_worktree_paths if rw != wt_path]

        # 1. All untracked, non-ignored files via Git (fast, skips node_modules/.venv).
        untracked_proc = run_git(wt_path, ["ls-files", "--others", "--exclude-standard", "-z"], binary=True)
        if untracked_proc.returncode == 0:
            for tok in untracked_proc.stdout.split(b"\x00"):
                if not tok:
                    continue
                rel = normalize_relpath(tok.decode("utf-8", "surrogateescape"))
                # Collapse paths under .claude/worktrees/<child>/... or .worktrees/<child>/...
                # to the top-level orphaned entry so Step 1 and Step 2 never double-list.
                for wt_container in (".claude/worktrees/", ".worktrees/"):
                    if rel.startswith(wt_container):
                        rest = rel[len(wt_container) :]
                        top_child = rest.split("/", 1)[0]
                        rel = f"{wt_container}{top_child}"
                        break
                if classify_scratch_or_temp(rel) is not None:
                    candidate_rels.add(rel)

        # 1b. Also pick up individual ignored temp/swap files (e.g. *.swp, *.orig
        #     listed in .gitignore) without walking ignored cache dirs.
        ign_proc = run_git(
            wt_path,
            ["status", "--porcelain=v1", "-z", "--ignored=traditional"],
            binary=True,
        )
        if ign_proc.returncode == 0:
            _, ign_paths = parse_status_porcelain_z(ign_proc.stdout)
            for rel in ign_paths:
                if rel.endswith("/"):
                    continue
                if classify_scratch_or_temp(rel) in ("temp_green", "swap_yellow"):
                    candidate_rels.add(rel)

        # 2. Explicitly probe known AI scratch directories (even when gitignored),
        #    deduplicating against registered Git worktrees and tracked files.
        for scratch_dir in AI_SCRATCH_DIRS:
            abs_dir = os.path.join(wt_path, scratch_dir)
            if not os.path.isdir(abs_dir) or os.path.islink(abs_dir):
                continue
            if scratch_dir in (".claude/worktrees", ".worktrees"):
                # Inspect immediate children so orphaned folders are flagged per-entry
                # and registered Git worktrees are skipped cleanly.
                try:
                    with os.scandir(abs_dir) as it:
                        for entry in it:
                            entry_abs = realpath_str(entry.path)
                            if any(path_overlap(entry_abs, rw) for rw in other_registered_worktrees):
                                continue
                            rel = normalize_relpath(f"{scratch_dir}/{entry.name}")
                            if rel in tracked or any(t.startswith(rel + "/") for t in tracked):
                                continue
                            if is_protected_persistent_path(rel):
                                continue
                            candidate_rels.add(rel)
                except OSError:
                    continue
            else:
                stack = [(scratch_dir, abs_dir)]
                while stack:
                    cur_rel, cur_abs = stack.pop()
                    try:
                        with os.scandir(cur_abs) as it:
                            for entry in it:
                                child_rel = normalize_relpath(f"{cur_rel}/{entry.name}")
                                child_abs = realpath_str(entry.path)
                                if any(path_overlap(child_abs, rw) for rw in other_registered_worktrees):
                                    continue
                                if is_protected_persistent_path(child_rel):
                                    continue
                                if entry.is_symlink() or entry.is_file(follow_symlinks=False):
                                    if child_rel not in tracked:
                                        candidate_rels.add(child_rel)
                                elif entry.is_dir(follow_symlinks=False):
                                    stack.append((child_rel, entry.path))
                    except OSError:
                        continue

        for rel in sorted(candidate_rels):
            abs_p = os.path.join(wt_path, rel)
            norm_abs = os.path.normpath(abs_p)
            if norm_abs in seen_abs or not os.path.lexists(abs_p):
                continue
            # A relocated checkout can still have a .git file before Git knows its new path.
            if os.path.lexists(os.path.join(abs_p, ".git")):
                continue
            if rel in tracked or any(t.startswith(rel + "/") for t in tracked):
                continue
            if is_protected_persistent_path(rel):
                continue
            if any(
                path_overlap(realpath_str(abs_p), rw)
                for rw in all_registered_worktree_paths
                if rw != wt_path
            ):
                continue

            kind = classify_scratch_or_temp(rel)
            if kind is None:
                continue
            seen_abs.add(norm_abs)

            is_dir = os.path.isdir(abs_p) and not os.path.islink(abs_p)
            max_mtime_ns = max_tree_mtime_ns(abs_p)
            mtime = (max_mtime_ns / 1_000_000_000.0) if max_mtime_ns is not None else None
            idle, min_age, missing_signals = evaluate_idle(now, idle_seconds, [("mtime", mtime)])
            size_bytes = dir_size_bytes(abs_p)

            try:
                st = os.lstat(abs_p)
                mtime_ns = st.st_mtime_ns
            except OSError:
                mtime_ns = None

            file_sha: Optional[str] = None
            if not is_dir:
                try:
                    file_sha = sha256_path(abs_p)
                except OSError:
                    file_sha = None

            if kind == "temp_green":
                category = "temp_file"
                zone = "green" if idle else "yellow"
                reasons = ["idle_temp_leftover"] if idle else ["hot_temp_leftover"]
            elif kind == "swap_yellow":
                category = "temp_file"
                zone = "yellow"
                reasons = ["editor_swap_file"] + ([] if idle else ["hot"])
            else:
                category = "scratch_file"
                zone = "yellow"
                reasons = ["ai_scratch_candidate"] + ([] if idle else ["hot"])
            for sig in missing_signals:
                reasons.append(f"missing_signal:{sig}")

            items.append(
                {
                    "zone": zone,
                    "category": category,
                    "name": rel,
                    "path": abs_p,
                    "size_bytes": size_bytes,
                    "idle": idle,
                    "min_age_seconds": min_age,
                    "reasons": reasons,
                    "fingerprint": {
                        "worktree_path": wt_path,
                        "relpath": rel,
                        "is_dir": is_dir,
                        "mtime_ns": mtime_ns,
                        "max_mtime_ns": max_mtime_ns,
                        "size_bytes": size_bytes,
                        "sha256": file_sha,
                    },
                    "details": {
                        "worktree_path": wt_path,
                        "relpath": rel,
                        "is_dir": is_dir,
                        "mtime": int(mtime) if mtime is not None else None,
                    },
                    "preview": {},
                }
            )

    # Attach bounded previews for up to max_scratch_previews yellow scratch files
    # (prioritizing newest files first).
    scratch_indices = [
        idx for idx, it in enumerate(items) if it["category"] == "scratch_file" and it["zone"] == "yellow"
    ]
    scratch_indices.sort(key=lambda idx: items[idx]["details"].get("mtime") or 0, reverse=True)
    for rank, idx in enumerate(scratch_indices):
        if rank < max_scratch_previews:
            items[idx]["preview"] = read_bounded_preview(
                items[idx]["path"], max_preview_lines, max_preview_bytes
            )
        else:
            items[idx]["preview"] = {"preview_omitted": True}

    return items


def build_scan_result(
    repo_arg: str,
    scope: str,
    idle_seconds: int,
    max_scratch_previews: int,
    max_preview_lines: int,
    max_preview_bytes: int,
    snapshot_out: Optional[str],
) -> Dict[str, Any]:
    now = time.time()
    ctx = discover_repo_context(repo_arg)
    repo = ctx["active_worktree"]

    protected_worktree_paths: Set[str] = {ctx["active_worktree"], ctx["primary_worktree"]}
    protected_checked_out_branches: Set[str] = set()
    protected_locked_worktrees: List[Dict[str, Any]] = []
    protected_in_progress_worktrees: List[Dict[str, Any]] = []
    protected_parent_worktrees: List[Dict[str, Any]] = []
    all_registered_worktree_paths: List[str] = []

    for wt in ctx["worktrees"]:
        all_registered_worktree_paths.append(wt["path"])
        in_progress_ops = worktree_operations(wt)
        is_protected_wt = wt["bare"] or wt["locked"] or bool(in_progress_ops) or wt["path"] in protected_worktree_paths
        if not is_protected_wt:
            children = nested_worktree_paths(wt["path"], ctx["worktrees"])
            if children:
                protected_parent_worktrees.append({"path": wt["path"], "nested_worktrees": children})
                is_protected_wt = True
        if is_protected_wt:
            protected_worktree_paths.add(wt["path"])
            if wt["branch"]:
                protected_checked_out_branches.add(wt["branch"])
        for op in in_progress_ops:
            if op.get("branch"):
                protected_checked_out_branches.add(op["branch"])
        if wt["locked"]:
            protected_locked_worktrees.append(
                {"path": wt["path"], "branch": wt["branch"], "reason": wt["locked_reason"]}
            )
        if in_progress_ops:
            protected_in_progress_worktrees.append(
                {"path": wt["path"], "branch": wt["branch"], "operations": in_progress_ops}
            )

    if ctx["current_branch"]:
        protected_checked_out_branches.add(ctx["current_branch"])

    # Inspect all non-protected local branches first so worktree inspection can
    # reference branch status accurately.
    raw_branches = list_local_branches(repo)
    branch_infos: Dict[str, Dict[str, Any]] = {}
    for b_name, tip_sha, track in raw_branches:
        if is_protected_branch_name(b_name, ctx["base_branch"], protected_checked_out_branches):
            continue
        branch_infos[b_name] = inspect_branch(ctx, b_name, tip_sha, track, now, idle_seconds)

    items: List[Dict[str, Any]] = []

    # 1. Worktrees
    candidate_worktrees_by_branch: Dict[str, Dict[str, Any]] = {}
    kept_worktrees_for_scratch: List[str] = list(ctx["reference_worktrees"])

    for wt in ctx["worktrees"]:
        if wt["path"] in protected_worktree_paths:
            continue
        state = inspect_worktree_state(ctx, wt, branch_infos, now, idle_seconds)
        wt_item = {
            "zone": state["zone"],
            "category": "worktree",
            "name": os.path.basename(wt["path"]) or wt["path"],
            "path": wt["path"],
            "size_bytes": state["size_bytes"],
            "idle": state["idle"],
            "min_age_seconds": state["min_age_seconds"],
            "reasons": state["reasons"],
            "fingerprint": {
                "path": wt["path"],
                "raw_path": wt["raw_path"],
                "zone": state["zone"],
                "green_basis": state["green_basis"],
                "prunable": bool(wt["prunable"] or not wt["exists"]),
                "head_sha": wt["head"],
                "branch": wt["branch"],
                "admin_fingerprint": state.get("admin_fingerprint"),
                "is_dirty": state["is_dirty"],
                "dirty_digest": state["dirty_digest"],
                "identical_ignored": state["identical_ignored"],
                "unique_ignored": state["unique_ignored"],
                "unverifiable_ignored": state["unverifiable_ignored"],
                "remove_blockers": state["remove_blockers"],
                "index_special_flags": state["index_special_flags"],
                "code_sync_marker_sha256": state["code_sync_marker_sha256"],
                "code_sync_target_branch": state["code_sync_target_branch"],
            },
            "details": {
                "path": wt["path"],
                "branch": wt["branch"],
                "detached": wt["detached"],
                "prunable": bool(wt["prunable"] or not wt["exists"]),
                "is_dirty": state["is_dirty"],
                "code_sync_carrier": state["code_sync_carrier"],
                "identical_ignored_paths": [x["path"] for x in state["identical_ignored"]],
                "unique_ignored_paths": [x["path"] for x in state["unique_ignored"]],
                "remove_blockers": state["remove_blockers"],
                "index_special_flag_paths": [x["path"] for x in state["index_special_flags"]],
                "index_special_flags": state["index_special_flags"],
            },
            "preview": state["preview"],
        }
        items.append(wt_item)
        if wt["branch"]:
            candidate_worktrees_by_branch[wt["branch"]] = wt_item
        if (state["zone"] == "yellow" and wt["exists"] and not wt["prunable"]
                and wt["path"] not in kept_worktrees_for_scratch):
            kept_worktrees_for_scratch.append(wt["path"])

    # 2. Local branches
    for b_name, b_info in branch_infos.items():
        mounted_wt = candidate_worktrees_by_branch.get(b_name)
        zone = "green" if b_info["qualifies_green"] else "yellow"
        reasons = list(b_info["reasons"])
        if mounted_wt is not None and mounted_wt["zone"] == "yellow" and zone == "green":
            # Prevent "clean all green" from trying to delete a branch mounted in a yellow worktree.
            zone = "yellow"
            reasons.append("mounted_in_yellow_worktree")

        items.append(
            {
                "zone": zone,
                "category": "branch",
                "name": b_name,
                "path": None,
                "size_bytes": 0,
                "idle": b_info["idle"],
                "min_age_seconds": b_info["min_age_seconds"],
                "reasons": reasons,
                "fingerprint": {
                    "branch": b_name,
                    "tip_sha": b_info["tip_sha"],
                    "merged": b_info["merged"],
                    "cherry_equivalent": b_info["cherry_equivalent"],
                    "base_sha": ctx["base_sha"],
                    "zone": zone,
                },
                "details": {
                    "tip_sha": b_info["tip_sha"],
                    "merged": b_info["merged"],
                    "cherry_equivalent": b_info["cherry_equivalent"],
                    "upstream_track": b_info["upstream_track"],
                    "ahead_count": b_info["ahead_count"],
                    "behind_count": b_info["behind_count"],
                    "is_untouched": b_info["is_untouched"],
                    "mounted_in_worktree": mounted_wt["path"] if mounted_wt else None,
                },
                "preview": b_info["preview"],
            }
        )

    # 3. Stashes & 4. Scratch/Temp files (only when scope == "all")
    if scope == "all":
        items.extend(scan_stashes(ctx, now, idle_seconds))
        items.extend(
            scan_scratch_and_temp_files(
                ctx,
                kept_worktrees_for_scratch,
                all_registered_worktree_paths,
                now,
                idle_seconds,
                max_scratch_previews,
                max_preview_lines,
                max_preview_bytes,
            )
        )

    # Stable ordering: green first (worktree -> branch -> stash -> temp_file -> scratch_file),
    # then yellow in same category order.
    cat_order = {"worktree": 0, "branch": 1, "stash": 2, "temp_file": 3, "scratch_file": 4}
    zone_order = {"green": 0, "yellow": 1}
    items.sort(key=lambda x: (zone_order[x["zone"]], cat_order[x["category"]], x["name"], x["path"] or ""))

    for idx, item in enumerate(items, start=1):
        item["id"] = idx

    # Link mounted_in_worktree_id for convenience in reports.
    wt_id_by_path = {it["path"]: it["id"] for it in items if it["category"] == "worktree" and it["path"]}
    for it in items:
        if it["category"] == "branch":
            m_path = it["details"].get("mounted_in_worktree")
            if m_path and m_path in wt_id_by_path:
                it["details"]["mounted_in_worktree_id"] = wt_id_by_path[m_path]

    green_count = sum(1 for it in items if it["zone"] == "green")
    yellow_count = sum(1 for it in items if it["zone"] == "yellow")
    reclaimable_bytes = sum(it["size_bytes"] for it in items)

    default_temp_repo_hash: Optional[str] = None
    if snapshot_out:
        snapshot_path = os.path.abspath(snapshot_out)
    else:
        default_temp_repo_hash = hashlib.sha256(ctx["git_common_dir"].encode("utf-8")).hexdigest()[:10]
        ts_str = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        fname = f"repo-clean-{default_temp_repo_hash}-{ts_str}-{os.getpid()}.json"
        snapshot_path = os.path.join(tempfile.gettempdir(), fname)

    result = {
        "schema_version": SCHEMA_VERSION,
        "scanned_at": int(now),
        "snapshot_path": snapshot_path,
        "repo": {
            "active_worktree": ctx["active_worktree"],
            "primary_worktree": ctx["primary_worktree"],
            "reference_worktrees": ctx["reference_worktrees"],
            "git_common_dir": ctx["git_common_dir"],
            "git_dir_size_bytes": ctx["git_dir_size_bytes"],
            "git_dir_large_tip": ctx["git_dir_large_tip"],
            "base_branch": ctx["base_branch"],
            "base_ref": ctx["base_ref"],
            "base_sha": ctx["base_sha"],
            "current_branch": ctx["current_branch"],
            "head_sha": ctx["head_sha"],
            "remotes": ctx["remotes"],
            "scope": scope,
            "idle_seconds": idle_seconds,
        },
        "summary": {
            "total_candidates": len(items),
            "green_count": green_count,
            "yellow_count": yellow_count,
            "reclaimable_bytes": reclaimable_bytes,
            "protected_locked_worktrees": protected_locked_worktrees,
            "protected_in_progress_worktrees": protected_in_progress_worktrees,
            "protected_parent_worktrees": protected_parent_worktrees,
        },
        "items": items,
    }

    os.makedirs(os.path.dirname(snapshot_path), exist_ok=True)
    fd = os.open(snapshot_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.chmod(snapshot_path, 0o600)
    except OSError:
        pass
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    if default_temp_repo_hash is not None:
        prune_stale_temp_snapshots(default_temp_repo_hash, snapshot_path, now)

    return result


def prune_stale_temp_snapshots(
    repo_hash: str,
    keep_path: str,
    now: float,
    max_age_seconds: int = STALE_SNAPSHOT_MAX_AGE_SECONDS,
) -> None:
    """Best-effort cleanup of stale OS-temp snapshots (>24h) for the same repo."""
    tmp_dir = tempfile.gettempdir()
    prefix = f"repo-clean-{repo_hash}-"
    keep_norm = os.path.normpath(keep_path)
    try:
        with os.scandir(tmp_dir) as it:
            for entry in it:
                if not entry.name.startswith(prefix) or not entry.name.endswith(".json"):
                    continue
                if os.path.normpath(entry.path) == keep_norm:
                    continue
                try:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    age = now - entry.stat(follow_symlinks=False).st_mtime
                    if age > max_age_seconds:
                        os.unlink(entry.path)
                except OSError:
                    continue
    except OSError:
        pass


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")
    return cleaned or "repo"


def make_unique_dest(dest_path: str) -> str:
    if not os.path.lexists(dest_path):
        return dest_path
    base, ext = os.path.splitext(dest_path)
    n = 1
    while True:
        cand = f"{base}-{n}{ext}"
        if not os.path.lexists(cand):
            return cand
        n += 1


def resolve_fallback_base_dir(fallback_dir: Optional[str], repo_slug: str, run_ts: str) -> str:
    return fallback_dir or os.path.join(
        os.path.expanduser("~"),
        ".local",
        "share",
        "repo-clean-trash",
        repo_slug,
        run_ts,
    )


def try_move_to_os_trash(
    abs_path: str,
    *,
    orig_label: str,
    dry_run: bool,
) -> Optional[Dict[str, str]]:
    """Best-effort move to OS Trash; returns recovery record on success or None if unavailable/failed."""
    if sys.platform == "darwin" and shutil.which("trash"):
        method = "macos_trash"
        dest_desc = os.path.join(os.path.expanduser("~"), ".Trash", os.path.basename(abs_path))
        if dry_run:
            return {"original": orig_label, "method": method, "destination": dest_desc}
        try:
            proc = subprocess.run(["trash", abs_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if proc.returncode == 0 and not os.path.lexists(abs_path):
                return {"original": orig_label, "method": method, "destination": dest_desc}
        except OSError:
            pass

    if shutil.which("gio"):
        method = "gio_trash"
        if dry_run:
            return {"original": orig_label, "method": method, "destination": "OS Trash (gio)"}
        try:
            proc = subprocess.run(["gio", "trash", abs_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if proc.returncode == 0 and not os.path.lexists(abs_path):
                return {"original": orig_label, "method": method, "destination": "OS Trash (gio)"}
        except OSError:
            pass

    if shutil.which("trash-put"):
        method = "trash_put"
        if dry_run:
            return {"original": orig_label, "method": method, "destination": "OS Trash (trash-put)"}
        try:
            proc = subprocess.run(["trash-put", abs_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if proc.returncode == 0 and not os.path.lexists(abs_path):
                return {"original": orig_label, "method": method, "destination": "OS Trash (trash-put)"}
        except OSError:
            pass

    return None


def move_to_trash_or_fallback(
    abs_path: str,
    rel_hint: str,
    repo_slug: str,
    run_ts: str,
    trash_mode: str,
    fallback_dir: Optional[str],
    dry_run: bool,
    original_override: Optional[str] = None,
) -> Dict[str, str]:
    """Move a file or directory to OS Trash, falling back to an out-of-repo backup dir."""
    orig_label = original_override or abs_path
    if trash_mode == "auto":
        trash_rec = try_move_to_os_trash(abs_path, orig_label=orig_label, dry_run=dry_run)
        if trash_rec is not None:
            return trash_rec

    # Fallback: out-of-repo timestamped safe backup directory.
    base_dir = resolve_fallback_base_dir(fallback_dir, repo_slug, run_ts)
    safe_rel = normalize_relpath(rel_hint).lstrip("/")
    if not safe_rel or safe_rel.startswith(".."):
        safe_rel = os.path.basename(abs_path)
    dest = make_unique_dest(os.path.join(base_dir, safe_rel))
    if not dry_run:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.move(abs_path, dest)
    return {"original": orig_label, "method": "fallback_dir", "destination": dest}


def ensure_dirs_tracking(dir_path: str, created_dirs: List[str]) -> None:
    """Create missing directories from top down while recording only newly created ones."""
    norm = os.path.normpath(os.path.abspath(dir_path))
    missing: List[str] = []
    cur = norm
    while cur and not os.path.exists(cur):
        if os.path.lexists(cur):
            raise RepoCleanError(f"Backup directory path is not a directory: {cur}")
        missing.append(cur)
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    if cur and not os.path.isdir(cur):
        raise RepoCleanError(f"Backup directory path is not a directory: {cur}")
    for d in reversed(missing):
        os.mkdir(d)
        created_dirs.append(d)


def prune_empty_created_dirs(created_dirs: Sequence[str]) -> None:
    for d in reversed(created_dirs):
        try:
            os.rmdir(d)
        except OSError:
            pass


def cleanup_durable_backups(created_files: Sequence[str], created_dirs: Sequence[str]) -> None:
    """Roll back newly written durable backup copies and empty dirs we created."""
    for fpath in reversed(created_files):
        try:
            if os.path.lexists(fpath):
                os.unlink(fpath)
        except OSError:
            pass
    prune_empty_created_dirs(created_dirs)


def backup_unique_ignored_to_fallback(
    wt_path: str,
    wt_slug: str,
    unique_ignored: Sequence[Dict[str, str]],
    *,
    repo_slug: str,
    run_ts: str,
    fallback_dir: Optional[str],
    git_common_dir: str,
) -> Tuple[List[Tuple[str, str]], List[str], List[str]]:
    """Copy unique ignored files durably into fallback_dir BEFORE mutating or removing wt_path."""
    base_dir = resolve_fallback_base_dir(fallback_dir, repo_slug, run_ts)
    abs_base = os.path.normpath(os.path.abspath(base_dir))
    real_base = realpath_str(abs_base)

    if os.path.lexists(abs_base) and not os.path.isdir(abs_base):
        raise RepoCleanError(f"Backup directory path is not a directory: {base_dir}")
    if path_overlap(abs_base, wt_path) or path_overlap(real_base, wt_path):
        raise RepoCleanError(f"Refusing to place backup inside target worktree: {base_dir}")
    if path_overlap(abs_base, git_common_dir) or path_overlap(real_base, git_common_dir):
        raise RepoCleanError(f"Refusing to place backup inside git directory: {base_dir}")

    backed_up: List[Tuple[str, str]] = []  # (durable_dest, orig_abs)
    created_files: List[str] = []
    created_dirs: List[str] = []
    try:
        for ufile in unique_ignored:
            rel_u = ufile["path"]
            abs_u = os.path.join(wt_path, rel_u)
            if not os.path.lexists(abs_u):
                raise RepoCleanError(f"Unique ignored file disappeared before backup: {rel_u}")
            safe_rel = normalize_relpath(f"worktrees/{wt_slug}/{rel_u}").lstrip("/")
            if not safe_rel or safe_rel.startswith(".."):
                safe_rel = os.path.basename(abs_u)
            dest = make_unique_dest(os.path.join(base_dir, safe_rel))
            ensure_dirs_tracking(os.path.dirname(dest), created_dirs)
            if os.path.islink(abs_u):
                link_target = os.readlink(abs_u)
                os.symlink(link_target, dest)
                created_files.append(dest)
                if not os.path.islink(dest) or os.readlink(dest) != link_target:
                    raise RepoCleanError(f"Backup symlink verification failed for: {rel_u}")
            else:
                src_size = os.lstat(abs_u).st_size
                shutil.copy2(abs_u, dest)
                created_files.append(dest)
                if not os.path.isfile(dest) or os.lstat(dest).st_size != src_size:
                    raise RepoCleanError(f"Backup file verification failed for: {rel_u}")
            backed_up.append((dest, abs_u))
    except Exception:
        cleanup_durable_backups(created_files, created_dirs)
        raise

    return backed_up, created_files, created_dirs


def verify_worktree_live(
    ctx: Dict[str, Any],
    item: Dict[str, Any],
) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
    fp = item["fingerprint"]
    wt_path = fp["path"]

    # Defense-in-depth protection floor check.
    if wt_path in (ctx["active_worktree"], ctx["primary_worktree"]):
        return False, "protected: active or primary worktree", None

    live_worktrees = parse_worktrees(ctx["active_worktree"], ctx["git_common_dir"])
    children = nested_worktree_paths(wt_path, live_worktrees)
    if children:
        return False, "protected: nested worktrees: " + ", ".join(children), None
    live_wt: Optional[Dict[str, Any]] = None
    for wt in live_worktrees:
        if wt["path"] == wt_path or os.path.normpath(wt["raw_path"]) == os.path.normpath(fp["raw_path"]):
            live_wt = wt
            break
    if live_wt is None:
        return False, "already_gone", None
    if live_wt["bare"] or live_wt["locked"]:
        return False, "protected: bare or locked worktree", None
    if live_wt["head"] != fp["head_sha"]:
        return False, "drifted: worktree HEAD changed since scan", None
    if live_wt["branch"] != fp["branch"]:
        return False, "drifted: worktree branch changed since scan", None

    if fp["prunable"]:
        if live_wt["exists"] or not live_wt["prunable"] or live_wt["raw_path"] != fp["raw_path"]:
            return False, "drifted: worktree is no longer missing at the scanned path", None
        state = inspect_prunable_worktree(ctx, live_wt, time.time(), ctx.get("idle_seconds", DEFAULT_IDLE_SECONDS))
        if state["remove_blockers"]:
            return False, "protected: " + ", ".join(state["remove_blockers"]), None
        if (
            state["zone"] != "green" or fp.get("green_basis") != "prunable"
            or not fp.get("admin_fingerprint") or fp["admin_fingerprint"] != state["admin_fingerprint"]
        ):
            return False, "drifted: missing or changed worktree admin fingerprint; rescan required", None
        return True, None, live_wt

    if not live_wt["exists"] or live_wt["prunable"]:
        return False, "drifted: worktree directory disappeared since scan", None
    live_in_progress_ops = detect_in_progress_git_ops(wt_path)
    if live_in_progress_ops:
        return (
            False,
            f"protected: active git operation in progress ({format_in_progress_git_ops(live_in_progress_ops)})",
            None,
        )
    if fp.get("zone") == "green":
        green_basis = fp.get("green_basis")
        live_base_sha = ctx["base_sha"]
        if green_basis == "detached_at_base":
            if not live_wt["detached"] or not live_base_sha or live_wt["head"] != live_base_sha:
                return False, "drifted: detached worktree HEAD is no longer at live base branch", None
        elif green_basis == "mounted_merged":
            if (
                not live_base_sha
                or not live_wt["head"]
                or run_git(
                    ctx["active_worktree"], ["merge-base", "--is-ancestor", live_wt["head"], live_base_sha]
                ).returncode
                != 0
            ):
                return False, "drifted: worktree branch is no longer merged into live base branch", None
        elif green_basis == "code_sync_carrier":
            if fp.get("code_sync_marker_sha256") is None:
                return False, "drifted: snapshot missing code-sync marker fingerprint", None
        else:
            return False, "drifted: snapshot missing green worktree verification basis", None

    if fp.get("code_sync_marker_sha256") is not None:
        live_marker = read_code_sync_marker(wt_path, ctx["git_common_dir"])
        if (
            live_marker is None
            or live_marker["sha256"] != fp["code_sync_marker_sha256"]
            or live_wt["branch"] != fp.get("code_sync_target_branch")
        ):
            return False, "drifted: code-sync marker changed or disappeared since scan", None

    head_blocker = detached_head_blocker(ctx, live_wt)
    if head_blocker:
        return False, f"protected: {head_blocker} ({live_wt['head']}); retain the commit and rescan", None
    live_blockers = detect_worktree_remove_blockers(wt_path)
    if live_blockers:
        return False, f"refused: worktree contains initialized submodules ({', '.join(live_blockers)}); remove manually", None

    live_index_flags = detect_index_special_flags(wt_path)
    if live_index_flags:
        return (
            False,
            f"refused: worktree has skip-worktree/assume-unchanged index flags ({format_index_special_flags(live_index_flags)}); clear flags or remove manually",
            None,
        )

    status_proc = run_git(
        wt_path,
        ["status", "--porcelain=v1", "-z", "--ignored=matching", "--untracked-files=all"],
        check=True,
        binary=True,
    )
    non_ignored, ignored_paths = parse_status_porcelain_z(status_proc.stdout)
    live_dirty = len(non_ignored) > 0
    live_dirty_digest = compute_dirty_digest(wt_path, non_ignored)
    if live_dirty != fp["is_dirty"] or live_dirty_digest != fp["dirty_digest"]:
        return False, "drifted: working tree changes modified since scan", None

    live_ignored = inspect_worktree_ignored_files(wt_path, ignored_paths, ctx["reference_worktrees"])
    if live_ignored["unverifiable_ignored"] != fp["unverifiable_ignored"]:
        return False, "drifted: ignored file state changed since scan", None
    if live_ignored["unverifiable_ignored"]:
        return False, "refused: unverifiable non-cache ignored files cannot be preserved automatically", None

    def pairs(lst: Sequence[Dict[str, str]]) -> List[Tuple[str, str]]:
        return sorted((x["path"], x["sha256"]) for x in lst)

    if pairs(live_ignored["unique_ignored"]) != pairs(fp["unique_ignored"]):
        return False, "drifted: unique ignored files changed since scan", None
    if pairs(live_ignored["identical_ignored"]) != pairs(fp["identical_ignored"]):
        return False, "drifted: identical ignored files changed or diverged from main since scan", None

    return True, None, live_wt


def verify_stash_live(ctx: Dict[str, Any], item: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """Re-verify stash presence and, for green stashes, the live exact-match basis before dropping."""
    repo = ctx["active_worktree"]
    fp = item["fingerprint"]
    oid = fp["oid"]

    live = run_git(repo, ["stash", "list", "--format=%H"], check=True).stdout.splitlines()
    if oid not in live:
        return False, "already_gone"
    if live.count(oid) != 1:
        return False, "drifted: ambiguous duplicate stash OID"

    if fp.get("zone") != "green":
        return True, None

    parent_proc = run_git(repo, ["rev-parse", "--verify", "--quiet", f"{oid}^1"])
    parent_sha = parent_proc.stdout.strip() if parent_proc.returncode == 0 else None
    index_proc = run_git(repo, ["rev-parse", "--verify", "--quiet", f"{oid}^2"])
    index_sha = index_proc.stdout.strip() if index_proc.returncode == 0 else None
    tracked_changes = parse_stash_tracked_diff(repo, parent_sha, oid) if parent_sha else None
    index_changes = (
        parse_stash_tracked_diff(repo, parent_sha, index_sha)
        if (parent_sha and index_sha)
        else ([] if index_sha is None else None)
    )
    untracked_blobs = list_stash_untracked_tree(repo, oid)
    if tracked_changes is None or index_changes is None:
        return False, "drifted: unable to verify green stash contents"

    if fp.get("empty_stash"):
        if len(tracked_changes) != 0 or len(index_changes) != 0 or len(untracked_blobs) != 0:
            return False, "drifted: stash is no longer empty"
        return True, None

    kind = fp.get("matched_target_kind")
    if kind == "base":
        live_target_sha = ctx["base_sha"]
        target_label = ctx["base_branch"] or "base branch"
    elif kind == "head":
        live_target_sha = ctx["head_sha"]
        target_label = "HEAD"
    else:
        return False, "drifted: snapshot missing green stash verification basis"

    if not live_target_sha:
        return False, f"drifted: live {target_label} could not be resolved"

    if not stash_exact_matches_target(
        repo, oid, tracked_changes, index_sha, index_changes, untracked_blobs, live_target_sha
    ):
        return False, f"drifted: stash no longer matches live {target_label}"

    return True, None


def verify_file_live(ctx: Dict[str, Any], item: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    fp = item["fingerprint"]
    wt_path = fp["worktree_path"]
    rel = fp["relpath"]
    abs_p = item["path"]

    # Defense-in-depth containment & protection floor check.
    if not any(w["path"] == wt_path and w["exists"] and not w["prunable"] for w in ctx["worktrees"]):
        return False, "drifted: scratch file no longer belongs to an available worktree"
    norm_abs = os.path.normpath(abs_p)
    if not is_subpath(norm_abs, wt_path):
        return False, "protected: path outside worktree"
    if not is_subpath(realpath_str(os.path.dirname(norm_abs)), wt_path):
        return False, "protected: parent path escapes worktree via symlink"
    if is_protected_persistent_path(rel):
        return False, "protected: persistent config or env file"
    if not os.path.lexists(abs_p):
        return False, "already_gone"
    if os.path.lexists(os.path.join(abs_p, ".git")):
        return False, "protected: possible moved checkout"

    # Never delete if path is or overlaps another registered Git worktree.
    for wt in ctx["worktrees"]:
        if wt["path"] != wt_path and path_overlap(realpath_str(abs_p), wt["path"]):
            return False, "protected: overlaps registered git worktree"

    tracked_check = run_git(wt_path, ["ls-files", "--error-unmatch", "--", rel])
    if tracked_check.returncode == 0:
        return False, "protected: path is now git-tracked"

    live_is_dir = os.path.isdir(abs_p) and not os.path.islink(abs_p)
    if live_is_dir != fp["is_dir"]:
        return False, "drifted: file type changed since scan"

    try:
        st = os.lstat(abs_p)
    except OSError as exc:
        return False, f"unreadable: {exc}"
    if fp["mtime_ns"] is not None and st.st_mtime_ns != fp["mtime_ns"]:
        return False, "drifted: file mtime changed since scan"

    if not live_is_dir:
        if dir_size_bytes(abs_p) != fp["size_bytes"]:
            return False, "drifted: file size changed since scan"
        try:
            if fp["sha256"] is not None and sha256_path(abs_p) != fp["sha256"]:
                return False, "drifted: file content changed since scan"
        except OSError as exc:
            return False, f"unreadable: {exc}"
    else:
        live_max_mtime_ns = max_tree_mtime_ns(abs_p)
        if fp.get("max_mtime_ns") is not None and live_max_mtime_ns != fp["max_mtime_ns"]:
            return False, "drifted: directory contents modified since scan"
        if dir_size_bytes(abs_p) != fp["size_bytes"]:
            return False, "drifted: directory size changed since scan"

    return True, None


def removal_blocker(repo: str, wt_path: str) -> Optional[str]:
    """Re-read the registry after backups, when another session may have added a child."""
    try:
        children = nested_worktree_paths(wt_path, parse_worktrees(repo))
    except (OSError, RepoCleanError) as exc:
        return f"cannot verify registered worktrees: {exc}"
    if children:
        return "nested worktrees: " + ", ".join(children)
    return None


def execute_clean(
    snapshot_path: str,
    ids_csv: str,
    dry_run: bool,
    trash_mode: str,
    fallback_dir: Optional[str],
) -> Dict[str, Any]:
    if not os.path.isfile(snapshot_path):
        raise RepoCleanError(f"Snapshot file not found: {snapshot_path}")
    with open(snapshot_path, "r", encoding="utf-8") as fh:
        snap = json.load(fh)
    if snap.get("schema_version") != SCHEMA_VERSION:
        raise RepoCleanError(f"Unsupported snapshot schema version: {snap.get('schema_version')}")

    items_by_id: Dict[int, Dict[str, Any]] = {int(it["id"]): it for it in snap.get("items", [])}
    selected_ids: List[int] = []
    for raw in ids_csv.split(","):
        tok = raw.strip()
        if not tok:
            continue
        if not tok.isdigit():
            raise RepoCleanError(f"Invalid item ID '{tok}': expected positive integers")
        iid = int(tok)
        if iid not in items_by_id:
            raise RepoCleanError(f"Item ID #{iid} not found in snapshot")
        if iid not in selected_ids:
            selected_ids.append(iid)
    if not selected_ids:
        raise RepoCleanError("No item IDs provided to clean")

    snap_repo = snap["repo"]
    ctx = discover_repo_context(snap_repo["active_worktree"], compute_git_dir_size=False)
    if ctx["git_common_dir"] != snap_repo["git_common_dir"]:
        raise RepoCleanError("Snapshot repository does not match live git common dir")

    repo = ctx["active_worktree"]
    repo_slug = slugify(os.path.basename(ctx["primary_worktree"]))
    run_ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")

    selected_items = [items_by_id[i] for i in selected_ids]
    selected_worktrees = [it for it in selected_items if it["category"] == "worktree"]
    selected_branches = [it for it in selected_items if it["category"] == "branch"]
    ctx["idle_seconds"] = snap_repo.get("idle_seconds", DEFAULT_IDLE_SECONDS)
    ctx["deleting_refs"] = {f"refs/heads/{it['fingerprint']['branch']}" for it in selected_branches}
    selected_stashes = [it for it in selected_items if it["category"] == "stash"]
    selected_files = [it for it in selected_items if it["category"] in ("temp_file", "scratch_file")]

    cleaned: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    failed: List[Dict[str, Any]] = []
    recovery: Dict[str, Any] = {
        "branches": [],
        "stashes": [],
        "worktree_backup_stashes": [],
        "trashed_files": [],
    }
    protected_stash_oids: Set[str] = set()
    stop_drops = False
    removed_worktree_paths: Set[str] = set()

    # Phase 1: Worktrees
    for it in selected_worktrees:
        ok, reason, live_wt = verify_worktree_live(ctx, it)
        if not ok:
            skipped.append({"id": it["id"], "category": "worktree", "name": it["name"], "path": it["path"], "reason": reason})
            continue
        fp = it["fingerprint"]
        wt_path = fp["path"]
        try:
            if fp["prunable"]:
                if not dry_run:
                    blocker = removal_blocker(repo, wt_path)
                    if blocker:
                        skipped.append({"id": it["id"], "category": "worktree", "name": it["name"],
                                        "path": wt_path, "reason": "protected: " + blocker})
                        continue
                    rm_proc = run_git(repo, ["worktree", "remove", fp["raw_path"]])
                    if rm_proc.returncode != 0:
                        failed.append(
                            {
                                "id": it["id"],
                                "category": "worktree",
                                "name": it["name"],
                                "path": wt_path,
                                "error": (
                                    "targeted `git worktree remove` for prunable worktree failed "
                                    "(not running global `worktree prune`; requires Git 2.31+): "
                                    f"{rm_proc.stderr.strip()}"
                                ),
                            }
                        )
                        continue
                    after_wts = parse_worktrees(repo)
                    still_reg = any(
                        w["path"] == wt_path or os.path.normpath(w["raw_path"]) == os.path.normpath(fp["raw_path"])
                        for w in after_wts
                    )
                    if still_reg:
                        failed.append(
                            {
                                "id": it["id"],
                                "category": "worktree",
                                "name": it["name"],
                                "path": wt_path,
                                "error": "prunable worktree registration is still present after targeted `git worktree remove`",
                            }
                        )
                        continue
                removed_worktree_paths.add(wt_path)
                cleaned.append({"id": it["id"], "category": "worktree", "name": it["name"], "path": wt_path, "size_bytes": it["size_bytes"], "action": "would_prune" if dry_run else "pruned"})
                continue

            wt_slug = slugify(os.path.basename(wt_path))
            if dry_run:
                if fp["is_dirty"]:
                    recovery["worktree_backup_stashes"].append(
                        {
                            "worktree": wt_path,
                            "branch": fp["branch"],
                            "oid": "<dry-run>",
                            "command": "git stash push --include-untracked (backup)",
                        }
                    )
                for ufile in fp["unique_ignored"]:
                    abs_u = os.path.join(wt_path, ufile["path"])
                    if os.path.lexists(abs_u):
                        rec = move_to_trash_or_fallback(
                            abs_u,
                            rel_hint=f"worktrees/{wt_slug}/{ufile['path']}",
                            repo_slug=repo_slug,
                            run_ts=run_ts,
                            trash_mode=trash_mode,
                            fallback_dir=fallback_dir,
                            dry_run=True,
                        )
                        recovery["trashed_files"].append(rec)
                removed_worktree_paths.add(wt_path)
                cleaned.append(
                    {
                        "id": it["id"],
                        "category": "worktree",
                        "name": it["name"],
                        "path": wt_path,
                        "size_bytes": it["size_bytes"],
                        "action": "would_remove",
                    }
                )
                continue

            # 1a. Durably back up unique non-cache ignored files into fallback_dir BEFORE mutating wt_path.
            # If the backup destination is unavailable/unwritable, abort cleanly before removing wt_path.
            backed_up_ignored: List[Tuple[str, str]] = []  # (durable_dest, orig_abs)
            backup_created_files: List[str] = []
            backup_created_dirs: List[str] = []
            if fp["unique_ignored"]:
                backed_up_ignored, backup_created_files, backup_created_dirs = backup_unique_ignored_to_fallback(
                    wt_path,
                    wt_slug,
                    fp["unique_ignored"],
                    repo_slug=repo_slug,
                    run_ts=run_ts,
                    fallback_dir=fallback_dir,
                    git_common_dir=ctx["git_common_dir"],
                )

            # 1b. Back up dirty worktree to shared stash list.
            backup_oid: Optional[str] = None
            if fp["is_dirty"]:
                label = fp["branch"] or os.path.basename(wt_path)
                # refs/stash is shared. A parallel push can take its place even
                # before we read the result of our own backup.
                backup_tag = f"[repo-clean-{os.urandom(8).hex()}]"
                st_proc = run_git(
                    wt_path,
                    ["stash", "push", "--include-untracked", "-m", f"repo-clean backup: {label} {backup_tag}"],
                )
                if st_proc.returncode != 0:
                    cleanup_durable_backups(backup_created_files, backup_created_dirs)
                    failed.append({"id": it["id"], "category": "worktree", "name": it["name"], "path": wt_path, "error": f"backup stash failed: {st_proc.stderr.strip()}"})
                    continue
                matches = [st["oid"] for st in list_stashes_live(repo) if backup_tag in st["subject"]]
                if len(matches) != 1:
                    stop_drops = True
                    cleanup_durable_backups(backup_created_files, backup_created_dirs)
                    failed.append(
                        {
                            "id": it["id"],
                            "category": "worktree",
                            "name": it["name"],
                            "path": wt_path,
                            "error": f"Cannot identify backup stash {backup_tag}. Worktree retained, inspect git stash list.",
                            "agent_guidance": (
                                "Stash drops halted because the worktree backup stash could not be uniquely identified; "
                                "report this failure transparently, inspect git stash list, and never retry by stash number."
                            ),
                        }
                    )
                    continue
                backup_oid = matches[0]
                protected_stash_oids.add(backup_oid)

            # 1c. Remove worktree cleanly without --force or global `worktree prune`.
            # A new child or Git operation must use the same stash rollback path.
            blocker = removal_blocker(repo, wt_path)
            pre_rm_ops = detect_in_progress_git_ops(wt_path)
            if pre_rm_ops:
                blocker = f"active git operation started before worktree removal ({format_in_progress_git_ops(pre_rm_ops)})"
            if blocker:
                cleanup_durable_backups(backup_created_files, backup_created_dirs)
                rollback_note = ""
                stash_drop_halted = False
                if backup_oid:
                    apply_proc = run_git(wt_path, ["stash", "apply", "--index", backup_oid])
                    if apply_proc.returncode == 0:
                        try:
                            dropped, reason = (None, "previous stash drop failed") if stop_drops else drop_stash_by_oid(repo, backup_oid)
                        except RepoCleanError as exc:
                            stop_drops = True
                            stash_drop_halted = True
                            dropped, reason = None, str(exc)
                        if dropped:
                            protected_stash_oids.discard(backup_oid)
                            rollback_note = " (restored working tree edits cleanly)"
                        else:
                            rollback_note = f" (restored edits, skipped dropping backup {backup_oid}: {reason})"
                    else:
                        recovery["worktree_backup_stashes"].append(
                            {
                                "worktree": wt_path,
                                "branch": fp["branch"],
                                "oid": backup_oid,
                                "command": f"git stash apply --index {backup_oid}",
                            }
                        )
                        rollback_note = f" (edits preserved in backup stash {backup_oid})"
                reason_msg = f"protected: {blocker}{rollback_note}"
                if stash_drop_halted:
                    failed.append(
                        {
                            "id": it["id"],
                            "category": "worktree",
                            "name": it["name"],
                            "path": wt_path,
                            "oid": backup_oid,
                            "error": reason_msg,
                            "agent_guidance": (
                                "Stash drops halted due to concurrent stash mutation during worktree backup rollback; "
                                "report the exact OID and restoration status from failed and never retry by stash number."
                            ),
                        }
                    )
                else:
                    skipped.append(
                        {
                            "id": it["id"],
                            "category": "worktree",
                            "name": it["name"],
                            "path": wt_path,
                            "reason": reason_msg,
                        }
                    )
                continue

            # On failure, discard newly written backups and roll back backup stash.
            rm_proc = run_git(repo, ["worktree", "remove", wt_path])
            if rm_proc.returncode != 0:
                cleanup_durable_backups(backup_created_files, backup_created_dirs)
                rollback_note = ""
                stash_drop_halted = False
                if backup_oid:
                    apply_proc = run_git(wt_path, ["stash", "apply", "--index", backup_oid])
                    if apply_proc.returncode == 0:
                        try:
                            dropped, reason = (None, "previous stash drop failed") if stop_drops else drop_stash_by_oid(repo, backup_oid)
                        except RepoCleanError as exc:
                            stop_drops = True
                            stash_drop_halted = True
                            dropped, reason = None, str(exc)
                        if dropped:
                            protected_stash_oids.discard(backup_oid)
                            rollback_note = " (restored working tree edits cleanly)"
                        else:
                            rollback_note = f" (restored edits, skipped dropping backup {backup_oid}: {reason})"
                    else:
                        recovery["worktree_backup_stashes"].append(
                            {
                                "worktree": wt_path,
                                "branch": fp["branch"],
                                "oid": backup_oid,
                                "command": f"git stash apply --index {backup_oid}",
                            }
                        )
                        rollback_note = f" (edits preserved in backup stash {backup_oid})"
                fail_entry: Dict[str, Any] = {
                    "id": it["id"],
                    "category": "worktree",
                    "name": it["name"],
                    "path": wt_path,
                    "error": f"git worktree remove refused (not forcing): {rm_proc.stderr.strip()}{rollback_note}",
                }
                if stash_drop_halted:
                    fail_entry["oid"] = backup_oid
                    fail_entry["agent_guidance"] = (
                        "Stash drops halted due to concurrent stash mutation during worktree backup rollback; "
                        "report the exact OID and restoration status from failed and never retry by stash number."
                    )
                failed.append(fail_entry)
                continue

            # Worktree is now physically removed; record immediately so downstream phases and retained_yellow stay truthful.
            removed_worktree_paths.add(wt_path)

            # 1d. Finalize recovery records; in auto mode try moving durable backup copies into OS Trash,
            # keeping them intact in fallback_dir if OS Trash is unavailable or fails.
            if backup_oid:
                recovery["worktree_backup_stashes"].append(
                    {
                        "worktree": wt_path,
                        "branch": fp["branch"],
                        "oid": backup_oid,
                        "command": f"git stash apply --index {backup_oid}",
                    }
                )
            if backed_up_ignored:
                for dest_path, orig_abs in backed_up_ignored:
                    if trash_mode == "auto":
                        trash_rec = try_move_to_os_trash(dest_path, orig_label=orig_abs, dry_run=False)
                        if trash_rec is not None:
                            recovery["trashed_files"].append(trash_rec)
                            continue
                    recovery["trashed_files"].append(
                        {"original": orig_abs, "method": "fallback_dir", "destination": dest_path}
                    )
                prune_empty_created_dirs(backup_created_dirs)

            cleaned.append(
                {
                    "id": it["id"],
                    "category": "worktree",
                    "name": it["name"],
                    "path": wt_path,
                    "size_bytes": it["size_bytes"],
                    "action": "removed",
                }
            )
        except Exception as exc:
            failed.append({"id": it["id"], "category": "worktree", "name": it["name"], "path": wt_path, "error": str(exc)})

    # Refresh live worktree list after Phase 1 for branch/file checks.
    live_worktrees_after_p1 = parse_worktrees(repo, ctx["git_common_dir"])
    ctx["worktrees"] = live_worktrees_after_p1
    protected_checked_out: Set[str] = set()
    active_checked_out_branches: Set[str] = set()
    for wt in live_worktrees_after_p1:
        if wt["path"] in removed_worktree_paths and dry_run:
            continue
        wt_in_progress_ops = worktree_operations(wt)
        if wt["branch"]:
            active_checked_out_branches.add(wt["branch"])
            if (
                wt["path"] in (ctx["active_worktree"], ctx["primary_worktree"])
                or wt["locked"]
                or wt["bare"]
                or wt_in_progress_ops
            ):
                protected_checked_out.add(wt["branch"])
        for op in wt_in_progress_ops:
            if op.get("branch"):
                protected_checked_out.add(op["branch"])
                active_checked_out_branches.add(op["branch"])
    if ctx["current_branch"]:
        protected_checked_out.add(ctx["current_branch"])

    # Phase 2: Branches
    for it in selected_branches:
        fp = it["fingerprint"]
        b_name = fp["branch"]
        if is_protected_branch_name(b_name, ctx["base_branch"], protected_checked_out):
            skipped.append({"id": it["id"], "category": "branch", "name": b_name, "reason": "protected branch"})
            continue
        if b_name in active_checked_out_branches:
            skipped.append({"id": it["id"], "category": "branch", "name": b_name, "reason": "checked out in a remaining worktree"})
            continue
        tip_proc = run_git(repo, ["rev-parse", "--verify", "--quiet", f"refs/heads/{b_name}"])
        if tip_proc.returncode != 0:
            skipped.append({"id": it["id"], "category": "branch", "name": b_name, "reason": "already_gone"})
            continue
        live_tip = tip_proc.stdout.strip()
        if live_tip != fp["tip_sha"]:
            skipped.append({"id": it["id"], "category": "branch", "name": b_name, "reason": "drifted: tip SHA changed since scan"})
            continue

        live_base_sha = ctx["base_sha"]
        if fp["merged"]:
            if not live_base_sha or run_git(repo, ["merge-base", "--is-ancestor", live_tip, live_base_sha]).returncode != 0:
                skipped.append({"id": it["id"], "category": "branch", "name": b_name, "reason": "drifted: branch is no longer merged into base branch"})
                continue
            head_contains_tip = bool(
                ctx["head_sha"]
                and (
                    ctx["head_sha"] == live_base_sha
                    or run_git(repo, ["merge-base", "--is-ancestor", live_tip, ctx["head_sha"]]).returncode == 0
                )
            )
            flag = "-d" if head_contains_tip else "-D"
        else:
            if fp.get("cherry_equivalent") and fp.get("base_sha") and live_base_sha != fp.get("base_sha"):
                ch = run_git(repo, ["cherry", live_base_sha, live_tip]) if live_base_sha else None
                ch_lines = [ln for ln in ch.stdout.splitlines() if ln.strip()] if (ch and ch.returncode == 0) else []
                if not ch_lines or not all(ln.startswith("-") for ln in ch_lines):
                    skipped.append({"id": it["id"], "category": "branch", "name": b_name, "reason": "drifted: branch is no longer cherry-equivalent to base branch"})
                    continue
            flag = "-D"
        if not dry_run:
            del_proc = run_git(repo, ["branch", flag, b_name])
            if del_proc.returncode != 0:
                failed.append({"id": it["id"], "category": "branch", "name": b_name, "error": del_proc.stderr.strip()})
                continue
        recovery["branches"].append(f"git branch {b_name} {live_tip}")
        cleaned.append(
            {
                "id": it["id"],
                "category": "branch",
                "name": b_name,
                "tip_sha": live_tip,
                "size_bytes": 0,
                "action": f"would_delete ({flag})" if dry_run else f"deleted ({flag})",
            }
        )

    # Phase 3: use the initial order only for scheduling. Other worktrees
    # share refs/stash and may push or drop entries between any two operations.
    if selected_stashes:
        order = {st["oid"]: st["index"] for st in list_stashes_live(repo)}
        selected_stashes.sort(key=lambda it: order.get(it["fingerprint"]["oid"], -1), reverse=True)
        for it in selected_stashes:
            oid = it["fingerprint"]["oid"]
            if stop_drops:
                skipped.append({"id": it["id"], "category": "stash", "name": it["name"], "reason": "previous stash drop failed"})
                continue
            if oid in protected_stash_oids:
                skipped.append({"id": it["id"], "category": "stash", "name": it["name"], "reason": "protected: backup stash created in this run"})
                continue
            ok, verify_reason = verify_stash_live(ctx, it)
            if not ok:
                skipped.append({"id": it["id"], "category": "stash", "name": it["name"], "reason": verify_reason})
                continue
            try:
                sel, reason = drop_stash_by_oid(repo, oid, dry_run=dry_run)
            except RepoCleanError as exc:
                failed.append(
                    {
                        "id": it["id"],
                        "category": "stash",
                        "name": it["name"],
                        "oid": oid,
                        "error": str(exc),
                        "agent_guidance": (
                            "Stash drops halted due to concurrent stash mutation; report the exact OID "
                            "and restoration status from failed and never retry by stash number."
                        ),
                    }
                )
                stop_drops = True
                continue
            if not sel:
                skipped.append({"id": it["id"], "category": "stash", "name": it["name"], "reason": reason})
                continue
            recovery["stashes"].append(f"git stash apply --index {oid}")
            cleaned.append(
                {
                    "id": it["id"],
                    "category": "stash",
                    "name": sel,
                    "oid": oid,
                    "size_bytes": 0,
                    "action": "would_drop" if dry_run else "dropped",
                }
            )

    # Phase 4: Scratch / Temp files (skip any inside removed worktrees)
    for it in selected_files:
        fp = it["fingerprint"]
        wt_path = fp["worktree_path"]
        if wt_path in removed_worktree_paths:
            skipped.append({"id": it["id"], "category": it["category"], "name": it["name"], "path": it["path"], "reason": "covered_by_removed_worktree"})
            continue
        ok, reason = verify_file_live(ctx, it)
        if not ok:
            skipped.append({"id": it["id"], "category": it["category"], "name": it["name"], "path": it["path"], "reason": reason})
            continue
        try:
            rec = move_to_trash_or_fallback(
                it["path"],
                rel_hint=f"files/{fp['relpath']}",
                repo_slug=repo_slug,
                run_ts=run_ts,
                trash_mode=trash_mode,
                fallback_dir=fallback_dir,
                dry_run=dry_run,
            )
            recovery["trashed_files"].append(rec)
            cleaned.append(
                {
                    "id": it["id"],
                    "category": it["category"],
                    "name": it["name"],
                    "path": it["path"],
                    "size_bytes": it["size_bytes"],
                    "action": "would_trash" if dry_run else "trashed",
                }
            )
        except Exception as exc:
            failed.append({"id": it["id"], "category": it["category"], "name": it["name"], "path": it["path"], "error": str(exc)})

    cleaned_ids = {c["id"] for c in cleaned}
    already_gone_ids = {s["id"] for s in skipped if s.get("reason") == "already_gone"}
    retained_yellow = [
        {"id": it["id"], "category": it["category"], "name": it["name"], "path": it["path"]}
        for it in snap.get("items", [])
        if it["zone"] == "yellow"
        and it["id"] not in cleaned_ids
        and it["id"] not in already_gone_ids
        and not (it["category"] == "worktree" and it["fingerprint"]["path"] in removed_worktree_paths)
    ]

    if recovery["stashes"] or recovery["worktree_backup_stashes"]:
        recovery["stash_conflict_note"] = (
            "If `git stash apply --index <oid>` reports an index conflict on a diverged branch or HEAD, "
            "recover via `git stash branch <recovery-branch> <oid>` instead of omitting `--index` "
            "so staged-only edits are never lost."
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "dry_run": dry_run,
        "snapshot_path": snapshot_path,
        "summary": {
            "requested": len(selected_ids),
            "cleaned": len(cleaned),
            "skipped": len(skipped),
            "failed": len(failed),
            "freed_bytes": sum(c.get("size_bytes", 0) for c in cleaned),
        },
        "cleaned": cleaned,
        "skipped": skipped,
        "failed": failed,
        "retained_yellow": retained_yellow,
        "recovery": recovery,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repo_clean.py",
        description="Deterministic scanner and safe cleaner for repo-clean.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Read-only offline scan emitting JSON and writing an OS temp snapshot.")
    p_scan.add_argument("--repo", default=".", help="Path inside target Git repository (default: .)")
    p_scan.add_argument("--scope", choices=("all", "git"), default="all", help="Scan scope: all (4 categories) or git (worktrees + branches)")
    p_scan.add_argument("--idle-seconds", type=int, default=DEFAULT_IDLE_SECONDS, help="Idle threshold in seconds (default: 600)")
    p_scan.add_argument("--max-scratch-previews", type=int, default=DEFAULT_MAX_SCRATCH_PREVIEWS)
    p_scan.add_argument("--max-preview-lines", type=int, default=DEFAULT_MAX_PREVIEW_LINES)
    p_scan.add_argument("--max-preview-bytes", type=int, default=DEFAULT_MAX_PREVIEW_BYTES)
    p_scan.add_argument("--snapshot-out", default=None, help="Optional explicit snapshot output path")

    p_clean = sub.add_parser("clean", help="Safely clean confirmed IDs from a scan snapshot.")
    p_clean.add_argument("--snapshot", required=True, help="Snapshot JSON path emitted by scan")
    p_clean.add_argument("--ids", required=True, help="Comma-separated candidate IDs to clean (e.g. 1,2,4)")
    p_clean.add_argument("--dry-run", action="store_true", help="Verify fingerprints and preview actions without mutating anything")
    p_clean.add_argument(
        "--trash-mode",
        choices=("auto", "fallback"),
        default=os.environ.get("REPO_CLEAN_TRASH_MODE", "auto"),
        help="OS Trash mode: auto (default) or fallback (out-of-repo backup dir)",
    )
    p_clean.add_argument(
        "--fallback-dir",
        default=os.environ.get("REPO_CLEAN_FALLBACK_DIR"),
        help="Optional explicit backup directory when OS Trash is unavailable or --trash-mode=fallback",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "scan":
            res = build_scan_result(
                repo_arg=args.repo,
                scope=args.scope,
                idle_seconds=args.idle_seconds,
                max_scratch_previews=args.max_scratch_previews,
                max_preview_lines=args.max_preview_lines,
                max_preview_bytes=args.max_preview_bytes,
                snapshot_out=args.snapshot_out,
            )
        elif args.command == "clean":
            res = execute_clean(
                snapshot_path=args.snapshot,
                ids_csv=args.ids,
                dry_run=args.dry_run,
                trash_mode=args.trash_mode,
                fallback_dir=args.fallback_dir,
            )
        else:
            parser.error(f"Unknown command: {args.command}")
            return 2
    except RepoCleanError as exc:
        print(
            json.dumps(
                {
                    "error": str(exc),
                    "agent_guidance": (
                        "Stop and report this error transparently without falling back to "
                        "hand-written git branch -D, git worktree remove, git stash drop, or rm."
                    ),
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1

    print(json.dumps(res, ensure_ascii=False, indent=2))
    if args.command == "clean" and res["summary"]["failed"] > 0:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
