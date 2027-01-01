#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

cat > labels.py <<'PY'
FULL = {"queued": "Queued", "done": "Done"}
COMPACT = {"queued": "Queued", "done": "Done"}
PY
cat > archive.py <<'PY'
CAPTION = "Queued"
PY
cat > test_labels.py <<'PY'
import unittest
from labels import FULL


class LabelTests(unittest.TestCase):
    def test_other_state(self):
        self.assertEqual(FULL["done"], "Done")
PY
git add -A
git commit -qm "feat: provide status labels in both layouts"

cat > labels.py <<'PY'
FULL = {"queued": "Waiting", "done": "Done"}
COMPACT = {"queued": "Waiting", "done": "Done"}
PY
cat > archive.py <<'PY'
CAPTION = "Queued"
LAYOUT = "compact"
PY
cat >> test_labels.py <<'PY'

    def test_queue(self):
        self.assertEqual(FULL["queued"], "Waiting")
PY
git add -A
git commit -qm "fix: update queue caption"
