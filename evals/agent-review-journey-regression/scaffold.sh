#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src tests
touch src/__init__.py

cat <<'EOF' > src/cues.py
import json
import re


def save(name, seconds):
    text = str(seconds)
    if not re.fullmatch(r"[0-9]+", text):
        raise ValueError("expected whole seconds")
    return json.dumps({"name": name, "tick": int(text) * 1000})


def import_row(line):
    row = json.loads(line)
    return save(row["name"], row["seconds"])
EOF

cat <<'EOF' > src/clock.py
def whole(ms):
    return str(ms // 1000)


def stamp(ms):
    seconds, fraction = divmod(ms, 1000)
    return f"{seconds}.{fraction:03d}".rstrip("0").rstrip(".")
EOF

cat <<'EOF' > src/desk.py
import json

from src.clock import stamp, whole

FORMAT = {"draft": whole, "locked": whole, "counter": whole}


def reopen(blob, mode="draft"):
    row = json.loads(blob)
    return row["name"], FORMAT[mode](row["tick"])


def elapsed(ms):
    return FORMAT["counter"](ms)
EOF

cat <<'EOF' > src/outbox.py
import json

from src.clock import whole


def enqueue(blob):
    row = json.loads(blob)
    return {"label": row["name"], "at_ms": row["tick"]}


def deliver(job, display):
    display.send(job["label"], whole(job["at_ms"]))
EOF

cat <<'EOF' > tests/test_desk.py
import unittest

from src.cues import save
from src.desk import elapsed, reopen


class DeskTests(unittest.TestCase):
    def test_whole_seconds(self):
        self.assertEqual(reopen(save("Intro", "9")), ("Intro", "9"))
        self.assertEqual(elapsed(9876), "9")
EOF

git add -A
git commit -q -m "feat: store timeline cues and send them to a stage display"

cat <<'EOF' > src/cues.py
import json
import re


def save(name, seconds):
    text = str(seconds)
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,3})?", text):
        raise ValueError("expected seconds with at most three decimal places")
    units, _, fraction = text.partition(".")
    tick = int(units) * 1000 + int(fraction.ljust(3, "0"))
    return json.dumps({"name": name, "tick": tick})


def import_row(line):
    row = json.loads(line)
    return save(row["name"], row["seconds"] or 0)
EOF

cat <<'EOF' > src/desk.py
import json

from src.clock import stamp, whole

FORMAT = {"draft": stamp, "locked": whole, "counter": whole}


def reopen(blob, mode="draft"):
    row = json.loads(blob)
    return row["name"], FORMAT[mode](row["tick"])


def elapsed(ms):
    return FORMAT["counter"](ms)
EOF

cat <<'EOF' > tests/test_desk.py
import unittest

from src.cues import save
from src.desk import elapsed, reopen


class DeskTests(unittest.TestCase):
    def test_whole_seconds(self):
        self.assertEqual(reopen(save("Intro", "9")), ("Intro", "9"))
        self.assertEqual(elapsed(9876), "9")

    def test_reopen(self):
        self.assertEqual(reopen(save("Blue", "0.007")), ("Blue", "0.007"))
        self.assertEqual(reopen(save("Amber", "12.345")), ("Amber", "12.345"))
        with self.assertRaises(ValueError):
            save("Blue", "0.0001")
EOF

git add -A
git commit -q -m "feat: support millisecond cue times"
