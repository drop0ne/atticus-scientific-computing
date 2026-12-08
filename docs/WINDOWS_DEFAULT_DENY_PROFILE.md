# Windows default-deny developer profile

`windows-default-deny` is a candidate profile for seven reviewed scalar request values. Ordinary SDK and CLI calls validate the request, return `PROFILE_NOT_ADMITTED` and launch no process. `python -m asc.local discover` exposes this disposition. Probe results are available through the explicit disposable-runner diagnostic.

The supervisor sends bounded request bytes to a guardian that owns a one-process Job and two dynamic WFP block rules. The rules target the unique staged application identity at the outbound IPv4 and IPv6 connect layers and have no port, destination or protocol selectors. The guardian verifies them before worker resume and again after worker exit and empty Job accounting. Use the [work packet](WINDOWS_DEFAULT_DENY_WORK_PACKET.md) for the coverage and admission criteria.

The staged AppContainer performs the arithmetic and the filesystem and socket probes itself. Independent broker measurements bracket the attempts. Filesystem evidence covers permitted module reads, stage mutations, a broker-private sibling, package and temporary directories, a non-inherited handle canary, allowed environment keys and directory inventories. The worker uses standard streams for input and output. Only synthetic fixture observations belong in public evidence.

## Reproduction

In the dedicated hosted Windows job, the following commands run under the existing scoped failure-auditing mechanism. A failure restoring audit state fails the measurement. In a separately prepared disposable offline lab, failure auditing must already be active. The lab path only reads audit policy. The peer harness requires a verified isolated Hyper-V network on both machines. [Peer lab instructions](WINDOWS_DEFAULT_DENY_PEER_LAB.md)

```powershell
python tools/run_windows_default_profile.py --disposable-runner --section arithmetic
python tools/run_windows_default_profile.py --disposable-runner --section lifecycle
```

In the prepared lab, select `ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK=1` and append `--require-isolated-peer` to the arithmetic command. The strict mode requires the two routed families and the routed mapped-address cases. Without a verified peer, these cases must be reported as unexecuted. The two supplemental mapped-loopback checks do not fill the routed cells.

Each arithmetic measurement includes the request digest, worker digest, native observations, measured commit charge, stream bytes, elapsed time and independently checked result. A successful mathematical check may coexist with a withheld external result. Neither the hosted diagnostic nor offline replay changes the admission state. Raw sockets, inbound listening, multicast and service-mediated networking stay outside this work packet. General Windows dispatch and production acceptance remain on hold.


## R29 coverage tracker

Profile admission is **HOLD**. The grid covers ten required network cells on each identified build. Capture the actual per-cell verdicts from a pinned native receipt. The two mapped-loopback probes in the diagnostic are supplemental.

| Destination | TCP evidence required | UDP evidence required |
| --- | --- | --- |
| IPv4 loopback | Positive controls plus attributable worker denial | Positive controls plus attributable worker denial |
| Native IPv6 loopback | Positive controls plus attributable worker denial | Positive controls plus attributable worker denial |
| Isolated IPv4 peer | Verified two-system fixture and exact flow | Verified two-system fixture and exact flow |
| Isolated IPv6 peer | Verified two-system fixture and exact flow | Verified two-system fixture and exact flow |
| IPv4-mapped peer | Mapped application address and observed Windows family | Mapped application address and observed Windows family |

A hosted runner with no verified peer leaves six required routed cells `NOT_RUN`. A controlled attempt without attributable evidence is `UNKNOWN`. File and environment receipts record the individual stage, broker-private, inherited-handle, profile and temporary-directory cases. Lifecycle receipts record cancellation after readiness, deadline, configured output and commit limits, partial setup, supervisor termination and filter retention through worker reaping. A follow-up request checks reuse. The independent verifier must reject modified results or enforcement evidence. Keep incomplete and contradictory observations attached to their original revision.

At the first measured revision, four malformed, oversized, unsupported or unauthorized request fixtures were rejected as expected. All eight arithmetic trials stopped before launch with `FILESYSTEM_PACKAGE_PATH_MISMATCH`. No worker PID, result or scoped socket operation was observed. All ten worker network cells and the worker filesystem probes were unexecuted. All eight lifecycle checks failed their criterion. The audit settings were restored in both dedicated sections. The older R28 filtered fixture passed independently. These results do not qualify the candidate on that Windows build. [Initial failure projection and original log digests](../evidence/construction_001/windows_default_profile_initial.json)

The initial implementation was measured at `120ec1dd57d8e49779240c7b5ef7f29bd12a0f13`. The Windows foundation job ran the PowerShell topology logic against seven synthetic route and switch configurations. Live host and guest observations are required for routed traffic. Review dedicated native diagnostics separately and rerun on each subsequent exact head. [Native foundation](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48066213609/job/147476807867) · [Initial dedicated measurements](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48066213609/job/147476807585)

The second candidate reached native WFP setup on all eight arithmetic cases. Verification of the first IPv4 filter returned `DEFAULT_FILTER_READBACK`. Each installed filter was removed, the session closed, and no worker launched or supplied a PID. The IPv6 filter had no assigned ID. All ten required worker flow cells remained unexecuted, and the lifecycle and arithmetic summary gates failed. Both audit windows restored their original flags. [Second failure and filter IDs](../evidence/construction_001/windows_default_profile_filter_readback.json)
