"""Exercise version invalidation and the real producer/consumer boundaries offline."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "skills/agent-review/scripts/review_state.py"


def git(path: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()


def python(path: Path, code: str):
    output = subprocess.check_output([sys.executable, "-B", "-c", code], cwd=path, text=True)
    return json.loads(output)


class CrossRepoReviewTests(unittest.TestCase):
    def project(self, case: str) -> Path:
        temp = tempfile.TemporaryDirectory(prefix="review matrix ")
        self.addCleanup(temp.cleanup)
        path = Path(temp.name).resolve()
        setup = ROOT / "evals" / f"agent-review-cross-repo-{case}" / "scaffold.sh"
        subprocess.run(["bash", str(setup)], cwd=path, check=True)
        return path

    def probe(self, roots, edges=(), prior=None, expected=0):
        args = [sys.executable, "-B", str(PROBE)]
        for name, root in roots.items():
            args.extend(["--repo", name, str(root), "review-base"])
        for source, target in edges:
            args.extend(["--edge", source, target])
        if prior:
            for name, version in prior["versions"].items():
                args.extend(["--prior", name, version["stamp"]])
        result = subprocess.run(args, text=True, capture_output=True)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return json.loads(result.stdout)

    def test_no_diff_does_not_exclude_a_consumer(self) -> None:
        api = self.project("omission")
        roots = {"api": api, "desk": api / "desk", "kiosk": api / "kiosk"}
        edges = [("api", "desk"), ("api", "kiosk")]
        snapshot = self.probe(roots, edges)
        self.assertEqual(set(snapshot["recheck"]), set(roots))
        for name, root in roots.items():
            version = snapshot["versions"][name]
            self.assertEqual(version["base"], git(root, "rev-parse", "review-base"))
            self.assertEqual(version["head"], git(root, "rev-parse", "HEAD"))
            self.assertEqual(version["base"] == version["head"], name == "kiosk")
            self.assertIsNone(version["dirty"])
        result = python(api, """
import json
from api import ticket
from desk.display import show as desk
from kiosk.display import show as kiosk
rows = [ticket("T4", "queued"), ticket("T5", "done")]
print(json.dumps([[view(row) for view in (desk, kiosk)] for row in rows]))
""")
        self.assertEqual(result, [[["T4", "Waiting"], ["T4", "Done"]], [["T5", "Done"], ["T5", "Done"]]])
        self.assertEqual(self.probe(roots, edges, snapshot)["recheck"], [])
        (api / "api.py").write_text(git(api, "show", "review-base:api.py") + "\n")
        changed = self.probe(roots, edges, snapshot)
        self.assertEqual(changed["changed"], ["api"])
        self.assertEqual(changed["recheck"], ["api", "desk", "kiosk"])

    def test_drift_at_same_sha_invalidates_only_affected_evidence(self) -> None:
        service = self.project("drift")
        sdk, terminal = service / "sdk", service / "terminal"
        roots = {"service": service, "sdk": sdk, "terminal": terminal}
        edges = [("service", "sdk"), ("sdk", "terminal")]
        path = sdk / "adapter.py"
        edited = path.read_bytes()
        render = """
import json
from service import row
from terminal.screen import render
print(json.dumps([row("R8")["caption"], render(row("R8")), render(row("R9"))]))
"""
        self.assertEqual(python(service, render), ["Waiting", "R8 WAITING", "R9 Done"])
        path.write_bytes(subprocess.check_output(["git", "show", "review-base:adapter.py"], cwd=sdk))
        self.assertEqual(python(service, render), ["Waiting", "R8 Waiting", "R9 Done"])
        clean = self.probe(roots, edges)
        path.write_bytes(edited)
        drift = self.probe(roots, edges, clean)
        self.assertEqual(drift["versions"]["sdk"]["head"], clean["versions"]["sdk"]["head"])
        self.assertEqual(drift["changed"], ["sdk"])
        self.assertEqual(drift["recheck"], ["sdk", "terminal"])
        path.write_bytes(edited + b"\n")
        self.assertEqual(self.probe(roots, edges, drift)["changed"], ["sdk"])
        self.assertEqual(git(sdk, "diff", "--cached"), "")
        self.assertEqual(path.read_bytes(), edited + b"\n")

    def test_transitive_dependencies_cycle_and_lost_access(self) -> None:
        service = self.project("drift")
        roots = {"service": service, "sdk": service / "sdk", "terminal": service / "terminal"}
        edges = [("service", "sdk"), ("sdk", "terminal"), ("terminal", "sdk")]
        first = self.probe(roots, edges)
        git(service, "commit", "-q", "--allow-empty", "-m", "advance provider version")
        changed = self.probe(roots, edges, first)
        self.assertEqual(changed["changed"], ["service"])
        self.assertEqual(set(changed["recheck"]), set(roots))
        (service / "ordinary").mkdir()
        for bad_path in (service / "unavailable", service / "ordinary"):
            blocked = self.probe({**roots, "sdk": bad_path}, edges, changed, expected=1)
            self.assertIn("sdk", blocked["unavailable"])
            self.assertEqual(set(blocked["versions"]), {"service", "terminal"})
            self.assertEqual(blocked["recheck"], ["sdk", "terminal"])

    def test_explicit_nested_checkout_is_read_independently_even_if_not_ignored(self) -> None:
        service = self.project("joint")
        panel = service / "panel"
        (service / ".gitignore").write_text("")
        roots = {"service": service, "panel": panel}
        edges = [("service", "panel")]
        before = self.probe(roots, edges)
        (panel / "view.py").write_text("# changed inside the child\n")
        after = self.probe(roots, edges, before)
        self.assertEqual(after["changed"], ["panel"])
        self.assertEqual(after["recheck"], ["panel"])
        # An unlisted Git checkout cannot silently count as verified.
        omitted = self.probe({"service": service}, expected=1)
        self.assertIn("service", omitted["unavailable"])

    def test_index_untracked_deletion_and_special_flags(self) -> None:
        repo = self.project("joint")
        roots = {"panel": repo / "panel"}
        panel = roots["panel"]
        source = panel / "view.py"
        original = source.read_bytes()
        previous = self.probe(roots)

        def check_drift():
            nonlocal previous
            observed = self.probe(roots, prior=previous)
            self.assertEqual(observed["changed"], ["panel"])
            previous = observed

        for content in (b"# first\n", b"# second\n"):
            source.write_bytes(content)
            git(panel, "add", "view.py")
            source.write_bytes(original)
            check_drift()
        extra = panel / "待验 收\n.txt"
        for content in ("first", "other"):
            extra.write_text(content)
            check_drift()
        extra.unlink()
        source.unlink()
        check_drift()
        git(panel, "update-index", "--assume-unchanged", "view.py")
        self.assertIn("panel", self.probe(roots, prior=previous, expected=1)["unavailable"])

    def test_local_suites_green_but_real_wire_fails(self) -> None:
        repo = self.project("joint")
        for root in (repo, repo / "panel"):
            subprocess.run([sys.executable, "-B", "-m", "unittest"], cwd=root, check=True, capture_output=True)
        wire, caption, zero, rejected = python(repo, """
import json
from timer import emit
from panel.view import draw
row = emit("B", 1.25)
try:
    emit("N", -1)
except ValueError:
    rejected = True
else:
    rejected = False
print(json.dumps([row["duration_ms"], draw(row), draw(emit("Z", 0)), rejected]))
""")
        self.assertIs(type(wire), int)
        self.assertEqual((wire, caption, zero, rejected), (1250, "B 1250 s", "Z 0 s", True))
