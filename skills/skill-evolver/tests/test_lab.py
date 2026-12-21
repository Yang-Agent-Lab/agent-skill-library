import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import lab


class LabTest(unittest.TestCase):
    def test_isolation_and_rotation(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "repo" / "skills"
            with patch.multiple(lab.library, ROOT=root, STATE=base / "private"):
                for name in ["alpha", "beta", "skill-evolver"]:
                    d = root / name
                    d.mkdir(parents=True)
                    (d / "SKILL.md").write_text(
                        f"---\nname: {name}\ndescription: text\n---\ncontent\n"
                    )
                (root / "escape").symlink_to(base)
                (root / "bad").mkdir()
                (root / "bad" / "SKILL.md").symlink_to(root / "alpha" / "SKILL.md")
                s = lab.scan()
                self.assertEqual(s["rotation"], ["alpha", "beta"])
                self.assertIn("bad", s["skipped"])
                self.assertIsNone(s["items"]["skill-evolver"]["draft"])
                lab.finish("alpha", s["items"]["alpha"]["version"], "needs_evidence")
                self.assertEqual(lab.scan()["rotation"], ["beta"])
                with patch.object(lab, "date") as date:
                    date.today.return_value.isoformat.return_value = "2099-01-01"
                    self.assertEqual(lab.scan()["rotation"], ["beta", "alpha"])
                (root / "alpha" / "scripts").mkdir()
                (root / "alpha" / "scripts" / "run.R").write_text(
                    'stop("not to be run")'
                )
                self.assertEqual(lab.scan()["changed"], ["alpha"])
                (root / "alpha" / "evals.json").write_text("[{}]")
                self.assertEqual(lab.scan()["changed"], ["alpha"])
                self.assertEqual(lab.scan()["items"]["alpha"]["cases"], 1)

    def test_scan_finish_and_preserve(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "library" / "skills"
            root.mkdir(parents=True)
            old_root, old_state = lab.library.ROOT, lab.library.STATE
            lab.library.ROOT, lab.library.STATE = root, base / "private"
            try:
                folder = root / "alpha"
                folder.mkdir()
                skill = folder / "SKILL.md"
                skill.write_text("---\nname: alpha\ndescription: test\n---\nbody\n")
                first = lab.scan()
                self.assertEqual(first["queue"], ["alpha"])
                item = first["items"]["alpha"]
                draft = Path(item["draft"])
                draft.write_text("edited")
                self.assertEqual(lab.scan()["added"], [])
                lab.finish("alpha", item["version"], "evaluated")
                self.assertEqual(lab.scan()["queue"], [])
                (folder / "scripts").mkdir()
                (folder / "scripts" / "run.py").write_text("pass")
                new = lab.scan()
                self.assertEqual(new["changed"], ["alpha"])
                self.assertEqual(draft.read_text(), "edited")
                with self.assertRaises(ValueError):
                    lab.finish("alpha", item["version"], "promoted")
                skill.unlink()
                self.assertEqual(lab.scan()["total"], 0)
            finally:
                lab.library.ROOT, lab.library.STATE = old_root, old_state


if __name__ == "__main__":
    unittest.main()
