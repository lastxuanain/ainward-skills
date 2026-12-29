#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src/styles src/components/ui src/api src/pages

cat <<'EOF' > package.json
{
  "name": "studio-workspace",
  "version": "1.0.0",
  "dependencies": {
    "react": "^19.0.0",
    "lucide-react": "^0.468.0"
  }
}
EOF

cat <<'EOF' > src/styles/tokens.css
:root {
  --surface-page: #fafaf9;
  --surface-elevated: #ffffff;
  --surface-subtle: #f4f4f5;
  --border-hairline: #e4e4e7;
  --text-primary: #18181b;
  --text-secondary: #52525b;
  --text-muted: #71717a;
  --accent-primary: #ea580c;
  --accent-primary-ink: #ffffff;
  --danger-solid: #dc2626;
  --danger-surface: #fef2f2;
  --danger-border: #fecaca;
  --radius-md: 10px;
  --radius-lg: 14px;
  --space-page: 28px;
  --space-section: 24px;
  --space-card: 20px;
}
EOF

cat <<'EOF' > src/components/ui/PageShell.tsx
import React from "react";

export function PageShell({
  title,
  eyebrow,
  actions,
  children,
}: {
  title: string;
  eyebrow?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <main style={{ background: "var(--surface-page)", padding: "var(--space-page)", minHeight: "100dvh" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", marginBottom: "var(--space-section)", gap: "16px" }}>
        <div style={{ minWidth: 0 }}>
          {eyebrow ? (
            <p style={{ margin: "0 0 4px", fontSize: "12px", color: "var(--text-muted)", letterSpacing: "0.04em", textTransform: "uppercase" }}>
              {eyebrow}
            </p>
          ) : null}
          <h1 style={{ margin: 0, color: "var(--text-primary)", fontSize: "24px", lineHeight: 1.2 }}>{title}</h1>
        </div>
        {actions}
      </header>
      {children}
    </main>
  );
}
EOF

cat <<'EOF' > src/api/workspace.ts
export type VisibilityMode = "public" | "team" | "private";

export interface WorkspaceProfile {
  id: string;
  name: string;
  memberCount: number;
  projectCount: number;
  visibility: VisibilityMode;
  archived: boolean;
}

export async function fetchWorkspace(): Promise<WorkspaceProfile> {
  const res = await fetch("/api/workspace");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function updateVisibility(visibility: VisibilityMode): Promise<WorkspaceProfile> {
  const res = await fetch("/api/workspace/visibility", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ visibility }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function archiveWorkspace(): Promise<void> {
  const res = await fetch("/api/workspace/archive", { method: "POST" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}

export async function restoreWorkspace(): Promise<void> {
  const res = await fetch("/api/workspace/restore", { method: "POST" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}

export async function deleteWorkspace(id: string): Promise<void> {
  const res = await fetch(`/api/workspace/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}
EOF

git add -A
git commit -q -m "feat: seed studio workspace tokens, shell, and API client"
