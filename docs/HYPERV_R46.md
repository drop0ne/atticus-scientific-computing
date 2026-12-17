# Hyper-V preflight for the integrated R46-A01 source

**Preparation only.** Independent Windows repetition and routed-peer qualification remain deferred. The following steps describe a future, separately authorized lab session. Hosted compatibility and loopback receipts cannot qualify a routed peer. Ordinary dispatch remains disabled.

## Identify both disposable systems

Use an isolated Windows x64 Hyper-V host and one Windows x64 receiver guest, with local consoles, fresh snapshots and verified offline media. If using a disposable nested host, disconnect its external adapters first. Keep credentials, shared homes, production workloads and public networks out. Use the pinned standard-GIL x64 CPython 3.14.10 on both sides. Record OS build, interpreter digest and machine and snapshot identities privately.

Use the same clean Git checkout on both systems. Check the preparing host and guest against the integrated commit `7520887b4879961bb9b1e790399ef75fa63fd531` and tree `d01002851f318c2a74b110a073d8fc02f30dcd77`. Register any different producer separately. From a disposable local **cmd.exe** console at each checkout root, run

```bat
git --no-replace-objects rev-parse HEAD
git --no-replace-objects rev-parse "HEAD^{tree}"
git status --porcelain --untracked-files=all --ignored
```

Require the exact identities and empty status. Review checkout filters and line endings. Use LF materialization for identical source bytes. Verify the pinned runner SHA-256 `a49ebcf1a5ef3d705852794da9ea8107b53535a4f72fa6d35dc1bcde6f5159d1`. Check for module shadowing. Set `PY` to the absolute verified interpreter executable and `CAP` to a new, private, empty directory outside the repository on each side. Use a clean shell without hosted-runner variables. Keep an independent command and time log. Record each exit code before running another command.

## Stop before traffic if either observation is incomplete

Use the [integrated peer procedure](https://github.com/drop0ne/atticus-scientific-computing/blob/7520887b4879961bb9b1e790399ef75fa63fd531/docs/WINDOWS_DEFAULT_DENY_PEER_LAB.md) for the exact internal switch, adapter names, private addresses, service registration and receiver restrictions. Require one host adapter and one guest adapter on that switch, firewalls active, no external paths, forwarding, gateways, DNS, bridging, sharing or NAT. Verify pre-existing failure auditing. Keep audit policy read-only. Confirm the lab operator can inspect the topology and supervise the fixture. Never elevate the restricted worker.

On the host run

```bat
"%PY%" -E -s -S -B -m asc.dev_windows_peer_topology --side host >"%CAP%\host.json" 2>"%CAP%\host.err"
echo %ERRORLEVEL% >"%CAP%\host.exit"
```

On the guest run

```bat
"%PY%" -E -s -S -B -m asc.dev_windows_peer_topology --side guest >"%CAP%\guest.json" 2>"%CAP%\guest.err"
echo %ERRORLEVEL% >"%CAP%\guest.exit"
```

Require both exit codes to be zero, every expected check present and passing, both statuses PASS, no unexplained stderr and stable inventories. Missing, inconsistent, UNKNOWN or NOT_RUN observations stop the trial. Verify these conditions again after the run, using fresh filenames.

## Capture a future approved session

Use one fresh guest service for the complete arithmetic section. The receiver accepts eight sessions and sets a 120-second accept timeout and a 90-second connected-stream timeout. Neither changes the 3,000 ms readiness deadline in the separate REV-R42-001 finding.

```bat
"%PY%" -E -s -S -B -m asc.dev_windows_default_net_peer >"%CAP%\peer.out" 2>"%CAP%\peer.err"
echo %ERRORLEVEL% >"%CAP%\peer.exit"
```

While the guest is ready, run on the host

```bat
set "ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK=1"
"%PY%" -E -s -S -B tools\run_windows_default_profile.py --disposable-runner --section arithmetic --require-isolated-peer >"%CAP%\arithmetic.jsonl" 2>"%CAP%\arithmetic.err"
echo %ERRORLEVEL% >"%CAP%\arithmetic.exit"
set "ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK="
```

The direct host script requires the reviewed sibling modules in `tools`. Its startup flags preserve that search path while suppressing user site, site initialization, Python environment options and bytecode writes. Preserve the guest exit and cleanup observations. On failure or interruption, clear the opt-in, close the disposable shell, retain the attempt and stop. A clean guest exit alone cannot establish eight successful sessions.

Capture lifecycle separately under the same approved offline conditions

```bat
set "ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK=1"
"%PY%" -E -s -S -B tools\run_windows_default_profile.py --disposable-runner --section lifecycle >"%CAP%\lifecycle.jsonl" 2>"%CAP%\lifecycle.err"
echo %ERRORLEVEL% >"%CAP%\lifecycle.exit"
set "ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK="
```

## Review before discarding both images

1. Hash the unmodified streams, command records and exits outside the disposable systems. Require the pinned producer on every row, zero process exits, successful section summaries, identical before/after failure-auditing observations in read-only mode, no writes, no unexplained diagnostics and unchanged topology.
2. Review all four validation refusals, seven scalar cases and the padded addition. Replay each arithmetic row at the exact producer using the [integrated receipt verifier](https://github.com/drop0ne/atticus-scientific-computing/blob/7520887b4879961bb9b1e790399ef75fa63fd531/docs/WINDOWS_DEFAULT_DENY_PROFILE.md#offline-arithmetic-replay). Require both mathematical refusals, all other expected answers and all resource, filesystem and cleanup checks. Check all twelve transport cells per row, including six routed cells, with bracketing positive controls, attributable denials, receiver confirmation, verified private control channel and closed listeners. A timeout or missing marker alone is inconclusive.
3. Inspect all eight lifecycle cases, including cancellation, deadline, supervisor loss, resource limits, output boundaries, cleanup and fresh recovery. Require the lifecycle criterion to pass. Preserve failed attempts. Discard both systems. A separately authorized independent repeat requires newly prepared systems, a new guest service and separate original captures. Keep device identifiers and raw observations private. Neither result changes profile admission.
