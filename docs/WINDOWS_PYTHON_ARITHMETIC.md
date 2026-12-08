# Fixed Windows CPython arithmetic trial

The trial runs four reviewed examples through ASC's exact-arithmetic implementation. A fresh Windows process performs each calculation. Before releasing the process, the supervisor verifies its AppContainer token and Windows Job membership. The same AppContainer profile covers the four sequential examples. This experiment has no input arguments and grants no public, production, or untrusted execution.

From a trusted checkout on Windows x64, use the base installation of CPython 3.14.10 x64 with the standard GIL. Windows must permit a temporary AppContainer profile and a per-profile read/execute grant on a temporary directory. Run the commands from the repository root with the base `python.exe`; a virtual environment fails the staging layout check.

```powershell
python tools/check_runtime.py
python tools/run_windows_python_trial.py
```

For the raw trial dictionary, call `asc.dev_windows_python.run_python_trial()` or run `python -m asc.dev_windows_python`. The module prints JSON and exits with 0 for `PASS`, 1 for `FAIL` or 2 for `UNAVAILABLE`. The receipt runner adds the checkout revision, runtime, runner and supervisor executable hashes, post-return process checks, and a platform-specific verdict. The scientific work uses `asc.dev_arithmetic.compute_trusted`, backed by `fractions.Fraction` and `math.gcd`. The examples are dimensionless exact scalars.

| Operation | Fixed operands | Expected scalar |
| --- | --- | --- |
| Rational addition | 1/2 and −1/3 | 1/6 |
| Rational multiplication | −3/5 and 10/9 | −2/3 |
| Rational division | 4 divided by −6/5 | −10/3 |
| Integer GCD | −84 and 126 | 42 |

The parent compares each decoded result with an independently hand-derived constant. For example, dividing 4 by −6/5 gives −20/6, which reduces to −10/3. For GCD, dividing 126 by 84 leaves 42, and 84 is divisible by 42. The child reconstructs its reviewed request from the selected case name. It transmits the computed scalar in a tagged native exit code, limited to numerators −64 through 63 and denominators 1 through 255. The parent checks the type and canonical integer or rational encoding. The broader 128-digit arithmetic contract and the unit tests for domain and overflow are documented in the [arithmetic reference](DEVELOPER_ARITHMETIC.md).

## Request identity and scientific evidence

The broker recomputes SHA-256 over the selected UTF-8 fixture bytes. Each case must match its independently pinned digest, and the typed scalar must match the reviewed value. The exit protocol carries a scalar only. The field `worker_request_sha256` therefore remains null. A hash of the parent’s selected fixture cannot establish which bytes an arbitrary child processed. The [fixed-fixture verifier](../asc/dev_windows_arithmetic_check.py) records separate reasons for unknown cases, wrong request bytes, invalid result frames and mathematical disagreement.

## What runs inside the controls

The supervisor copies a fixed list of interpreter, standard-library and ASC files to a temporary directory. Only the fresh profile’s SID receives the additional read/execute grant on these copies. A `python314._pth` file limits the Python search path to that directory and its `Lib` subdirectory. The supervisor hashes the files before launch and after the last attempted case. It checks each suspended process image against the staged executable. Before computing, the child checks its launch flags and paths and attempts to open its own staged script for writing. A valid result requires this single-file access check to return Windows access denied.

Each case requests a 1,000 ms monotonic budget and 134,217,728 bytes of Windows committed memory. The Job limits both process and aggregate commit, allows one active process, and is configured to terminate members when its last handle closes. The parent samples native peak commitment while the child is alive. Setup for the shared profile and staged files occurs outside the per-case timer. Cleanup may extend elapsed time. The child returns one 32-bit exit word. There is no caller-provided cancellation control or arbitrary result stream.

## Reading a receipt

| Field in the runner output | Meaning |
| --- | --- |
| `criterion`, `criterion_status`, `failed_checks` | On Windows, success requires all four computations and the native evidence. On a non-Windows host the criterion is `VERIFY_PLATFORM_DENIAL`. Its `PASS` verifies that the trial reported `UNAVAILABLE / UNSUPPORTED_PLATFORM` and launched nothing. |
| `trial.stage_identity`, `cases[].identity` | The staged manifest maps relative filenames to SHA-256. Pre-launch and post-run readbacks, plus each executable image digest, bind the calculation to those bytes. Interpret these alongside `checkout_revision`. |
| `cases[].observations`, `cases[].usage` | The suspended process's package SID and zero-capability token are checked on the same PID that joins the configured one-member Job. Peak process and Job commit readings are in bytes. Wall time is recorded in nanoseconds. |
| `cases[].checks.mathematical`, `expected`, `observed` | Compare the decoded typed scalar with the independent fixed expectation. Preserve the operation name and request digest when reproducing a discrepancy. |
| `post_return_process_state`, `trial.cleanup_completed` | The runner checks that each successful case's PID is absent or signaled after return. The trial reports whether profile and staging cleanup completed. |

`cases` is a list inside `trial`. On Windows, preserve the full JSON and the failing native job if the runner reports `FAIL`. Inspect `trial.code`, the per-case status and `failed_checks`. For `STAGE_INTERPRETER_LAYOUT`, retry with the pinned base installation. For a missing file, failed staging digest, or mismatched executable, verify the checkout and installation identified by the receipt. A `MATHEMATICAL_MISMATCH` preserves the decoded scalar. An invalid result frame supplies no mathematical observation. To recheck only the result decoder and fixture bindings, run `python -m unittest discover -s tests -p test_windows_arithmetic_check.py -v`. Repeat the full runner on the same revision with the pinned interpreter to obtain native evidence.

## Scope of the result

Keep a receipt from the exact revision together with its native Windows job. The older same-process .NET GCD and the separate AppContainer marker/loopback trial have distinct workloads and evidence. Filesystem and network enforcement for an arbitrary Windows arithmetic request still require direct verification. A timeout or an empty listener cannot establish an explicit policy denial. [Combined .NET example](WINDOWS_COMBINED_GCD.md) · [File and loopback observations](WINDOWS_APPCONTAINER_TRIAL.md)

## Recorded Windows execution

At `ce5c6b651950e3978e298d7e0b611e8c5a4ef268`, all four processes exited and the staged files passed both readbacks. Each row gives a separate Job’s measured aggregate commit and the interval from Job setup through the observed process exit. [Full receipt](../evidence/construction_001/windows_python_arithmetic.json) · [Windows verification job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47975751213/job/147172581598)

| Case | Observed scalar | Execution (ms) | Peak Job commit (bytes) |
| --- | ---: | ---: | ---: |
| Add | 1/6 | 189.0482 | 13,729,792 |
| Multiply | −2/3 | 175.5116 | 14,348,288 |
| Divide | −10/3 | 178.9223 | 13,819,904 |
| GCD | 42 | 184.0824 | 14,147,584 |

Run `python -m unittest discover -s tests -p test_construction_receipt.py -v` on either platform to verify the archived file digest and decode its four exit words again. The earlier Windows run returned exit code 1 for all four cases and produced no accepted scalar. [Initial run](../evidence/construction_001/windows_python_initial_trial.json)
