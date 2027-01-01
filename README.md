# Regression runs

A passing test tells you very little if it also passed before the fix. This runner executes the same command in two working directories. It checks the failure message on the old version, then checks the exit code on the patched version.

## Try a local change

From a project with a committed fix and a regression test, put a copy of the new test into the old tree. For example, with this repository next to the project:

```sh
git worktree add --detach ../before HEAD^
cp tests/test_diff.py ../before/tests/test_diff.py
python ../regression-runs/verify.py --expect 'missing 1 required positional argument' \
   ../before . -- python -m unittest discover -s tests -p test_diff.py
```

Use a clean working directory for the patched version. If the old tree has no tests directory, create it first. The runner leaves both directories in place. It uses only the Python standard library. Each command inherits your environment and has a 120-second timeout by default. Only run projects you trust.

| Exit | Meaning |
| --- | --- |
| 0 | The baseline failed with the requested text and the patch passed. |
| 1 | The failure was absent, had another cause, or the patch still failed. |
| 2 | Bad input, execution error or timeout. |

## Public examples

[Run logs](../../actions/workflows/regressions.yml) include both outputs. The workflow checks out each pinned patch and restores only the changed implementation files from its parent in the baseline copy. Both copies run the same tests, with the same dependencies. These are focused checks. They do not exercise every part of the upstream projects.

To test the runner itself, use `python -m unittest test_verify`.
