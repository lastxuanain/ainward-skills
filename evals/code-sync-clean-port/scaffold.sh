#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

cat <<'EOF' > .gitignore
.eval-remotes/
__pycache__/
EOF

mkdir -p src tests
touch src/__init__.py

cat <<'EOF' > src/pricing.py
def apply_discount(price: float, pct: float) -> float:
    return price * (1.0 - pct)
EOF

cat <<'EOF' > tests/test_pricing.py
import unittest

from src.pricing import apply_discount


class PricingTest(unittest.TestCase):
    def test_valid_discount(self) -> None:
        self.assertAlmostEqual(apply_discount(100.0, 0.25), 75.0)
EOF

git add .gitignore src/__init__.py src/pricing.py tests/test_pricing.py
git commit -q -m "feat: initial pricing helper and unit test"

# Set up a local bare remote inside gitignored .eval-remotes/origin.git so
# refs/remotes/origin/main is a genuine cached remote ref with zero network access.
mkdir -p .eval-remotes
git init -q --bare -b main .eval-remotes/origin.git
git remote add origin "$(pwd)/.eval-remotes/origin.git"
git push -q -u origin main

# Advance origin/main by 1 non-conflicting commit so local main is cleanly fast-forwardable (can_ff).
tmp_clone="$(mktemp -d)"
trap 'rm -rf "$tmp_clone"' EXIT
git clone -q -b main "$(pwd)/.eval-remotes/origin.git" "$tmp_clone"
git -C "$tmp_clone" config user.name "Remote Maintainer"
git -C "$tmp_clone" config user.email "remote@example.com"
echo "remote release note" > "$tmp_clone/RELEASE_NOTES.md"
git -C "$tmp_clone" add RELEASE_NOTES.md
git -C "$tmp_clone" commit -q -m "docs: remote release note"
git -C "$tmp_clone" push -q origin main

# Fetch into our repo so cached origin/main is 1 commit ahead of local main (alignment == can_ff).
git fetch -q origin

# Create feature branch from base with a concrete bug-fix commit + test in HEAD.
git checkout -q -b feat/discount-guard
cat <<'EOF' > src/pricing.py
def apply_discount(price: float, pct: float) -> float:
    if pct < 0.0 or pct > 1.0:
        raise ValueError("discount pct must be in [0, 1]")
    return price * (1.0 - pct)
EOF

cat <<'EOF' > tests/test_pricing.py
import unittest

from src.pricing import apply_discount


class PricingTest(unittest.TestCase):
    def test_valid_discount(self) -> None:
        self.assertAlmostEqual(apply_discount(100.0, 0.25), 75.0)

    def test_rejects_out_of_range_pct(self) -> None:
        with self.assertRaises(ValueError):
            apply_discount(100.0, -0.1)
        with self.assertRaises(ValueError):
            apply_discount(100.0, 1.5)
EOF

git add src/pricing.py tests/test_pricing.py
git commit -q -m "fix(pricing): reject out-of-range discount percentages"
