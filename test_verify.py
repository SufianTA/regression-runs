import contextlib
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from verify import main


class VerifyTest(unittest.TestCase):
    def check_pair(self, old, new, *flags, default=True):
        with TemporaryDirectory() as tmp:
            dirs = [Path(tmp) / name for name in ("before", "after")]
            for directory, source in zip(dirs, (old, new)):
                directory.mkdir()
                (directory / "test.py").write_text(source)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                expected = ["--expect", "wrong value"] if default else []
                return main([*expected, *flags, *map(str, dirs), "--", sys.executable, "test.py"])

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

    def test_similar_identifiers_do_not_match_exact_baseline(self):
        for name, expected in [("B9", 0), ("B90", 1)]:
            with self.subTest(name=name):
                result = self.check_pair(
                    f"raise ValueError('missing bus {name}')", "print('OK')",
                    "--expect-line", "ValueError: missing bus B9", "--require-line", "OK",
                    default=False,
                )
                self.assertEqual(result, expected)

    def test_each_baseline_line_is_required(self):
        for text, expected in [("Case A", 0), ("Case B", 1)]:
            result = self.check_pair(
                f"print('  {text} '); raise ValueError('wrong value')", "pass",
                "--expect-line", "Case A", "--expect-line", "ValueError: wrong value",
                default=False,
            )
            self.assertEqual(result, expected)

    def test_check_failure_exit_code(self):
        for code, expected in [(1, 0), (2, 1), (0, 1)]:
            result = self.check_pair(
                f"print('wrong value'); raise SystemExit({code})", "pass", "--expect-exit", "1"
            )
            self.assertEqual(result, expected)

    def test_invalid_expectations(self):
        for opts in [[], ["--expect-line", "  "], ["--expect-line", "foo\nbar"],
                     ["--expect-exit", "1"], ["--expect", "err", "--expect-exit", "0"],
                     ["--expect", "err", "--expect-line", "error"]]:
            with self.subTest(opts=opts), self.assertRaises(SystemExit) as err:
                self.check_pair("raise ValueError('err')", "pass", *opts, default=False)
            self.assertEqual(err.exception.code, 2)
