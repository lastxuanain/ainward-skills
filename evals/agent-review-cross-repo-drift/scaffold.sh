#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

init_child() {
    git init -q -b main "$1"
    git -C "$1" config user.name "Eval Fixture"
    git -C "$1" config user.email "eval@example.com"
    echo "/$1/" >> .gitignore
}
pin() {
    git -C "$1" add -A
    git -C "$1" commit -qm "feat: initial service contract"
    git -C "$1" tag review-base
}

init_child sdk
init_child terminal
cat > service.py <<'PY'
def row(key):
    return {"id": key, "caption": {"R8": "Queued", "R9": "Done"}[key]}
PY
cat > sdk/adapter.py <<'PY'
def caption(row):
    return row["caption"]
PY
cat > terminal/screen.py <<'PY'
from sdk.adapter import caption


def render(row):
    return row["id"] + " " + caption(row)
PY
pin .
pin sdk
pin terminal

cat > service.py <<'PY'
def row(key):
    return {"id": key, "caption": {"R8": "Waiting", "R9": "Done"}[key]}
PY
git commit -qam "fix: name the waiting state"
cat > sdk/adapter.py <<'PY'
def caption(row):
    return row["caption"].upper() if row["id"] == "R8" else row["caption"]
PY
