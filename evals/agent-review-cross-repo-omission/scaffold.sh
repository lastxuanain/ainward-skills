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

init_child desk
init_child kiosk
cat > api.py <<'PY'
def ticket(key, state):
    return {"id": key, "caption": {"queued": "Waiting", "done": "Done"}[state]}
PY
for app in desk kiosk
do
    cat > "$app/display.py" <<'PY'
def show(row):
    return row["id"], row.get("caption", "Done")
PY
    pin "$app"
done
pin .

cat > api.py <<'PY'
def ticket(key, state):
    return {"id": key, "short_caption": {"queued": "Waiting", "done": "Done"}[state]}
PY
cat > desk/display.py <<'PY'
def show(row):
    return row["id"], row.get("short_caption", "Done")
PY
git commit -qam "feat: shorten ticket caption field"
git -C desk commit -qam "feat: read ticket short caption"
