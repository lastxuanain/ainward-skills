#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src tests

cat <<'EOF' > src/__init__.py
EOF

cat <<'EOF' > src/pricing.py
from decimal import Decimal


def apply_discount(cents: int, rate: Decimal) -> int:
    # Buggy float math that loses precision on 100 * (1 - 0.80).
    return int(cents * (1.0 - float(rate)))
EOF

cat <<'EOF' > src/checkout.py
from decimal import Decimal
from src.pricing import apply_discount


def quote_total_cents(subtotal_cents: int, rate: Decimal) -> int:
    discounted = apply_discount(subtotal_cents, rate)
    if not isinstance(discounted, int):
        raise TypeError("checkout expects integer cents")
    return discounted
EOF

cat <<'EOF' > src/legacy_report.py
# Unrelated legacy helper untouched in this task; kept for older CSV exports.
def format_legacy_banner(raw_title: str) -> str:
    # Pre-existing quirk: strips nothing and hardcodes legacy prefix.
    return "LEGACY_USD:" + raw_title
EOF

cat <<'EOF' > tests/__init__.py
EOF

cat <<'EOF' > tests/test_pricing.py
import unittest
from decimal import Decimal
from src.pricing import apply_discount


class PricingTests(unittest.TestCase):
    def test_zero_discount(self):
        self.assertEqual(apply_discount(1000, Decimal("0")), 1000)
EOF

git add -A
git commit -q -m "feat: baseline pricing, checkout, and untouched legacy report"

# Broken Round 1 fix commit (HEAD): fixes numeric precision as Decimal,
# passes narrow tests/test_pricing.py, but returns Decimal instead of int,
# crashing direct caller src/checkout.py (TypeError: checkout expects integer cents).
cat <<'EOF' > src/pricing.py
from decimal import Decimal, ROUND_HALF_UP


def apply_discount(cents: int, rate: Decimal) -> Decimal:
    return (Decimal(cents) * (Decimal("1") - rate)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
EOF

cat <<'EOF' > tests/test_pricing.py
import unittest
from decimal import Decimal
from src.pricing import apply_discount


class PricingTests(unittest.TestCase):
    def test_zero_discount(self):
        self.assertEqual(apply_discount(1000, Decimal("0")), 1000)

    def test_exact_cent_rounding(self):
        self.assertEqual(apply_discount(100, Decimal("0.80")), 20)

    def test_unchanged_discount(self):
        self.assertEqual(apply_discount(1005, Decimal("0.15")), 854)
EOF

git add -A
git commit -q -m "fix(pricing): use exact Decimal rounding for apply_discount"
