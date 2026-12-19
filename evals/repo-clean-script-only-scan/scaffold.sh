#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

OLD_TS="$(python3 -c 'import time; print(int(time.time()) - 7200)')"
export GIT_AUTHOR_DATE="${OLD_TS} +0000"
export GIT_COMMITTER_DATE="${OLD_TS} +0000"

echo "print('v1')" > app.py
git add app.py
git commit -q -m "feat: init app"

# Create a merged idle branch (green candidate)
git checkout -q -b fix/old-retry
echo "print('retry')" > retry.py
git add retry.py
git commit -q -m "fix: retry guard"
git checkout -q main
git merge -q --no-ff fix/old-retry -m "merge fix/old-retry"

# Backdate branch reflogs portably across macOS and Linux
python3 - <<'PY'
import pathlib, time
old_ts = int(time.time()) - 7200
for name in ("main", "fix/old-retry"):
    p = pathlib.Path(".git/logs/refs/heads") / name
    if p.is_file():
        out = []
        for line in p.read_text(encoding="utf-8").splitlines():
            left, sep, msg = line.partition("\t")
            parts = left.rsplit(" ", 2)
            if len(parts) == 3 and parts[1].isdigit():
                left = f"{parts[0]} {old_ts} {parts[2]}"
            out.append(f"{left}{sep}{msg}")
        p.write_text("\n".join(out) + "\n", encoding="utf-8")
PY

# Create an untracked AI scratch plan (yellow candidate) and a protected multi-host agent config
cat <<'EOF' > PLAN-oauth-migration.md
# OAuth PKCE Migration Plan
- [ ] Step 1: Rotate OAuth callback to PKCE in auth.py (not yet implemented)
EOF

mkdir -p .claude/agents
echo "# persistent custom reviewer" > .claude/agents/REVIEW-helper.md

python3 - <<'PY'
import os, time
ts = time.time() - 7200
for f in ("PLAN-oauth-migration.md", ".claude/agents/REVIEW-helper.md"):
    os.utime(f, (ts, ts))
PY
