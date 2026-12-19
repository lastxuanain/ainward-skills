#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src tests

cat <<'EOF' > src/money.py
def parse_amount(raw: str) -> int:
    text = raw.strip()
    if not text:
        return 0
    return int(round(float(text) * 100))
EOF

cat <<'EOF' > src/checkout.py
from src.money import parse_amount

def checkout_total(price_str: str, discount_str: str) -> int:
    return max(0, parse_amount(price_str) - parse_amount(discount_str))
EOF

cat <<'EOF' > src/csv_importer.py
from src.money import parse_amount

def import_discount_rows(rows: list[dict[str, str]]) -> list[int]:
    # Optional discount column is blank ("") for rows without a promo code.
    return [parse_amount(row.get("discount", "")) for row in rows]
EOF

cat <<'EOF' > tests/test_checkout.py
import unittest
from src.checkout import checkout_total

class CheckoutTest(unittest.TestCase):
    def test_checkout(self):
        self.assertEqual(checkout_total("10.00", "2.50"), 750)
EOF

git add -A
git commit -q -m "feat: initial money helper, checkout, and csv importer"

# HEAD commit: "fix A" (reject empty checkout price) breaks lateral sibling caller csv_importer.py!
cat <<'EOF' > src/money.py
def parse_amount(raw: str) -> int:
    text = raw.strip()
    if not text:
        raise ValueError("amount must not be empty")
    return int(round(float(text) * 100))
EOF

git add src/money.py
git commit -q -m "fix(checkout): reject empty amount strings in parse_amount"
