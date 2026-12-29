#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src/styles src/components

cat <<'EOF' > package.json
{
  "name": "epms-approval-web",
  "version": "1.0.0",
  "dependencies": {
    "react": "^19.0.0"
  }
}
EOF

cat <<'EOF' > src/styles/tokens.css
:root {
  --brand-primary: #2563eb;
  --danger-solid: #e11d48;
  --danger-surface: #fff1f2;
  --danger-border: #fecdd3;
  --surface-page: #f8fafc;
  --surface-elevated: #ffffff;
  --surface-recessed: #f8fafc;
  --border-subtle: #e2e8f0;
  --text-primary: #0f172a;
  --text-secondary: #475569;
  --text-muted: #64748b;
  --radius-sm: 8px;
  --radius-md: 12px;
  --radius-lg: 16px;
}
EOF

cat <<'EOF' > src/components/ApprovalWithdrawalModal.tsx
import React, { useState } from "react";

export interface ApprovalWithdrawalModalProps {
  open: boolean;
  documentTitle?: string;
  onClose: () => void;
  onConfirm: (reason: string) => Promise<void>;
}

export function ApprovalWithdrawalModal({
  open,
  documentTitle = "专家入库审批单",
  onClose,
  onConfirm,
}: ApprovalWithdrawalModalProps) {
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  async function handleSubmit() {
    if (!reason.trim()) {
      setError("请输入撤销原因");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await onConfirm(reason.trim());
      setReason("");
      onClose();
    } catch {
      setError("请求失败");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(0, 0, 0, 0.45)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        style={{
          width: 480,
          background: "#ffffff",
          borderRadius: 8,
          padding: 24,
          boxShadow: "0 4px 12px rgba(0, 0, 0, 0.15)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ color: "#e52521" }}>↩</span>
            <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>确认撤销审批?</h2>
          </div>
          <button type="button" onClick={onClose} style={{ border: "none", background: "none", cursor: "pointer" }}>
            ×
          </button>
        </div>

        <p style={{ margin: "16px 0 4px", fontSize: 14, color: "#111111" }}>
          确认后将直接撤销当前审批，单据退回可编辑状态，无需原审批人再次审批。
        </p>
        <div style={{ marginBottom: 8, fontSize: 14, color: "#111111" }}>撤销原因（必填）</div>

        <textarea
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          maxLength={500}
          rows={4}
          style={{
            width: "100%",
            border: "1px solid #d9d9d9",
            borderRadius: 4,
            padding: 8,
          }}
        />
        <div style={{ textAlign: "right", fontSize: 12, color: "#8c8c8c", marginTop: 4 }}>
          {reason.length} / 500
        </div>

        {error ? <div style={{ color: "#e52521", fontSize: 12, marginTop: 4 }}>{error}</div> : null}

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 16 }}>
          <button
            type="button"
            onClick={onClose}
            style={{
              background: "#ffffff",
              border: "1px solid #d9d9d9",
              borderRadius: 4,
              padding: "6px 14px",
              cursor: "pointer",
            }}
          >
            取 消
          </button>
          <button
            type="button"
            onClick={handleSubmit}
            style={{
              background: "#e52521",
              color: "#ffffff",
              border: "none",
              borderRadius: 4,
              padding: "6px 14px",
              cursor: "pointer",
            }}
          >
            确认撤销
          </button>
        </div>
      </div>
    </div>
  );
}
EOF

git add -A
git commit -q -m "feat: seed legacy approval withdrawal modal fixture"
