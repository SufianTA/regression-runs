"""Run one regression command against two independent working directories."""

import argparse
from pathlib import Path
import subprocess
import sys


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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    expected = parser.add_mutually_exclusive_group(required=True)
    expected.add_argument("--expect", help="a literal fragment of the original failure")
    expected.add_argument(
        "--expect-line", action="append", default=[],
        help="require a complete line on the original run, repeat for multiple lines",
    )
    parser.add_argument(
        "--reject-before-line", action="append", default=[],
        help="stop before running the patch if the baseline prints this complete line",
    )
    parser.add_argument("--expect-exit", type=int, help="specific positive exit status for the original run")
    parser.add_argument(
        "--require-line", action="append", default=[],
        help="require a complete line on the patched run, repeat to check multiple lines",
    )
    parser.add_argument(
        "--reject-line", action="append", default=[],
        help="fail if the patch prints this complete line, repeat for multiple lines",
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
    print("Reproduced on the baseline. Passed on the patch.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
