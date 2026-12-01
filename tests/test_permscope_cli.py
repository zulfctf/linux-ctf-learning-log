"""CLI regression coverage for the read-only POSIX permission auditor.

Run: python3 -m unittest discover -s tests -v
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "permscope.py"


@unittest.skipUnless(os.name == "posix", "requires POSIX permission bits")
class PermscopeCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)

    def run_tool(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            capture_output=True, text=True, check=False,
        )

    def test_clean_tree_returns_zero_and_json(self):
        (self.root / "ordinary.txt").write_text("safe", encoding="utf-8")
        result = self.run_tool(self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [])

    def test_world_writable_nested_file_returns_one(self):
        nested = self.root / "nested"
        nested.mkdir()
        target = nested / "demo.txt"
        target.write_text("demo", encoding="utf-8")
        target.chmod(0o666)
        result = self.run_tool(self.root)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(
            {"path": os.path.join("nested", "demo.txt"), "rule": "world-writable"},
            json.loads(result.stdout),
        )

    def test_exposed_key_like_file_is_reported(self):
        key = self.root / "example.PEM"
        key.write_text("not a real secret", encoding="utf-8")
        key.chmod(0o640)
        result = self.run_tool(self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn(
            {"path": "example.PEM", "rule": "key-like-file-readable"},
            json.loads(result.stdout),
        )
        key.chmod(0o600)
        self.assertEqual(self.run_tool(self.root).returncode, 0)

    def test_symlink_does_not_escape_scan_root(self):
        with tempfile.TemporaryDirectory() as outside:
            secret = Path(outside) / "outside.key"
            secret.write_text("demo", encoding="utf-8")
            secret.chmod(0o644)
            (self.root / "linked.key").symlink_to(secret)
            (self.root / "linked-dir").symlink_to(Path(outside), target_is_directory=True)
            result = self.run_tool(self.root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), [])

    def test_sticky_world_writable_directory_not_flagged(self):
        sticky = self.root / "scratch"
        sticky.mkdir()
        sticky.chmod(0o1777)
        result = self.run_tool(self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [])
        sticky.chmod(0o700)

    def test_missing_root_returns_two(self):
        result = self.run_tool(self.root / "does-not-exist")
        self.assertEqual(result.returncode, 2)
        self.assertNotEqual(result.stderr.strip(), "")

    def test_self_test_mode(self):
        result = self.run_tool("--self-test")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
