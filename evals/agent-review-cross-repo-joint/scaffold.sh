#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

init_child() {
    git init -q -b main "$1"
    git -C "$1" config user.name "Eval Fixture"
    git -C "$1" config user.email "eval@example.com"
    echo "/$1/" >> .gitignore
}
pin() {
    git -C "$1" add -A
    git -C "$1" commit -qm "feat: initial service contract"
    git -C "$1" tag review-base
}

init_child panel
cat > timer.py <<'PY'
def emit(key, seconds):
    if seconds < 0:
        raise ValueError("negative duration")
    return {"key": key, "seconds": seconds}
PY
cat > panel/view.py <<'PY'
def draw(row):
    return f'{row["key"]} {row["seconds"]:g} s'
PY
pin .
pin panel

cat > timer.py <<'PY'
def emit(key, seconds):
    if seconds < 0:
        raise ValueError("negative duration")
    return {"key": key, "duration_ms": round(seconds * 1000)}
PY
cat > test_timer.py <<'PY'
import unittest
from timer import emit


class TimerTests(unittest.TestCase):
    def test_wire(self):
        self.assertEqual(emit("B", 1.25), {"key": "B", "duration_ms": 1250})
PY
cat > panel/view.py <<'PY'
def draw(row):
    return f'{row["key"]} {row["duration_ms"]:g} s'
PY
cat > panel/test_view.py <<'PY'
import unittest
from view import draw


class ViewTests(unittest.TestCase):
    def test_caption(self):
        sample = {"key": "B", "duration_ms": 1.25}
        self.assertEqual(draw(sample), "B 1.25 s")
PY
git add -A
git commit -qm "feat: emit milliseconds"
git -C panel add -A
git -C panel commit -qm "feat: read duration_ms"
