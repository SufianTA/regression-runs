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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", required=True, help="a literal fragment of the original failure")
    parser.add_argument(
        "--require-line", action="append", default=[],
        help="require a complete line on the patched run, repeat to check multiple lines",
    )
    parser.add_argument("--timeout", default=120, type=int, help="seconds per run")
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if not args.command or not args.expect.strip() or args.timeout <= 0:
        parser.error("provide a command, a nonblank failure fragment and a positive timeout")
    if any(not line.strip() or len(line.splitlines()) != 1 for line in args.require_line):
        parser.error("each required line must be a single nonblank line")
    if not args.before.is_dir() or not args.after.is_dir():
        parser.error("both working directories must exist")
    if args.before.samefile(args.after):
        parser.error("use two distinct directories")
    try:
        before = run(args.before, args.command, args.timeout)
        after = run(args.after, args.command, args.timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(exc, file=sys.stderr)
        return 2
    if before.returncode <= 0 or args.expect not in before.stdout:
        print("The baseline did not reproduce the expected failure.", file=sys.stderr)
        return 1
    if after.returncode:
        print("The command still fails on the patch.", file=sys.stderr)
        return 1
    if args.require_line:
        actual = {line.strip() for line in after.stdout.splitlines()}
        for line in args.require_line:
            if line.strip() not in actual:
                print(f"Missing evidence on the patch: {line!r}", file=sys.stderr)
                return 1
    print("Reproduced on the baseline. Passed on the patch.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
