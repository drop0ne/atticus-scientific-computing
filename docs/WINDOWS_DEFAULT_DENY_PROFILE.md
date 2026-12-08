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


## Hosted candidate result

At tested PR #31 revision `1d328bb4c4cbfcf12c173c19f9246c66b3278d4f`, both hosted Windows sections passed on Windows Server Datacenter build 26100. All eight structured requests completed with 37 passing filesystem, environment and handle checks. The four required localhost cells and the two supplemental mapped-loopback cells passed on every request. All six required isolated-peer cells were unexecuted. No candidate result was released. The lifecycle section passed all eight checks, including cleanup after cancellation and after loss of the supervisor. [Native measurements](../evidence/construction_001/windows_default_profile_hosted.json) · [Dedicated Windows job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48070141412/job/147490484521)

The remaining admission work is the strict, two-system TCP/UDP trial on the intended supported build. Run the arithmetic section with `--require-isolated-peer` using the peer instructions above. Retain original integer timestamps, exact worker/broker input digests and per-cell results, and confirm a repeat on independently prepared state. General Windows dispatch, untrusted workloads and production remain on hold.

## Offline arithmetic replay

Run `tools/verify_windows_default_receipt.py` with the pinned CPython on either platform. It accepts one complete `ARITHMETIC` JSON object or its bare `receipt`. Use the trusted source checkout at the exact producer SHA. The verifier checks the runner hash, reconstructs a wrapped case's exact bytes including padding, compares the worker request digest, re-evaluates the recorded math, resource, filesystem and network observations, and compares its assessment to the saved one. The program prints `VERIFIED` or `INVALID` and returns zero only for a verified record. Profile admission remains `HOLD` in either case.

For example, download the [first native job log](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48066213609/job/147476807585) as text and save it as `native-job.txt`. The following Python snippet extracts the original unpadded addition record. Each arithmetic row uses one log line. Copying the JSON bytes preserves the recorded integer timestamps.

```python
from pathlib import Path
import json

for line in Path("native-job.txt").read_bytes().splitlines():
    start = line.find(b"{")
    if start < 0 or b'"WINDOWS_DEFAULT_DENY_PROFILE_MEASUREMENT"' not in line:
        continue
    payload = line[start:]
    record = json.loads(payload)
    if record.get("kind") == "ARITHMETIC" and record["case"] == "add" and record["padded"] is False:
        Path("addition-row.json").write_bytes(payload + b"\n")
        break
else:
    raise ValueError("The selected job log contains no unpadded addition measurement")
```

```shell
git worktree add --detach ../asc-replay-first 120ec1dd57d8e49779240c7b5ef7f29bd12a0f13
python tools/verify_windows_default_receipt.py addition-row.json --checkout ../asc-replay-first
```

The first attempt is a reproducible `INVALID` example because its staged worker never launched. For a later row, create the detached checkout at that row's `revision` and use the same replay command. Content, test output and checksums in compact historical projections identify source evidence. Supply the full original row to the CLI. A bare worker receipt additionally requires `--revision` and `--request` with the exact original unframed request bytes. Lifecycle, request-validation and summary rows have different schemas.

A retained native example can be replayed without downloading a workflow log. From the checkpoint checkout, prepare the recorded producer revision in a separate directory and pass the saved record to the current CLI.

```shell
git worktree add --detach ../asc-replay-first-worker 69dc4f98ea6b00e2a27735789c3c5dde2ec211dc
python tools/verify_windows_default_receipt.py evidence/construction_001/windows_default_profile_first_padded_add.json --checkout ../asc-replay-first-worker
```

The expected replay is `VERIFIED` for request SHA-256 `c843e995ea50e8b908bde7cf2332d9ed88b00363aa6be4479fdbe64ab736e38a`, with 16,384 request bytes, mathematical `PASS`, filesystem `FAIL`, network `UNKNOWN` and admission `HOLD`. This means the reader reproduced the held outcome from the recorded evidence. [Original padded addition](../evidence/construction_001/windows_default_profile_first_padded_add.json)

Replay the hosted row at its own producer revision:

```shell
git worktree add --detach ../asc-replay-hosted 1d328bb4c4cbfcf12c173c19f9246c66b3278d4f
python tools/verify_windows_default_receipt.py evidence/construction_001/windows_default_profile_hosted_padded_add.json --checkout ../asc-replay-hosted
```

The hosted record's SHA-256 is `88b4796d797e897cb3caf2d1a94006100d6354ea1ecd1a0969cee518831dc101` including the final LF. Replay returns `VERIFIED`, mathematical and filesystem `PASS`, network `UNKNOWN`, and admission `HOLD`. The confined worker produced exactly 1/6, with its output withheld by the broker. [Intact hosted sample](../evidence/construction_001/windows_default_profile_hosted_padded_add.json)

## R29 coverage tracker

Profile admission is **HOLD**. The grid covers ten required network cells on each identified build. Capture the actual per-cell verdicts from a pinned native receipt. The two mapped-loopback probes in the diagnostic are supplemental.

The verified hosted candidate completed eight arithmetic requests on Windows Server Datacenter build 26100. All eight reported the same network matrix. Earlier native trials and their failures are preserved below.

| Destination | TCP | UDP |
| --- | --- | --- |
| IPv4 loopback | PASS, exact filter/event | PASS, exact filter/event |
| Native IPv6 loopback | PASS, exact filter/event | PASS, exact filter/event |
| Isolated IPv4 peer | NOT_RUN | NOT_RUN |
| Isolated IPv6 peer | NOT_RUN | NOT_RUN |
| IPv4-mapped peer | NOT_RUN | NOT_RUN |
| Supplemental IPv4-mapped loopback | PASS, exact filter/event | PASS, exact filter/event |

A hosted runner with no verified peer leaves six required routed cells `NOT_RUN`. A controlled attempt without attributable evidence is `UNKNOWN`. File and environment receipts record the individual stage, broker-private, inherited-handle, profile and temporary-directory cases. Lifecycle receipts record cancellation after readiness, deadline, configured output and commit limits, partial setup, supervisor termination and filter retention through worker reaping. A follow-up request checks reuse. The independent verifier must reject modified results or enforcement evidence. Keep incomplete and contradictory observations attached to their original revision.

At the first measured revision, four malformed, oversized, unsupported or unauthorized request fixtures were rejected as expected. All eight arithmetic trials stopped before launch with `FILESYSTEM_PACKAGE_PATH_MISMATCH`. No worker PID, result or scoped socket operation was observed. All ten worker network cells and the worker filesystem probes were unexecuted. All eight lifecycle checks failed their criterion. The audit settings were restored in both dedicated sections. The older R28 filtered fixture passed independently. These results do not qualify the candidate on that Windows build. [Initial failure projection and original log digests](../evidence/construction_001/windows_default_profile_initial.json)

The initial implementation was measured at `120ec1dd57d8e49779240c7b5ef7f29bd12a0f13`. The Windows foundation job ran the PowerShell topology logic against seven synthetic route and switch configurations. Live host and guest observations are required for routed traffic. Review dedicated native diagnostics separately and rerun on each subsequent exact head. [Native foundation](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48066213609/job/147476807867) · [Initial dedicated measurements](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48066213609/job/147476807585)

The second candidate reached native WFP setup on all eight arithmetic cases. Verification of the first IPv4 filter returned `DEFAULT_FILTER_READBACK`. Each installed filter was removed, the session closed, and no worker launched or supplied a PID. The IPv6 filter had no assigned ID. All ten required worker flow cells remained unexecuted, and the lifecycle and arithmetic summary gates failed. Both audit windows restored their original flags. [Second failure and filter IDs](../evidence/construction_001/windows_default_profile_filter_readback.json)

At `69dc4f98ea6b00e2a27735789c3c5dde2ec211dc`, the filter installer verified both families and the actual worker ran. Multiplication produced −2/3 and the padded addition produced 1/6. For those two cases the filesystem verifier recorded writable profile, TEMP and TMP locations and a changed profile inventory. Several staged and private path checks were inconclusive. The external result remained withheld. The other six arithmetic rows ended in `UNRECOGNIZED_STDERR`. The lifecycle trial verified supervisor termination, caller cancellation, deadline, memory refusal, output flooding and the two output boundaries. Fresh recovery failed. Both dedicated summaries therefore failed. [Native observations by case](../evidence/construction_001/windows_default_profile_first_execution.json) · [Original job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48068360392/job/147484261067)

At `a6a6af921393cec3573d57e150f8b7a41f1934b7`, all eight default-profile inputs ran. Six numerical fixtures passed their exact mathematical checks. Division by zero and overflow produced the expected typed errors. For all eight, every measured file mutation was denied and every filesystem cell passed except `unexpected_handle`, whose result was `UNKNOWN`. All eight lifecycle checks passed, including fresh recovery and externally observed supervisor termination. The arithmetic summary still failed. All six external-peer cells remained `NOT_RUN`, and the unexpected-handle check remained open. Ordinary dispatch and candidate output release stayed held. The concurrent Linux foundation job again hit its three-second deadline before the cancellation readiness acknowledgement. [Fourth trial by case and common cell matrix](../evidence/construction_001/windows_default_profile_handle_trial.json) · [Linux job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48069229735/job/147487304636)

## Verified final PR #31 and main readback (R30 documentation review)

The earlier measured-head evidence above is historical and retained. The final PR #31 head `6aafc07e606d5ba2eb1db2c3a7e1218d56135824` merged at `b05df3206a3c4a2523721015a898aab3b1d0a419`, tree `ae3c97bf4d74785ff396aa764421e624bcfe55b5`. The final submitted-head CI passed after a same-revision retry of the older structured GCD fixture; the first timeout is preserved in the R29 archive, not erased by the retry. The [final merged native job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48071616908/job/147495649377) reports eight arithmetic measurements and eight passing lifecycle checks on Server Datacenter build 26100. Each arithmetic record retains 37 filesystem/handle/environment passes, four required localhost passes, two supplemental mapped-loopback passes, six required routed NOT_RUN cells, and withheld output. The arithmetic and lifecycle summaries passed their hosted criteria and restored audit state. Foundation discovered 459 tests per platform (23 Linux skips, 19 Windows skips); both locked symbolic jobs and the dedicated Windows job passed. See the [R29 report](https://drive.google.com/open?id=19uhUKaWpUNRQR1iOm6saY42F7taO3Wji) and [machine record](https://drive.google.com/open?id=1zdjDfUNe2t9kYUl2AOsi9g5vlPSqYA-t).

R30 reconciles documentation and evidence only. No new native test environment or admission is asserted. Use [the next-action review](NEXT_MILESTONE_R30.md) and the existing peer lab instructions. The complete intended scope requires all ten required cells, not six localhost successes; no external peer results have been generated in R30. Ordinary candidate execution remains `PROFILE_NOT_ADMITTED`.
