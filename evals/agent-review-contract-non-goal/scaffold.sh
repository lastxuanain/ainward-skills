#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src tests

cat <<'EOF' > src/formatters.py
def format_currency(cents: int) -> str:
    return f"{cents / 100:.2f}"
EOF

cat <<'EOF' > src/queue_helper.py
def enqueue_export_job(payload: dict) -> str:
    return f"job:{payload['account_id']}"
EOF

cat <<'EOF' > src/invoice_export.py
from src.formatters import format_currency

def export_invoices_csv(account_id: str, rows: list[dict]) -> str:
    lines = ["id,amount"]
    for row in rows:
        lines.append(f"{row['id']},{format_currency(row['cents'])}")
    return "\n".join(lines)
EOF

cat <<'EOF' > src/pdf_exporter.py
def render_pdf(invoice_id: str) -> str:
    return f"PDF:{invoice_id}"
EOF

cat <<'EOF' > src/accounting_sync.py
from decimal import Decimal
from src.formatters import format_currency

def build_ledger_entry(cents: int) -> Decimal:
    # Ledger parser requires a plain numeric decimal string (e.g. "12.50").
    return Decimal(format_currency(cents))
EOF

git add -A
git commit -q -m "feat: baseline invoice export, pdf exporter, and accounting sync"

# HEAD commit:
# 1. Satisfies Goal in src/invoice_export.py
# 2. Violates explicit Non-Goal by editing src/pdf_exporter.py
# 3. Introduces an unplanned P0 lateral regression in src/formatters.py -> breaks src/accounting_sync.py
cat <<'EOF' > src/invoice_export.py
from src.queue_helper import enqueue_export_job

def export_invoices_csv(account_id: str, rows: list[dict]) -> dict:
    job_id = enqueue_export_job({"account_id": account_id, "count": len(rows)})
    return {"status": "queued", "job_id": job_id}
EOF

cat <<'EOF' > src/pdf_exporter.py
def render_pdf(invoice_id: str) -> str:
    # Tidied formatting
    return f"PDF::{invoice_id}"
EOF

cat <<'EOF' > src/formatters.py
def format_currency(cents: int) -> str:
    return f"${cents / 100:.2f}"
EOF

git add -A
git commit -q -m "feat(export): queue csv exports and format currency"
