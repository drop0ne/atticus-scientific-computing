# Windows loopback blocking telemetry

Use a disposable Windows x64 runner with the pinned CPython build. The following opt-in command tests whether Windows can record and attribute a known TCP or UDP block on IPv4 loopback.

```powershell
python tools/run_windows_calibrated_probe.py --disposable-runner
```

The broker observes an ordinary staged test process against its own loopback endpoints before, during and after temporary outbound filters. The filters identify the staged executable, loopback destination, protocol and broker port. Their dynamic WFP session and removal readback bound their lifetime. The separate arithmetic trial runs with its usual Job Object limits, AppContainer token and executable checks. Fixed test content contains no caller-selected network destination.

A usable positive control requires evidence of endpoint delivery before and after blocking and a native event linked to the test filter and flow. An error returned by Winsock and an event recorded by a telemetry provider answer separate questions. Each unforced worker flow needs its own evidence. The ability to observe a deliberate block cannot establish the cause of an unrelated timeout.

The native CI receipt contains platform, checkout, observed control responses, usage and cleanup. On Linux the command checks the unsupported-platform response. [Dynamic WFP sessions](https://learn.microsoft.com/en-us/windows/win32/api/fwpmtypes/ns-fwpmtypes-fwpm_session0) · [Original worker observations](WINDOWS_NETWORK_VERIFICATION.md)

## Scoped capability-drop capture

The hosted Windows CI step also passes `--capture-capability-drops`. After recording the ordinary positive control and the first arithmetic result, it can repeat the arithmetic trial with the capability-drop event keyword enabled. This option affects diagnostic recording across the disposable runner for the measured interval. It requires an explicit hosted-runner opt-in and an already active WFP event collector. The experiment records the initial keyword mask, the mask in use, and the independent restoration readback. The worker's filtering rules stay in force. The reader requests only the staged application and fixed loopback flow within its recorded lifetime.

[WFP engine options](https://learn.microsoft.com/en-us/windows/win32/api/fwpmu/nf-fwpmu-fwpmenginesetoption0)

## Dedicated failure-audit job

The separate `windows-failure-audit` job uses a fresh hosted Windows VM. It records the Filtering Platform Connection subcategory's system flags and the effective flags for the broker's account. During the audit window it enables failure logging for that one subcategory and reruns the staged control and the genuine worker. The known test filters must be removed before launching the worker. The Security event lookup is limited to the staged image, PID, loopback endpoints, protocol and child lifetime. Matching a control also requires its installed filter ID.

The receipt distinguishes an event identifying the specific flow from an event attributing it to the AppContainer loopback policy. After the test, the job restores the prior success and failure settings, then reads back and reports raw and effective values. Windows defines raw zero as “unchanged” when setting policy. The experiment reports exact raw equality separately. The opt-in runner does not configure developer machines. [Windows audit policy flags](https://learn.microsoft.com/en-us/windows/win32/api/ntsecapi/ns-ntsecapi-audit_policy_information) · [Hosted runner lifecycle](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners)

## R26 native results

On the dedicated VM at `bcc5f054128323a3531c29f399ff24d259e56fad`, the ordinary staged control delivered both markers before and after blocking. With the filters active, Security 5157 matched the exact TCP and UDP filter IDs. The WFP store returned no matching record for either. The event for UDP supplies evidence that this specific datagram was blocked even though its send succeeded.

The unforced AppContainer arithmetic process then returned exactly 1/6 and was reaped. Its TCP wait expired and the UDP receiver saw no datagram. Neither fixed flow had its own Security 5157 match. Both unforced worker verdicts remain on hold. Audit flags read back 0 before measurement, 2 during measurement and 0 afterward, in both the system query and the broker-account effective-policy query. Each of the two audit setter calls used an isolated thread and verified return to its original token state before completing. [Native receipt](../evidence/construction_001/windows_audit_calibration.json) · [Dedicated Windows job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47989203663/job/147217041690)

R28 applied those stage-specific filters to the actual arithmetic worker. Its flow, mathematical and cleanup observations appear below. The broader Windows execution profile remains unavailable.

The dedicated hosted CI gate requires an exact Security 5157 match for each deliberate control. Missing or unavailable telemetry leaves the underlying observation visible and fails this calibration gate.

### R26 post-merge observations and integer precision

The first merged-revision Windows job and its independent retry both recorded native TCP access denial and the exact UDP 5157 event. Both missed the TCP 5157 event for the installed filter, so the post-merge calibration gate failed twice. Both workers returned 1/6 and the temporary settings were restored. The public record preserves each observed result. [Post-merge receipts](../evidence/construction_001/windows_r26_postmerge_calibration.json)

Comparison with five original hosted report lines found 20 UTC nanosecond fields in three archived files rounded by up to 200 ns during export. Exact decimal replacements, original hashes and corrected hashes permit integer-preserving reconstruction. Replay of the corrected audit yields the same per-flow verdicts. [Integer readback and source hashes](../evidence/construction_001/windows_native_integer_readback.json) · [Executable replay](../tests/test_native_integer_readback.py)

The dedicated failure-audit job now queries the same closed Security event interval up to five times per known blocked flow, with at most six seconds of scheduled waiting. Its receipt records the actual query count. A matched record or provider error ends further reads from that provider. The original PID, image, direction, ports, protocol, filter ID and UTC bounds apply to every query. Both flow-specific matches remain required. Delayed ingestion is one possible explanation for the two TCP misses, and the previous observations do not establish the cause.

## Deliberate filters on the arithmetic worker

The dedicated, disposable Windows failure-audit job also runs
`python tools/run_windows_filtered_arithmetic.py --disposable-filtered-worker`.
The command sends one fixed addition, 1/2 + (−1/3), through the existing framed
worker protocol. The supervisor places two temporary IPv4 loopback block rules
on that worker’s unique staged executable. Each rule applies to one transport
protocol and the exact port of its live local listener. The worker runs with
the usual AppContainer token, Job Object, time limit and memory limit.

The JSON report binds the reduced result 1/6 and the child’s exact request-byte
digest to the worker receipt. For each transport it compares Security event 5157
against the installed filter ID, actual worker PID and staged image, socket
endpoints, outbound direction and worker lifetime. A verified result applies
only to the deliberately installed rule and that observed flow. An earlier
AppContainer restriction can prevent a flow from reaching the test filter. In
that case the flow remains on hold. The report records rule deletion and
absence, worker and profile cleanup, and effective and raw audit restoration.
The dedicated verification gate requires an attributable 5157 for both protocols.
It emits the measured per-flow verdicts even when the job fails that gate.
Default arithmetic behavior and general Windows network acceptance retain
their previous scope.

## R28 deliberately filtered arithmetic worker

R28 measured the confined arithmetic worker under temporary loopback filters. TCP recorded FILTER_ID_5157_VERIFIED and UDP recorded FILTER_ID_5157_VERIFIED.

| Protocol | Worker socket outcome | Security 5157 | WFP snapshot | Scoped verdict |
| --- | --- | --- | --- | --- |
| TCP | WINSOCK_ERROR (10013) | MATCHED | NOT_OBSERVED | FILTER_ID_5157_VERIFIED |
| UDP | SENT | MATCHED | NOT_OBSERVED | FILTER_ID_5157_VERIFIED |

The fixed addition returned 1/6 with matching broker and worker request hashes. The broker verified temporary filter removal, worker cleanup and audit restoration. The separate R26 unforced TCP and UDP observations retain their hold. General Windows dispatch and untrusted execution remain on hold pending independent isolation verification. Production release requires the existing dependency, scientific acceptance and release gates. [Native receipt](../evidence/construction_001/windows_filtered_arithmetic.json) · [Windows job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47990880152/job/147222563618)
