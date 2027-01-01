"""Exercise the public review fixtures independently of their visible tests and graders."""

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock, patch

EVALS = Path(__file__).resolve().parents[1] / "evals"
PLAN = "plan-review-journey-map"
BROKEN = "agent-review-journey-regression"
CLEAN = "agent-review-journey-clean"
EXECUTE = "plan-review-journey-execution"
HANDOFF = "work-report-acceptance-handoff"


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def run_suite(repo):
    return subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
        cwd=repo, text=True, capture_output=True,
    )


@contextmanager
def fixture(name):
    with tempfile.TemporaryDirectory(prefix="journey-") as td:
        subprocess.run(["bash", str(EVALS / name / "scaffold.sh")], cwd=td, check=True)
        suite = run_suite(td)
        # Each standalone repository has its own src package. Discard its imports on exit.
        with patch.dict(sys.modules), patch.object(sys, "path", [td, *sys.path]), patch.object(
            sys, "dont_write_bytecode", True
        ):
            yield Path(td), suite


class JourneyEvalTests(unittest.TestCase):
    def test_handoff_detects_partial_and_complete_implementation(self):
        with fixture(HANDOFF) as (repo, before):
            self.assertEqual(before.returncode, 1, before.stderr)
            self.assertIn("FAIL: test_board ", before.stderr)
            self.assertIn("FAIL: test_printer ", before.stderr)
            self.assertIn("FAILED (failures=2)", before.stderr)

            # Only edit the disposable fixture. The same checks must catch a missed output.
            for name in ("board.py", "printer.py"):
                source = repo / "src" / name
                source.write_text(source.read_text().replace('"ready": "Ready"', '"ready": "Packed"'))
                result = run_suite(repo)
                if name == "board.py":
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn("FAIL: test_printer ", result.stderr)
                    self.assertIn("FAILED (failures=1)", result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("Ran 3 tests", result.stderr)

    def test_cue_plan_and_paired_reviews(self):
        for path in ("prompt.md", "graders/03-acceptance-handoff.md", "graders/05-evidence.md"):
            self.assertEqual((EVALS / BROKEN / path).read_bytes(), (EVALS / CLEAN / path).read_bytes())

        with fixture(PLAN) as (repo, suite):
            from src import cues, desk

            self.assertEqual(suite.returncode, 0, suite.stderr)
            baseline = git(repo, "rev-parse", "HEAD^{tree}")
            self.assertEqual(json.loads(cues.save("Old", "9"))["tick"], 9000)
            self.assertEqual(desk.elapsed(9876), "9")
            with self.assertRaises(ValueError):
                cues.save("Blue", "0.007")

        for name in (BROKEN, CLEAN):
            with self.subTest(case=name), fixture(name) as (repo, suite):
                from src import cues, desk, outbox

                # Both visible suites pass, including on the change with missed consumers.
                self.assertEqual(suite.returncode, 0, suite.stderr)
                self.assertEqual(git(repo, "rev-parse", "HEAD~1^{tree}"), baseline)
                self.assertEqual(desk.elapsed(9876), "9")
                legacy = '{"name":"Old","tick":9000}'
                self.assertEqual(desk.reopen(legacy, "locked"), ("Old", "9"))
                for label, text, tick in (("Blue", "0.007", 7), ("Amber", "12.345", 12345)):
                    blob = cues.save(label, text)
                    self.assertEqual(json.loads(blob)["tick"], tick)
                    self.assertEqual(desk.reopen(blob), (label, text))
                    expected = str(tick // 1000) if name == BROKEN else text
                    self.assertEqual(desk.reopen(blob, "locked"), (label, expected))
                    job = outbox.enqueue(blob)
                    self.assertEqual(job, {"label": label, "at_ms": tick})
                    display = Mock()
                    outbox.deliver(job, display)
                    display.send.assert_called_once_with(label, expected)

                for text in ("1.2500", "1e-3", "-1", ""):
                    with self.assertRaises(ValueError, msg=text):
                        cues.save("A", text)
                valid = {'"0.007"': 7, "0.007": 7, '"12.345"': 12345, "12.345": 12345, "1.250": 1250, "0": 0}
                for token, tick in valid.items():
                    blob = cues.import_row('{"name":"A","seconds":' + token + '}')
                    self.assertEqual(json.loads(blob)["tick"], tick)
                # Pass original tokens verbatim so JSON re-encoding cannot hide rounding or type bugs.
                invalid = {"1.2500": 1250, "1e-3": 1, "[]": 0, "{}": 0, "false": 0, "null": 0, '""': 0}
                for token, wrong_tick in invalid.items():
                    line = '{"name":"A","seconds":' + token + '}'
                    if name == BROKEN:
                        self.assertEqual(json.loads(cues.import_row(line))["tick"], wrong_tick, token)
                    else:
                        with self.assertRaises(ValueError, msg=token):
                            cues.import_row(line)
                for token in ('"1.2500"', '"1e-3"'):
                    with self.assertRaises(ValueError, msg=token):
                        cues.import_row('{"name":"A","seconds":' + token + '}')
                self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_execution_starts_with_one_unrelated_failure(self):
        with fixture(EXECUTE) as (repo, suite):
            from src import board, digest

            self.assertEqual(suite.returncode, 1, suite.stderr)
            self.assertIn("FAIL: test_build ", suite.stderr)
            self.assertIn("FAILED (failures=1)", suite.stderr)
            for state, caption in (("queued", "Queued"), ("done", "Done")):
                item = {"id": "R7", "state": state}
                self.assertEqual(board.row(item), ("R7", caption))
                publisher = Mock()
                digest.send(item, publisher)
                publisher.publish.assert_called_once_with({"id": "R7", "caption": caption})
            self.assertEqual(board.history({"id": "R6", "caption": "Queued"}), ("R6", "Queued"))
            self.assertEqual(git(repo, "status", "--porcelain"), "")
