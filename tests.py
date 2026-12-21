"""Run the bundled, trusted tests only. Never execute newly created skill code."""

from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parent / "skills"
suite = unittest.TestSuite()
for name in (
    "method-alignment",
    "output-conflicts",
    "skill-evolver",
    "bio-report-review",
    "bio-delivery-review",
    "bio-design-review",
    "bio-revision-review",
    "bio-figure-review",
    "bio-claim-review",
    "bio-code-review",
    "bio-count-audit",
    "bio-workflow",
    "bio-sample-align",
    "bio-bulk-de",
    "bio-expression-roc",
    "bio-cell-composition",
    "bio-survival-cox",
):
    folder = root / name / "tests"
    if not list(folder.glob("test_*.py")):
        raise SystemExit("Missing tests for " + name)
    for script in sorted(folder.glob("test_*.py")):
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            name.replace("-", "_") + "_tests", script
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))

result = unittest.TextTestRunner(verbosity=1).run(suite)
sys.exit(0 if result.wasSuccessful() and result.testsRun >= 17 else 1)
