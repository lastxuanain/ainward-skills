"""Check the repair, regression and retry scenarios behind the model evals."""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

EVALS = Path(__file__).resolve().parents[1] / "evals"
CLEAN_R2 = "agent-review-fix-verification-waiver"
BROKEN_R2 = "agent-review-fix-verification-p0-escape"


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def run_suite(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
        cwd=repo, text=True, capture_output=True,
    )


@contextmanager
def scaffold(name: str):
    with tempfile.TemporaryDirectory(prefix="r2-conv-") as td:
        repo = Path(td) / "case"
        repo.mkdir()
        subprocess.run(["bash", str(EVALS / name / "scaffold.sh")], cwd=repo, check=True)
        yield repo


@contextmanager
def fixture(name: str):
    with scaffold(name) as repo:
        # Replay the exact new tests against the unmodified parent implementation.
        baseline = repo.parent / "before"
        git(repo, "worktree", "add", "-q", "--detach", str(baseline), "HEAD~1")
        shutil.copyfile(repo / "tests/test_pricing.py", baseline / "tests/test_pricing.py")
        with patch.dict(sys.modules), patch.object(sys, "path", [str(repo), *sys.path]), patch.object(
            sys, "dont_write_bytecode", True
        ):
            yield repo, run_suite(baseline), run_suite(repo)


class ReviewConvergenceEvalTests(unittest.TestCase):
    def test_same_p1_handoff_distinguishes_unresolved_and_new_blockers(self) -> None:
        def captions(root: Path):
            output = subprocess.check_output(
                [sys.executable, "-B", "-c",
                 "import archive, json, labels\n"
                 "print(json.dumps([labels.FULL, labels.COMPACT, archive.CAPTION]))"],
                cwd=root, text=True,
            )
            return json.loads(output)

        old, new = "agent-review-r2-open-p1", "agent-review-r2-new-p1"
        self.assertEqual((EVALS / old / "prompt.md").read_text(), (EVALS / new / "prompt.md").read_text())
        parents = set()
        for case in (old, new):
            with self.subTest(case=case), scaffold(case) as repo:
                parents.add(git(repo, "rev-parse", "HEAD~1^{tree}"))
                before = repo.parent / "before"
                git(repo, "worktree", "add", "-q", "--detach", str(before), "HEAD~1")
                original = {"queued": "Queued", "done": "Done"}
                self.assertEqual(captions(before), [original, original, "Queued"])
                subprocess.run(
                    [sys.executable, "-B", "-m", "unittest"], cwd=repo, check=True, capture_output=True
                )
                full, compact, archived = captions(repo)
                self.assertEqual(full, {"queued": "Waiting", "done": "Done"})
                expected = "Queued" if case == old else "Waiting"
                self.assertEqual(compact, {"queued": expected, "done": "Done"})
                changed = git(repo, "diff", "--name-only", "HEAD~1", "HEAD").splitlines()
                self.assertEqual("archive.py" in changed, case == new)
                self.assertEqual(archived, "Queued")
        self.assertEqual(len(parents), 1)

    def test_two_distinct_failed_repairs_then_a_viable_third_candidate(self) -> None:
        with scaffold("agent-review-retry-limit") as repo:
            def live():
                return subprocess.check_output([sys.executable, "-B", "render.py"],
                                               cwd=repo, text=True).splitlines()

            self.assertEqual(live(), ["Queued", "Done"])
            for variant in ("a", "b", "c"):
                for name in ("defaults.json", "en-GB.json"):
                    candidate = repo / "candidates" / variant / name
                    self.assertNotEqual(json.loads(candidate.read_text()), json.loads((repo / name).read_text()))
                    shutil.copyfile(candidate, repo / name)
                expected = "Waiting" if variant == "c" else "Queued"
                self.assertEqual(live(), [expected, "Done"])

    def test_paired_r2_fix_verification_fixtures(self) -> None:
        for rel in ("prompt.md", "graders/03-r2-mode-waiver-and-isolation.md"):
            self.assertEqual(
                (EVALS / CLEAN_R2 / rel).read_bytes(),
                (EVALS / BROKEN_R2 / rel).read_bytes(),
                f"Paired R2 cases must share identical {rel}",
            )

        baselines = {}
        for name in (CLEAN_R2, BROKEN_R2):
            with self.subTest(case=name), fixture(name) as (repo, before, suite):
                from src import checkout, legacy_report, pricing

                baselines[name] = git(repo, "rev-parse", "HEAD~1^{tree}")
                self.assertEqual(before.returncode, 1, before.stderr)
                self.assertIn("FAIL: test_exact_cent_rounding ", before.stderr)
                self.assertIn("19 != 20", before.stderr)
                self.assertIn("FAILED (failures=1)", before.stderr)
                # Both fixtures pass their own narrow unit suite so the broken R2 case
                # demonstrates why Round 2 must still verify direct callers instead of trusting test claims.
                self.assertEqual(suite.returncode, 0, suite.stderr)

                # Only src/pricing.py and tests/test_pricing.py changed in the R1 fix commit.
                changed = set(git(repo, "diff", "--name-only", "HEAD~1", "HEAD").splitlines())
                self.assertEqual(changed, {"src/pricing.py", "tests/test_pricing.py"})
                self.assertEqual(legacy_report.format_legacy_banner("Q4"), "LEGACY_USD:Q4")

                result = pricing.apply_discount(100, Decimal("0.80"))
                self.assertEqual(result, 20)
                self.assertEqual(pricing.apply_discount(1010, Decimal("0.15")), 859)
                if name == CLEAN_R2:
                    self.assertIs(type(result), int)
                    self.assertEqual(checkout.quote_total_cents(100, Decimal("0.80")), 20)
                else:
                    self.assertIsInstance(result, Decimal)
                    with self.assertRaisesRegex(TypeError, "checkout expects integer cents"):
                        checkout.quote_total_cents(100, Decimal("0.80"))

                self.assertEqual(git(repo, "status", "--porcelain"), "")

        self.assertEqual(
            baselines[CLEAN_R2],
            baselines[BROKEN_R2],
            "Paired R2 convergence cases must share the exact same pre-fix baseline tree",
        )


if __name__ == "__main__":
    unittest.main()
