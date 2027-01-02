# Regression runs

A test that passes on both sides of a patch can hide a bug. Run the same command in two worktrees and check three things.

1. The original fails with the specified message and, optionally, the expected exit status.
2. The patch runs only after the original failure is confirmed and must exit successfully.
3. If you specify `--require-line`, the patched output also contains each complete line you asked for. This catches checks that exit zero after skipping the work.

## Try it

The [Python wheel](https://github.com/SufianTA/regression-runs/releases/tag/v0.10.0) requires Python 3.10 or later and has no runtime dependencies. From a checkout you can also use `python verify.py` without installing.

```sh
python -m pip install https://github.com/SufianTA/regression-runs/releases/download/v0.10.0/regression_runs-0.10.0-py3-none-any.whl
```

Try the following in an empty directory.

```sh
mkdir -p before after
echo "raise ValueError('missing bus B9')" > before/check.py
echo "print('1 device checked')" > after/check.py
regression-runs --expect 'missing bus B9' --require-line '1 device checked' \
   before after -- python check.py
```

Change the second script to print `11 devices checked` or only `skipped`. Both commands still exit successfully on the patched side. The runner now fails because the required line is absent.

## Did the same test pass?

A suite can exit zero after skipping the one case that exposed a bug. Use the exact `classname` and `name` from a pytest JUnit report to check that specific case.

```sh
regression-runs --expect 'assert 9 == 10' --expect-exit 1 \
    --junit-case result.xml test_grid test_bus_count \
    before after -- python -m pytest -q test_grid.py --junitxml=result.xml
```

Each checkout must start without `result.xml`. The report path must resolve inside its own checkout both before and after the command runs. If your build links to a shared results directory, configure it to write a fresh local report instead. The runner leaves both reports in place for inspection. Move them before repeating the command or choose another relative filename in both flags.

The original report must contain exactly one matching test with a `failure` element. The patched report must contain that same case once, with no `failure`, `error` or `skipped` element. For example, a selected case with <code>status="failed"</code> or <code>result="skipped"</code> is rejected even if it has no child elements and the command exits zero. A pass on retry can mask an intermittent failure. The selected patched case also fails the check if its XML contains a Surefire retry marker (`flakyFailure`, `flakyError`, `rerunFailure` or `rerunError`). Retries in unrelated cases do not change the selected result. Parameter IDs are part of the name. Missing, ambiguous and unreadable reports fail the check. The text condition still applies to the whole command output.

If two tests fail, the expected message can come from the wrong one. Add `--junit-failure 'assert 9 == 10'` alongside `--junit-case` in the example above to require the literal text in that case’s baseline failure message or body. Output from a different test or a separate `system-out` element cannot satisfy this condition.

## Check more than one regression

A patch can fix one case and skip another. Repeat `--junit-case` to require both to fail on the original code and pass on the patch.

```sh
regression-runs --expect 'FAILED' \
    --junit-case result.xml test_grid test_bus_count \
    --junit-case result.xml test_grid test_branch_count \
    before after -- python -m pytest -q test_grid.py --junitxml=result.xml
```

Each selected case must appear exactly once in its report. Cases can share a file or use separate reports. A missing or passing baseline case stops the run before the patch. A skipped case on the patch fails verification. If you supply `--junit-failure`, its text must occur in every selected baseline failure. When each test has a different expected failure, select it with `--junit-case-failure`.

```sh
regression-runs --expect FAILED \
    --junit-case-failure result.xml test_grid test_bus_count 'assert 9 == 10' \
    --junit-case-failure result.xml test_grid test_branch_count 'assert 5 == 6' \
    before after -- python -m pytest -q test_grid.py --junitxml=result.xml
```

This runs the command once per checkout. If the two messages are swapped, verification stops before running the patch. Each selected test must pass on the patch. You can also add plain `--junit-case` checks for other tests. Use either the global failure text or one per case in a single invocation.

## Keep a passing test in the comparison

Suppose the patch fixes the bus count, but its test command skips the branch count. The command can still exit zero. Use `--junit-control` for a test you expect to pass in both checkouts.

```sh
regression-runs --expect FAILED \
    --junit-case result.xml test_grid test_bus_count \
    --junit-control result.xml test_grid test_branch_count \
    before after -- python -m pytest -q test_grid.py --junitxml=result.xml
```

When a baseline fails both the bus count and an unrelated fixture setup, the bus count alone can still satisfy the comparison. Add `--reject-other-failures` to stop before the patch runs in that situation. It checks unselected testcases in the supplied JUnit files on both sides for failure or error elements and explicit failure states, even when a wrapper exits zero. Unrelated skips and successful retries are allowed. Use a control for a case that must run and pass cleanly.

Each control must appear exactly once and pass without a skip or retry on each side. A failed control on the baseline stops the comparison before the patch runs. Repeat the option for more controls. Failure text applies only to cases expected to fail.

## Distinguish similar failures

The fragment `missing bus B9` also matches `missing bus B90`. For a specific device, match the complete diagnostic and distinguish the expected exit code from an error starting the test.

```sh
regression-runs --expect-line 'ValueError: missing bus B9' --expect-exit 1 \
    --require-line '1 device checked' before after -- python check.py
```

If a wrapper and the command line supply different values for the same `--expect`, `--expect-exit` or `--junit-failure` option, the runner exits with status 2 before running either command. Repeating an identical value is safe.

Use either `--expect` for a substring or `--expect-line` for a full line. Repeat `--expect-line` to require several lines in any order. All line checks ignore surrounding whitespace and preserve case. Status alone cannot identify a failure, so `--expect-exit` always needs a message check.

## Check the baseline environment

A missing fixture can trigger the same error as the bug. If the original run prints both `fixture unavailable` and `ValueError: missing bus B9`, stop before running the patch.

```sh
regression-runs --expect-line 'ValueError: missing bus B9' --expect-exit 1 \
    --reject-before-line 'fixture unavailable' --require-line '1 device checked' \
    before after -- python check.py
```

Repeat `--reject-before-line` for other setup errors. It checks complete lines on the original run only. A match returns 1 and leaves the patch untouched.

## Catch partial runs

Some programs print a success line after skipping one case. Add `--reject-line` to catch that diagnostic even if the exit status is zero and the expected success line is present.

```sh
regression-runs --expect 'missing bus B9' --require-line '1 device checked' \
    --reject-line 'SKIPPED: bus B9' before after -- python check.py
```

The rejection only applies to the patched run. Repeat the option to check for several diagnostics. A line cannot be both required and rejected.

## Check a real patch

If the current commit contains both the fix and the regression test, copy the test into the parent checkout first. Install the project’s test dependencies once and make sure each checkout imports its own source.

```sh
git worktree add --detach ../before HEAD^
mkdir -p ../before/tests
cp tests/test_diff.py ../before/tests/test_diff.py
regression-runs --expect 'missing 1 required positional argument' --require-line OK \
    ../before . -- python -m unittest discover -s tests -p test_diff.py
```

The command inherits your environment and runs directly without a shell. Only run code you trust. Each invocation gets 120 seconds by default. Set `--timeout` to change that limit. The runner leaves both directories in place.

| Exit | Meaning |
| --- | --- |
| 0 | The original failure and the patched result both matched. |
| 1 | The baseline failed for a different reason, the bug did not reproduce, or the patch did not meet the requested checks. |
| 2 | Invalid input, execution error or timeout. |

## Public examples

The links pair each proposed change with a pinned test run. The [combined workflow](https://github.com/SufianTA/regression-runs/actions/runs/53081139038) restores the original implementation alongside the new tests. These are focused checks. The upstream projects run their own CI.

| Project | What to look for | Evidence |
| --- | --- | --- |
| [PhysioNet Build #2959](https://github.com/MIT-LCP/physionet-build/pull/2959) | The [test workflow](.github/workflows/physionet-training.yml) mounts the original template over the updated one. The assertion checks the Training link and its label before a redirect can hide the outdated link. | [One failure with the original template, then 1,412 tests with 57 skips and no failures](https://github.com/SufianTA/regression-runs/actions/runs/53108827873/attempts/2) |
| [Perma #3948](https://github.com/harvard-lil/perma/pull/3948) | Open a pending batch from history, then switch batches before the response arrives. The dialog should keep polling and ignore the first batch’s late response. | [Two failures before, 243 tests passing after (JSDOM)](https://github.com/SufianTA/regression-runs/actions/runs/53250852018) |
| [WFDB #1155](https://github.com/MIT-LCP/wfdb-python/pull/1155) | A trailing CSV delimiter turned description codes into event times and shifted signal channels. Both cases now raise an error. A comma inside quotes still parses. | [Two pandas versions and the offline suite](https://github.com/SufianTA/regression-runs/actions/runs/53244013463) |
| [PhysioNet #251](https://github.com/MIT-LCP/physionet/pull/251) | With repeated CSV headers, check both the first and last field for each name. Two scans missed the first field. The control already grouped repeated matches correctly. | [Both Python versions](https://github.com/SufianTA/regression-runs/actions/runs/53237716539) |
| [PhysioNet #250](https://github.com/MIT-LCP/physionet/pull/250) | Sampling CSV rows reset the caller’s random sequence. The [workflow](.github/workflows/physionet-sampling.yml) checks that both validators fail the same state assertion on the parent and pass it on the patch. | [JUnit comparison and full suite on Python 3.10 and 3.14](https://github.com/SufianTA/regression-runs/actions/runs/53225369577) |
| [MITx StringGrader #378](https://github.com/mitodl/mitx-grading-library/pull/378) | With two alternatives, yesterday passed as yes. Both the student response and the answer key now need a complete match. | [Two failures before, 490 Python tests passing after](https://github.com/SufianTA/regression-runs/actions/runs/53182131755) |
| [Chronos #14 at ec249067](https://github.com/mitdbg/chronos/pull/14/commits/ec249067fea46573a45166552c4e8802b2fe6549) | After the author removed persistent mode, the CLI returned the original bytes for all six inputs, including `1e400`, whitespace and an empty file. The test uses the project's mocked workspace. | [Earlier reproduction](https://github.com/SufianTA/regression-runs/actions/runs/53102839899) and [revised CLI](https://github.com/SufianTA/regression-runs/actions/runs/53182870737) |
| [FasterPFH at 8b58b118](https://github.com/MIT-SPARK/KISS-Matcher/blob/8b58b118e00c7a5a22448741f8d956d638a44ae2/cpp/kiss_matcher/core/kiss_matcher/FasterPFH.cpp#L110-L119) | The same sparse cloud yields no descriptors on a fresh extractor and one after a dense cloud. Resetting the validity flags restores zero. One worker, synthetic points only. | [Reuse test with dense controls](https://github.com/SufianTA/regression-runs/actions/runs/53176520277) |
| [WFDB #1145](https://github.com/MIT-LCP/wfdb-python/pull/1145) | CSV event times must be finite. Both layouts now identify the offending row and field. | [Eight failures before, 37 CSV tests passing on two pandas versions after](https://github.com/SufianTA/regression-runs/actions/runs/53189659492) |
| [WFDB #1143](https://github.com/MIT-LCP/wfdb-python/pull/1143) | Numeric event codes 001 and 002 lost their leading zeros. Test both CSV layouts with and without headers in memory and after a file round trip. | [Four cases, two pandas versions and offline suite](https://github.com/SufianTA/regression-runs/actions/runs/53175239404) |
| [cem #29](https://github.com/IQSS/cem/pull/29) | Grouping absent categories raised the matched count from two to four. With the fix, only grouping the two categories present in the sample increases the count. | [Grouping controls and R package checks](https://github.com/SufianTA/regression-runs/actions/runs/53175613163) |
| [PowerMCP #185](https://github.com/Power-Agent/PowerMCP/pull/185) | After raising demand from 500 to 2,000 kW, allow one iteration. The failed snapshot still exposed voltages. With the fix, reads resume after a converged retry. | [OpenDSS server and project tests](https://github.com/SufianTA/regression-runs/actions/runs/53168593989) |
| [MIMIC #2204](https://github.com/MIT-LCP/mimic-code/issues/2204) | PostgreSQL has 1 and DuckDB has 2. A typo in the shared schema name turned a failing comparison into success with zero tables checked. | [Two empty cases and four controls](https://github.com/SufianTA/regression-runs/actions/runs/53167305385) |
| [Picard #2146](https://github.com/broadinstitute/picard/pull/2146) | Convert a nested option containing `run=1/part=2.txt`. The old translator replaced both equals signs in the path with spaces. | [Java 17, both parser modes](https://github.com/SufianTA/regression-runs/actions/runs/53160796676) |
| [Drake #25510](https://github.com/RobotLocomotion/drake/pull/25510) | Publish a frame to a missing directory. OpenCV returned a closed writer and the simulation continued silently. The first publish now raises a descriptive error. | [Before and after, eight video tests](https://github.com/SufianTA/regression-runs/actions/runs/53153857448) |
| [OptimusKG #222](https://github.com/mims-harvard/OptimusKG/pull/222) | Sync one or both Parquet datasets in the same YAML file. The original writer discarded sibling entries. Both regression tests check what survives on disk. | [Catalog tests and type comparison](https://github.com/SufianTA/regression-runs/actions/runs/53153668330) |
| [TxGNN #32](https://github.com/mims-harvard/TxGNN/pull/32) | Check seeded row order and membership when splitting a table on pandas 1.5.3 and 2.2.3. The old code failed on five paths after DataFrame.append was removed. | [Two-version comparison](https://github.com/SufianTA/regression-runs/actions/runs/53149322540) |
| [PrimeKG #29](https://github.com/mims-harvard/PrimeKG/pull/29) | Resolve dependencies on Ubuntu 22.04. Check the CSV query, XML support and two local readers without downloading a dataset. | [Processing environment](https://github.com/SufianTA/regression-runs/actions/runs/53148741866) |
| [Kimera #21](https://github.com/MIT-SPARK/Kimera/pull/21) | Identify the branch containing the ROS 2 VIO package and compare launch files with the ROS 1 example. | [Manifest and link checks](https://github.com/SufianTA/regression-runs/actions/runs/53148741858) |
| [Dataverse #13075](https://github.com/IQSS/dataverse/pull/13075) | Search for a dataset in Chromium. The result cards lose the data table role while the title link and advanced search still work. | [SearchJT before and after](https://github.com/SufianTA/regression-runs/actions/runs/53146187996) |
| [DAAAM #25](https://github.com/MIT-SPARK/DAAAM/pull/25) | Read a binary COLMAP camera and project an off-axis point. Dropping the first radial coefficient shifts x from 563.75 to 570. | [Three tests and OpenCV projections](https://github.com/SufianTA/regression-runs/actions/runs/53147164366) |
| [GenX #946](https://github.com/GenXProject/GenX.jl/issues/946) | Reuse an output directory after switching from CSV to gzip. The reader returns the old annual sum of 10 even though the new file contains 20. | [Julia reproduction and controls](https://github.com/SufianTA/regression-runs/actions/runs/53146646982) · [Parquet and gzip with CSV fallback](https://github.com/SufianTA/regression-runs/actions/runs/53161855530) |
| [MIT xPRO #4341](https://github.com/mitodl/mitxpro/pull/4341) | Interrupt enrollment after the first database write. Retry the same order with a stub gateway and check for one enrollment and one receipt. | [PostgreSQL regression and 447 ecommerce tests](https://github.com/SufianTA/regression-runs/actions/runs/53139667844) |
| [Kimera-VIO #262](https://github.com/MIT-SPARK/Kimera-VIO/pull/262) | Pass display flags and an output path containing a space after `--`. Compare the exact arguments received by a stand-in executable. | [Launcher test and pinned hook](https://github.com/SufianTA/regression-runs/actions/runs/53133371515) |
| [How2AI #3](https://github.com/MIT-MI/how2ai-course/pull/3) | Open the schedule and projects in each semester. Follow the header links and compare their destinations with that semester’s homepage. | [Jekyll build and navigation checks](https://github.com/SufianTA/regression-runs/actions/runs/53127402083) |
| [ReXrank #27](https://github.com/rajpurkarlab/ReXrank/pull/27) | Interrupt a checkpoint write, then verify that the previous batch is still readable. The tests use synthetic inputs and stubbed inference. | [Four checkpoint tests](https://github.com/SufianTA/regression-runs/actions/runs/53127158944) |
| [Chronos #18](https://github.com/mitdbg/chronos/pull/18) | Two invalid byte sequences resolved to the same SQLite file. A third case checks the explicitly encoded replacement character. | [Workspace CLI tests](https://github.com/SufianTA/regression-runs/actions/runs/53120819836) |
| [LawSkills #24](https://github.com/harvard-lil/lawskills-hub/pull/24) | Delay a trace response, select another conversation, then release the old success or error. | [Two Chromium tests](https://github.com/SufianTA/regression-runs/actions/runs/53120795574) |
| [llm-awq #360](https://github.com/mit-han-lab/llm-awq/pull/360) | Replace a child called 1 in a sequence registered in the order 1, 0. Check the intended layer and its untouched sibling. | [CPU test on PyTorch 2.3.0](https://github.com/SufianTA/regression-runs/actions/runs/53114639866) |
| [Hail #16108](https://github.com/hail-is/hail/pull/16108) | Rounding .9999995 at midnight carries into the next day and preserves the UTC offset. | [Leap day and New Year on two Python versions](https://github.com/SufianTA/regression-runs/actions/runs/53114781252) |
| [PhysioNet #2958](https://github.com/MIT-LCP/physionet-build/pull/2958) | On January 1, a fixture put the first record one day in the future. The date-only run reproduces HTTP 400 and checks the start and end dates. | [Docker suite](https://github.com/SufianTA/regression-runs/actions/runs/53109949475) |
| [xv6 #635](https://github.com/mit-pdos/xv6-riscv/pull/635) | When the child exits early, the runner now saves the output immediately. A final success line and a delayed response still pass. | [Pipe tests and QEMU](https://github.com/SufianTA/regression-runs/actions/runs/53110831594) |
| [Voyages #207](https://github.com/IQSS/voyages/pull/207) | The CSV checker now shows both IDs when 17 differs from 23 and handles an unpaired row. | [Synthetic CSV checks](https://github.com/SufianTA/regression-runs/actions/runs/53110075018) |
| [Cheetah #107](https://github.com/mit-biomimetics/Cheetah-Software/pull/107) | Duplicate fields made a YAML reader interpret the ground plane as stairs. The comparison also loads each obstacle separately. | [Native parser and YAML checks](https://github.com/SufianTA/regression-runs/actions/runs/53109610493) |
| [Arch2 #33](https://github.com/harvard-edge/arch2/pull/33) | When a sentence repeats 5 W on either side of 12 W, the middle edit used to fail. The check covers all three replacements and preserves the original line ending. | [Two failures, pre-commit and repository tests](https://github.com/SufianTA/regression-runs/actions/runs/53108676031) |
| [MITgcm #1079](https://github.com/MITgcm/MITgcm/pull/1079) | The Python package listed `restore_MNC_keys` but did not import it. Both the documented example and wildcard imports now work outside the checkout. | [Two wheel installs](https://github.com/SufianTA/regression-runs/actions/runs/53104015234) |
| [UpSetR #287](https://github.com/hms-dbmi/UpSetR/pull/287) | Factor labels 2, 1 and 0 produce six rows on the parent and three on the patch. The new test checks the exact memberships and rejects fractional counts. Both package checks have the same two vignette warnings. | [R package comparison](https://github.com/SufianTA/regression-runs/actions/runs/53103033689) |
| [Hydra #265](https://github.com/MIT-SPARK/Hydra/pull/265) | Install the evaluation wheel outside the checkout. The original CLI cannot load its commands. The patched CLI reports 2 ms for objects and 1 ms for rooms on a one-frame log. | [Wheel and hooks](https://github.com/SufianTA/regression-runs/actions/runs/53097842273) |
| [PEAR #53](https://github.com/mit-han-lab/pear/pull/53) | When two runs have disjoint sample IDs, the report now distinguishes that case from a missing run. Two failures on the parent, 17 tests passing on the patch. | [CPU tests and hooks](https://github.com/SufianTA/regression-runs/actions/runs/53096769808) |
| [cem #28](https://github.com/IQSS/cem/pull/28) | Four rows split evenly between two groups gave four lengths of one. Six assertions now pass across single and imputed matches. Clean package checks still report the same two Surv errors on both revisions. | [R comparison](https://github.com/SufianTA/regression-runs/actions/runs/53097046488) |
| [LOGos #4](https://github.com/mitdbg/logos/pull/4) | The parser read part of a caller's field name as a template position. Both `request_id` and `request_1` now produce the same IDs as `RequestId`. | [Two parent exceptions, three passing field names](https://github.com/SufianTA/regression-runs/actions/runs/53093117733) |
| [MIT SPARK, Spark-DSG #124](https://github.com/MIT-SPARK/Spark-DSG/pull/124) | A collection saved with IDs 42, 7 and 105 iterated as empty. Traversal now visits all three in order. The same six TorchScript setup errors occur on both readers with torch 2.16.0. | [30 tests with torch 2.8.0 and PyG 2.6.1](https://github.com/SufianTA/regression-runs/actions/runs/53092328481) |
| [OpenDP SmartNoise #656](https://github.com/opendp/smartnoise-sdk/pull/656) | Empty categories shrank a 2 × 10 histogram to 1 × 7. Two QUAIL failures with SciPy 1.18.1 also occur on the parent. [All 132 tests pass with SciPy 1.17.1](https://github.com/SufianTA/regression-runs/actions/runs/53090943100). | [12 MWEM tests and 220 count comparisons](https://github.com/SufianTA/regression-runs/actions/runs/53090653419) |
| [MIT TinyEngine #117](https://github.com/mit-han-lab/tinyengine/pull/117) | Subtracting 1,002 from all three logits made the old kernel return nonfinite log probabilities. The corrected rows normalize and agree. | [6 compiler checks and 5 generated examples](https://github.com/SufianTA/regression-runs/actions/runs/53090719988) |
| [MIT REALM #34](https://github.com/MIT-REALM/neural_clbf/pull/34) | The simulation applied a command of [3, −4] despite per-input limits of [1, 2]. It now holds the bounded command over both steps and leaves the reference intact. | [2 CPU simulation tests and lint](https://github.com/SufianTA/regression-runs/actions/runs/53090569973) |
| [Harvard NLP #141](https://github.com/harvardnlp/annotated-transformer/pull/141) | Five batches at an accumulation interval of two advanced the scheduler five times. Three synchronized updates bring the test weight to −2.25 instead of −0.625. Both revisions have the same four F824 warnings. | [5 PyTorch tests and notebook build](https://github.com/SufianTA/regression-runs/actions/runs/53088952927) |
| [MIT OCW Studio #3435](https://github.com/mitodl/ocw-studio/pull/3435) | Hide nine rows, then a whole page, then search again. The API offsets went from 1, 1, 0 to 10, 19, 0. | [931 tests, type check and lint](https://github.com/SufianTA/regression-runs/actions/runs/53088905731) |
| [MIT xPRO #4338](https://github.com/mitodl/mitxpro/pull/4338) | Three combinations of missing enrollment dates showed “Invalid date”. Each missing field is now omitted independently. | [22 dashboard tests, 694 total](https://github.com/SufianTA/regression-runs/actions/runs/53088939381) |
| [MIT Open Learning handbook #105](https://github.com/mitodl/handbook/pull/105) | Check the six reported links on the parent page and verify that the rebuilt guide points to the current review template. | [Jekyll build and rendered links](https://github.com/SufianTA/regression-runs/actions/runs/53089146528) |
| [Dataverse JS #550](https://github.com/IQSS/dataverse-client-javascript/pull/550) | Read installation or collection downloads. Running the review fixtures first also exposed [a test that assumed exactly seven metadata blocks](https://github.com/SufianTA/regression-runs/actions/runs/53085775019). | [632 unit, 455 integration, 151 functional](https://github.com/SufianTA/regression-runs/actions/runs/53085646853) |
| [Bag Nabit #6](https://github.com/harvard-lil/bag-nabit/pull/6) | A nested file output failed on both copy and hard link. The full suite has the same nine failures and two errors on both revisions. | [5 path tests on Python 3.11–3.13](https://github.com/SufianTA/regression-runs/actions/runs/53085038439) |
| [pandapower #3468](https://github.com/e2nIEE/pandapower/pull/3468) | The IEEE 14- and 118-bus imports lost all 15 shunts. Both patched models converge with the full inventories. | [15 devices checked](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370906993) |
| [HEMCO #387](https://github.com/geoschem/HEMCO/pull/387) | At 3.7°W a 60-minute offset selected UTC−1. An explicit units setting selects UTC+1. | [10 clock cases](https://github.com/SufianTA/regression-runs/actions/runs/53081711369/job/164372758611) |
| [KempnerForge #847](https://github.com/KempnerInstitute/KempnerForge/pull/847) | The resume test looked for batches after the loader began reporting global samples. | [8,277 CPU tests passed](https://github.com/SufianTA/regression-runs/actions/runs/53079689447/job/164366222518) |
| [MITx grading #377](https://github.com/mitodl/mitx-grading-library/pull/377) | A submission of −0.005° fell outside a 0.01° tolerance around zero. | [48 tests](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370906911) |
| [WFDB #1135](https://github.com/MIT-LCP/wfdb-python/pull/1135) | A 64-bit counter reset looked like a forward tick. | [98 tests](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370906910) |
| [Optical Link Budget #3](https://github.com/MIT-STARLab/Optical-Link-Budget/pull/3) | A small receiver collected a fraction of 2 × 10⁻¹⁸ that rounded to zero in the original calculation. | [2 tests](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370906886) |
| [Dataverse #55](https://github.com/IQSS/dataverse-client-python/pull/55) | An HTTP 413 upload rejection looked successful after a metadata refresh. | [7 tests](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370906789) |
| [Palimpzest #306](https://github.com/mitdbg/palimpzest/pull/306) | An Excel row with a decimal price changed an integer join key from `100` to `100.0`. | [Workbook test](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370906838) |
| [MEM1 #19](https://github.com/MIT-MI/MEM1/pull/19) | An evaluation with zero exact matches crashed before it finished reporting. | [3 tests](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370906897) |
| [Data Vault #3](https://github.com/harvard-lil/data-vault/pull/3) | An unused argument stopped the JSONL diff command before it opened either file. | [2 tests](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370906768) |
| [WACZ Exhibitor #66](https://github.com/harvard-lil/wacz-exhibitor/pull/66) | The archive player ignored timestamp zero in messages and accepted partial numbers. | [2 tests](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370907001) |
| [Perma #3947](https://github.com/harvard-lil/perma/pull/3947) | A fixed header could cover the status of a pending or failed capture. | [DOM and template checks](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370906891) |
| [MIT release script #531](https://github.com/mitodl/release-script/pull/531) | A local checkout can now preview release notes without publishing a release. | [3 tests](https://github.com/SufianTA/regression-runs/actions/runs/53081139038/job/164370907020) |
| [Kempner handbook #485](https://github.com/KempnerInstitute/kempner-computing-handbook/pull/485) | A broken storage link now leads to the working data and transfer chapters. | [Book build and link check](https://github.com/SufianTA/regression-runs/actions/runs/53079845650/job/164366728645) |

The [grid audit](check_conversion.py) also compares solved reactive power with the reading expected at the actual bus voltage. The [HEMCO fixture](check_timezones.F90) supplies synthetic inputs to the standalone clock. It does not run a coupled atmospheric model.

Run the CLI’s own tests with `python -m unittest test_verify`.
