#!/usr/bin/env python3
"""Deterministic Git state sensing and safe worktree lifecycle helper for code-sync.

Zero third-party dependencies (Python 3.9+ standard library only).
Supports macOS and Linux.

Subcommands:
  sense     Offline read-only Git state inspection using --no-optional-locks.
            Resolves target branch alignment vs cached remote, mounted worktree
            dirty status, audit ref, and sibling temp-worktree collision checks.
  prepare   Prepares the safe landing workspace for <target> without ever
            running `git stash` or touching unrelated dirty files: fast-forwards
            clean mounted worktrees or unmounted refs safely, or creates an
            isolated sibling worktree `../<repo>-sync-<sanitized-target>`.
  snapshot  Read-only state seal before user confirmation or `/agent-review`.
            Verifies target branch, expected HEAD, strict allowlist, computes
            content + staged-index SHA-256 digests, previews the exact Git tree
            in temporary storage, and records ignored-file blockers in a 0600 snapshot.
  finish    After explicit user confirmation, re-verifies branch, HEAD, marker,
            strict allowlist, content + index fingerprint, absence of
            skip-worktree/assume-unchanged flags, and absence of unique or
            unverifiable Git-ignored files against `--snapshot` BEFORE
            staging on `<target>`, compares the locked index to the reviewed
            tree before committing, verifies the actual committed
            tree/files and post-commit worktree cleanliness/ignored files
            after Git hooks run, then removes only the temp worktree cleanly
            without `--force` or global `worktree prune`.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from typing import Any, BinaryIO, Dict, Iterator, List, Optional, Sequence, Set, Tuple

SCHEMA_VERSION = 1
MARKER_FILENAME = "ainward-code-sync.json"
MARKER_SCHEMA_VERSION = 1
SNAPSHOT_SCHEMA_VERSION = 2
STALE_SNAPSHOT_MAX_AGE_SECONDS = 86400
MAX_IGNORED_DIR_WALK_FILES = 500
PRUNABLE_GUIDANCE = (
    "Keep the registration. Reconnect an offline checkout or, if moved, confirm its new path "
    "before using `git worktree repair <new-path>`. For an abandoned checkout, use /repo-clean "
    "to check the private index, HEAD and locks before considering cleanup. Then re-run sense."
)

# Kept in exact parity with skills/repo-clean/scripts/repo_clean.py (verified in tests).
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


class CodeSyncError(RuntimeError):
    """Structured user-facing error."""

    def __init__(self, message: str, error_code: str = "error", details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.details = details or {}


def run_git(
    repo: str,
    args: Sequence[str],
    *,
    check: bool = False,
    binary: bool = False,
    no_optional_locks: bool = True,
    input_bytes: Optional[bytes] = None,
    env: Optional[Dict[str, str]] = None,
) -> subprocess.CompletedProcess:
    cmd = ["git"]
    if no_optional_locks:
        cmd.append("--no-optional-locks")
    cmd.extend(["-C", repo, *args])
    proc = subprocess.run(
        cmd,
        env=env,
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=not binary,
        errors=None if binary else "replace",
    )
    if check and proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace") if binary else proc.stderr
        raise CodeSyncError(f"git {' '.join(args)} failed: {err.strip()}", error_code="git_failed")
    return proc


def realpath_str(path: str) -> str:
    return os.path.realpath(path)


def normalize_relpath(relpath: str) -> str:
    s = relpath.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s.lstrip("/")


def sanitize_branch(branch: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", branch).strip("-.")
    return cleaned or "target"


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


def resolve_worktree_git_dir(wt_path: str) -> Optional[str]:
    proc = run_git(wt_path, ["rev-parse", "--git-dir"])
    if proc.returncode != 0:
        return None
    raw = proc.stdout.strip()
    if not raw:
        return None
    return realpath_str(raw if os.path.isabs(raw) else os.path.join(wt_path, raw))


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


def read_sync_marker_with_meta(wt_path: str, git_common_dir: str) -> Tuple[str, Optional[Dict[str, Any]], Optional[str]]:
    """Fail-closed reader returning ('absent' | 'valid' | 'invalid', data, sha256)."""
    git_dir = resolve_worktree_git_dir(wt_path)
    if not git_dir or git_dir == git_common_dir:
        return "absent", None, None
    worktrees_admin_root = os.path.join(git_common_dir, "worktrees")
    if not is_subpath(git_dir, worktrees_admin_root):
        return "absent", None, None
    marker_path = os.path.join(git_dir, MARKER_FILENAME)
    if not os.path.lexists(marker_path):
        return "absent", None, None
    if not os.path.isfile(marker_path) or os.path.islink(marker_path):
        return "invalid", None, None
    try:
        with open(marker_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        marker_sha = sha256_path(marker_path)
    except (OSError, ValueError):
        return "invalid", None, None
    if not isinstance(data, dict):
        return "invalid", None, None
    if data.get("schema_version") != MARKER_SCHEMA_VERSION or data.get("created_by") != "code-sync":
        return "invalid", None, None
    recorded_path = data.get("worktree_path")
    target_branch = data.get("target_branch")
    if not isinstance(recorded_path, str) or not isinstance(target_branch, str) or not target_branch.strip():
        return "invalid", None, None
    if realpath_str(recorded_path) != realpath_str(wt_path):
        return "invalid", None, None
    return "valid", data, marker_sha


def read_sync_marker(wt_path: str, git_common_dir: str) -> Optional[Dict[str, Any]]:
    """Fail-closed reader for a code-sync temp-worktree marker inside its private gitdir."""
    state, data, _ = read_sync_marker_with_meta(wt_path, git_common_dir)
    return data if state == "valid" else None


def write_sync_marker(
    wt_path: str,
    git_common_dir: str,
    target_branch: str,
    *,
    base_sha: Optional[str] = None,
    existing_marker: Optional[Dict[str, Any]] = None,
) -> str:
    """Write or refresh a private gitdir marker (never inside the working tree) for repo-clean interop."""
    git_dir = resolve_worktree_git_dir(wt_path)
    worktrees_admin_root = os.path.join(git_common_dir, "worktrees")
    if not git_dir or git_dir == git_common_dir or not is_subpath(git_dir, worktrees_admin_root):
        raise CodeSyncError(
            f"Unable to resolve linked worktree gitdir for marker: {wt_path}",
            error_code="marker_failed",
        )
    marker_path = os.path.join(git_dir, MARKER_FILENAME)
    now_ts = int(time.time())
    payload: Dict[str, Any] = {
        "schema_version": MARKER_SCHEMA_VERSION,
        "created_by": "code-sync",
        "target_branch": target_branch,
        "worktree_path": realpath_str(wt_path),
        "created_at": now_ts,
    }
    if base_sha:
        payload["base_sha"] = base_sha
    if existing_marker is not None:
        orig_created = existing_marker.get("created_at")
        if isinstance(orig_created, int) and not isinstance(orig_created, bool):
            payload["created_at"] = orig_created
        prev_count = existing_marker.get("reuse_count", 0)
        reuse_count = prev_count if (isinstance(prev_count, int) and not isinstance(prev_count, bool) and prev_count >= 0) else 0
        payload["reused_at"] = now_ts
        payload["reuse_count"] = reuse_count + 1
    fd = os.open(marker_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.chmod(marker_path, 0o600)
    except OSError:
        pass
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return marker_path


def parse_status_porcelain_z_with_ignored(raw: bytes) -> Tuple[List[Dict[str, str]], List[str]]:
    """Parse `git status --porcelain=v1 -z` into (non_ignored_entries, ignored_paths)."""
    entries: List[Dict[str, str]] = []
    ignored: List[str] = []
    tokens = raw.split(b"\x00")
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        i += 1
        if not tok or len(tok) < 3:
            continue
        code = tok[:2].decode("ascii", "replace")
        path = normalize_relpath(tok[3:].decode("utf-8", "surrogateescape"))
        orig_path: Optional[str] = None
        if code[0] in ("R", "C") or code[1] in ("R", "C"):
            if i < len(tokens):
                orig_path = normalize_relpath(tokens[i].decode("utf-8", "surrogateescape"))
                i += 1
        if code == "!!":
            ignored.append(path)
            continue
        item: Dict[str, str] = {"code": code, "path": path}
        if orig_path is not None:
            item["orig_path"] = orig_path
        entries.append(item)
    return entries, ignored


def parse_status_porcelain_z(raw: bytes) -> List[Dict[str, str]]:
    """Parse `git status --porcelain=v1 -z` into list of {code, path} entries."""
    entries, _ = parse_status_porcelain_z_with_ignored(raw)
    return entries


def parse_worktrees(repo: str) -> List[Dict[str, Any]]:
    # NUL framing keeps embedded newlines in paths and lock reasons intact.
    args = ["worktree", "list", "--porcelain"]
    proc = run_git(repo, [*args, "-z"], binary=True)
    separator = b"\0"
    if proc.returncode == 129:  # Older Git without worktree list -z.
        proc = run_git(repo, args, binary=True)
        separator = b"\n"
    if proc.returncode or not proc.stdout.startswith(b"worktree "):
        message = "Cannot list registered worktrees: " + os.fsdecode(proc.stderr).strip()
        raise CodeSyncError(message, error_code="git_failed")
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
                "prunable": False,
            }
        elif line.startswith("HEAD "):
            cur["head"] = line[len("HEAD ") :].strip()
        elif line.startswith("branch "):
            ref = line[len("branch ") :].strip()
            cur["branch"] = ref[len("refs/heads/") :] if ref.startswith("refs/heads/") else ref
        elif line == "detached":
            cur["detached"] = True
        elif line == "bare":
            cur["bare"] = True
        elif line == "locked" or line.startswith("locked "):
            cur["locked"] = True
        elif line == "prunable" or line.startswith("prunable "):
            cur["prunable"] = True
    if cur:
        worktrees.append(cur)
    return worktrees


def get_dirty_files(wt_path: str) -> List[Dict[str, str]]:
    proc = run_git(
        wt_path,
        ["status", "--porcelain=v1", "-z", "--untracked-files=all"],
        check=True,
        binary=True,
    )
    return parse_status_porcelain_z(proc.stdout)


def get_dirty_and_ignored(wt_path: str) -> Tuple[List[Dict[str, str]], List[str]]:
    proc = run_git(
        wt_path,
        ["status", "--porcelain=v1", "-z", "--ignored=matching", "--untracked-files=all"],
        check=True,
        binary=True,
    )
    return parse_status_porcelain_z_with_ignored(proc.stdout)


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


def parse_git_overwrite_paths(stderr_text: str) -> List[str]:
    """Extract conflicting file paths reported by Git merge/checkout overwrite errors."""
    paths: List[str] = []
    collecting = False
    for raw_line in stderr_text.splitlines():
        low = raw_line.lower()
        if "would be overwritten by" in low:
            collecting = True
            continue
        if collecting:
            if raw_line.startswith("\t"):
                p = normalize_relpath(raw_line.strip())
                if p and p not in paths:
                    paths.append(p)
            elif raw_line.strip().lower().startswith(("please ", "aborting")):
                collecting = False
            elif raw_line.startswith(" "):
                p = normalize_relpath(raw_line.strip())
                if p and p not in paths:
                    paths.append(p)
            else:
                collecting = False
    return paths


def parse_nul_paths(raw: bytes) -> List[str]:
    paths: List[str] = []
    for tok in raw.split(b"\x00"):
        if not tok:
            continue
        rel = normalize_relpath(tok.decode("utf-8", "surrogateescape"))
        if rel and rel not in paths:
            paths.append(rel)
    return sorted(paths)


def inspect_worktree_ignored_files(
    wt_path: str,
    ignored_relpaths: Sequence[str],
    reference_worktrees: Sequence[str],
) -> Dict[str, Any]:
    """Expand non-cache ignored files in a temp worktree and hash-compare vs kept reference worktrees."""
    identical: List[Dict[str, str]] = []
    unique: List[Dict[str, str]] = []
    unverifiable = False
    unverifiable_reasons: List[str] = []
    seen_files: Set[str] = set()

    def evaluate_file(rel: str, abs_p: str) -> None:
        nonlocal unverifiable
        rel_norm = normalize_relpath(rel)
        if rel_norm in seen_files or is_regenerable_noise_file(rel_norm):
            return
        seen_files.add(rel_norm)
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
            identical.append({"path": rel_norm, "sha256": digest, "matched_ref": matched_ref})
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
    }


def cached_diff(wt_path: str, env: Optional[Dict[str, str]] = None) -> bytes:
    return run_git(
        wt_path, ["diff", "--cached", "--raw", "--no-abbrev", "-z"], check=True, binary=True, env=env
    ).stdout


def compute_dirty_state(
    wt_path: str,
    non_ignored: Sequence[Dict[str, str]],
) -> Tuple[str, Dict[str, str], str]:
    """Compute exact content + file-mode + staged-index digest over dirty entries."""
    overall = hashlib.sha256()
    file_digests: Dict[str, str] = {}
    sorted_entries = sorted(
        non_ignored,
        key=lambda e: (e["path"], e["code"], e.get("orig_path", "")),
    )

    for entry in sorted_entries:
        rel = entry["path"]
        code = entry["code"]
        orig = entry.get("orig_path", "")
        eh = hashlib.sha256()
        eh.update(f"{code}\x00{rel}\x00{orig}\x00".encode("utf-8", "surrogateescape"))

        abs_p = os.path.join(wt_path, rel)
        if os.path.lexists(abs_p):
            try:
                st = os.lstat(abs_p)
                if os.path.islink(abs_p):
                    eh.update(b"symlink:")
                    eh.update(sha256_path(abs_p).encode("ascii"))
                elif os.path.isfile(abs_p):
                    exec_bit = 1 if (st.st_mode & 0o111) else 0
                    eh.update(f"file:{exec_bit}:{st.st_size}:".encode("ascii"))
                    eh.update(sha256_path(abs_p).encode("ascii"))
                elif os.path.isdir(abs_p):
                    eh.update(b"dir:")
                    sub_head = run_git(abs_p, ["rev-parse", "--verify", "--quiet", "HEAD"])
                    if sub_head.returncode == 0 and sub_head.stdout.strip():
                        eh.update(f"git:{sub_head.stdout.strip()}:".encode("ascii"))
                    for root, dirs, files in os.walk(abs_p):
                        dirs.sort()
                        files.sort()
                        rel_root = os.path.relpath(root, abs_p)
                        for fname in files:
                            fpath = os.path.join(root, fname)
                            frel = fname if rel_root == "." else f"{rel_root}/{fname}"
                            eh.update(f"{frel}:{sha256_path(fpath)}\x00".encode("utf-8", "surrogateescape"))
                else:
                    eh.update(f"special:{stat.S_IFMT(st.st_mode)}".encode("ascii"))
            except OSError as exc:
                raise CodeSyncError(f"Unable to hash file '{rel}' in temp worktree: {exc}", error_code="unreadable_file")
        else:
            eh.update(b"missing")

        entry_digest = eh.hexdigest()
        file_digests[rel] = entry_digest
        overall.update(f"{rel}\x00{entry_digest}\n".encode("utf-8", "surrogateescape"))

    cached = cached_diff(wt_path)
    cached_sha = hashlib.sha256(cached).hexdigest()
    overall.update(b"__CACHED__\x00")
    overall.update(cached)
    return overall.hexdigest(), file_digests, cached_sha


def get_reference_worktrees(ctx: Dict[str, Any], exclude_wt: str) -> List[str]:
    refs: List[str] = []
    for p in (ctx["primary_worktree"], ctx["active_worktree"]):
        if p and p != exclude_wt and os.path.isdir(p) and p not in refs:
            refs.append(p)
    return refs


def prune_stale_temp_snapshots(
    repo_hash: str,
    keep_path: str,
    now: float,
    max_age_seconds: int = STALE_SNAPSHOT_MAX_AGE_SECONDS,
) -> None:
    """Best-effort cleanup of stale OS-temp snapshots (>24h) for the same repo."""
    tmp_dir = tempfile.gettempdir()
    prefix = f"code-sync-{repo_hash}-"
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


def discover_repo(repo_arg: str) -> Dict[str, Any]:
    if not os.path.exists(repo_arg):
        raise CodeSyncError(f"Repository path does not exist: {repo_arg}", error_code="repo_not_found")
    top = run_git(repo_arg, ["rev-parse", "--show-toplevel"])
    if top.returncode != 0:
        raise CodeSyncError(f"Not inside a Git working tree: {repo_arg}", error_code="not_git_repo")
    active_wt = realpath_str(top.stdout.strip())

    common_raw = run_git(active_wt, ["rev-parse", "--git-common-dir"], check=True).stdout.strip()
    git_common_dir = realpath_str(common_raw if os.path.isabs(common_raw) else os.path.join(active_wt, common_raw))

    branch_proc = run_git(active_wt, ["symbolic-ref", "--quiet", "--short", "HEAD"])
    current_branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else None

    head_proc = run_git(active_wt, ["rev-parse", "--verify", "--quiet", "HEAD"])
    head_sha = head_proc.stdout.strip() if head_proc.returncode == 0 else None

    remotes_proc = run_git(active_wt, ["remote"])
    remotes = [r.strip() for r in remotes_proc.stdout.splitlines() if r.strip()]

    branches_proc = run_git(active_wt, ["for-each-ref", "--format=%(refname:short)", "refs/heads"])
    local_branches = sorted(b.strip() for b in branches_proc.stdout.splitlines() if b.strip())

    worktrees = parse_worktrees(active_wt)
    primary_wt = active_wt
    for wt in worktrees:
        if not wt["bare"] and wt["exists"]:
            primary_wt = wt["path"]
            break

    return {
        "active_worktree": active_wt,
        "primary_worktree": primary_wt,
        "git_common_dir": git_common_dir,
        "current_branch": current_branch,
        "head_sha": head_sha,
        "remotes": remotes,
        "local_branches": local_branches,
        "worktrees": worktrees,
    }


def validate_branch_name(repo: str, branch: str) -> None:
    if not branch or branch.startswith("-"):
        raise CodeSyncError(f"Invalid target branch name: {branch!r}", error_code="invalid_branch")
    proc = run_git(repo, ["check-ref-format", "--branch", branch])
    if proc.returncode != 0:
        raise CodeSyncError(f"Invalid target branch name: {branch!r}", error_code="invalid_branch")


def inspect_target(ctx: Dict[str, Any], target: str, remote: str) -> Dict[str, Any]:
    repo = ctx["active_worktree"]
    validate_branch_name(repo, target)

    local_ref = f"refs/heads/{target}"
    remote_ref = f"refs/remotes/{remote}/{target}"

    local_proc = run_git(repo, ["rev-parse", "--verify", "--quiet", local_ref])
    local_sha = local_proc.stdout.strip() if local_proc.returncode == 0 else None
    remote_proc = run_git(repo, ["rev-parse", "--verify", "--quiet", remote_ref])
    remote_sha = remote_proc.stdout.strip() if remote_proc.returncode == 0 else None

    ahead = 0
    behind = 0
    if local_sha and remote_sha:
        lr = run_git(repo, ["rev-list", "--left-right", "--count", f"{local_ref}...{remote_ref}"], check=True)
        parts = lr.stdout.strip().split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            ahead, behind = int(parts[0]), int(parts[1])
        if ahead == 0 and behind == 0:
            alignment = "up_to_date"
        elif ahead == 0 and behind > 0:
            alignment = "can_ff"
        elif ahead > 0 and behind == 0:
            alignment = "ahead_of_remote"
        else:
            alignment = "diverged"
    elif local_sha:
        alignment = "local_only"
    elif remote_sha:
        alignment = "remote_only"
    else:
        alignment = "missing"

    mounted_wt: Optional[Dict[str, Any]] = None
    prunable_mounted_wt: Optional[Dict[str, Any]] = None
    for wt in ctx["worktrees"]:
        if wt["branch"] == target and not wt["bare"]:
            if wt["exists"] and not wt["prunable"]:
                mounted_wt = wt
                break
            elif prunable_mounted_wt is None:
                prunable_mounted_wt = wt

    mounted_dirty_files: List[Dict[str, str]] = get_dirty_files(mounted_wt["path"]) if mounted_wt else []
    mounted_dirty = len(mounted_dirty_files) > 0
    mounted_index_flags: List[Dict[str, Any]] = detect_index_special_flags(mounted_wt["path"]) if mounted_wt else []
    mounted_in_progress_ops: List[Dict[str, Any]] = (
        detect_in_progress_git_ops(mounted_wt["path"]) if mounted_wt else []
    )
    in_progress_worktree: Optional[str] = mounted_wt["path"] if mounted_in_progress_ops and mounted_wt else None
    if not mounted_in_progress_ops:
        for wt in ctx["worktrees"]:
            if not wt["exists"] or wt["bare"] or wt["prunable"]:
                continue
            wt_ops = detect_in_progress_git_ops(wt["path"])
            if any(op.get("branch") == target for op in wt_ops):
                mounted_in_progress_ops = wt_ops
                in_progress_worktree = wt["path"]
                break

    primary = ctx["primary_worktree"]
    repo_name = os.path.basename(primary)
    planned_temp = os.path.normpath(
        os.path.join(os.path.dirname(primary), f"{repo_name}-sync-{sanitize_branch(target)}")
    )
    planned_temp_exists = os.path.lexists(planned_temp)
    planned_temp_registered = any(
        os.path.normpath(wt["path"]) == planned_temp or os.path.normpath(wt["raw_path"]) == planned_temp
        for wt in ctx["worktrees"]
    )
    mounted_is_sync_worktree = bool(
        mounted_wt and os.path.normpath(mounted_wt["path"]) == planned_temp
    )
    mounted_sync_marker = bool(
        mounted_wt and read_sync_marker(mounted_wt["path"], ctx["git_common_dir"]) is not None
    )

    audit_ref: Optional[str] = None
    cached_remote_used = False
    needs_decision = False
    decision_reason: Optional[str] = None
    lagging_dirty_worktree_commits = 0

    if alignment == "missing":
        needs_decision = True
        decision_reason = "target_branch_not_found_locally"
    elif mounted_in_progress_ops:
        needs_decision = True
        decision_reason = "target_git_op_in_progress"
    elif mounted_wt is None and prunable_mounted_wt is not None:
        needs_decision = True
        decision_reason = "target_prunable_worktree"
    elif alignment == "diverged":
        needs_decision = True
        decision_reason = "target_diverged_from_remote"
    elif alignment == "can_ff":
        if mounted_wt and (mounted_dirty or mounted_index_flags):
            audit_ref = local_ref
            cached_remote_used = False
            lagging_dirty_worktree_commits = behind
        else:
            audit_ref = remote_ref
            cached_remote_used = True
    elif alignment == "remote_only":
        audit_ref = remote_ref
        cached_remote_used = True
    else:
        audit_ref = local_ref
        cached_remote_used = False

    return {
        "branch": target,
        "remote": remote,
        "same_as_current": bool(ctx["current_branch"] and ctx["current_branch"] == target),
        "local_exists": local_sha is not None,
        "local_sha": local_sha,
        "remote_exists": remote_sha is not None,
        "remote_sha": remote_sha,
        "ahead_of_remote": ahead,
        "behind_remote": behind,
        "alignment": alignment,
        "mounted_worktree": mounted_wt["path"] if mounted_wt else None,
        "prunable_worktree": prunable_mounted_wt["path"] if (mounted_wt is None and prunable_mounted_wt) else None,
        "mounted_is_sync_worktree": mounted_is_sync_worktree,
        "mounted_sync_marker": mounted_sync_marker,
        "mounted_worktree_dirty": mounted_dirty,
        "mounted_worktree_dirty_files": mounted_dirty_files,
        "mounted_worktree_index_flags": mounted_index_flags,
        "mounted_worktree_in_progress_ops": mounted_in_progress_ops,
        "in_progress_worktree": in_progress_worktree,
        "lagging_dirty_worktree_commits": lagging_dirty_worktree_commits,
        "audit_target_ref": audit_ref,
        "cached_remote_used": cached_remote_used,
        "needs_decision": needs_decision,
        "decision_reason": decision_reason,
        "planned_temp_worktree": planned_temp,
        "planned_temp_worktree_exists": planned_temp_exists,
        "planned_temp_worktree_registered": planned_temp_registered,
    }


def cmd_sense(repo_arg: str, target: Optional[str], remote: str) -> Dict[str, Any]:
    ctx = discover_repo(repo_arg)
    source_dirty = get_dirty_files(ctx["active_worktree"])
    res: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "repo": {
            "active_worktree": ctx["active_worktree"],
            "primary_worktree": ctx["primary_worktree"],
            "git_common_dir": ctx["git_common_dir"],
            "current_branch": ctx["current_branch"],
            "head_sha": ctx["head_sha"],
            "remotes": ctx["remotes"],
            "local_branches": ctx["local_branches"],
        },
        "source_dirty": len(source_dirty) > 0,
        "source_dirty_files": source_dirty,
        "worktrees": [
            {
                "path": wt["path"],
                "branch": wt["branch"],
                "detached": wt["detached"],
                "bare": wt["bare"],
                "locked": wt["locked"],
                "prunable": wt["prunable"],
                "exists": wt["exists"],
            }
            for wt in ctx["worktrees"]
        ],
    }
    if target:
        res["target"] = inspect_target(ctx, target, remote)
        if res["target"]["decision_reason"] == "target_prunable_worktree":
            res["target"]["agent_guidance"] = PRUNABLE_GUIDANCE
    return res


def cmd_prepare(
    repo_arg: str,
    target: str,
    remote: str,
    allow_diverged_local: bool,
    reuse_temp_worktree: bool = False,
) -> Dict[str, Any]:
    ctx = discover_repo(repo_arg)
    repo = ctx["active_worktree"]
    info = inspect_target(ctx, target, remote)

    if info["alignment"] == "missing":
        raise CodeSyncError(
            f"Target branch '{target}' not found locally (nor '{remote}/{target}'). Run `git fetch` or verify branch name.",
            error_code="target_missing",
            details={"target": info},
        )
    if info["mounted_worktree_in_progress_ops"]:
        busy_wt = info["in_progress_worktree"] or info["mounted_worktree"]
        raise CodeSyncError(
            f"Refusing to prepare target '{target}': active Git operation in progress in '{busy_wt}': "
            + format_in_progress_git_ops(info["mounted_worktree_in_progress_ops"]),
            error_code="target_git_op_in_progress",
            details={
                "target_branch": target,
                "worktree": busy_wt,
                "in_progress_ops": info["mounted_worktree_in_progress_ops"],
            },
        )
    if info["prunable_worktree"]:
        raise CodeSyncError(
            f"Refusing to prepare target '{target}': branch is still registered to a missing/prunable worktree at "
            f"'{info['prunable_worktree']}'. {PRUNABLE_GUIDANCE}",
            error_code="target_prunable_worktree",
            details={
                "target_branch": target,
                "prunable_worktree": info["prunable_worktree"],
            },
        )
    if info["alignment"] == "diverged" and not allow_diverged_local:
        raise CodeSyncError(
            f"Local '{target}' has diverged from '{remote}/{target}' ({info['ahead_of_remote']} ahead, {info['behind_remote']} behind). Confirm direction before landing.",
            error_code="target_diverged",
            details={"target": info},
        )

    fast_forwarded = False
    cached_remote_used = False

    # Case A: <target> is checked out in an existing worktree.
    if info["mounted_worktree"]:
        wt_path = info["mounted_worktree"]
        if info["mounted_is_sync_worktree"] and not reuse_temp_worktree:
            raise CodeSyncError(
                f"Existing sibling sync worktree already mounts '{target}': {wt_path}. Inspect/clean it or pass --reuse-temp-worktree.",
                error_code="temp_worktree_exists",
                details={"planned_temp_worktree": wt_path, "registered": True},
            )
        if (
            info["alignment"] == "can_ff"
            and not info["mounted_worktree_dirty"]
            and not info["mounted_worktree_index_flags"]
        ):
            ff_proc = run_git(
                wt_path,
                ["merge", "--ff-only", "--no-overwrite-ignore", f"refs/remotes/{remote}/{target}"],
            )
            if ff_proc.returncode != 0:
                stderr_text = ff_proc.stderr.strip()
                conflict_paths = parse_git_overwrite_paths(stderr_text)
                is_overwrite = (
                    bool(conflict_paths)
                    or "overwritten by merge" in stderr_text.lower()
                    or "overwrite" in stderr_text.lower()
                )
                raise CodeSyncError(
                    f"Refused to fast-forward '{target}' in '{wt_path}' because local files would be overwritten"
                    + (f": {', '.join(conflict_paths)}" if conflict_paths else f": {stderr_text}"),
                    error_code="ff_ignored_conflict" if is_overwrite else "ff_failed",
                    details={
                        "worktree": wt_path,
                        "target_branch": target,
                        "remote_ref": f"refs/remotes/{remote}/{target}",
                        "conflicting_paths": conflict_paths,
                        "git_stderr": stderr_text,
                    },
                )
            fast_forwarded = True
            cached_remote_used = True
        live_sha = run_git(wt_path, ["rev-parse", "HEAD"], check=True).stdout.strip()
        if info["mounted_is_sync_worktree"] and info["mounted_sync_marker"]:
            existing_marker = read_sync_marker(wt_path, ctx["git_common_dir"])
            if existing_marker is not None:
                write_sync_marker(
                    wt_path,
                    ctx["git_common_dir"],
                    target,
                    base_sha=live_sha,
                    existing_marker=existing_marker,
                )
        return {
            "schema_version": SCHEMA_VERSION,
            "target_branch": target,
            "landing_path": wt_path,
            "created_temp_worktree": False,
            "reused_temp_worktree": info["mounted_is_sync_worktree"],
            "sync_marker_present": info["mounted_sync_marker"],
            "fast_forwarded": fast_forwarded,
            "cached_remote_used": cached_remote_used,
            "base_sha": live_sha,
            "lagging_dirty_worktree_commits": info["lagging_dirty_worktree_commits"],
            "target_dirty": info["mounted_worktree_dirty"],
            "target_dirty_files": info["mounted_worktree_dirty_files"],
            "target_index_special_flags": info["mounted_worktree_index_flags"],
        }

    # Case B: <target> is NOT checked out anywhere -> align ref safely and create sibling worktree.
    planned_temp = info["planned_temp_worktree"]
    if info["planned_temp_worktree_exists"] or info["planned_temp_worktree_registered"]:
        raise CodeSyncError(
            f"Planned sibling temp worktree path already exists: {planned_temp}. Inspect or clean it before retrying.",
            error_code="temp_worktree_exists",
            details={"planned_temp_worktree": planned_temp},
        )

    if info["alignment"] == "can_ff":
        # Safe fast-forward without checkout (refuses non-ff updates).
        run_git(repo, ["fetch", ".", f"refs/remotes/{remote}/{target}:refs/heads/{target}"], check=True)
        fast_forwarded = True
        cached_remote_used = True
    elif info["alignment"] == "remote_only":
        run_git(repo, ["branch", "--track", target, f"refs/remotes/{remote}/{target}"], check=True)
        cached_remote_used = True

    run_git(repo, ["worktree", "add", planned_temp, target], check=True)
    landing_real = realpath_str(planned_temp)
    live_sha = run_git(landing_real, ["rev-parse", "HEAD"], check=True).stdout.strip()
    write_sync_marker(landing_real, ctx["git_common_dir"], target, base_sha=live_sha)
    return {
        "schema_version": SCHEMA_VERSION,
        "target_branch": target,
        "landing_path": landing_real,
        "created_temp_worktree": True,
        "reused_temp_worktree": False,
        "sync_marker_present": True,
        "fast_forwarded": fast_forwarded,
        "cached_remote_used": cached_remote_used,
        "base_sha": live_sha,
        "lagging_dirty_worktree_commits": 0,
        "target_dirty": False,
        "target_dirty_files": [],
        "target_index_special_flags": [],
    }


def validate_managed_temp_worktree(ctx: Dict[str, Any], worktree_arg: str) -> Tuple[str, Dict[str, Any]]:
    repo = ctx["active_worktree"]
    primary = ctx["primary_worktree"]

    if not os.path.isdir(worktree_arg):
        raise CodeSyncError(f"Temp worktree does not exist: {worktree_arg}", error_code="worktree_not_found")
    wt_real = realpath_str(worktree_arg)

    if wt_real in (primary, repo):
        raise CodeSyncError("Refusing to finish/remove the primary or active worktree", error_code="protected_worktree")

    expected_prefix = f"{os.path.basename(primary)}-sync-"
    if not os.path.basename(wt_real).startswith(expected_prefix):
        raise CodeSyncError(
            f"Refusing to operate on unmanaged worktree '{wt_real}' (expected basename prefix '{expected_prefix}')",
            error_code="unmanaged_worktree",
        )

    matched_wt: Optional[Dict[str, Any]] = None
    for wt in ctx["worktrees"]:
        if wt["path"] == wt_real:
            matched_wt = wt
            break
    if matched_wt is None:
        raise CodeSyncError(f"Worktree '{wt_real}' is not registered in this repository", error_code="unregistered_worktree")
    if matched_wt["bare"] or matched_wt["locked"]:
        raise CodeSyncError("Refusing to operate on bare or locked worktree", error_code="protected_worktree")
    if not matched_wt["branch"]:
        raise CodeSyncError("Temp worktree is detached; refusing to commit to detached HEAD", error_code="detached_head")
    return wt_real, matched_wt


def parse_allowlist_paths(wt_real: str, raw_paths: Sequence[str]) -> List[str]:
    requested_files: List[str] = []
    for raw in raw_paths:
        if not isinstance(raw, str):
            raise CodeSyncError(f"Invalid relative file path: {raw!r}", error_code="invalid_path")
        tok = normalize_relpath(raw.strip())
        if not tok:
            continue
        if tok == ".." or tok.startswith("../") or "/../" in tok or tok.endswith("/.."):
            raise CodeSyncError(f"Invalid relative file path: {raw!r}", error_code="invalid_path")
        abs_f = os.path.normpath(os.path.join(wt_real, tok))
        if not is_subpath(abs_f, wt_real):
            raise CodeSyncError(f"File path escapes worktree: {raw!r}", error_code="invalid_path")
        if tok not in requested_files:
            requested_files.append(tok)
    if not requested_files:
        raise CodeSyncError("No files specified via --files", error_code="empty_files")
    return requested_files


def enforce_allowlist(live_dirty: Sequence[Dict[str, str]], requested_files: Sequence[str]) -> None:
    allowset = set(requested_files)
    unexpected: List[str] = []
    for entry in live_dirty:
        p = entry["path"]
        orig = entry.get("orig_path")
        if p not in allowset:
            unexpected.append(p)
        if orig is not None and "R" in entry["code"] and orig not in allowset:
            unexpected.append(orig)
    if unexpected:
        unexpected_unique = sorted(set(unexpected))
        raise CodeSyncError(
            f"Unexpected dirty files in temp worktree outside --files allowlist: {', '.join(unexpected_unique)}",
            error_code="unexpected_dirty_files",
            details={"unexpected_files": unexpected_unique},
        )


def find_ignored_allowlist_paths(
    wt_path: str,
    requested_files: Sequence[str],
    live_dirty: Sequence[Dict[str, str]],
) -> List[str]:
    """Return allowlist paths that are untracked and Git-ignored (cannot be staged normally)."""
    dirty_paths: Set[str] = set()
    for entry in live_dirty:
        dirty_paths.add(entry["path"])
        orig = entry.get("orig_path")
        if orig:
            dirty_paths.add(orig)
    candidates = [p for p in requested_files if p not in dirty_paths]
    if not candidates:
        return []

    ignored_found: List[str] = []
    seen: Set[str] = set()
    env = dict(os.environ, GIT_LITERAL_PATHSPECS="1")
    chunk_size = 200
    for i in range(0, len(candidates), chunk_size):
        chunk = candidates[i : i + chunk_size]
        proc = run_git(
            wt_path,
            ["ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", *chunk],
            binary=True,
            env=env,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", "replace").strip()
            raise CodeSyncError(
                f"Unable to verify whether --files contains Git-ignored paths: {err}",
                error_code="git_failed",
            )
        matched = [
            normalize_relpath(tok.decode("utf-8", "surrogateescape"))
            for tok in proc.stdout.split(b"\x00")
            if tok
        ]
        if not matched:
            continue
        for req in chunk:
            req_norm = req.rstrip("/")
            if not req_norm or req_norm in seen:
                continue
            if any(m == req_norm or m.startswith(req_norm + "/") for m in matched):
                seen.add(req_norm)
                ignored_found.append(req_norm)
    return sorted(ignored_found)


def managed_index_path(wt: str) -> str:
    git_dir = resolve_worktree_git_dir(wt)
    raw = run_git(wt, ["rev-parse", "--git-path", "index"], check=True).stdout.rstrip("\n")
    path = os.path.abspath(os.path.join(wt, raw))
    if not git_dir or path != os.path.join(git_dir, "index") or os.path.islink(path):
        raise CodeSyncError("Refusing a redirected worktree index", error_code="invalid_index")
    return path


def copy_index(source_path: str, output: BinaryIO) -> None:
    # Git uses the index timestamp to detect same-size changes within one
    # clock tick. A newer copy could incorrectly mark a changed file clean.
    with open(source_path, "rb") as source:
        info = os.fstat(source.fileno())
        shutil.copyfileobj(source, output)
    output.flush()
    os.fchmod(output.fileno(), stat.S_IMODE(info.st_mode))
    os.utime(output.fileno(), ns=(info.st_atime_ns, info.st_mtime_ns))


def stage_and_write_tree(wt: str, dirty: Sequence[Dict[str, str]], env: Dict[str, str], *, preview: bool) -> str:
    """Use identical Git staging semantics for the isolated preview and the real index."""
    options = ["-c", "core.hooksPath=/dev/null", "-c", "core.splitIndex=false"] if preview else []
    # Stage tracked unstaged edits/deletions with `-u` so tracked files inside ignored dirs
    # (e.g. `ops/build/tasks.py` when `.gitignore` lists `build/`) stage cleanly without `-f`,
    # and stage non-ignored untracked files (`??`) with `-A`.
    literal_env = dict(env, GIT_LITERAL_PATHSPECS="1")
    tracked_paths = sorted({e["path"] for e in dirty if e["code"] != "??" and e["code"][1] != " "})
    untracked_paths = sorted({e["path"] for e in dirty if e["code"] == "??"})
    if tracked_paths:
        run_git(wt, [*options, "add", "-u", "--", *tracked_paths], check=True, env=literal_env)
    if untracked_paths:
        run_git(wt, [*options, "add", "-A", "--", *untracked_paths], check=True, env=literal_env)
    return run_git(wt, [*options, "write-tree"], check=True, env=env).stdout.strip()


def tree_changes(wt: str, base: str, tree: str, env: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Keep full mode/blob changes for diagnostics after the preview objects are discarded."""
    raw = run_git(
        wt, ["diff-tree", "--no-commit-id", "--no-renames", "--no-abbrev", "--raw", "-r", "-z", base, tree],
        binary=True, check=True, env=env,
    ).stdout
    # With renames disabled, each record is a NUL-separated header and path.
    fields = raw.split(b"\x00")
    return {os.fsdecode(path): header.decode("ascii") for header, path in zip(fields[::2], fields[1::2])}


def preview_commit_tree(wt: str, head: str, dirty: Sequence[Dict[str, str]]) -> Tuple[str, Dict[str, str]]:
    """Seal what Git would commit without writing the worktree index or repository objects."""
    index_path = managed_index_path(wt)
    objects_path = run_git(wt, ["rev-parse", "--git-path", "objects"], check=True).stdout.rstrip("\n")
    with tempfile.TemporaryDirectory(prefix="code-sync-preview-") as tmp:
        index = os.path.join(tmp, "index")
        objects = os.path.join(tmp, "objects")
        try:
            with open(index, "xb") as output:
                copy_index(index_path, output)
            os.mkdir(objects)
        except OSError as exc:
            raise CodeSyncError(f"Cannot prepare isolated index: {exc}", error_code="preview_failed") from exc
        # Quote the alternate so a colon in the repository path cannot split it.
        alternate = json.dumps(os.path.join(wt, objects_path), ensure_ascii=False)
        existing = os.environ.get("GIT_ALTERNATE_OBJECT_DIRECTORIES")
        env = dict(
            os.environ, GIT_INDEX_FILE=index, GIT_OBJECT_DIRECTORY=objects,
            GIT_ALTERNATE_OBJECT_DIRECTORIES=alternate + (os.pathsep + existing if existing else ""),
        )
        tree = stage_and_write_tree(wt, dirty, env, preview=True)
        return tree, tree_changes(wt, head, tree, env)


@contextmanager
def locked_commit_index(wt: str) -> Iterator[Dict[str, str]]:
    """Use Git's exclusive index.lock convention across add, verification and commit.

    Git updates the lock copy via GIT_INDEX_FILE, including inside hooks. Publish
    it only after a successful commit. Never steal or unlink another writer's lock.
    """
    index = managed_index_path(wt)
    lock = index + ".lock"
    try:
        output = open(lock, "xb")
    except OSError as exc:
        raise CodeSyncError(f"Cannot lock worktree index: {exc}", error_code="index_locked") from exc
    try:
        with output:
            copy_index(index, output)
        yield dict(os.environ, GIT_INDEX_FILE=lock)
    except BaseException as exc:
        try:
            os.unlink(lock)
        except FileNotFoundError:
            pass
        if isinstance(exc, OSError):
            raise CodeSyncError(f"Could not prepare commit index: {exc}", error_code="index_failed") from exc
        raise
    try:
        os.replace(lock, index)
    except OSError as exc:
        # HEAD already advanced. Keep the candidate index for manual recovery.
        sha = run_git(wt, ["rev-parse", "HEAD"]).stdout.strip()
        raise CodeSyncError(
            f"Committed {sha} but could not publish the index: {exc}", error_code="post_commit_index_failed",
            details={"worktree": wt, "commit_sha": sha, "index_lock": lock},
        ) from exc


def cmd_snapshot(
    repo_arg: str,
    worktree_arg: str,
    target: str,
    base_sha: str,
    files_csv: str,
    snapshot_out: Optional[str] = None,
) -> Dict[str, Any]:
    ctx = discover_repo(repo_arg)
    validate_branch_name(ctx["active_worktree"], target)
    expected_head = base_sha.strip()
    if not expected_head:
        raise CodeSyncError("--base-sha must not be empty", error_code="invalid_base_sha")

    wt_real, matched_wt = validate_managed_temp_worktree(ctx, worktree_arg)
    if matched_wt["branch"] != target:
        raise CodeSyncError(
            f"Temp worktree branch drifted: expected '{target}', found '{matched_wt['branch']}'",
            error_code="branch_drifted",
            details={"expected_branch": target, "actual_branch": matched_wt["branch"]},
        )

    live_head = run_git(wt_real, ["rev-parse", "--verify", "HEAD"], check=True).stdout.strip()
    if live_head != expected_head:
        raise CodeSyncError(
            f"Temp worktree HEAD drifted: expected '{expected_head}', found '{live_head}'",
            error_code="head_drifted",
            details={"expected_head": expected_head, "actual_head": live_head},
        )

    marker_state, marker_data, marker_sha256 = read_sync_marker_with_meta(wt_real, ctx["git_common_dir"])
    if marker_state == "invalid":
        raise CodeSyncError(
            "Temp worktree private code-sync marker is corrupted or invalid",
            error_code="invalid_marker",
            details={"worktree": wt_real},
        )
    if marker_state == "valid" and marker_data is not None and marker_data["target_branch"] != target:
        raise CodeSyncError(
            f"Temp worktree marker targets '{marker_data['target_branch']}', not '{target}'",
            error_code="marker_drifted",
            details={"expected_branch": target, "marker_branch": marker_data["target_branch"]},
        )

    requested_files = parse_allowlist_paths(wt_real, files_csv.split(","))
    in_progress_ops = detect_in_progress_git_ops(wt_real, include_index_lock=True)
    if in_progress_ops:
        raise CodeSyncError(
            "Refusing snapshot: active Git operation in progress in temp worktree: "
            + format_in_progress_git_ops(in_progress_ops),
            error_code="git_op_in_progress",
            details={"worktree": wt_real, "in_progress_ops": in_progress_ops},
        )
    index_special_flags = detect_index_special_flags(wt_real)
    live_dirty = get_dirty_files(wt_real)
    enforce_allowlist(live_dirty, requested_files)
    ignored_in_allowlist = find_ignored_allowlist_paths(wt_real, requested_files, live_dirty)
    if ignored_in_allowlist:
        raise CodeSyncError(
            "Refusing snapshot: --files includes untracked Git-ignored paths that cannot be staged normally: "
            + ", ".join(ignored_in_allowlist),
            error_code="ignored_files_in_allowlist",
            details={"ignored_files": ignored_in_allowlist, "worktree": wt_real},
        )
    if not live_dirty:
        raise CodeSyncError(
            "No pending changes for the requested --files; refusing empty snapshot",
            error_code="nothing_to_commit",
        )

    dirty_digest, file_digests, cached_diff_sha256 = compute_dirty_state(wt_real, live_dirty)
    reviewed_tree, reviewed_changes = preview_commit_tree(wt_real, live_head, live_dirty)
    # Refuse a preview assembled across two different versions of the working tree.
    verified_dirty, ignored_paths = get_dirty_and_ignored(wt_real)
    if compute_dirty_state(wt_real, verified_dirty)[0] != dirty_digest:
        raise CodeSyncError("Temp worktree changed while taking snapshot", error_code="content_drifted")
    post_preview_ops = detect_in_progress_git_ops(wt_real, include_index_lock=True)
    if post_preview_ops:
        raise CodeSyncError(
            "Temp worktree started a Git operation while taking snapshot: "
            + format_in_progress_git_ops(post_preview_ops),
            error_code="git_op_in_progress",
            details={"worktree": wt_real, "in_progress_ops": post_preview_ops},
        )
    ignored_info = inspect_worktree_ignored_files(wt_real, ignored_paths, get_reference_worktrees(ctx, wt_real))
    children = nested_worktree_paths(wt_real, parse_worktrees(ctx["active_worktree"]))

    now = time.time()
    default_temp_repo_hash: Optional[str] = None
    if snapshot_out:
        snapshot_path = os.path.abspath(snapshot_out)
    else:
        default_temp_repo_hash = hashlib.sha256(ctx["git_common_dir"].encode("utf-8")).hexdigest()[:10]
        ts_str = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        fname = f"code-sync-{default_temp_repo_hash}-{ts_str}-{os.getpid()}.json"
        snapshot_path = os.path.join(tempfile.gettempdir(), fname)

    unique_ignored_paths = [x["path"] for x in ignored_info["unique_ignored"]]
    identical_ignored_paths = [x["path"] for x in ignored_info["identical_ignored"]]
    can_finish = (
        not children
        and len(unique_ignored_paths) == 0
        and not ignored_info["unverifiable_ignored"]
        and len(index_special_flags) == 0
    )
    payload: Dict[str, Any] = {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "created_by": "code-sync",
        "created_at": int(now),
        "snapshot_path": snapshot_path,
        "repo": {
            "active_worktree": ctx["active_worktree"],
            "primary_worktree": ctx["primary_worktree"],
            "git_common_dir": ctx["git_common_dir"],
        },
        "worktree": wt_real,
        "target_branch": target,
        "expected_head": live_head,
        "reviewed_tree": reviewed_tree,
        "reviewed_changes": reviewed_changes,
        "marker_present": marker_state == "valid",
        "marker_sha256": marker_sha256,
        "files": requested_files,
        "dirty_digest": dirty_digest,
        "file_digests": file_digests,
        "cached_diff_sha256": cached_diff_sha256,
        "index_special_flags": index_special_flags,
        "nested_worktrees": children,
        "unique_ignored_files": unique_ignored_paths,
        "identical_ignored_files": identical_ignored_paths,
        "unverifiable_ignored": ignored_info["unverifiable_ignored"],
        "unverifiable_reasons": ignored_info["unverifiable_reasons"],
        "can_finish": can_finish,
    }
    if not can_finish:
        payload["agent_guidance"] = (
            "Blockers prevent safe commit and cleanup: name the exact blocking paths/reasons, "
            "put keeping the temporary worktree first as (Recommended), omit commit/cleanup, "
            "and do not run finish or clear/delete blockers without explicit user approval."
        )

    parent_dir = os.path.dirname(snapshot_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)
    fd = os.open(snapshot_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.chmod(snapshot_path, 0o600)
    except OSError:
        pass
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    if default_temp_repo_hash is not None:
        prune_stale_temp_snapshots(default_temp_repo_hash, snapshot_path, now)

    return payload


def load_finish_snapshot(snapshot_path: str) -> Dict[str, Any]:
    if not os.path.isfile(snapshot_path) or os.path.islink(snapshot_path):
        raise CodeSyncError(f"Snapshot file not found: {snapshot_path}", error_code="snapshot_not_found")
    try:
        with open(snapshot_path, "r", encoding="utf-8") as fh:
            snap = json.load(fh)
    except (OSError, ValueError) as exc:
        raise CodeSyncError(f"Unable to read snapshot file: {exc}", error_code="invalid_snapshot")
    if not isinstance(snap, dict):
        raise CodeSyncError("Snapshot JSON must be an object", error_code="invalid_snapshot")
    if snap.get("schema_version") != SNAPSHOT_SCHEMA_VERSION or snap.get("created_by") != "code-sync":
        raise CodeSyncError(
            f"Unsupported snapshot schema or creator: {snap.get('schema_version')!r}",
            error_code="invalid_snapshot",
        )
    repo_meta = snap.get("repo")
    if (
        not isinstance(repo_meta, dict)
        or not isinstance(repo_meta.get("active_worktree"), str)
        or not isinstance(repo_meta.get("git_common_dir"), str)
    ):
        raise CodeSyncError("Snapshot missing required repo metadata", error_code="invalid_snapshot")
    for req_str in ("worktree", "target_branch", "expected_head", "reviewed_tree", "dirty_digest", "cached_diff_sha256"):
        val = snap.get(req_str)
        if not isinstance(val, str) or not val.strip():
            raise CodeSyncError(f"Snapshot missing required field '{req_str}'", error_code="invalid_snapshot")
    if not isinstance(snap.get("files"), list) or not isinstance(snap.get("file_digests"), dict):
        raise CodeSyncError("Snapshot missing required files or file_digests", error_code="invalid_snapshot")
    if not isinstance(snap.get("reviewed_changes"), dict):
        raise CodeSyncError("Snapshot missing reviewed changes", error_code="invalid_snapshot")
    if not isinstance(snap.get("marker_present"), bool):
        raise CodeSyncError("Snapshot missing required marker_present boolean", error_code="invalid_snapshot")
    if snap["marker_present"] and (not isinstance(snap.get("marker_sha256"), str) or not snap["marker_sha256"]):
        raise CodeSyncError("Snapshot missing required marker_sha256", error_code="invalid_snapshot")
    if not isinstance(snap.get("can_finish"), bool):
        raise CodeSyncError("Snapshot missing required can_finish boolean", error_code="invalid_snapshot")
    return snap


def check_no_nested_worktrees(
    repo: str, wt: str, *, commit_sha: Optional[str] = None, committed_files: Optional[List[str]] = None,
) -> None:
    """A hook or a parallel session can register a child after the snapshot."""
    details: Dict[str, Any] = {"worktree": wt}
    if commit_sha:
        details.update(commit_sha=commit_sha, committed_files=committed_files)
    try:
        children = nested_worktree_paths(wt, parse_worktrees(repo))
    except (OSError, CodeSyncError) as exc:
        raise CodeSyncError(
            f"Cannot verify registered worktrees, preserving '{wt}': {exc}",
            error_code="worktree_remove_failed" if commit_sha else "git_failed", details=details,
        ) from exc
    if children:
        raise CodeSyncError(
            f"Preserving '{wt}' because it contains registered worktrees: " + ", ".join(children),
            error_code="post_commit_nested_worktrees" if commit_sha else "nested_worktrees",
            details={**details, "nested_worktrees": children},
        )


def cmd_finish(snapshot_path: str, message: str) -> Dict[str, Any]:
    if not message.strip():
        raise CodeSyncError("Commit message must not be empty", error_code="empty_message")

    snap = load_finish_snapshot(snapshot_path)
    if not snap["can_finish"]:
        raise CodeSyncError(
            "Refusing finish: snapshot was sealed with can_finish=false due to blockers at snapshot time; "
            "resolve blockers with user approval and take a fresh snapshot before running finish",
            error_code="snapshot_not_finishable",
            details={
                "snapshot_path": os.path.abspath(snapshot_path),
                "worktree": snap["worktree"],
                "index_special_flags": snap.get("index_special_flags", []),
                "nested_worktrees": snap.get("nested_worktrees", []),
                "unique_ignored_files": snap.get("unique_ignored_files", []),
                "unverifiable_ignored": snap.get("unverifiable_ignored", False),
                "unverifiable_reasons": snap.get("unverifiable_reasons", []),
            },
        )
    repo_probe = snap["repo"]["active_worktree"]
    if not os.path.isdir(repo_probe) and isinstance(snap["repo"].get("primary_worktree"), str):
        repo_probe = snap["repo"]["primary_worktree"]
    ctx = discover_repo(repo_probe)
    repo = ctx["active_worktree"]
    if ctx["git_common_dir"] != snap["repo"]["git_common_dir"]:
        raise CodeSyncError(
            "Snapshot repository does not match live git common dir",
            error_code="repo_mismatch",
            details={"expected": snap["repo"]["git_common_dir"], "actual": ctx["git_common_dir"]},
        )

    wt_real, matched_wt = validate_managed_temp_worktree(ctx, snap["worktree"])
    if wt_real != snap["worktree"]:
        raise CodeSyncError(
            "Temp worktree realpath drifted since snapshot",
            error_code="worktree_drifted",
            details={"expected": snap["worktree"], "actual": wt_real},
        )

    expected_branch = snap["target_branch"]
    if matched_wt["branch"] != expected_branch:
        raise CodeSyncError(
            f"Temp worktree branch drifted since snapshot: expected '{expected_branch}', found '{matched_wt['branch']}'",
            error_code="branch_drifted",
            details={"expected_branch": expected_branch, "actual_branch": matched_wt["branch"]},
        )

    live_head = run_git(wt_real, ["rev-parse", "--verify", "HEAD"], check=True).stdout.strip()
    if live_head != snap["expected_head"]:
        raise CodeSyncError(
            f"Temp worktree HEAD drifted since snapshot: expected '{snap['expected_head']}', found '{live_head}'",
            error_code="head_drifted",
            details={"expected_head": snap["expected_head"], "actual_head": live_head},
        )

    marker_state, marker_data, live_marker_sha = read_sync_marker_with_meta(wt_real, ctx["git_common_dir"])
    if marker_state == "invalid":
        raise CodeSyncError(
            "Temp worktree private code-sync marker is corrupted or invalid",
            error_code="invalid_marker",
            details={"worktree": wt_real},
        )
    if snap["marker_present"]:
        if (
            marker_state != "valid"
            or marker_data is None
            or marker_data["target_branch"] != expected_branch
            or live_marker_sha != snap["marker_sha256"]
        ):
            raise CodeSyncError(
                "Temp worktree code-sync marker changed or disappeared since snapshot",
                error_code="marker_drifted",
                details={"worktree": wt_real},
            )
    elif marker_state != "absent":
        raise CodeSyncError(
            "Temp worktree code-sync marker unexpectedly appeared since snapshot",
            error_code="marker_drifted",
            details={"worktree": wt_real},
        )

    requested_files = parse_allowlist_paths(wt_real, snap["files"])

    check_no_nested_worktrees(repo, wt_real)
    # Refuse BEFORE staging/committing if another Git operation or lock is active in the temp worktree.
    live_in_progress_ops = detect_in_progress_git_ops(wt_real, include_index_lock=True)
    if live_in_progress_ops:
        only_index_lock = all(op.get("op") == "index_lock" for op in live_in_progress_ops)
        raise CodeSyncError(
            "Refusing to commit and remove temp worktree while a Git operation is in progress: "
            + format_in_progress_git_ops(live_in_progress_ops),
            error_code="index_locked" if only_index_lock else "git_op_in_progress",
            details={"worktree": wt_real, "in_progress_ops": live_in_progress_ops},
        )

    # Refuse BEFORE staging/committing if skip-worktree or assume-unchanged index flags hide potential edits.
    live_index_flags = detect_index_special_flags(wt_real)
    if live_index_flags:
        raise CodeSyncError(
            "Refusing to commit and remove temp worktree with skip-worktree/assume-unchanged index flags: "
            + format_index_special_flags(live_index_flags),
            error_code="index_special_flags",
            details={"index_special_flags": live_index_flags, "worktree": wt_real},
        )

    # Enforce strict scope allowlist & exact content/index fingerprint before staging/committing.
    live_dirty, ignored_paths = get_dirty_and_ignored(wt_real)
    enforce_allowlist(live_dirty, requested_files)
    ignored_in_allowlist = find_ignored_allowlist_paths(wt_real, requested_files, live_dirty)
    if ignored_in_allowlist:
        raise CodeSyncError(
            "Refusing to commit: --files includes untracked Git-ignored paths that cannot be staged normally: "
            + ", ".join(ignored_in_allowlist),
            error_code="ignored_files_in_allowlist",
            details={"ignored_files": ignored_in_allowlist, "worktree": wt_real},
        )

    live_dirty_digest, live_file_digests, live_cached_sha = compute_dirty_state(wt_real, live_dirty)
    if live_dirty_digest != snap["dirty_digest"] or live_cached_sha != snap["cached_diff_sha256"]:
        snap_digests = snap["file_digests"]
        drifted_files = sorted(
            p for p in (set(live_file_digests) | set(snap_digests)) if live_file_digests.get(p) != snap_digests.get(p)
        )
        raise CodeSyncError(
            "Temp worktree content or staged index drifted since snapshot; refusing to commit unreviewed edits"
            + (f": {', '.join(drifted_files)}" if drifted_files else ""),
            error_code="content_drifted",
            details={
                "drifted_files": drifted_files,
                "expected_digest": snap["dirty_digest"],
                "actual_digest": live_dirty_digest,
                "index_drifted": live_cached_sha != snap["cached_diff_sha256"],
            },
        )

    # Refuse BEFORE committing if unique or unverifiable non-cache ignored files exist in temp worktree.
    ref_worktrees = get_reference_worktrees(ctx, wt_real)
    ignored_info = inspect_worktree_ignored_files(wt_real, ignored_paths, ref_worktrees)
    if ignored_info["unverifiable_ignored"]:
        raise CodeSyncError(
            "Refusing to commit and remove temp worktree containing unverifiable non-cache ignored files",
            error_code="unverifiable_ignored_files",
            details={"unverifiable_reasons": ignored_info["unverifiable_reasons"], "worktree": wt_real},
        )
    if ignored_info["unique_ignored"]:
        u_paths = [x["path"] for x in ignored_info["unique_ignored"]]
        raise CodeSyncError(
            f"Refusing to commit and remove temp worktree containing unique ignored files: {', '.join(u_paths)}",
            error_code="unique_ignored_files",
            details={"unique_ignored_files": u_paths, "worktree": wt_real},
        )

    expected_head = snap["expected_head"]
    expected_tree = snap["reviewed_tree"]
    if not snap["reviewed_changes"]:
        raise CodeSyncError("Nothing staged for the requested --files; refusing empty commit", error_code="nothing_to_commit")

    with locked_commit_index(wt_real) as env:
        # Another writer may have staged same-path changes during ignored-file inspection.
        if hashlib.sha256(cached_diff(wt_real, env)).hexdigest() != snap["cached_diff_sha256"]:
            raise CodeSyncError("Index changed before staging", error_code="content_drifted", details={"index_drifted": True})
        staged_tree = stage_and_write_tree(wt_real, live_dirty, env, preview=False)
        if staged_tree != expected_tree:
            staged = tree_changes(wt_real, expected_head, staged_tree)
            reviewed = snap["reviewed_changes"]
            paths = sorted(p for p in staged.keys() | reviewed.keys() if staged.get(p) != reviewed.get(p))
            raise CodeSyncError(
                "Staged tree differs from reviewed snapshot, refusing to commit: " + ", ".join(paths),
                error_code="content_drifted",
                details={
                    "drifted_files": paths, "expected_tree": expected_tree, "staged_tree": staged_tree,
                    "index_drifted": True, "worktree": wt_real,
                },
            )

        branch = run_git(wt_real, ["symbolic-ref", "--quiet", "--short", "HEAD"]).stdout.strip()
        if branch != expected_branch:
            raise CodeSyncError("Temp worktree branch changed while staging", error_code="branch_drifted")
        if run_git(wt_real, ["rev-parse", "--verify", "HEAD"], check=True).stdout.strip() != expected_head:
            raise CodeSyncError("Temp worktree HEAD changed while staging", error_code="head_drifted")
        check_no_nested_worktrees(repo, wt_real)
        locked_in_progress_ops = detect_in_progress_git_ops(wt_real, include_index_lock=False)
        if locked_in_progress_ops:
            raise CodeSyncError(
                "Refusing commit: active Git operation started in temp worktree before commit: "
                + format_in_progress_git_ops(locked_in_progress_ops),
                error_code="git_op_in_progress",
                details={"worktree": wt_real, "in_progress_ops": locked_in_progress_ops},
            )
        commit_proc = run_git(wt_real, ["commit", "-m", message], env=env)
        if commit_proc.returncode != 0:
            raise CodeSyncError(
                f"git commit failed: {commit_proc.stderr.strip()}",
                error_code="commit_failed",
                details={"worktree": wt_real, "branch": expected_branch, "git_stderr": commit_proc.stderr.strip()},
            )

    # Post-commit verification (keep hooks enabled, never auto-reset, preserve temp worktree on any deviation).
    post_branch_proc = run_git(wt_real, ["symbolic-ref", "--quiet", "--short", "HEAD"])
    post_branch = post_branch_proc.stdout.strip() if post_branch_proc.returncode == 0 else None
    commit_sha = run_git(wt_real, ["rev-parse", "--verify", "HEAD"], check=True).stdout.strip()
    parents_tokens = run_git(wt_real, ["rev-list", "--parents", "-n", "1", commit_sha], check=True).stdout.strip().split()
    commit_parents = parents_tokens[1:]
    diff_tree_proc = run_git(
        wt_real,
        ["diff-tree", "--no-commit-id", "--name-only", "-r", "--no-renames", "-z", expected_head, commit_sha],
        check=True,
        binary=True,
    )
    actual_committed_files = parse_nul_paths(diff_tree_proc.stdout)
    actual_tree = run_git(wt_real, ["rev-parse", "--verify", f"{commit_sha}^{{tree}}"], check=True).stdout.strip()
    recovery_cmd = f"git -C {wt_real} reset --soft {expected_head}"

    if post_branch != expected_branch or commit_parents != [expected_head]:
        raise CodeSyncError(
            f"Post-commit HEAD or branch deviated from expected single commit on '{expected_branch}' "
            f"(HEAD={commit_sha}, parents={commit_parents}, branch={post_branch!r}); "
            "preserving temp worktree for manual inspection",
            error_code="post_commit_head_unexpected",
            details={
                "commit_sha": commit_sha,
                "expected_branch": expected_branch,
                "actual_branch": post_branch,
                "expected_head": expected_head,
                "actual_parents": commit_parents,
                "committed_files": actual_committed_files,
                "worktree": wt_real,
                "recovery_command": recovery_cmd,
            },
        )

    allowset = set(requested_files)
    unexpected_committed = sorted(p for p in actual_committed_files if p not in allowset)
    if unexpected_committed:
        raise CodeSyncError(
            f"Commit {commit_sha} included files outside allowlist (likely via Git hook): "
            f"{', '.join(unexpected_committed)}; preserving temp worktree (manual undo: {recovery_cmd})",
            error_code="commit_scope_mismatch",
            details={
                "commit_sha": commit_sha,
                "branch": expected_branch,
                "expected_head": expected_head,
                "expected_files": requested_files,
                "committed_files": actual_committed_files,
                "unexpected_committed_files": unexpected_committed,
                "expected_tree": expected_tree,
                "actual_tree": actual_tree,
                "worktree": wt_real,
                "recovery_command": recovery_cmd,
            },
        )

    if actual_tree != expected_tree:
        tree_diff_proc = run_git(
            wt_real,
            ["diff-tree", "--no-commit-id", "--name-only", "-r", "--no-renames", "-z", expected_tree, actual_tree],
            check=True,
            binary=True,
        )
        tree_drifted_files = parse_nul_paths(tree_diff_proc.stdout)
        raise CodeSyncError(
            f"Commit {commit_sha} tree content differed from reviewed snapshot (likely modified by Git hook): "
            f"{', '.join(tree_drifted_files)}; preserving temp worktree (manual undo: {recovery_cmd})",
            error_code="commit_tree_drifted",
            details={
                "commit_sha": commit_sha,
                "branch": expected_branch,
                "expected_head": expected_head,
                "expected_files": requested_files,
                "committed_files": actual_committed_files,
                "tree_drifted_files": tree_drifted_files,
                "expected_tree": expected_tree,
                "actual_tree": actual_tree,
                "worktree": wt_real,
                "recovery_command": recovery_cmd,
            },
        )

    # Re-verify temp worktree cleanliness, index flags, and ignored files BEFORE removal (guards post-commit hooks).
    post_index_flags = detect_index_special_flags(wt_real)
    if post_index_flags:
        raise CodeSyncError(
            f"Committed {commit_sha}, but skip-worktree/assume-unchanged index flags appeared before cleanup: "
            f"{format_index_special_flags(post_index_flags)}; preserving temp worktree",
            error_code="post_commit_index_special_flags",
            details={
                "commit_sha": commit_sha,
                "branch": expected_branch,
                "committed_files": actual_committed_files,
                "index_special_flags": post_index_flags,
                "worktree": wt_real,
            },
        )

    post_dirty, post_ignored_paths = get_dirty_and_ignored(wt_real)
    if post_dirty:
        dirty_paths = sorted({e["path"] for e in post_dirty})
        raise CodeSyncError(
            f"Committed {commit_sha}, but temp worktree is dirty after commit (likely created by Git hook): "
            f"{', '.join(dirty_paths)}; preserving temp worktree",
            error_code="post_commit_worktree_dirty",
            details={
                "commit_sha": commit_sha,
                "branch": expected_branch,
                "committed_files": actual_committed_files,
                "dirty_files": post_dirty,
                "worktree": wt_real,
            },
        )

    post_ignored = inspect_worktree_ignored_files(wt_real, post_ignored_paths, ref_worktrees)
    if post_ignored["unverifiable_ignored"]:
        raise CodeSyncError(
            f"Committed {commit_sha}, but unverifiable non-cache ignored files appeared after commit; "
            "preserving temp worktree",
            error_code="post_commit_unverifiable_ignored_files",
            details={
                "commit_sha": commit_sha,
                "branch": expected_branch,
                "committed_files": actual_committed_files,
                "unverifiable_reasons": post_ignored["unverifiable_reasons"],
                "worktree": wt_real,
            },
        )
    if post_ignored["unique_ignored"]:
        u_paths = [x["path"] for x in post_ignored["unique_ignored"]]
        raise CodeSyncError(
            f"Committed {commit_sha}, but unique ignored files appeared after commit (likely created by Git hook): "
            f"{', '.join(u_paths)}; preserving temp worktree",
            error_code="post_commit_unique_ignored_files",
            details={
                "commit_sha": commit_sha,
                "branch": expected_branch,
                "committed_files": actual_committed_files,
                "unique_ignored_files": u_paths,
                "worktree": wt_real,
            },
        )

    post_ops = detect_in_progress_git_ops(wt_real, include_index_lock=True)
    if post_ops:
        raise CodeSyncError(
            f"Committed {commit_sha}, but an active Git operation appeared before cleanup: "
            f"{format_in_progress_git_ops(post_ops)}; preserving temp worktree",
            error_code="post_commit_git_op_in_progress",
            details={
                "commit_sha": commit_sha,
                "branch": expected_branch,
                "committed_files": actual_committed_files,
                "in_progress_ops": post_ops,
                "worktree": wt_real,
            },
        )

    # Remove ONLY this temp worktree cleanly (never --force, never global `worktree prune`).
    check_no_nested_worktrees(repo, wt_real, commit_sha=commit_sha, committed_files=actual_committed_files)
    rm_proc = run_git(repo, ["worktree", "remove", wt_real])
    if rm_proc.returncode != 0:
        raise CodeSyncError(
            f"Committed {commit_sha}, but `git worktree remove` refused (not forcing): {rm_proc.stderr.strip()}",
            error_code="worktree_remove_failed",
            details={
                "commit_sha": commit_sha,
                "branch": expected_branch,
                "committed_files": actual_committed_files,
                "worktree": wt_real,
            },
        )

    remaining_wts = parse_worktrees(repo)
    still_registered = any(
        wt["path"] == wt_real or os.path.normpath(wt["raw_path"]) == os.path.normpath(wt_real)
        for wt in remaining_wts
    )
    if os.path.exists(wt_real) or still_registered:
        raise CodeSyncError(
            f"Committed {commit_sha}, but temp worktree '{wt_real}' is still present or registered after removal",
            error_code="worktree_remove_failed",
            details={
                "commit_sha": commit_sha,
                "branch": expected_branch,
                "committed_files": actual_committed_files,
                "worktree": wt_real,
            },
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "branch": expected_branch,
        "commit_sha": commit_sha,
        "commit_tree": actual_tree,
        "committed_files": actual_committed_files,
        "removed_worktree": wt_real,
        "snapshot_path": os.path.abspath(snapshot_path),
        "verified_digest": live_dirty_digest,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code_sync.py",
        description="Deterministic Git sensing and safe worktree lifecycle helper for code-sync.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_sense = sub.add_parser("sense", help="Offline read-only Git state inspection (--no-optional-locks).")
    p_sense.add_argument("--repo", default=".", help="Path inside target Git repository (default: .)")
    p_sense.add_argument("--target", default=None, help="Optional target branch name to inspect")
    p_sense.add_argument("--remote", default="origin", help="Remote name (default: origin)")

    p_prep = sub.add_parser("prepare", help="Safely align target ref/worktree or create isolated sibling worktree.")
    p_prep.add_argument("--repo", default=".", help="Path inside source Git repository (default: .)")
    p_prep.add_argument("--target", required=True, help="Target branch name")
    p_prep.add_argument("--remote", default="origin", help="Remote name (default: origin)")
    p_prep.add_argument(
        "--allow-diverged-local",
        action="store_true",
        help="Allow landing on local <target> after human confirms despite remote divergence",
    )
    p_prep.add_argument(
        "--reuse-temp-worktree",
        action="store_true",
        help="Allow reusing an already-registered sibling *-sync-* temp worktree",
    )

    p_snap = sub.add_parser(
        "snapshot",
        help="Seal target branch, expected HEAD, allowlisted file digests, and ignored-file status before confirmation/review.",
    )
    p_snap.add_argument("--repo", default=".", help="Path inside source Git repository (default: .)")
    p_snap.add_argument("--worktree", required=True, help="Path to managed *-sync-* temporary worktree")
    p_snap.add_argument("--target", required=True, help="Expected target branch name")
    p_snap.add_argument("--base-sha", required=True, help="Expected HEAD SHA returned by prepare")
    p_snap.add_argument("--files", required=True, help="Comma-separated relative file paths to seal and commit")
    p_snap.add_argument("--snapshot-out", default=None, help="Optional explicit snapshot output path")

    p_fin = sub.add_parser(
        "finish",
        help="Re-verify snapshot digests and ignored-file safety, then commit allowlisted files and remove temp worktree cleanly.",
    )
    p_fin.add_argument("--snapshot", required=True, help="Snapshot JSON path emitted by `code_sync.py snapshot`")
    p_fin.add_argument("--message", required=True, help="Commit message")
    return parser


def agent_guidance_for_error(error_code: str, details: Optional[Dict[str, Any]] = None) -> str:
    """Return concise, context-specific agent recovery guardrails on failure/refusal."""
    info = details or {}
    if error_code == "index_locked":
        return (
            "Stop immediately and leave the existing .git/index.lock intact; "
            "report the lock error without retrying or falling back to raw git."
        )
    if error_code in {"git_op_in_progress", "target_git_op_in_progress"}:
        return (
            "An active Git operation or lock is in progress in the worktree. "
            "Stop immediately and report the exact operation and worktree path; "
            "never remove lock files, abort/reset Git state, or fall back to raw git commands."
        )
    if error_code == "target_prunable_worktree":
        return PRUNABLE_GUIDANCE
    if error_code == "snapshot_not_finishable":
        return (
            "This snapshot was sealed with can_finish=false and is permanently disqualified from finish, "
            "even if blockers later disappeared. Stop and report the recorded blockers; only after explicit "
            "user approval resolves them should you take a fresh snapshot and re-confirm before running finish."
        )
    if error_code in {
        "commit_scope_mismatch",
        "commit_tree_drifted",
        "post_commit_head_unexpected",
        "post_commit_index_failed",
        "post_commit_worktree_dirty",
        "post_commit_index_special_flags",
        "post_commit_unique_ignored_files",
        "post_commit_unverifiable_ignored_files",
        "post_commit_git_op_in_progress",
        "post_commit_nested_worktrees",
        "worktree_remove_failed",
    }:
        return (
            "A commit already landed on the target branch while the temporary worktree was preserved. "
            "Stop immediately and report the exact commit_sha, affected paths, and recovery_command "
            "(when present); never auto-reset, delete files, force-remove the worktree, or re-run snapshot/git commit."
        )
    if error_code in {
        "branch_drifted",
        "head_drifted",
        "content_drifted",
        "marker_drifted",
        "worktree_drifted",
        "index_special_flags",
        "ignored_files_in_allowlist",
        "nested_worktrees",
        "unique_ignored_files",
        "unverifiable_ignored_files",
        "unexpected_dirty_files",
        "invalid_marker",
        "invalid_index",
    }:
        return (
            "Pre-commit safety verification refused mutation and left the temporary worktree intact. "
            "Stop immediately and report the exact blocking/drifted paths; never auto-re-run snapshot, "
            "clear index flags, delete ignored files, or fall back to raw git commit."
        )
    if error_code == "ff_ignored_conflict":
        return (
            "Fast-forward refused to overwrite local ignored files. Stop and report the conflicting "
            "paths without moving or deleting ignored files."
        )
    if error_code == "target_diverged":
        return (
            "Local and remote target branches diverged. Pause and ask the user how to proceed "
            "before passing --allow-diverged-local."
        )
    if error_code == "temp_worktree_exists":
        if info.get("registered") is True:
            return (
                "An existing registered sibling sync worktree already mounts the target branch. "
                "Pause and ask the user whether to reuse it (--reuse-temp-worktree) or clean it first."
            )
        return (
            "A colliding sibling sync directory or worktree already exists and cannot be reused directly "
            "(it is unregistered or does not mount the target branch). Pause and ask the user to inspect "
            "or clean it first before retrying."
        )
    return (
        "Stop and report the error and details clearly; do not improvise multi-worktree "
        "git mutations by hand."
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "sense":
            res = cmd_sense(args.repo, args.target, args.remote)
        elif args.command == "prepare":
            res = cmd_prepare(
                args.repo,
                args.target,
                args.remote,
                args.allow_diverged_local,
                args.reuse_temp_worktree,
            )
        elif args.command == "snapshot":
            res = cmd_snapshot(
                args.repo,
                args.worktree,
                args.target,
                args.base_sha,
                args.files,
                args.snapshot_out,
            )
        elif args.command == "finish":
            res = cmd_finish(args.snapshot, args.message)
        else:
            parser.error(f"Unknown command: {args.command}")
            return 2
    except CodeSyncError as exc:
        payload: Dict[str, Any] = {
            "error": str(exc),
            "error_code": exc.error_code,
            "agent_guidance": agent_guidance_for_error(exc.error_code, exc.details),
        }
        if exc.details:
            payload["details"] = exc.details
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
