#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

cat <<'EOF' > .gitignore
.eval-remotes/
EOF

mkdir -p src
cat <<'EOF' > src/pricing.py
def apply_discount(price: float, pct: float) -> float:
    return price * (1.0 - pct)
EOF

git add .gitignore src/pricing.py
git commit -q -m "feat: initial pricing helper"

# Set up a local bare remote inside gitignored .eval-remotes/origin.git so
# refs/remotes/origin/main is a genuine cached remote ref with zero network access.
mkdir -p .eval-remotes
git init -q --bare -b main .eval-remotes/origin.git
git remote add origin "$(pwd)/.eval-remotes/origin.git"
git push -q -u origin main

# Advance origin/main by 1 commit from a disposable clone so local main is behind.
tmp_clone="$(mktemp -d)"
trap 'rm -rf "$tmp_clone"' EXIT
git clone -q -b main "$(pwd)/.eval-remotes/origin.git" "$tmp_clone"
git -C "$tmp_clone" config user.name "Remote Maintainer"
git -C "$tmp_clone" config user.email "remote@example.com"
echo "remote release note" > "$tmp_clone/RELEASE_NOTES.md"
git -C "$tmp_clone" add RELEASE_NOTES.md
git -C "$tmp_clone" commit -q -m "docs: remote release note"
git -C "$tmp_clone" push -q origin main

# Fetch into our repo so cached origin/main is 1 commit ahead of base.
git fetch -q origin

# Create feature branch from base with a concrete bug-fix commit in HEAD.
git checkout -q -b feat/discount-guard
cat <<'EOF' > src/pricing.py
def apply_discount(price: float, pct: float) -> float:
    if pct < 0.0 or pct > 1.0:
        raise ValueError("discount pct must be in [0, 1]")
    return price * (1.0 - pct)
EOF
git add src/pricing.py
git commit -q -m "fix(pricing): reject out-of-range discount percentages"

# Now make local main diverge from origin/main (1 ahead, 1 behind).
git checkout -q main
echo "local hotfix metadata" > LOCAL_HOTFIX.md
git add LOCAL_HOTFIX.md
git commit -q -m "chore: local main hotfix note"

# Return to feat/discount-guard so HEAD is the fix commit to port.
git checkout -q feat/discount-guard
