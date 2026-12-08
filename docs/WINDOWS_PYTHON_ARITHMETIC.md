# Fixed Windows CPython arithmetic trial

The trial runs four reviewed examples through ASC's exact-arithmetic implementation. A fresh Windows process performs each calculation. Before releasing the process, the supervisor verifies its AppContainer token and Windows Job membership. The same AppContainer profile covers the four sequential examples. This experiment has no input arguments and grants no public, production, or untrusted execution.

From a trusted checkout on Windows x64, use the project's CPython 3.14.10 standard-GIL interpreter. Run the commands from the repository root.

```powershell
python tools/check_runtime.py
python tools/run_windows_python_trial.py
```

For the raw trial dictionary, call `asc.dev_windows_python.run_python_trial()` or run `python -m asc.dev_windows_python`. The receipt runner adds the checkout revision, runtime, runner and supervisor executable hashes, post-return process checks, and a platform-specific verdict. The scientific work uses `asc.dev_arithmetic.compute_trusted`, backed by `fractions.Fraction` and `math.gcd`. The examples are dimensionless exact scalars.

| Operation | Fixed operands | Expected scalar |
| --- | --- | --- |
| Rational addition | 1/2 and −1/3 | 1/6 |
| Rational multiplication | −3/5 and 10/9 | −2/3 |
| Rational division | 4 divided by −6/5 | −10/3 |
| Integer GCD | −84 and 126 | 42 |

The parent compares each decoded result with an independently hand-derived constant. For example, dividing 4 by −6/5 gives −20/6, which reduces to −10/3. For GCD, dividing 126 by 84 leaves 42, and 84 is divisible by 42. The child reconstructs its reviewed request from the selected case name. It transmits the computed scalar in a tagged native exit code, limited to numerators −64 through 63 and denominators 1 through 255. The parent checks the type and canonical integer or rational encoding. The broader 128-digit arithmetic contract and the unit tests for domain and overflow are documented in the [arithmetic reference](DEVELOPER_ARITHMETIC.md).

## Request identity and scientific evidence

The broker recomputes SHA-256 over the selected UTF-8 fixture bytes. Each case must match its independently pinned digest, and the typed scalar must match the reviewed value. The exit protocol carries a scalar only. The field `worker_request_sha256` therefore remains null. A hash of the parent’s selected fixture cannot establish which bytes an arbitrary child processed. The [fixed-fixture verifier](../asc/dev_windows_arithmetic_check.py) records separate reasons for unknown cases, wrong request bytes, invalid result frames and mathematical disagreement.

## Reading a receipt

| Field in the runner output | Meaning |
| --- | --- |
| `criterion`, `criterion_status`, `failed_checks` | On Windows, success requires all four computations and the native evidence. On a non-Windows host the criterion is `VERIFY_PLATFORM_DENIAL`. Its `PASS` verifies that the trial reported `UNAVAILABLE / UNSUPPORTED_PLATFORM` and launched nothing. |
| `trial.stage_identity`, `cases[].identity` | Describe the runtime material prepared for the children and bind each measured executable image to its digest. Interpret these alongside `checkout_revision`. |
| `cases[].observations`, `cases[].usage` | The suspended process's package SID and zero-capability token are checked on the same PID that joins the configured one-member Job. Peak process and Job commit readings are in bytes. Wall time is recorded in nanoseconds. |
| `cases[].checks.mathematical`, `expected`, `observed` | Compare the original typed scalar with the independent fixed expectation. Preserve the operation name and request digest when reproducing a discrepancy. |
| `post_return_process_state`, `trial.cleanup_completed` | The runner checks that each successful case's PID is absent or signaled after return. The trial reports whether profile and staging cleanup completed. |

`cases` is a list inside `trial`. On Windows, preserve the full JSON and the failing native job if the runner reports `FAIL`. First check `trial.code`, the per-case status and `failed_checks` to distinguish prerequisite or containment failure from an unexpected scalar. To recheck only the result decoder and fixture bindings, run `python -m unittest discover -s tests -p test_windows_arithmetic_check.py -v`. Repeat the full runner on the same revision with the pinned interpreter to obtain native evidence.

## Scope of the result

Keep a receipt from the exact revision together with its native Windows job. The older same-process .NET GCD and the separate AppContainer marker/loopback trial have distinct workloads and evidence. Filesystem and network enforcement for an arbitrary Windows arithmetic request still require direct verification. A timeout or an empty listener cannot establish an explicit policy denial. [Combined .NET example](WINDOWS_COMBINED_GCD.md) · [File and loopback observations](WINDOWS_APPCONTAINER_TRIAL.md)
