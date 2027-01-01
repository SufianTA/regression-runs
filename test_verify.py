import contextlib
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from verify import main


class VerifyTest(unittest.TestCase):
    def check_pair(self, old, new, *flags):
        with TemporaryDirectory() as tmp:
            dirs = [Path(tmp) / name for name in ("before", "after")]
            for directory, source in zip(dirs, (old, new)):
                directory.mkdir()
                (directory / "test.py").write_text(source)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return main(["--expect", "wrong value", *flags, *map(str, dirs), "--", sys.executable, "test.py"])

    def test_fixed(self):
        self.assertEqual(self.check_pair("raise ValueError('wrong value')", "pass"), 0)

    def test_no_failure(self):
        self.assertEqual(self.check_pair("print('wrong value')", "pass"), 1)

    def test_unrelated_failure(self):
        self.assertEqual(self.check_pair("import missing_dependency_xyz", "pass"), 1)

    def test_still_fails(self):
        self.assertEqual(self.check_pair("raise ValueError('wrong value')", "raise ValueError"), 1)

    def test_skipped_run_is_not_a_pass(self):
        result = self.check_pair(
            "raise ValueError('wrong value')", "print('OK (skipped=1)')",
            "--require-line", "OK",
        )
        self.assertEqual(result, 1)

    def test_complete_lines(self):
        result = self.check_pair(
            "raise ValueError('wrong value')", "print(' 2 tests '); print('OK')",
            "--require-line", "2 tests", "--require-line", "OK",
        )
        self.assertEqual(result, 0)

    def test_no_substring_match(self):
        result = self.check_pair(
            "raise ValueError('wrong value')", "print('12 tests')",
            "--require-line", "2 tests",
        )
        self.assertEqual(result, 1)

    def test_both_lines_are_required(self):
        result = self.check_pair(
            "raise ValueError('wrong value')", "print('OK')",
            "--require-line", "2 tests", "--require-line", "OK",
        )
        self.assertEqual(result, 1)

    def test_distinct_directories(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            main(["--expect", "wrong value", ".", ".", "--", "python"])
        self.assertEqual(raised.exception.code, 2)

    def test_missing_directory(self):
        with TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                main(["--expect", "wrong value", tmp, str(Path(tmp)/"missing"), "--", "python"])
        self.assertEqual(raised.exception.code, 2)
