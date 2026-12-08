# Fixed Windows network verification

This developer trial asks whether a staged CPython arithmetic worker can reach broker-owned IPv4 loopback endpoints. It exercises one TCP connection and one UDP datagram with a fixed synthetic addition request. The local addresses, ports and test content come from the harness. The result describes these attempts on the tested Windows build and revision. Public dispatch, untrusted execution and general Windows network acceptance remain held.

Run `python tools/run_windows_network_probe.py` to reproduce the measured CI receipt. A non-Windows host exercises the unsupported-platform path.

The platform receipt runner checks the fixed request, exact digest, native controls, time and memory observations, cleanup and per-flow classifications. It emits the checkout revision, the raw receipt and the scoped criterion. On Linux, a passing runner verifies only the unsupported-platform outcome.

```powershell
python tools/check_runtime.py
python tools/run_windows_network_probe.py
```

The Python entry point is `asc.dev_windows_transport.run_structured_trial`. From a trusted checkout on Windows x64, start with the base CPython 3.14.10 standard-GIL interpreter and run the exact fixed request.

```python
from asc.dev_windows_transport import run_structured_trial, transport_request

receipt = run_structured_trial(transport_request("add"), mode="network")
print(receipt["status"], receipt["code"])
print(receipt["observations"].get("network_probe"))
```

## Reading the observations

Read TCP and UDP separately. Compare the positive controls before and after the restricted attempt. For UDP the broker uses distinct control and restricted markers and checks the restricted datagram against its expected loopback source port. For TCP, a listener connection from the recorded child source address and port, or a reported successful connect, is evidence of access. A queued peer from another source is inconclusive. For UDP, the sender can report a successful send even when the datagram never reaches the receiver. A received datagram demonstrates access. A missing datagram, expired wait, connection refusal, or ordinary timeout leaves the cause unresolved. [Windows sendto semantics](https://learn.microsoft.com/en-us/windows/win32/api/winsock/nf-winsock-sendto)

| Per-flow outcome | Interpretation |
| --- | --- |
| `CONFIRMED_DELIVERY` | The trial observed access to the endpoint. This contradicts a claim that the attempted flow was blocked. |
| `UNVERIFIED_CONTROL` | Endpoint controls, restricted-host observation or the loopback exemption check could not support the comparison. |
| `WINSOCK_ACCESS_DENIED` | With the controls in place, the TCP connect or UDP send specifically returned native WSAEACCES (10013). Socket creation, setup or diagnostic-query failures cannot establish a denial at that endpoint. |
| `WFP_CAPABILITY_DROP` | A Windows Filtering Platform capability-drop event matched this worker package, executable and loopback flow within the measured interval. [Capability-drop record](https://learn.microsoft.com/en-us/windows/win32/api/fwpmtypes/ns-fwpmtypes-fwpm_net_event_capability_drop0) |
| `WFP_CLASSIFY_DROP` | A Windows Filtering Platform classification-drop event matched the same scoped identifiers. This establishes the observed drop; the specific policy cause remains unverified. [Classification-drop record](https://learn.microsoft.com/en-us/windows/win32/api/fwpmtypes/ns-fwpmtypes-fwpm_net_event_classify_drop0) |
| `HOLD_PENDING_EXPLICIT_DENIAL` | The attempted flow produced no qualifying explicit denial or attributable drop. Preserve the raw outcome and native error. |

The Windows Network Isolation API takes a destination name or IP literal. A success return code plus a recognized missing-capability enum is a destination diagnostic. It does not include a socket handle, protocol, port or flow timestamp. Treat it separately from a matched TCP or UDP drop. Enum zero reports no missing capability. The enum’s maximum sentinel and an unexpected value supply no missing-capability conclusion. [API contract](https://learn.microsoft.com/en-us/windows/win32/api/netfw/nf-netfw-networkisolationdiagnoseconnectfailureandgetinfo) · [Enum values](https://learn.microsoft.com/en-us/windows/win32/api/networkisolation/ne-networkisolation-netiso_error_type)

For reproducibility retain the native CI job, commit, request hashes, arithmetic result, token and Job checks, endpoint controls, per-flow outcomes and cleanup status. A successful arithmetic check can coexist with an unresolved flow. This trial covers no external destinations, DNS, IPv6, inbound listeners or arbitrary caller-supplied networking.

## Observed Windows result

At revision `728d8cf389a54c34c56fdb59d5599be6c174c748`, the worker returned exactly 1/6. Both protocols' unrestricted endpoint checks passed before and after the worker attempt. The TCP wait expired. The UDP send accepted all nine bytes and the receiver observed no datagram. Neither scoped WFP query returned a matching event, and the destination diagnostic returned zero with `NO_MISSING_CAPABILITY`. Both protocol verdicts were `HOLD_PENDING_EXPLICIT_DENIAL`. Source write and protected-marker read each returned Windows error 5. The worker ran for 369.763 ms, reached 16,371,712 bytes of peak Job memory, and was reaped. [Machine receipt](../evidence/construction_001/windows_loopback_flows.json) · [Windows foundation job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47984724444/job/147202265463)

The next enforcement packet needs a disposable Windows runner with working, flow-specific drop telemetry. First demonstrate that this telemetry observes a known blocked control. Then repeat the same worker attempts and report each result individually. Retain the local seven-fixture scope and the general Windows dispatch hold pending that evidence.

The [disposable-runner calibration](WINDOWS_NETWORK_CALIBRATION.md) measures the visibility of deliberate blocks alongside the unforced worker.
