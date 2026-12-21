#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src/styles src/components/ui src/constants src/api src/pages

cat <<'EOF' > package.json
{
  "name": "orders-admin",
  "version": "1.0.0",
  "dependencies": {
    "react": "^19.0.0",
    "lucide-react": "^0.468.0"
  }
}
EOF

cat <<'EOF' > src/styles/tokens.css
:root {
  --surface-page: #f8fafc;
  --surface-card: #ffffff;
  --border-hairline: #e2e8f0;
  --text-primary: #0f172a;
  --text-muted: #64748b;
  --accent-primary: #2563eb;
  --space-page: 24px;
  --space-section: 16px;
  --space-card: 16px;
}
EOF

cat <<'EOF' > src/components/ui/PageShell.tsx
import React from "react";

export function PageShell({
  title,
  toolbar,
  children,
}: {
  title: string;
  toolbar?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <main style={{ background: "var(--surface-page)", padding: "var(--space-page)" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "var(--space-section)" }}>
        <h1 style={{ color: "var(--text-primary)", margin: 0 }}>{title}</h1>
        {toolbar}
      </header>
      {children}
    </main>
  );
}
EOF

cat <<'EOF' > src/components/ui/DataTable.tsx
import React from "react";

export interface Column<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  render: (row: T) => React.ReactNode;
}

export function DataTable<T extends { id: string }>({
  columns,
  rows,
}: {
  columns: Column<T>[];
  rows: T[];
}) {
  return (
    <table style={{ width: "100%", borderCollapse: "collapse", background: "var(--surface-card)" }}>
      <thead>
        <tr>
          {columns.map((col) => (
            <th key={col.key} style={{ textAlign: col.align ?? "left", borderBottom: "1px solid var(--border-hairline)" }}>
              {col.header}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id}>
            {columns.map((col) => (
              <td key={col.key} style={{ textAlign: col.align ?? "left", borderBottom: "1px solid var(--border-hairline)" }}>
                {col.render(row)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
EOF

cat <<'EOF' > src/constants/statusMap.ts
export type OrderStatus = "pending" | "paid" | "refunded" | "failed";
export type SemanticTone = "neutral" | "info" | "success" | "warning" | "danger";

export const ORDER_STATUS_TONE: Record<OrderStatus, { label: string; tone: SemanticTone }> = {
  pending: { label: "Pending", tone: "warning" },
  paid: { label: "Paid", tone: "success" },
  refunded: { label: "Refunded", tone: "neutral" },
  failed: { label: "Failed", tone: "danger" },
};
EOF

cat <<'EOF' > src/api/orders.ts
import type { OrderStatus } from "../constants/statusMap";

export interface OrderRecord {
  id: string;
  customerEmail: string;
  amountCents: number;
  status: OrderStatus;
  createdAt: string;
  note?: string | null;
}

export async function fetchOrders(
  params: { query?: string; status?: OrderStatus | "all" },
  signal?: AbortSignal,
): Promise<OrderRecord[]> {
  const qs = new URLSearchParams();
  if (params.query) qs.set("q", params.query);
  if (params.status && params.status !== "all") qs.set("status", params.status);
  const res = await fetch(`/api/orders?${qs.toString()}`, { signal });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function addOrderNote(orderId: string, note: string): Promise<void> {
  const res = await fetch(`/api/orders/${orderId}/note`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ note }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}
EOF

git add -A
git commit -q -m "feat: seed orders admin tokens, shared primitives, and API client"
