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

## Native results and next experiment

On the dedicated VM at `bcc5f054128323a3531c29f399ff24d259e56fad`, the ordinary staged control delivered both markers before and after blocking. With the filters active, Security 5157 matched the exact TCP and UDP filter IDs. The WFP store returned no matching record for either. The event for UDP supplies evidence that this specific datagram was blocked even though its send succeeded.

The unforced AppContainer arithmetic process then returned exactly 1/6 and was reaped. Its TCP wait expired and the UDP receiver saw no datagram. Neither fixed flow had its own Security 5157 match. Both unforced worker verdicts remain on hold. Audit flags read back 0 before measurement, 2 during measurement and 0 afterward, in both the system query and the broker-account effective-policy query. Each of the two audit setter calls used an isolated thread and verified return to its original token state before completing. [Native receipt](../evidence/construction_001/windows_audit_calibration.json) · [Dedicated Windows job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47989203663/job/147217041690)

The next packet applies explicit, stage-specific outbound filtering to the actual arithmetic worker, checks both flow IDs and repeats the mathematical and cleanup checks. The broader Windows execution profile remains unavailable.

The dedicated hosted CI gate requires an exact Security 5157 match for each deliberate control. Missing or unavailable telemetry leaves the underlying observation visible and fails this calibration gate.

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
Default arithmetic behavior and general Windows network acceptance retain
their previous scope.
