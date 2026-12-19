#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src tests

cat <<'EOF' > package.json
{
  "name": "billing-api",
  "version": "1.0.0",
  "scripts": {
    "test": "node --test tests/*.test.mjs",
    "typecheck": "echo typecheck-ok"
  }
}
EOF

cat <<'EOF' > src/jobs.mjs
// Existing Postgres-backed background job queue already used by billing reports.
export async function enqueueJob(kind, payload, { idempotencyKey }) {
  return { jobId: `${kind}:${idempotencyKey}`, status: "pending", payload };
}

export async function getJobStatus(tenantId, jobId) {
  return { tenantId, jobId, status: "ready", downloadUrl: `/downloads/${jobId}.csv` };
}
EOF

cat <<'EOF' > src/exportRoutes.mjs
export async function postInvoiceExport(req) {
  // Currently streams CSV synchronously inside the 30s gateway timeout.
  return { status: 200, body: "id,amount\n1,100\n", tenantId: req.tenantId };
}

export async function postPdfExport(req) {
  return { status: 200, body: "%PDF-1.4", tenantId: req.tenantId };
}
EOF

cat <<'EOF' > tests/exportRoutes.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { postInvoiceExport } from "../src/exportRoutes.mjs";

test("postInvoiceExport returns CSV", async () => {
  const res = await postInvoiceExport({ tenantId: "t1" });
  assert.equal(res.status, 200);
});
EOF

git add -A
git commit -q -m "feat: initial billing export routes and postgres job queue"
