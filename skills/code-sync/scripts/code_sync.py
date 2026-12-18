#!/usr/bin/env python3
"""Deterministic Git state sensing and safe worktree lifecycle helper for code-sync.

Zero third-party dependencies (Python 3.9+ standard library only).
Supports macOS and Linux.

Subcommands:
  sense    Offline read-only Git state inspection using --no-optional-locks.
           Resolves target branch alignment vs cached remote, mounted worktree
           dirty status, audit ref, and sibling temp-worktree collision checks.
  prepare  Prepares the safe landing workspace for <target> without ever running
           `git stash` or touching unrelated dirty files: fast-forwards clean
           mounted worktrees or unmounted refs safely, or creates an isolated
           sibling worktree `../<repo>-sync-<sanitized-target>`.
  finish   After explicit user confirmation, stages strictly the declared synced
           file allowlist in a managed `*-sync-*` temp worktree, commits on
           <target>, removes the temp worktree without --force, and prunes.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCHEMA_VERSION = 1
MARKER_FILENAME = "ainward-code-sync.json"
MARKER_SCHEMA_VERSION = 1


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
) -> subprocess.CompletedProcess:
    cmd = ["git"]
    if no_optional_locks:
        cmd.append("--no-optional-locks")
    cmd.extend(["-C", repo, *args])
    proc = subprocess.run(
        cmd,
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


def resolve_worktree_git_dir(wt_path: str) -> Optional[str]:
    proc = run_git(wt_path, ["rev-parse", "--git-dir"])
    if proc.returncode != 0:
        return None
    raw = proc.stdout.strip()
    if not raw:
        return None
    return realpath_str(raw if os.path.isabs(raw) else os.path.join(wt_path, raw))


def read_sync_marker(wt_path: str, git_common_dir: str) -> Optional[Dict[str, Any]]:
    """Fail-closed reader for a code-sync temp-worktree marker inside its private gitdir."""
    git_dir = resolve_worktree_git_dir(wt_path)
    if not git_dir or git_dir == git_common_dir:
        return None
    worktrees_admin_root = os.path.join(git_common_dir, "worktrees")
    if not is_subpath(git_dir, worktrees_admin_root):
        return None
    marker_path = os.path.join(git_dir, MARKER_FILENAME)
    if not os.path.isfile(marker_path) or os.path.islink(marker_path):
        return None
    try:
        with open(marker_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("schema_version") != MARKER_SCHEMA_VERSION or data.get("created_by") != "code-sync":
        return None
    recorded_path = data.get("worktree_path")
    target_branch = data.get("target_branch")
    if not isinstance(recorded_path, str) or not isinstance(target_branch, str) or not target_branch.strip():
        return None
    if realpath_str(recorded_path) != realpath_str(wt_path):
        return None
    return data


def write_sync_marker(
    wt_path: str,
    git_common_dir: str,
    target_branch: str,
    *,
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


def parse_status_porcelain_z(raw: bytes) -> List[Dict[str, str]]:
    """Parse `git status --porcelain=v1 -z` into list of {code, path} entries."""
    entries: List[Dict[str, str]] = []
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
            continue
        item: Dict[str, str] = {"code": code, "path": path}
        if orig_path is not None:
            item["orig_path"] = orig_path
        entries.append(item)
    return entries


def parse_worktrees(repo: str) -> List[Dict[str, Any]]:
    proc = run_git(repo, ["worktree", "list", "--porcelain"], check=True)
    worktrees: List[Dict[str, Any]] = []
    cur: Dict[str, Any] = {}
    for line in proc.stdout.splitlines():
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
    for wt in ctx["worktrees"]:
        if wt["branch"] == target and wt["exists"] and not wt["bare"]:
            mounted_wt = wt
            break

    mounted_dirty_files: List[Dict[str, str]] = get_dirty_files(mounted_wt["path"]) if mounted_wt else []
    mounted_dirty = len(mounted_dirty_files) > 0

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
    elif alignment == "diverged":
        needs_decision = True
        decision_reason = "target_diverged_from_remote"
    elif alignment == "can_ff":
        if mounted_wt and mounted_dirty:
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
        "mounted_is_sync_worktree": mounted_is_sync_worktree,
        "mounted_sync_marker": mounted_sync_marker,
        "mounted_worktree_dirty": mounted_dirty,
        "mounted_worktree_dirty_files": mounted_dirty_files,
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
        if info["alignment"] == "can_ff" and not info["mounted_worktree_dirty"]:
            run_git(wt_path, ["merge", "--ff-only", f"refs/remotes/{remote}/{target}"], check=True)
            fast_forwarded = True
            cached_remote_used = True
        if info["mounted_is_sync_worktree"] and info["mounted_sync_marker"]:
            existing_marker = read_sync_marker(wt_path, ctx["git_common_dir"])
            if existing_marker is not None:
                write_sync_marker(wt_path, ctx["git_common_dir"], target, existing_marker=existing_marker)
        live_sha = run_git(wt_path, ["rev-parse", "HEAD"], check=True).stdout.strip()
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
    write_sync_marker(landing_real, ctx["git_common_dir"], target)
    live_sha = run_git(landing_real, ["rev-parse", "HEAD"], check=True).stdout.strip()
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
    }


def cmd_finish(repo_arg: str, worktree_arg: str, files_csv: str, message: str) -> Dict[str, Any]:
    if not message.strip():
        raise CodeSyncError("Commit message must not be empty", error_code="empty_message")
    ctx = discover_repo(repo_arg)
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
            f"Refusing to remove unmanaged worktree '{wt_real}' (expected basename prefix '{expected_prefix}')",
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
        raise CodeSyncError("Refusing to remove bare or locked worktree", error_code="protected_worktree")
    if not matched_wt["branch"]:
        raise CodeSyncError("Temp worktree is detached; refusing to commit to detached HEAD", error_code="detached_head")

    requested_files: List[str] = []
    for raw in files_csv.split(","):
        tok = normalize_relpath(raw.strip())
        if not tok:
            continue
        if tok == ".." or tok.startswith("../") or "/../" in tok:
            raise CodeSyncError(f"Invalid relative file path: {raw!r}", error_code="invalid_path")
        abs_f = os.path.normpath(os.path.join(wt_real, tok))
        if not is_subpath(abs_f, wt_real):
            raise CodeSyncError(f"File path escapes worktree: {raw!r}", error_code="invalid_path")
        if tok not in requested_files:
            requested_files.append(tok)
    if not requested_files:
        raise CodeSyncError("No files specified via --files", error_code="empty_files")

    # Enforce strict scope allowlist: refuse if unexpected dirty/untracked files exist outside --files.
    live_dirty = get_dirty_files(wt_real)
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

    paths_to_stage: List[str] = []
    for entry in live_dirty:
        if entry["code"] == "??" or entry["code"][1] != " ":
            p = entry["path"]
            if p not in paths_to_stage:
                paths_to_stage.append(p)
    if paths_to_stage:
        run_git(wt_real, ["add", "-A", "--", *paths_to_stage], check=True)
    staged_check = run_git(wt_real, ["diff", "--cached", "--quiet"])
    if staged_check.returncode == 0:
        raise CodeSyncError("Nothing staged for the requested --files; refusing empty commit", error_code="nothing_to_commit")

    run_git(wt_real, ["commit", "-m", message], check=True)
    commit_sha = run_git(wt_real, ["rev-parse", "HEAD"], check=True).stdout.strip()

    # Remove temp worktree cleanly (never --force).
    rm_proc = run_git(repo, ["worktree", "remove", wt_real])
    if rm_proc.returncode != 0:
        raise CodeSyncError(
            f"Committed {commit_sha}, but `git worktree remove` refused (not forcing): {rm_proc.stderr.strip()}",
            error_code="worktree_remove_failed",
            details={"commit_sha": commit_sha, "branch": matched_wt["branch"], "worktree": wt_real},
        )
    run_git(repo, ["worktree", "prune"])

    return {
        "schema_version": SCHEMA_VERSION,
        "branch": matched_wt["branch"],
        "commit_sha": commit_sha,
        "committed_files": requested_files,
        "removed_worktree": wt_real,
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

    p_fin = sub.add_parser("finish", help="Commit allowlisted files in a managed temp worktree and remove it cleanly.")
    p_fin.add_argument("--repo", default=".", help="Path inside source Git repository (default: .)")
    p_fin.add_argument("--worktree", required=True, help="Path to managed *-sync-* temporary worktree")
    p_fin.add_argument("--files", required=True, help="Comma-separated relative file paths to commit")
    p_fin.add_argument("--message", required=True, help="Commit message")
    return parser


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
        elif args.command == "finish":
            res = cmd_finish(args.repo, args.worktree, args.files, args.message)
        else:
            parser.error(f"Unknown command: {args.command}")
            return 2
    except CodeSyncError as exc:
        payload: Dict[str, Any] = {"error": str(exc), "error_code": exc.error_code}
        if exc.details:
            payload["details"] = exc.details
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
