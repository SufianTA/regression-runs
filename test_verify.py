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

    def test_reject_other_failures_needs_a_report(self):
        with self.assertRaises(SystemExit) as error:
            self.check_pair("raise ValueError('wrong value')", "pass", "--reject-other-failures")
        self.assertEqual(error.exception.code, 2)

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

    def test_repeated_identical_expectations_are_allowed(self):
        self.assertEqual(self.check_pair(
            "raise ValueError('wrong value')", "pass", "--expect", "wrong value",
            "--expect-exit", "1", "--expect-exit=1",
        ), 0)

    def test_invalid_expectations(self):
        for opts in [[], ["--expect-line", "  "], ["--expect-line", "foo\nbar"],
                     ["--expect-exit", "1"], ["--expect", "err", "--expect-exit", "0"],
                     ["--expect", "err", "--expect-line", "error"]]:
            with self.subTest(opts=opts), self.assertRaises(SystemExit) as err:
                self.check_pair("raise ValueError('err')", "pass", *opts, default=False)
            self.assertEqual(err.exception.code, 2)

    def test_invalid_baseline_never_runs_the_patch(self):
        for old, flags in [
            ("print('wrong value')", []),
            ("raise ValueError('unrelated')", []),
            ("raise ValueError('wrong value')", ["--expect-exit", "2"]),
            ("raise ValueError('wrong value')", ["--expect-line", "wrong value"]),
        ]:
            with self.subTest(old=old, flags=flags), TemporaryDirectory() as tmp:
                marker = Path(tmp) / "started"
                new = f"from pathlib import Path; Path({str(marker)!r}).touch()"
                if "--expect-line" not in flags:
                    flags = ["--expect", "wrong value", *flags]
                self.assertEqual(self.check_pair(old, new, *flags, default=False), 1)
                self.assertFalse(marker.exists())

    def test_reject_diagnostic_even_if_patch_exits_zero(self):
        old = "print('wrong value'); raise SystemExit(1)"
        for line, expected in [(" SKIPPED ", 1), ("wrong value", 1), ("not SKIPPED", 0), ("ok", 0)]:
            with self.subTest(line=line):
                result = self.check_pair(
                    old, f"print('OK'); print({line!r})",
                    "--require-line", "OK", "--reject-line", "wrong value", "--reject-line", "SKIPPED",
                )
                self.assertEqual(result, expected)

    def test_reject_line_without_required_output(self):
        old = "raise ValueError('wrong value')"
        self.assertEqual(self.check_pair(old, "pass", "--reject-line", "skipped"), 0)
        self.assertEqual(self.check_pair(old, "print('skipped')", "--reject-line", "skipped"), 1)

    def test_invalid_patch_conditions(self):
        for flags in [["--reject-line", " "], ["--reject-line", "a\nb"],
                      ["--reject-line", " skipped ", "--require-line", "skipped"]]:
            with self.subTest(flags=flags), self.assertRaises(SystemExit) as err:
                self.check_pair("raise ValueError('wrong value')", "pass", *flags)
            self.assertEqual(err.exception.code, 2)

    def test_reject_contaminated_baseline_before_patch(self):
        with TemporaryDirectory() as tmp:
            marker = Path(tmp) / "ran"
            result = self.check_pair(
                "print('  fixture unavailable  '); raise ValueError('wrong value')",
                f"from pathlib import Path; Path({str(marker)!r}).touch()",
                "--expect-exit", "1", "--reject-before-line", "other error",
                "--reject-before-line", "fixture unavailable",
            )
            self.assertEqual(result, 1)
            self.assertFalse(marker.exists())

    def test_before_rejection_is_exact_and_scoped(self):
        result = self.check_pair(
            "print('error 10'); print('wrong value'); raise SystemExit(1)",
            "print('error 1')",
            "--expect-line", "wrong value", "--reject-before-line", "error 1",
            "--require-line", "error 1", default=False,
        )
        self.assertEqual(result, 0)

    def test_invalid_baseline_rejections(self):
        for line in [" ", "two\nlines", " wrong value "]:
            with self.subTest(line=line), self.assertRaises(SystemExit) as err:
                self.check_pair(
                    "pass", "pass", "--expect-line", "wrong value",
                    "--reject-before-line", line, default=False,
                )
            self.assertEqual(err.exception.code, 2)


class JUnitTest(unittest.TestCase):
    failure = '<testcase classname="Grid" name="loss"><failure/></testcase>'
    passed = '<testcase classname="Grid" name="loss"/>'

    def run_reports(self, before, after, *, stale=False, filename="out.xml", diagnostic=None, extra=()):
        with TemporaryDirectory() as tmp:
            dirs = [Path(tmp) / side for side in ("old", "new")]
            for directory, report in zip(dirs, (before, after)):
                directory.mkdir()
                script = "from pathlib import Path\nPath('ran').touch()\n"
                if report:
                    script += f"Path('out.xml').write_text({report!r})\n"
                if directory == dirs[0]:
                    script += "raise ValueError('wrong value')\n"
                (directory / "check.py").write_text(script)
            if stale:
                (dirs[1] / "out.xml").write_text(self.passed)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                options = [] if diagnostic is None else ["--junit-failure", diagnostic]
                result = main([*options, *extra, "--expect", "wrong value", "--junit-case", filename, "Grid", "loss",
                               *map(str, dirs), "--", sys.executable, "check.py"])
            return result, (dirs[1] / "ran").exists()

    control = '<testcase classname="Grid" name="balance"/>'
    select = ("--junit-control", "out.xml", "Grid", "balance")

    def test_control_shares_a_report_but_not_the_failure_message(self):
        before = self.failure.replace("<failure/>", "<failure>wrong value</failure>")
        self.assertEqual(self.run_reports(
            f"<testsuite>{before}{self.control}</testsuite>",
            f"<testsuite>{self.passed}{self.control}</testsuite>",
            diagnostic="wrong value", extra=self.select,
        ), (0, True))

    def test_bad_control_on_the_baseline_stops_before_the_patch(self):
        for marker in ("failure", "skipped", "error", "rerunFailure"):
            with self.subTest(marker=marker):
                case = self.control.replace("/>", f"><{marker}/></testcase>")
                self.assertEqual(self.run_reports(
                    f"<testsuite>{self.failure}{case}</testsuite>",
                    f"<testsuite>{self.passed}{self.control}</testsuite>", extra=self.select,
                ), (1, False))

    def test_control_must_run_once_on_the_patch(self):
        for case in ("", self.control * 2, self.control.replace("/>", ' result="skipped"/>')):
            with self.subTest(case=case):
                self.assertEqual(self.run_reports(
                    f"<testsuite>{self.failure}{self.control}</testsuite>",
                    f"<testsuite>{self.passed}{case}</testsuite>", extra=self.select,
                ), (1, True))

    def test_multiple_controls(self):
        other = self.control.replace("balance", "frequency")
        self.assertEqual(self.run_reports(
            f"<testsuite>{self.failure}{self.control}{other}</testsuite>",
            f"<testsuite>{self.passed}{self.control}</testsuite>",
            extra=(*self.select, "--junit-control", "out.xml", "Grid", "frequency"),
        ), (1, True))

    def test_control_cannot_also_be_a_regression(self):
        with self.assertRaises(SystemExit) as err:
            self.run_reports(self.failure, self.passed, extra=(
                "--junit-control", "./out.xml", "Grid", "loss",
            ))
        self.assertEqual(err.exception.code, 2)

    def test_conflicting_baseline_conditions(self):
        baseline = self.failure.replace("<failure/>", "<failure>wrong value</failure>")
        for flags in [
            ["--expect=missing bus"],
            ["--expect-exit", "2", "--expect-exit=1"],
            ["--junit-failure", "wrong voltage", "--junit-failure", "wrong value"],
        ]:
            with self.subTest(flags=flags):
                with self.assertRaises(SystemExit) as err:
                    self.run_reports(baseline, self.passed, extra=flags)
                self.assertEqual(err.exception.code, 2)

    def test_independent_failure_messages(self):
        loss = self.failure.replace("<failure/>", '<failure message="lost 4"/>')
        voltage = self.failure.replace("loss", "voltage").replace("<failure/>", "<failure>low 3</failure>")
        old = f"<testsuite>{loss}{voltage}</testsuite>"
        new = f'<testsuite>{self.passed}{self.passed.replace("loss", "voltage")}</testsuite>'
        for first, second, expected in [
            ("lost 4", "low 3", (0, True)),
            ("low 3", "lost 4", (1, False)),
            ("lost 4", "lost 4", (1, False)),
        ]:
            with self.subTest(first=first, second=second):
                args = ["--junit-case-failure", "out.xml", "Grid", "loss", first,
                        "--junit-case-failure", "out.xml", "Grid", "voltage", second]
                self.assertEqual(self.run_reports(old, new, extra=args), expected)

    def test_case_failure_selects_patch_case_too(self):
        old = self.failure.replace("<failure/>", "<failure>low 3</failure>")
        extra = ["--junit-case-failure", "out.xml", "Grid", "voltage", "low 3"]
        both = f'<testsuite>{self.failure}{old.replace("loss", "voltage")}</testsuite>'
        self.assertEqual(self.run_reports(both, self.passed, extra=extra), (1, True))

    def test_invalid_case_diagnostics(self):
        flag = ["--junit-case-failure", "out.xml", "Grid", "loss"]
        for args in (flag + [" "], flag + ["a"] + flag + ["b"], flag + ["a", "--junit-failure", "b"]):
            with self.subTest(args=args), self.assertRaises(SystemExit) as err:
                self.run_reports(self.failure, self.passed, extra=args)
            self.assertEqual(err.exception.code, 2)

    def test_each_selected_case_must_reproduce(self):
        extra = ["--junit-case", "out.xml", "Grid", "voltage"]
        for other in ("", self.passed.replace("loss", "voltage")):
            with self.subTest(other=other):
                before = f"<testsuite>{other}{self.failure}</testsuite>"
                self.assertEqual(self.run_reports(before, self.passed, extra=extra), (1, False))

    def test_each_selected_case_must_pass(self):
        extra = ["--junit-case", "out.xml", "Grid", "voltage"]
        other = self.failure.replace("loss", "voltage")
        before = f"<testsuite>{other}{self.failure}</testsuite>"
        for result in ("", other.replace("failure", "skipped"), other.replace("failure", "flakyError")):
            with self.subTest(result=result):
                after = f"<testsuite>{result}{self.passed}</testsuite>"
                self.assertEqual(self.run_reports(before, after, extra=extra), (1, True))
        after = f'<testsuite>{self.passed.replace("loss", "voltage")}{self.passed}</testsuite>'
        self.assertEqual(self.run_reports(before, after, extra=extra), (0, True))

    def test_failure_text_applies_to_each_case(self):
        extra = ["--junit-case", "out.xml", "Grid", "voltage"]
        other = self.failure.replace("loss", "voltage")
        loss = self.failure.replace("<failure/>", "<failure>wrong value</failure>")
        before = f"<testsuite>{other}{loss}</testsuite>"
        self.assertEqual(self.run_reports(before, self.passed, diagnostic="wrong value", extra=extra),
                         (1, False))

    def test_missing_first_report_stops_before_patch(self):
        extra = ["--junit-case", "missing.xml", "Grid", "voltage"]
        self.assertEqual(self.run_reports(self.failure, self.passed, extra=extra), (1, False))

    def test_invalid_first_path_is_not_shadowed(self):
        extra = ["--junit-case", "../other.xml", "Grid", "voltage"]
        with self.assertRaises(SystemExit) as err:
            self.run_reports(self.failure, self.passed, extra=extra)
        self.assertEqual(err.exception.code, 2)

    def test_other_failures_are_opt_in(self):
        for fault in ('<testcase name="other"><failure/></testcase>',
                      '<testcase name="other"><error/></testcase>',
                      '<testcase name="other" status="FAILED"/>'):
            with self.subTest(fault=fault):
                old = f'<testsuite xmlns="urn:example">{self.failure}{fault}</testsuite>'
                self.assertEqual(self.run_reports(old, self.passed), (0, True))
                self.assertEqual(self.run_reports(
                    old, self.passed, extra=("--reject-other-failures",),
                ), (1, False))

    def test_other_patch_error_even_if_command_returns_zero(self):
        new = f'<testsuite>{self.passed}<testcase name="setup"><error/></testcase></testsuite>'
        self.assertEqual(self.run_reports(
            self.failure, new, extra=("--reject-other-failures",),
        ), (1, True))

    def test_allow_selected_failures_and_unrelated_skips(self):
        suite = '<testsuite>{}<testcase name="optional"><skipped/></testcase></testsuite>'
        self.assertEqual(self.run_reports(
            suite.format(self.failure + self.failure.replace("loss", "flow")),
            suite.format(self.passed + self.passed.replace("loss", "flow")),
            extra=("--reject-other-failures", "--junit-case", "out.xml", "Grid", "flow"),
        ), (0, True))

    def test_same_case_fails_then_passes(self):
        old = f'<testsuites><testsuite>{self.failure}</testsuite></testsuites>'
        new = f'<testsuite xmlns="urn:example">{self.passed}</testsuite>'
        self.assertEqual(self.run_reports(old, new), (0, True))

    def test_baseline_must_fail_in_the_requested_case(self):
        for cases in (self.passed, self.failure.replace("failure", "error"),
                      self.failure.replace("loss", "losses"), self.failure * 2):
            with self.subTest(cases=cases):
                self.assertEqual(self.run_reports(f"<testsuite>{cases}</testsuite>", ""), (1, False))

    def test_zero_exit_does_not_prove_the_case_passed(self):
        for cases in ("", self.failure, self.passed.replace("Grid", "Other"),
                      self.failure.replace("failure", "skipped"), self.passed * 2,
                      self.passed.replace("/>", ' status="notrun"/>')):
            with self.subTest(cases=cases):
                self.assertEqual(self.run_reports(self.failure, f"<testsuite>{cases}</testsuite>"), (1, True))

    def test_explicit_nonpassing_outcome_with_no_child_elements(self):
        for attrs in ('status="FAILED"', 'result="error"', 'status="run" result="skipped"',
                      'status="pending"', 'result="suppressed"', 'status=" ignored "'):
            with self.subTest(attrs=attrs):
                case = self.passed.replace("/>", f" {attrs}/>")
                self.assertEqual(self.run_reports(self.failure, case), (1, True))

    def test_skip_attribute_invalidates_a_baseline_failure(self):
        skipped = self.failure.replace('name="loss"', 'name="loss" result="skipped"')
        self.assertEqual(self.run_reports(skipped, self.passed), (1, False))

    def test_completed_and_failed_status_with_matching_elements(self):
        baseline = self.failure.replace('name="loss"', 'name="loss" status="failed"')
        other = '<testcase classname="Grid" name="other" status="failed"/>'
        for attrs in ('status="run" result="completed"', 'status="passed"'):
            with self.subTest(attrs=attrs):
                case = self.passed.replace("/>", f" {attrs}/>")
                self.assertEqual(self.run_reports(baseline, f"<testsuite>{other}{case}</testsuite>"),
                                 (0, True))

    def test_passing_on_retry_is_not_a_clean_pass(self):
        for tag in ("flakyFailure", "flakyError", "rerunFailure", "rerunError"):
            with self.subTest(tag=tag):
                case = self.passed.replace("/>", f"><{tag}/></testcase>")
                report = f'<testsuite xmlns="urn:example">{case}</testsuite>'
                self.assertEqual(self.run_reports(self.failure, report), (1, True))

    def test_retry_in_another_case_is_unrelated(self):
        other = '<testcase classname="Grid" name="other"><flakyFailure/></testcase>'
        report = f'<testsuite>{other}{self.passed}</testsuite>'
        self.assertEqual(self.run_reports(self.failure, report), (0, True))

    def test_other_failure_cannot_supply_the_diagnostic(self):
        baseline = ('<testsuite><testcase classname="Grid" name="setup">'
                    '<failure>wrong value</failure></testcase>'
                    '<testcase classname="Grid" name="loss">'
                    '<failure message="unrelated fault"/></testcase></testsuite>')
        self.assertEqual(self.run_reports(baseline, self.passed, diagnostic="wrong value"), (1, False))

    def test_accept_diagnostic_from_message_or_traceback(self):
        for detail in ['<failure message="wrong value: 8"/>',
                       '<failure>AssertionError: wrong value</failure>',
                       '<failure><trace>wrong value</trace></failure>']:
            with self.subTest(detail=detail):
                baseline = self.failure.replace("<failure/>", detail)
                self.assertEqual(self.run_reports(baseline, self.passed, diagnostic="wrong value"),
                                 (0, True))

    def test_case_stdout_cannot_supply_the_failure(self):
        baseline = self.failure.replace("<failure/>", "<failure/><system-out>wrong value</system-out>")
        self.assertEqual(self.run_reports(baseline, self.passed, diagnostic="wrong value"), (1, False))

    def test_invalid_failure_requirement(self):
        with self.assertRaises(SystemExit) as err:
            self.run_reports(self.failure, self.passed, diagnostic="  ")
        self.assertEqual(err.exception.code, 2)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
            main(["--expect", "error", "--junit-failure", "error", ".", "..", "--", "never"])
        self.assertEqual(err.exception.code, 2)

    def test_report_must_be_present_and_parseable(self):
        for report in ("", "<testsuite>"):
            with self.subTest(report=report):
                self.assertEqual(self.run_reports(report, self.passed), (1, False))
                self.assertEqual(self.run_reports(self.failure, report), (1, True))

    def test_old_patch_report_is_never_reused(self):
        self.assertEqual(self.run_reports(self.failure, "", stale=True), (1, False))

    def test_disallow_shared_or_external_report_path(self):
        for name in ("../out.xml", str(Path.cwd() / "out.xml"), "."):
            with self.subTest(name=name), self.assertRaises(SystemExit) as err:
                self.run_reports("", "", filename=name)
            self.assertEqual(err.exception.code, 2)

    def test_old_results_linked_during_command_are_not_fresh_evidence(self):
        for side, folder in (("old", False), ("new", False), ("new", True)):
            with self.subTest(side=side, folder=folder), TemporaryDirectory() as tmp:
                root = Path(tmp)
                old, new = root / "old", root / "new"
                stale = root / "previous"
                stale.mkdir()
                (stale / "out.xml").write_text(self.failure if side == "old" else self.passed)
                try:
                    (root / "probe").symlink_to(stale, target_is_directory=True)
                except OSError as exc:
                    self.skipTest(f"symlinks not available: {exc}")
                for directory, report in ((old, self.failure), (new, self.passed)):
                    directory.mkdir()
                    script = "from pathlib import Path\nPath('ran').touch()\n"
                    if directory.name != side:
                        script += f"Path('reports').mkdir()\nPath('reports/out.xml').write_text({report!r})\n"
                    elif folder:
                        script += "Path('reports').symlink_to('../previous', target_is_directory=True)\n"
                    else:
                        script += "Path('reports').mkdir()\nPath('reports/out.xml').symlink_to('../../previous/out.xml')\n"
                    if directory == old:
                        script += "raise ValueError('wrong value')\n"
                    (directory / "check.py").write_text(script)
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                    result = main(["--expect", "wrong value", "--junit-case", "reports/out.xml", "Grid", "loss",
                                   str(old), str(new), "--", sys.executable, "check.py"])
                self.assertEqual(result, 1)
                self.assertIn("working directory", err.getvalue())
                self.assertEqual((new / "ran").exists(), side == "new")

    def test_baseline_cannot_supply_the_patch_report(self):
        with TemporaryDirectory() as tmp:
            before, after = Path(tmp) / "old", Path(tmp) / "new"
            before.mkdir()
            after.mkdir()
            script = ("from pathlib import Path; "
                      f"Path('out.xml').write_text({self.failure!r}); "
                      f"Path('../new/out.xml').write_text({self.passed!r}); "
                      "raise ValueError('wrong value')")
            (before / "check.py").write_text(script)
            (after / "check.py").write_text("from pathlib import Path; Path('ran').touch()")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                result = main(["--expect", "wrong value", "--junit-case", "out.xml", "Grid", "loss",
                               str(before), str(after), "--", sys.executable, "check.py"])
            self.assertEqual(result, 1)
            self.assertFalse((after / "ran").exists())
