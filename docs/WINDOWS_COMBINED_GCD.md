# Windows combined GCD trial

`asc.dev_windows_combined.run_combined_trial()` has no parameters. It computes the exact GCD of 84 and 30 in one fixed process when Windows Job membership and a zero-capability AppContainer token can be verified. The expected result is **6**. From a trusted checkout on Windows x64 with the pinned CPython 3.14.10 standard-GIL interpreter, use these commands.

```powershell
python tools/check_runtime.py
python -m asc.dev_windows_combined
```

The Python supervisor launches the system Windows PowerShell executable. Its fixed script uses the OS-provided .NET Framework `System.Numerics.BigInteger.GreatestCommonDivisor`. The independent Python oracle uses integer remainders. Dividing 84 by 30 leaves 24, 30 divided by 24 leaves 6, and 24 divided by 6 leaves 0. The last nonzero remainder is 6. The child returns its computed scalar through a tagged process exit code. For 6 the raw code is `0x47430006`. A startup error or an unrecognized exit code yields no mathematical result. [Microsoft’s BigInteger method reference](https://learn.microsoft.com/en-us/dotnet/api/system.numerics.biginteger.greatestcommondivisor?view=netframework-4.8.1)

## Reading the JSON receipt

| Fields | Evidence |
| --- | --- |
| `observations.token`, `token_pid`, `job_pid`, `active_processes` | Before resuming the suspended child, the supervisor queries its token and image, checks the package SID and zero capability count, assigns that same process handle to the configured Job and verifies exactly one active member. Both PID observations must identify `usage.worker_pid`. |
| `observations.job_controls`, `usage` | The Job limits active processes to one, sets per-process and aggregate committed-memory ceilings to 134,217,728 bytes and enables kill-on-close without breakaway flags. The supervisor samples peak committed bytes while the child is live and waits for the specific process to exit. The monotonic budget is 15 seconds. Reported wall time includes cleanup. |
| `identity` | SHA-256 digests bind the three supervisor source modules, the fixed script and the executable image checked on the suspended handle. The receipt also records the Windows build and Python supervisor version. |
| `inputs`, `expected`, `observed`, `checks` | A decoded value is checked against the independent Euclidean result. Only the mathematical check applies. A missing backend result leaves the scientific checks unrun. |
| `observations.cleanup_completed` | A completed run has closed the process and Job handles and completed the temporary AppContainer profile cleanup. |

The CLI prints one receipt. Exit 0 (`PASS`) requires the native checks, cleanup, and matching calculation. Exit 1 (`FAIL`) records a decoded value that disagrees with Euclid. Exit 2 (`UNAVAILABLE`) records an unsupported host/runtime, missing control, unverified memory observation, deadline, startup or result-protocol failure. Read `code` and the available observations for the failed stage. Require a Windows CI result at the exact reviewed revision before recording an execution claim.

This is a single trusted fixture. It accepts no operands, commands or scientific requests from callers. Both filesystem and network fields remain `UNVERIFIED` for this process. The separate marker/loopback experiment has its own receipt. Windows arithmetic dispatch, production and untrusted execution remain disabled. [Job controls](WINDOWS_WORKER_CONSTRUCTION.md) · [AppContainer trial](WINDOWS_APPCONTAINER_TRIAL.md)

The first native run exceeded the strict aggregate commit limit by 28,672 bytes. A subsequent revision uses PowerShell’s built-in `bigint` type directly. The recorded memory threshold applies to both versions. [Initial Windows job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47971982599/job/147160054358)

At `9e9c8b0fbcdfa90ff80660144d078ee18ad4249a`, the measured process returned 6. The token and Job observations agreed on the worker PID, and the recorded aggregate peak was 55,218,176 bytes. [Observed receipt](../evidence/construction_001/windows_combined_gcd.json) · [Native verification job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47972227198/job/147160872218)
