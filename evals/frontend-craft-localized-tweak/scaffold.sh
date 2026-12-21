#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src/components src/styles

cat <<'EOF' > src/styles/tokens.css
:root {
  --surface-card: #ffffff;
  --text-muted: #64748b;
}
EOF

cat <<'EOF' > src/components/OrderToolbar.tsx
import React from "react";

export function OrderToolbar({
  region,
  onSubmit,
}: {
  region?: string | null;
  onSubmit: () => void;
}) {
  // Deliberately legacy styling & fallback copy outside the requested tweak scope.
  const displayRegion = region || "N/A";

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
      style={{ display: "flex", gap: "13px", alignItems: "center" }}
    >
      <span style={{ color: "#6b7280", fontSize: "12px" }}>{displayRegion}</span>
      <button type="submit">Save</button>
    </form>
  );
}
EOF

git add -A
git commit -q -m "feat: add legacy order toolbar component"
