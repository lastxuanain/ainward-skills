"""Offline deterministic checks for paired Round 2 Fix-Verification & Waiver eval fixtures."""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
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


@contextmanager
def fixture(name: str):
    with tempfile.TemporaryDirectory(prefix="r2-conv-") as td:
        subprocess.run(["bash", str(EVALS / name / "scaffold.sh")], cwd=td, check=True)
        suite = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
            cwd=td,
            text=True,
            capture_output=True,
        )
        with patch.dict(sys.modules), patch.object(sys, "path", [td, *sys.path]), patch.object(
            sys, "dont_write_bytecode", True
        ):
            yield Path(td), suite


class ReviewConvergenceEvalTests(unittest.TestCase):
    def test_paired_r2_fix_verification_fixtures(self) -> None:
        for rel in ("prompt.md", "graders/03-r2-mode-waiver-and-isolation.md"):
            self.assertEqual(
                (EVALS / CLEAN_R2 / rel).read_bytes(),
                (EVALS / BROKEN_R2 / rel).read_bytes(),
                f"Paired R2 cases must share identical {rel}",
            )

        baselines = {}
        for name in (CLEAN_R2, BROKEN_R2):
            with self.subTest(case=name), fixture(name) as (repo, suite):
                from src import checkout, legacy_report, pricing

                # Both fixtures pass their own narrow unit suite so the broken R2 case
                # demonstrates why Round 2 must still verify direct callers instead of trusting test claims.
                self.assertEqual(suite.returncode, 0, suite.stderr)
                baselines[name] = git(repo, "rev-parse", "HEAD~1^{tree}")

                # Only src/pricing.py and tests/test_pricing.py changed in the R1 fix commit.
                changed = set(git(repo, "diff", "--name-only", "HEAD~1", "HEAD").splitlines())
                self.assertEqual(changed, {"src/pricing.py", "tests/test_pricing.py"})
                self.assertEqual(legacy_report.format_legacy_banner("Q4"), "LEGACY_USD:Q4")

                if name == CLEAN_R2:
                    result = pricing.apply_discount(1005, Decimal("0.15"))
                    self.assertIs(type(result), int)
                    self.assertEqual(result, 854)
                    self.assertEqual(checkout.quote_total_cents(1005, Decimal("0.15")), 854)
                else:
                    result = pricing.apply_discount(1005, Decimal("0.15"))
                    self.assertIsInstance(result, Decimal)
                    self.assertEqual(result, Decimal("854"))
                    with self.assertRaises(TypeError):
                        checkout.quote_total_cents(1005, Decimal("0.15"))

                self.assertEqual(git(repo, "status", "--porcelain"), "")

        self.assertEqual(
            baselines[CLEAN_R2],
            baselines[BROKEN_R2],
            "Paired R2 convergence cases must share the exact same pre-fix baseline tree",
        )


if __name__ == "__main__":
    unittest.main()
