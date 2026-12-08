# Windows worker construction

## Native Job Object trial

The native trial asks whether Windows enforces a configured Job Object around fixed development fixtures. Run it on Windows x64 with the project's CPython 3.14.10 standard-GIL interpreter from a trusted checkout. The Linux arithmetic worker has its own evidence. Windows supervised arithmetic remains unavailable. A receipt from this trial applies to its exact revision, host and fixtures.

```powershell
python tools/check_runtime.py
python tools/run_windows_job_trial.py
```

`asc.dev_windows_job.run_job_trial(kind)` runs one named fixture. The runner invokes the six reviewed names and collects the observations. Each record distinguishes `PASS`, `FAIL` and `UNAVAILABLE`. Its interface accepts a fixture name, with all commands and inputs supplied by project code. Keep the interpreter, process launcher, parent and child code under developer control. The outputs concern operating-system behavior and contain no scientific result.

| Fixture name | Evidence to examine on Windows |
| --- | --- |
| `membership` | The launched process belongs to the specific job configured by the supervisor. Membership in an unrelated runner job is insufficient. |
| `memory` | A fixed allocation that exceeds the configured commitment limit is denied. Record the configured byte limit separately from peak usage. |
| `descendant` | The fixed child's attempt to start another process is denied under the active-process limit. |
| `cleanup` | Confirm termination of the job's fixed process using native wait/accounting evidence. A request to terminate is insufficient on its own. |
| `flood` | The supervisor enforces its output-byte budget and cleans up the fixture process. |
| `timeout` | A fixed waiting process cannot complete inside the monotonic deadline. The supervisor stops it and observes cleanup. |

Job Objects manage groups of processes and apply resource limits. A job memory limit measures committed virtual memory. Working-set size and elapsed wall time have different meanings. Kill-on-close takes effect when the last job handle closes. Job membership and handle inheritance therefore need explicit control. A CI runner can already belong to an outer job, and nested assignment can fail. A failed setup or unsupported host cannot supply a passing control result. [Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects) · [Extended limit information](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_extended_limit_information) · [Job flags](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information) · [Nested jobs](https://learn.microsoft.com/en-us/windows/win32/procthread/nested-jobs)

## Supervisor and probe details

The supervisor creates an unnamed, noninheritable Job Object. It sets both per-process and aggregate job commit ceilings to 134,217,728 bytes, limits the job to one active process, omits breakaway flags and enables kill-on-last-handle-close. It starts a fixed, trusted Python bootstrap that waits for a gate byte. The bootstrap can execute interpreter startup code before assignment. It exits on gate EOF. The supervisor releases the fixture only after assigning the child, reading the limits back, confirming exact membership and observing one active process. This ordering supports this fixture trial. Future untrusted startup would need containment at launch. [Job limits](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information) · [Launch-time job assignment](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute)

The memory fixture requests a 268,435,456-byte reservation and commit through `VirtualAlloc`. Inspect the returned allocation status and Win32 error in conjunction with the membership and limit readbacks. The worker reports job and process peak commitment in bytes. The flood fixture exercises a 65,536-byte combined output limit. The timeout fixture uses a 1,000 ms monotonic deadline after readiness. The startup watchdog is 10 seconds. The supplied environment contains only `SystemRoot`, obtained from `GetWindowsDirectoryW`. Those observations describe the trusted fixture environment and its measured run. [VirtualAlloc](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc) · [Extended limit information](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_extended_limit_information)

## Remaining Windows gates

The threat model for this trial covers accidental over-allocation, persistent child processes, excessive output and missed deadlines in reviewed fixtures. The process still runs with the access rights granted by its token, inherited handles and object permissions. File access, network access and untrusted scientific inputs require separate evidence. Job configuration alone cannot establish any of these properties. [Job security and access rights](https://learn.microsoft.com/en-us/windows/win32/procthread/job-object-security-and-access-rights) · [AppContainer isolation](https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation)

1. Preserve the exact Windows job and receipt from CI. Check each fixture's actual observations and cleanup. Classify missing, unsupported, skipped or ambiguous observations separately from verified controls. Linux runs validate portable logic and refusal only for a Windows-only fixture.
2. Integrate and test a least-privilege token, for example an AppContainer with an explicit capability list and access policy for the pinned runtime. Check the actual token and inherited handles. Use controlled allow/deny file fixtures, an explicit environment allowlist and a supervised local network test with a reachable control endpoint. Distinguish access denial from a missing file, connection refusal or timeout. AppContainer permits some resources according to the applicable access rules. Define and test the intended reads, writes and network scope. [Launch an AppContainer](https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer) · [Process creation attributes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute)
3. Before enabling a supervised Windows arithmetic path, verify the complete seven-control contract against actual arithmetic request bytes, independent mathematical checks, bounded failure paths and cleanup including cancellation. Reconcile both platform jobs, source/runtime identities and evidence on the exact proposed revision. Production, public dispatch and hostile-input acceptance each require their applicable review and explicit scope decision. [Developer acceptance](../state/developer_acceptance.json) · [Existing worker contract](DEVELOPER_WORKER.md)

The [historical native receipt](../evidence/construction_001/windows_job_object_trial.json) records six observations at the revision printed inside the file. Later trial revisions keep terminal-reply workers alive until the supervisor reads their memory counters. The exact-revision workflow emits a new receipt for each run.
