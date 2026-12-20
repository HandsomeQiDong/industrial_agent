"""Offline checks. Run from the repository root with python -m unittest discover -s deploy/tests."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from deploy.mcp import start


class StartupTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    @staticmethod
    def make_env(slot, requirements):
        python = slot / start.VENV_PYTHON
        python.parent.mkdir(parents=True, exist_ok=True)
        python.touch()

    def test_update_reuse_and_rollback(self):
        with patch.object(start, "install", side_effect=self.make_env) as install:
            a = start.select_slot(self.root, None, b"v1")
            self.assertEqual(start.select_slot(self.root, a, b"v1"), a)
            b = start.select_slot(self.root, a, b"v2")
            self.assertNotEqual(a, b)
            self.assertEqual(start.select_slot(self.root, b, b"v1"), a)
            self.assertEqual(install.call_count, 2)

    def test_runtime_change_and_missing_python(self):
        with patch.object(start, "install", side_effect=self.make_env):
            a = start.select_slot(self.root, None, b"same")
            with patch.object(start.sysconfig, "get_platform", return_value="other"):
                b = start.select_slot(self.root, a, b"same")
                self.assertNotEqual(a, b)
                (self.root / b / start.VENV_PYTHON).unlink()
                self.assertNotEqual(start.select_slot(self.root, b, b"same"), b)

    def test_failed_install_does_not_publish_environment(self):
        with patch.object(start, "install", side_effect=self.make_env):
            active = start.select_slot(self.root, None, b"old")
        with patch.object(start, "install", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                start.select_slot(self.root, active, b"new")
            self.assertEqual(start.select_slot(self.root, active, b"old"), active)
        self.assertEqual(list(self.root.glob("*/.ready")), [self.root / active / ".ready"])

    @patch.dict(os.environ, PIP_NO_INDEX="1")
    def test_real_venv_offline(self):
        if os.name == "nt":
            # Windows may disallow symbolic links. Exercise the real installer directly.
            with patch.object(start, "VENV_PYTHON", "Scripts/python.exe"):
                slot = start.select_slot(self.root, None, b"")
                python = self.root / slot / start.VENV_PYTHON
        else:
            python = start.prepare(self.root, b"")
            self.assertTrue((self.root / "current").is_symlink())
            self.assertEqual(start.prepare(self.root, b""), python)
        subprocess.run([str(python), "-c", "import sys; assert sys.prefix != sys.base_prefix"],
                       check=True)
