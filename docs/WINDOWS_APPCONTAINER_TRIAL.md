# Windows AppContainer file and loopback trial

`asc.dev_windows_appcontainer.run_appcontainer_trial()` takes no arguments and returns a dictionary with the trial ID, status, reason code and measured observations. A native run needs Windows x64, the project's CPython 3.14.10 standard-GIL interpreter, the system Windows PowerShell executable and permission to create and remove a temporary per-user AppContainer profile. From a trusted repository root, use the installed interpreter directly. The trial has no third-party dependency or virtual-environment requirement.

```powershell
python tools/check_runtime.py
python -m asc.dev_windows_appcontainer
python -m unittest discover -s tests -p test_windows_appcontainer.py -v
```

The module prints one JSON record. Its exit codes are 0 for `PASS`, 1 for `FAIL`, and 2 for `UNAVAILABLE` or `HOLD`. The Windows diagnostic tests require positive controls both before and after the restricted run, exact token and policy readback, explicit marker denial, an empty restricted listener and completed cleanup. A timeout can pass the reporting test only if the network verdict stays on `HOLD`. Other platforms can test the classifier and unsupported-host behavior.

## How to read the evidence

The supervisor creates a temporary marker containing one byte and a TCP listener on an ephemeral IPv4 loopback port. The unrestricted, fixed-script positive control must read the expected byte and connect to this listener. The supervisor independently accepts a positive control connection both before and after the restricted attempt. The restricted launch uses a fresh AppContainer profile, no inherited handles, and the fixed script. Before allowing the child to run, the supervisor checks that the suspended process has an AppContainer token, the expected package SID and zero capability entries. The trial records bootstrap environment key names only. [Windows AppContainer launch](https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer)

| Status | Required interpretation |
| --- | --- |
| `PASS` | Positive controls succeeded, the token matched, the marker read reported Windows access denial, and the loopback attempt explicitly reported the expected socket denial. The listener observed no restricted connection and cleanup completed. |
| `HOLD` | The marker was denied, the package was absent from the loopback exemption list and no confined connection was accepted, but the fixed five-second wait or socket error did not establish explicit access denial. Consult `restricted.socket` and `winsock_error`. |
| `FAIL` | The restricted probe accessed a trial resource, or the listener observed a restricted connection. Read the fields to identify the contrary observation. |
| `UNAVAILABLE` | A launch prerequisite, control, cleanup, or required observation was missing or inconclusive. A failed connection, timeout or silent listener by itself cannot identify a policy denial. |

The host reads the loopback exemption list and compares the trial SID. Only the status of that comparison is emitted. The file check covers reading this protected marker. The socket check covers this outbound IPv4 TCP loopback attempt. Other files and operations, external destinations, IPv6, UDP, DNS and listening behavior require their own evidence. The trial runs independently of the Job Object checks. Production and untrusted execution stay disabled. [Job Object trial](WINDOWS_WORKER_CONSTRUCTION.md)

## PR #20 Windows observations

| Exact head | Native result |
| --- | --- |
| `266507d33d02d4055a530fe09fe0f4f6b3d938d6` | The positive control returned 85 and the listener accepted it. The restricted `CreateProcessW` call failed with Win32 203 (`ERROR_ENVVAR_NOT_FOUND`). The result was `UNAVAILABLE / PROCESS_CREATE`. Token, file and socket checks had no restricted observation. [Windows job 147154900401](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47970453000/job/147154900401) |
| `77e004122a728db3715dbc5318389504c8b7ce0b` | The revised launch supplied `LOCALAPPDATA`, `TEMP` and `TMP` alongside the trial keys. The positive control returned 85. The restricted token matched and the child returned 88, encoding an explicit marker-read denial and an inconclusive socket outcome. The listener observed no restricted connection. Cleanup completed. The combined result was `UNAVAILABLE / RESOURCE_DENIAL_INCONCLUSIVE`. [Windows job 147156164275](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47970823953/job/147156164275) |

Use the native job at the current exact revision for later decisions. Keep token identity, file denial, socket disposition and cleanup independently visible in the receipt. The current probe distinguishes an expired application wait from a native Winsock error and preserves both positive controls. [Windows loopback configuration query](https://learn.microsoft.com/en-us/windows/win32/api/netfw/nf-netfw-networkisolationgetappcontainerconfig)

At `d146a4f299fac238ad152ba2ca46b0befec390b2`, the five-second restricted wait expired. Both bracketing positive controls read the marker and completed a TCP connection. Windows confirmed zero capabilities and no loopback exemption. The confined marker read returned access denied. No restricted connection was accepted and no native Winsock denial was returned. The tool recorded `HOLD / LOOPBACK_DENIAL_UNCONFIRMED`. [Exact Windows job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47971457821/job/147158284881)
