import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.release_plan import next_tag, plan


class ReleasePlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.git("config", "user.email", "ci@example.invalid")
        self.git("config", "user.name", "CI")
        self.commit("initial", "feat: initial")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def commit(self, content, subject):
        (self.root / "sample").write_text(content)
        self.git("add", "sample")
        self.git("commit", "-qm", subject)

    def test_initial_and_no_change(self):
        self.assertEqual(plan(self.root, [])["tag"], "v0.3.0")
        self.git("tag", "v0.3.0")
        self.assertEqual(plan(self.root, ["v0.3.0"])["publish"], "false")
        self.commit("temporary", "fix: change")
        self.commit("initial", "revert: restore original tree")
        self.assertEqual(plan(self.root, ["v0.3.0"])["publish"], "false")

    def test_semver_and_existing_tag(self):
        self.git("tag", "v0.3.0")
        self.commit("update", "chore(deps): weekly dependencies")
        self.assertEqual(plan(self.root, ["v0.3.0"])["tag"], "v0.3.1")
        self.git("tag", "v0.3.1")
        with self.assertRaises(RuntimeError):
            plan(self.root, ["v0.3.0"])

    def test_version_selection(self):
        self.assertEqual(next_tag("v0.3.1", ["feat(core): feature"]), "v0.4.0")
        self.assertEqual(next_tag("v0.3.1", ["fix!: incompatible"]), "v1.0.0")
        self.assertEqual(next_tag("v0.3.1", ["fix: change\n\nBREAKING CHANGE: behavior"]), "v1.0.0")
        self.assertEqual(next_tag("v0.3.1", ["ci: checks"]), "v0.3.2")


if __name__ == "__main__":
    unittest.main()
