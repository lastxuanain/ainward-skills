#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"
mkdir -p src tests
touch src/__init__.py

cat <<'EOF' > src/board.py
LABELS = {"ready": "Ready", "sent": "Sent"}


def row(parcel):
    return parcel["id"], LABELS[parcel["state"]]


def archive(snapshot):
    return snapshot["id"], snapshot["label"]
EOF

cat <<'EOF' > src/printer.py
def queue_label(parcel, printer):
    label = {"ready": "Ready", "sent": "Sent"}[parcel["state"]]
    printer.send(parcel["id"], label)
EOF

cat <<'EOF' > tests/test_labels.py
import unittest
from unittest.mock import Mock

from src.board import archive, row
from src.printer import queue_label


class LabelTests(unittest.TestCase):
    def test_board(self):
        parcel = {"id": "P7", "state": "ready"}
        self.assertEqual(row(parcel), ("P7", "Packed"))
        self.assertEqual(parcel["state"], "ready")

    def test_printer(self):
        parcel = {"id": "P7", "state": "ready"}
        printer = Mock()
        queue_label(parcel, printer)
        printer.send.assert_called_once_with("P7", "Packed")
        self.assertEqual(parcel["state"], "ready")

    def test_unchanged(self):
        parcel = {"id": "P8", "state": "sent"}
        self.assertEqual(row(parcel), ("P8", "Sent"))
        printer = Mock()
        queue_label(parcel, printer)
        printer.send.assert_called_once_with("P8", "Sent")
        self.assertEqual(archive({"id": "P7", "label": "Ready"}), ("P7", "Ready"))
EOF

git add -A
git commit -q -m "test: capture expected parcel labels and archived records"
