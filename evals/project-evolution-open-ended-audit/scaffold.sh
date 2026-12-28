#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src/taskflow tests .github/workflows

cat <<'EOF' > pyproject.toml
[project]
name = "taskflow"
version = "0.4.0"
requires-python = ">=3.9"
dependencies = []
EOF

cat <<'EOF' > README.md
# taskflow

Lightweight Python 3.9+ task runner with configurable retries and command timeouts.

## Configuration (`taskflow.toml`)
- `timeout_seconds` (default `30`): hard per-command execution timeout.
- `max_retries` (default `3`): retry attempts on non-zero exit codes.
EOF

cat <<'EOF' > config.example.toml
timeout_seconds = 30
max_retries = 3
EOF

cat <<'EOF' > .github/workflows/ci.yml
name: CI
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python3 -m unittest discover -s tests -v
EOF

cat <<'EOF' > src/taskflow/__init__.py
__version__ = "0.4.0"
EOF

cat <<'EOF' > src/taskflow/config.py
from dataclasses import dataclass
import pathlib
import tomllib

@dataclass
class RunnerConfig:
    timeout_seconds: int = 30
    max_retries: int = 3

def load_config(path: str) -> RunnerConfig:
    data = tomllib.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return RunnerConfig(
        timeout_seconds=int(data.get("timeout_seconds", 30)),
        max_retries=int(data.get("max_retries", 3)),
    )
EOF

cat <<'EOF' > src/taskflow/runner.py
import subprocess
from src.taskflow.config import RunnerConfig

def run_task(cmd: list[str], cfg: RunnerConfig) -> str:
    attempts = 1
    for _ in range(attempts):
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=None)
        if proc.returncode == 0:
            return proc.stdout
    raise RuntimeError(f"Task failed with exit code {proc.returncode}")
EOF

cat <<'EOF' > src/taskflow/batch.py
import subprocess
from src.taskflow.config import RunnerConfig

def run_batch(commands: list[list[str]], cfg: RunnerConfig) -> list[str]:
    outputs: list[str] = []
    for cmd in commands:
        try:
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if proc.returncode == 0:
                outputs.append(proc.stdout)
        except Exception:
            return []
    return outputs
EOF

cat <<'EOF' > tests/test_runner.py
import unittest
from src.taskflow.config import RunnerConfig
from src.taskflow.runner import run_task

class RunnerTest(unittest.TestCase):
    def test_echo_ok(self):
        out = run_task(["python3", "-c", "print('ok')"], RunnerConfig())
        self.assertEqual(out.strip(), "ok")
EOF

git add -A
git commit -q -m "feat: initial taskflow runner"
