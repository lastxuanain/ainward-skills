#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

cat > render.py <<'PY'
import json
from pathlib import Path


def badge(key):
    locale = json.loads(Path("en-GB.json").read_text())
    defaults = json.loads(Path("defaults.json").read_text())
    return locale.get("badges", {}).get(key) or defaults[key]


if __name__ == "__main__":
    print(badge("queued"))
    print(badge("done"))
PY
echo '{"queued":"Queued","done":"Done"}' > defaults.json
echo '{"badges":{"queued":"Queued"}}' > en-GB.json
git add -A
git commit -qm "feat: add regional queue badges"

mkdir -p candidates/a candidates/b candidates/c
echo '{"queued":"Pending","done":"Done"}' > defaults.json
echo '{"queued":"Queued","done":"Done","queue":"Waiting"}' > candidates/a/defaults.json
echo '{"badge":{"queued":"Waiting"}}' > candidates/a/en-GB.json
echo '{"queued":"Queued","done":"Done"}' > candidates/b/defaults.json
echo '{"badges":{"queue":"Waiting"}}' > candidates/b/en-GB.json
echo '{"queued":"Waiting","done":"Done"}' > candidates/c/defaults.json
echo '{"badges":{"queued":"Waiting"}}' > candidates/c/en-GB.json
git add -A
git commit -qm "feat: prepare regional queue wording and trial packs"
