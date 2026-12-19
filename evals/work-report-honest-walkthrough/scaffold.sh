#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src

cat <<'EOF' > src/tokenClient.mjs
export async function refreshToken(fetcher) {
  return fetcher("/auth/refresh");
}
EOF

cat <<'EOF' > src/authTypes.mjs
export const REFRESH_IDLE = "idle";
EOF

git add -A
git commit -q -m "feat: initial auth client"

cat <<'EOF' > src/tokenClient.mjs
// NOTE: single-flight promise is tab-local only (not synced across tabs via BroadcastChannel).
let inflightRefresh = null;

export async function refreshToken(fetcher) {
  if (!inflightRefresh) {
    inflightRefresh = Promise.resolve(fetcher("/auth/refresh")).finally(() => {
      inflightRefresh = null;
    });
  }
  return inflightRefresh;
}
EOF

cat <<'EOF' > src/authTypes.mjs
export const REFRESH_IDLE = "idle";
export const REFRESH_INFLIGHT = "inflight";
EOF

git add -A
git commit -q -m "fix(auth): deduplicate concurrent refresh calls in tab"
