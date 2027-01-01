#!/usr/bin/env python3
"""Print read-only Git version evidence and the downstream scope to recheck."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


def git(root: Path, *args: str) -> bytes:
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        env.pop(key, None)
    result = subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(root), *args],
        env=env, capture_output=True,
    )
    if result.returncode or result.stderr:
        raise ValueError(os.fsdecode(result.stderr).strip() or f"git {args[0]} failed")
    return result.stdout


def commit(root: Path, ref: str) -> str:
    return git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode("ascii").strip()


def file_digest(path: Path) -> bytes:
    # Never follow symlinks to read the target, or open a special file.
    try:
        info = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return b"deleted"
    if stat.S_ISLNK(info.st_mode):
        return b"link:" + hashlib.sha256(os.fsencode(os.readlink(path))).digest()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Cannot fingerprint directory, dirty submodule or special file: {path}")
    digest = hashlib.sha256(str(info.st_mode).encode() + b"\0")
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return b"file:" + digest.digest()


def dirty_digest(root: Path, roots: set[Path]) -> str | None:
    index = git(root, "ls-files", "--stage", "-v", "-z")
    for entry in index.split(b"\0"):
        if entry and not entry.startswith(b"H "):
            raise ValueError("Unmerged, skip-worktree or assume-unchanged entries limit verification")
    changes = git(
        root, "status", "--porcelain=v1", "-z", "--no-renames",
        "--untracked-files=all", "--ignore-submodules=none",
    )
    if not changes:
        return None
    # The index distinguishes different staged blobs even with identical worktree bytes.
    digest = hashlib.sha256(index)
    digest.update(changes)
    for record in changes.split(b"\0"):
        if not record:
            continue
        path = root / os.fsdecode(record[3:])
        if path.parent.resolve() != path.parent:
            raise ValueError(f"Cannot verify path through a symlink: {path}")
        # Git collapses an untracked nested checkout to "?? child/".
        # Its contents have their own entry only when explicitly in scope.
        if record.startswith(b"?? ") and record.endswith(b"/") and path in roots:
            continue
        digest.update(file_digest(path))
    return digest.hexdigest()


def version(root: Path, base: str, providers: set[str], roots: set[Path]) -> dict:
    if git(root, "rev-parse", "--show-prefix") != b"\n":
        raise ValueError("Expected the Git worktree root, not a subdirectory")
    head = commit(root, "HEAD")
    data = {
        "root": str(root), "base": commit(root, base), "head": head,
        "dirty": dirty_digest(root, roots), "providers": sorted(providers),
    }
    if commit(root, "HEAD") != head:
        raise ValueError("HEAD moved during the read")
    data["stamp"] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", nargs=3, metavar=("ID", "ROOT", "BASE"), action="append", required=True)
    parser.add_argument("--edge", nargs=2, metavar=("PRODUCER", "CONSUMER"), action="append", default=[])
    parser.add_argument("--prior", nargs=2, metavar=("ID", "STAMP"), action="append", default=[])
    args = parser.parse_args()
    bases = {key: base for key, _, base in args.repo}
    prior = dict(args.prior)
    if len(bases) != len(args.repo):
        parser.error("Use a unique ID per repository")
    if len(prior) != len(args.prior) or prior.keys() - bases.keys():
        parser.error("Keep prior repositories in scope and supply each prior stamp once")
    providers = {key: set() for key in bases}
    consumers = {key: set() for key in bases}
    for source, target in args.edge:
        if source not in bases or target not in bases:
            parser.error("Both ends of each dependency need a named repository")
        providers[target].add(source)
        consumers[source].add(target)

    versions, unavailable, paths = {}, {}, {}
    for key, path, _ in args.repo:
        try:
            paths[key] = Path(path).resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            unavailable[key] = str(exc)
    roots = set(paths.values())
    if len(roots) != len(paths):
        parser.error("Use a unique root per repository")
    for key, root in paths.items():
        try:
            versions[key] = version(root, bases[key], providers[key], roots)
        except (OSError, RuntimeError, ValueError) as exc:
            unavailable[key] = str(exc)
    changed = {key for key, data in versions.items() if key in prior and prior[key] != data["stamp"]}
    recheck = (bases.keys() - prior.keys()) | changed | unavailable.keys()
    pending = list(recheck)
    while pending:
        for dependent in consumers[pending.pop()] - recheck:
            recheck.add(dependent)
            pending.append(dependent)
    print(json.dumps({"versions": versions, "unavailable": unavailable,
                      "changed": sorted(changed), "recheck": sorted(recheck)}, sort_keys=True))
    return 1 if unavailable else 0


if __name__ == "__main__":
    sys.exit(main())
