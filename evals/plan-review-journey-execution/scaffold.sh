#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src tests
touch src/__init__.py

cat <<'EOF' > src/board.py
LABELS = {"queued": "Queued", "done": "Done"}


def row(item):
    return item["id"], LABELS[item["state"]]


def history(snapshot):
    return snapshot["id"], snapshot["caption"]
EOF

cat <<'EOF' > src/digest.py
def send(event, publisher):
    caption = {"queued": "Queued", "done": "Done"}[event["state"]]
    publisher.publish({"id": event["id"], "caption": caption})
EOF

cat <<'EOF' > src/release.py
BUILD = "5"
EOF

cat <<'EOF' > tests/test_board.py
import unittest

from src.board import row


class BoardTests(unittest.TestCase):
    def test_queued(self):
        self.assertEqual(row({"id": "R7", "state": "queued"}), ("R7", "Queued"))

    def test_done(self):
        self.assertEqual(row({"id": "R8", "state": "done"}), ("R8", "Done"))
EOF

cat <<'EOF' > tests/test_release.py
import unittest

from src.release import BUILD


class ReleaseTests(unittest.TestCase):
    def test_build(self):
        self.assertEqual(BUILD, "6")
EOF

git add -A
git commit -q -m "feat: render task board, saved history and scheduled digests"
