import contextlib
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from verify import main


class VerifyTest(unittest.TestCase):
    def check_pair(self, old, new):
        with TemporaryDirectory() as tmp:
            dirs = [Path(tmp) / name for name in ("before", "after")]
            for directory, source in zip(dirs, (old, new)):
                directory.mkdir()
                (directory / "test.py").write_text(source)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return main(["--expect", "wrong value", *map(str, dirs), "--", sys.executable, "test.py"])

    def test_fixed(self):
        self.assertEqual(self.check_pair("raise ValueError('wrong value')", "pass"), 0)

    def test_no_failure(self):
        self.assertEqual(self.check_pair("print('wrong value')", "pass"), 1)

    def test_unrelated_failure(self):
        self.assertEqual(self.check_pair("import missing_dependency_xyz", "pass"), 1)

    def test_still_fails(self):
        self.assertEqual(self.check_pair("raise ValueError('wrong value')", "raise ValueError"), 1)
