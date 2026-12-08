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
