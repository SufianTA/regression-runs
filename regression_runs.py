"""Run one regression command against two independent working directories."""

import argparse
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree


def run(directory, command, timeout):
    print(f"\n[{directory}] {command!r}", flush=True)
    result = subprocess.run(
        command, cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, errors="replace", timeout=timeout, check=False,
    )
    print(result.stdout, end="", flush=True)
    return result


def matches_lines(output, lines, side, rejected=()):
    if not lines and not rejected:
        return True
    actual = {line.strip() for line in output.splitlines()}
    for line in lines:
        if line.strip() not in actual:
            print(f"Missing evidence on the {side}: {line!r}", file=sys.stderr)
            return False
    for line in rejected:
        if line.strip() in actual:
            print(f"Unexpected output on the {side}: {line!r}", file=sys.stderr)
            return False
    return True


FAILED_STATES = {"failed", "failure", "error", "aborted", "cancelled", "canceled"}


def case_states(node):
    return {node.get(key, "").strip().lower() for key in ("status", "result")}


def check_reports(directory, cases, side, diagnostic=None, *, per_case=None, controls=(),
                  reject_other_failures=False):
    """Read each JUnit file once, even when several tests share a report."""
    reports = {}
    for filename, classname, name in cases:
        reports.setdefault(Path(filename), {}).setdefault((classname, name), [])

    for filename, selected in reports.items():
        try:
            # A build can replace a missing report or output directory with
            # a link to a previous run after the initial path check.
            target = (directory / filename).resolve(strict=True)
            if not target.is_relative_to(directory.resolve()):
                print(f"The {side} JUnit report must stay inside the working directory: {filename}",
                      file=sys.stderr)
                return False
            report = ElementTree.parse(target)
        except (OSError, RuntimeError, ElementTree.ParseError, LookupError, ValueError) as exc:
            print(f"Cannot read {side} JUnit report {filename}: {exc}", file=sys.stderr)
            return False
        for node in report.iter():
            if node.tag.rsplit("}", 1)[-1] == "testcase":
                key = (node.get("classname"), node.get("name"))
                if key in selected:
                    selected[key].append(node)
                elif reject_other_failures:
                    outcomes = {child.tag.rsplit("}", 1)[-1] for child in node}
                    if outcomes & {"failure", "error"} or case_states(node) & FAILED_STATES:
                        print(f"Unexpected {side} failure in {filename}: {key[0]}::{key[1]}",
                              file=sys.stderr)
                        return False
        for (classname, name), matches in selected.items():
            key = (filename, classname, name)
            control = key in controls
            message = None if control else (per_case or {}).get(key, diagnostic)
            if not check_case(matches, classname, name, side, message, control=control):
                return False
    return True


def check_case(matches, classname, name, side, diagnostic, *, control=False):
    if len(matches) != 1:
        print(f"Found {len(matches)} results for {classname}::{name} on the {side}, expected one.",
              file=sys.stderr)
        return False
    # Some reporters put the outcome on the testcase instead of adding a child.
    states = case_states(matches[0])
    if states & {"notrun", "disabled", "skipped", "suppressed", "ignored", "pending"}:
        print(f"{classname}::{name} did not run on the {side}.", file=sys.stderr)
        return False
    outcomes = {child.tag.rsplit("}", 1)[-1] for child in matches[0]}
    # A Surefire retry can leave a successful exit code and a failed first attempt.
    require_pass = control or side == "patch"
    if require_pass:
        failed = states & FAILED_STATES
        if failed:
            print(f"Unexpected {side} result for {classname}::{name}: {min(failed)}", file=sys.stderr)
            return False
        retries = outcomes & {"flakyFailure", "flakyError", "rerunFailure", "rerunError"}
        if retries:
            print(f"{classname}::{name} needed a retry on the {side}.", file=sys.stderr)
            return False
    outcomes &= {"failure", "skipped", "error"}
    expected = set() if require_pass else {"failure"}
    if outcomes != expected:
        status = ", ".join(sorted(outcomes)) or "pass"
        print(f"Unexpected {side} result for {classname}::{name}: {status}", file=sys.stderr)
        return False
    if diagnostic is not None:
        failures = (node for node in matches[0] if node.tag.rsplit("}", 1)[-1] == "failure")
        if not any(diagnostic in node.get("message", "") or diagnostic in "".join(node.itertext())
                   for node in failures):
            print(f"Missing failure text for {classname}::{name}: {diagnostic!r}", file=sys.stderr)
            return False
    return True


class BaselineCondition(argparse.Action):
    """Keep a wrapper's expectation from silently replacing a different one."""

    def __call__(self, parser, namespace, values, option_string=None):
        previous = getattr(namespace, self.dest)
        if previous is not None and previous != values:
            raise argparse.ArgumentError(self, "conflicting baseline conditions")
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    expected = parser.add_mutually_exclusive_group(required=True)
    expected.add_argument("--expect", action=BaselineCondition, help="a literal fragment of the original failure")
    expected.add_argument(
        "--expect-line", action="append", default=[],
        help="require a complete line on the original run, repeat for multiple lines",
    )
    parser.add_argument(
        "--reject-before-line", action="append", default=[],
        help="stop before running the patch if the baseline prints this complete line",
    )
    parser.add_argument("--expect-exit", action=BaselineCondition, type=int,
                        help="specific positive exit status for the original run")
    parser.add_argument(
        "--require-line", action="append", default=[],
        help="require a complete line on the patched run, repeat to check multiple lines",
    )
    parser.add_argument(
        "--reject-line", action="append", default=[],
        help="fail if the patch prints this complete line, repeat for multiple lines",
    )
    parser.add_argument(
        "--junit-case", action="append", default=[], nargs=3, metavar=("FILE", "CLASS", "NAME"),
        help="require a fresh JUnit report where the case fails and then passes, repeat for more cases",
    )
    parser.add_argument(
        "--junit-control", action="append", default=[], nargs=3, metavar=("FILE", "CLASS", "NAME"),
        help="require this JUnit case to pass on both revisions, repeat for more controls",
    )
    parser.add_argument("--junit-failure", action=BaselineCondition, metavar="TEXT",
                        help="require this text in every selected baseline case's failure message or body")
    parser.add_argument(
        "--junit-case-failure", action="append", default=[], nargs=4,
        metavar=("FILE", "CLASS", "NAME", "TEXT"),
        help="select a JUnit case and require its own baseline failure text, repeat per case",
    )
    parser.add_argument(
        "--reject-other-failures", action="store_true",
        help="reject failures and errors in unselected testcases in the supplied JUnit reports",
    )
    parser.add_argument("--timeout", default=120, type=int, help="seconds per run")
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if not args.command or args.timeout <= 0:
        parser.error("provide a command and a positive timeout")
    if args.expect is not None and not args.expect.strip():
        parser.error("the expected failure fragment cannot be blank")
    if args.expect_exit is not None and args.expect_exit <= 0:
        parser.error("expected failure exit status must be positive")
    for line in args.expect_line + args.reject_before_line + args.require_line + args.reject_line:
        if not line.strip() or len(line.splitlines()) != 1:
            parser.error("each output condition must be a single nonblank line")
    if set(map(str.strip, args.expect_line)).intersection(map(str.strip, args.reject_before_line)):
        parser.error("a baseline line cannot be both expected and rejected")
    if set(map(str.strip, args.require_line)).intersection(map(str.strip, args.reject_line)):
        parser.error("a patch line cannot be both required and rejected")
    if not args.before.is_dir() or not args.after.is_dir():
        parser.error("both working directories must exist")
    if args.before.samefile(args.after):
        parser.error("use two distinct directories")
    per_case = {}
    for filename, classname, name, message in args.junit_case_failure:
        key = (Path(filename), classname, name)
        if not message.strip():
            parser.error("--junit-case-failure requires nonblank failure text")
        if key in per_case:
            parser.error(f"duplicate failure condition for {classname}::{name} in {filename}")
        per_case[key] = message
        args.junit_case.append((filename, classname, name))
    if args.junit_failure is not None:
        if per_case:
            parser.error("choose either --junit-failure or --junit-case-failure")
        if not args.junit_case or not args.junit_failure.strip():
            parser.error("--junit-failure requires --junit-case and nonblank failure text")
    controls = {(Path(path), cls, name) for path, cls, name in args.junit_control}
    for filename, classname, name in args.junit_case:
        if (Path(filename), classname, name) in controls:
            parser.error(f"{classname}::{name} cannot be both a control and a failing case")
    cases = args.junit_case + args.junit_control
    if args.reject_other_failures and not cases:
        parser.error("--reject-other-failures requires at least one JUnit case or control")
    for filename, classname, name in cases:
        report = Path(filename)
        if report.is_absolute() or report.drive or ".." in report.parts or not report.name:
            parser.error("JUnit report must be relative to each working directory")
        if not classname.strip() or not name.strip():
            parser.error("provide a nonblank JUnit classname and test name")
        for directory in (args.before, args.after):
            target = directory / report
            try:
                local = target.resolve().is_relative_to(directory.resolve())
            except (OSError, RuntimeError, ValueError) as exc:
                parser.error(f"invalid JUnit report location: {exc}")
            if not local:
                parser.error("JUnit report must stay inside the working directory")
            if target.exists() or target.is_symlink():
                print(f"Refusing to reuse an existing JUnit report: {target}", file=sys.stderr)
                return 1
    try:
        before = run(args.before, args.command, args.timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.expect_exit is not None and before.returncode != args.expect_exit:
        print(f"Expected baseline exit {args.expect_exit}, got {before.returncode}.", file=sys.stderr)
        return 1
    if before.returncode <= 0 or (args.expect is not None and args.expect not in before.stdout):
        print("The baseline did not reproduce the expected failure.", file=sys.stderr)
        return 1
    if not matches_lines(before.stdout, args.expect_line, "baseline", args.reject_before_line):
        return 1
    if not check_reports(args.before, cases, "baseline", args.junit_failure,
                         per_case=per_case, controls=controls,
                         reject_other_failures=args.reject_other_failures):
        return 1
    for filename, _, _ in cases:
        target = args.after / filename
        if target.exists() or target.is_symlink():
            print("Patch report already exists before the patch run.", file=sys.stderr)
            return 1
    try:
        after = run(args.after, args.command, args.timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(exc, file=sys.stderr)
        return 2
    if after.returncode:
        print("The command still fails on the patch.", file=sys.stderr)
        return 1
    if not matches_lines(after.stdout, args.require_line, "patch", args.reject_line):
        return 1
    if not check_reports(args.after, cases, "patch",
                         reject_other_failures=args.reject_other_failures):
        return 1
    print("Reproduced on the baseline. Passed on the patch.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
