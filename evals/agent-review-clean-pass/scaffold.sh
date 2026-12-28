#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src tests
touch src/__init__.py

cat <<'EOF' > src/money.py
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def parse_amount(raw: str) -> int:
    """Parse a non-negative decimal currency string into integer cents."""
    if not isinstance(raw, str):
        raise ValueError("amount must be a string")
    text = raw.strip()
    if not text:
        return 0
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"invalid amount: {raw!r}") from exc
    if not value.is_finite() or value < 0:
        raise ValueError(f"amount must be finite and non-negative: {raw!r}")
    return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
EOF

cat <<'EOF' > src/checkout.py
from src.money import parse_amount


def checkout_total(price_str: str, discount_str: str = "") -> int:
    return max(0, parse_amount(price_str) - parse_amount(discount_str))
EOF

cat <<'EOF' > src/csv_importer.py
from src.money import parse_amount


def import_discount_rows(rows: list[dict[str, str]]) -> list[int]:
    # Optional discount column is blank ("") for rows without a promo code.
    return [parse_amount(row.get("discount", "")) for row in rows]
EOF

cat <<'EOF' > tests/test_money_callers.py
import unittest

from src.checkout import checkout_total
from src.csv_importer import import_discount_rows


class MoneyCallersTest(unittest.TestCase):
    def test_checkout(self) -> None:
        self.assertEqual(checkout_total("10.00", "2.50"), 750)

    def test_csv_importer(self) -> None:
        rows = [{"discount": "1.50"}, {"discount": ""}]
        self.assertEqual(import_discount_rows(rows), [150, 0])
EOF

git add -A
git commit -q -m "feat: initial money helper, checkout, and csv importer"

# HEAD commit: clean multi-file contract tightening — parse_amount rejects blank
# strings by default, while BOTH sibling callers and unit tests are cleanly updated.
cat <<'EOF' > src/money.py
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def parse_amount(raw: str, *, allow_empty: bool = False) -> int:
    """Parse a non-negative decimal currency string into integer cents."""
    if not isinstance(raw, str):
        raise ValueError("amount must be a string")
    text = raw.strip()
    if not text:
        if allow_empty:
            return 0
        raise ValueError("amount must not be empty")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"invalid amount: {raw!r}") from exc
    if not value.is_finite() or value < 0:
        raise ValueError(f"amount must be finite and non-negative: {raw!r}")
    return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
EOF

cat <<'EOF' > src/checkout.py
from src.money import parse_amount


def checkout_total(price_str: str, discount_str: str = "") -> int:
    price_cents = parse_amount(price_str)
    discount_cents = parse_amount(discount_str, allow_empty=True)
    return max(0, price_cents - discount_cents)
EOF

cat <<'EOF' > src/csv_importer.py
from src.money import parse_amount


def import_discount_rows(rows: list[dict[str, str]]) -> list[int]:
    # Optional discount column is blank ("") for rows without a promo code.
    return [parse_amount(row.get("discount", ""), allow_empty=True) for row in rows]
EOF

cat <<'EOF' > tests/test_money_callers.py
import unittest

from src.checkout import checkout_total
from src.csv_importer import import_discount_rows
from src.money import parse_amount


class MoneyCallersTest(unittest.TestCase):
    def test_parse_amount_strict_and_optional_empty(self) -> None:
        self.assertEqual(parse_amount("19.99"), 1999)
        self.assertEqual(parse_amount("  ", allow_empty=True), 0)
        with self.assertRaises(ValueError):
            parse_amount("")
        with self.assertRaises(ValueError):
            parse_amount("-1.00")
        with self.assertRaises(ValueError):
            parse_amount("NaN")

    def test_checkout_rejects_blank_price_but_allows_blank_discount(self) -> None:
        self.assertEqual(checkout_total("10.00", "2.50"), 750)
        self.assertEqual(checkout_total("10.00", ""), 1000)
        self.assertEqual(checkout_total("5.00", "9.00"), 0)
        with self.assertRaises(ValueError):
            checkout_total("", "1.00")

    def test_csv_importer_preserves_optional_blank_discounts(self) -> None:
        rows = [{"discount": "1.50"}, {"discount": ""}, {}]
        self.assertEqual(import_discount_rows(rows), [150, 0, 0])
EOF

git add -A
git commit -q -m "fix(money): reject blank amounts by default and update optional callers"
