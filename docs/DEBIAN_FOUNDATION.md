# Debian foundation verification

The trusted ASC developer worker and foundation tests ran on Debian GNU/Linux 13.7 (trixie) x86-64 userland with glibc 2.41. The container used the host’s Linux 6.18.64 kernel. Kernel distribution and outer cgroup limits are unknown. The broker already had `NoNewPrivs=1` and a seccomp filter. These observations cover this combination of interpreter, userland and shared kernel. A booted Debian-kernel VM, a different kernel architecture, the Windows peer lab and production admission each require separate evidence. [Host measurement](../evidence/debian_foundation_001/host.json) · [Evidence index](../evidence/debian_foundation_001/index.json)

## Foundation and resource measurements

| Source | Foundation tests | Arithmetic fixtures | Worker probes | Cancellation and reuse |
| --- | --- | --- | --- | --- |
| R32 merged `fb98f1dcdd652e9f887226a6aa0af4991edd4270` | 454 passed, 23 Windows-only skips, 4.518 s | 4/4 | 7/7 | 5/5 |
| R33 integrated source `09ea275a05b1952d2e3b2a80121b0d0d3ca24111` | 482 passed, 23 Windows-only skips, 6.648 s | 4/4 | 7/7 | 5/5 |

On R32 the four arithmetic workers took 56.145–71.724 ms each. Each returned its independently checkable scalar and the digest of the exact input read by the child. The five cancellation workers took 76.942–87.562 ms through reaping. Each acknowledged its exact input, stopped with `CANCELLED`, and left no process group. The next worker completed in 62.595–77.609 ms and returned −9/35 with its own terminal input digest. These are elapsed times for separate executions. They include work after readiness and do not directly time the initial handshake. [Raw R32 receipts](../evidence/debian_foundation_001/r32_worker.json) · [R32 foundation test log](../evidence/debian_foundation_001/r32_unittest.txt)

The clean detached R33 checkout had tree `b0cc7498d00044ddfeb8f5aeb023b0c1d66e9dbc`. The runtime check and state validator passed. All 505 foundation tests were accounted for, including the integration and inconsistency-witness regressions. The four arithmetic workers took 52.730–63.391 ms each. The five cancellation workers took 78.010–148.153 ms through reaping, and their fresh follow-ups took 54.385–63.876 ms. The 2,000 ms timeout worker was reaped at 2,006.019 ms. Peak RSS across the examples, probes and reuse sequence ranged from 17,379,328 to 17,547,264 bytes. The checkout remained clean after both measurements. [Raw R33 receipts](../evidence/debian_foundation_001/r33_worker.json) · [R33 foundation test log](../evidence/debian_foundation_001/r33_unittest.txt)

| Boundary | Measurement |
| --- | --- |
| Runtime | Final standard-GIL CPython 3.14.10, 64-bit. The receipt identifies the executable, Python build, launcher, standard library and source digests. The host reported util-linux `prlimit` 2.41.5 at `/usr/bin/prlimit`. |
| Address space | The worker reported 134,217,728 bytes and the fixed allocation probe returned `MEMORY_LIMIT`. The index also gives the separately measured peak RSS from process accounting. |
| Output | The two pipes share a 65,536-byte ceiling. The fixed flood produced the 65,537th sentinel byte and the worker returned `OUTPUT_LIMIT_EXCEEDED`. |
| Time | The elapsed-time probe with a 2,000 ms limit returned `DEADLINE_EXCEEDED` and confirmed both process-group absence and reap. Elapsed wall time includes termination and cleanup. The five reuse pairs each retained their original 3,000 ms ceiling. |
| Process, files and network | The fixed file-open, socket-creation and fork probes received errno 1 (`EPERM`). The worker reported its x86-64 seccomp allowlist, `no_new_privs`, `SIGKILL` parent-death signal and an empty environment. File reads for trusted interpreter startup and source identity occur before the worker's own filter is installed. |

The foundation tests exercise the developer contracts, including exact arithmetic, on this userland. Optional third-party packages and general untrusted execution have separate acceptance criteria. A byte-for-byte replay can verify stored digests, mathematical values and internal consistency. It cannot authenticate the original host or timing. [Worker contract](DEVELOPER_WORKER.md) · [Linux seccomp filter interface](https://docs.kernel.org/userspace-api/seccomp_filter.html)

## Reproducing the measurements

Use a clean checkout at the full revision in the index, a Debian x86-64 userland, a mounted procfs, and `/usr/bin/prlimit`. The exact arithmetic foundation requires the Python standard library. Select the final standard-GIL CPython 3.14.10 executable through `ASC_PYTHON`, or put it on PATH as `python3.14`. Compare the observed executable and launcher SHA-256 values with the host record when binary identity matters. A different build can test compatibility but produces a different identity.

Run these commands from the selected checkout. The output directory sits outside the tree.

```sh
set -eu
asc_python=${ASC_PYTHON:-python3.14}
asc_out=$(mktemp -d)
git rev-parse HEAD
git status --porcelain
cat /etc/debian_version
uname -srm
getconf GNU_LIBC_VERSION
/usr/bin/prlimit --version
"$asc_python" tools/check_runtime.py
"$asc_python" tools/validate_state.py
"$asc_python" -m unittest discover -s tests -v >"$asc_out/foundation.txt" 2>&1
"$asc_python" tools/run_worker_examples.py >"$asc_out/worker.json"
sha256sum "$asc_out/foundation.txt" "$asc_out/worker.json"
```

Check the exit statuses, the final test counts and skip reasons, and each receipt’s `criterion_status`. Compare the report’s `checkout_revision` with the checkout SHA. A fresh run has new PIDs and timings, so its raw report normally has a new digest. To check retained file integrity without launching workers, run this from the repository root.

```python
import hashlib
import json
from pathlib import Path

base = Path("evidence/debian_foundation_001")
index = json.loads((base / "index.json").read_bytes())
files = [index["host"], index["historical_ubuntu_readiness"]]
for run in index["runs"].values():
    files.extend([run["unit_test_log"], run["worker_report"]])
for item in files:
    data = (base / item["file"]).read_bytes()
    assert len(data) == item["bytes"]
    assert hashlib.sha256(data).hexdigest() == item["sha256"]
```

## Earlier Ubuntu readiness failure

R32 PR revision `c891d4258f7c8794bd8e709a40fcdcfd7c3d375c` had a failed Ubuntu foundation attempt and a successful retry at the same revision. In `test_cancel_during_execution_and_then_run_again`, PID 2232 exited with −9 after 3,003,019,881 ns against a 3,000 ms deadline. Both pipes contained zero bytes, the terminal worker digest was absent, peak RSS was 41,848,832 bytes, and user/system CPU were approximately 0.042293/0.017118 s. The bounded pre-readiness observation recorded state D, one thread, syscall number 0, `wait_class=wait`, 28,243,328 read characters, zero written characters, `NoNewPrivs=0` and `Seccomp=0`. The kernel recorded a wait before the confined worker acknowledged startup. The read target and cause remain unknown.

That failed job's **separate** five cancellation/reuse pairs passed, with 78.912–80.825 ms through cancellation and 57.560–59.289 ms for the following workers. The retry's five pairs measured 92.406–94.334 ms and 68.196–69.530 ms. The successful observations belong to different PIDs. The failure remains in the record, and the three-second deadline remains in force. [Failed Ubuntu job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48100960047/job/147599843942) · [Same-revision Ubuntu retry](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48100960047/job/147600974519) · [Retained readbacks](../evidence/debian_foundation_001/r32_ubuntu_readiness.json)

## R33 Ubuntu follow-up

The superseded PR head `89faf5347bb000ffb11282b7dc37c7c4974de687` passed foundation testing (512 discovered, 23 skipped) and all five cancellation/reuse pairs. Its separate catalog gate failed. The example runner verified the 19 capabilities it exercised, while discovery advertised 20. That run contains no failed cancellation diagnostic. [Superseded foundation job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48107717813/job/147623920287)

At `71c9eae7950de29ddcbce971547f806faedb7aeb`, the cancellation unit test reached its 3,000 ms deadline before the ready frame and input acknowledgement. PID 2245 exited with −9 at 3,003,468,183 ns. Peak RSS was 42,377,216 bytes, both pipes were empty, and user/system CPU were approximately 0.044787/0.018499 s. The snapshot recorded state D, one thread, no new privileges flag or seccomp filter set, syscall 0, `wait_class=wait`, `rchar=32440787`, `wchar=0` and 291 read syscalls. The exact file and cause remain unknown for both this and the earlier R32 occurrence. The same job's five later cancellation/reuse pairs passed in different processes, taking 78.170–80.250 ms through cancellation and 57.191–59.365 ms for their fresh workers. [Failed foundation job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48107808196/job/147624229543) · [Retained R33 observations](../evidence/debian_foundation_001/r33_ubuntu_readiness.json)

For a subsequent pre-readiness timeout, the supervisor can capture a bounded read-target label before reaping its own child. It checks the file descriptor from the observed x86-64 read syscall against the fixed launcher, interpreter, configured CPython shared library, mathematical standard library files and reviewed worker sources. It emits a label only when the descriptor's kernel link matches an allowlisted path and a second syscall snapshot still names the same descriptor. Unavailable, unfamiliar or changing observations yield `UNKNOWN`. The supervisor opens no target files for this check and publishes no register values, descriptor numbers, or local paths. A label identifies a sampled object and leaves causal diagnosis open. [Linux worker guide](DEVELOPER_WORKER.md) · [Linux procfs syscall fields](https://man7.org/linux/man-pages/man5/proc_pid_syscall.5.html) · [Linux procfs descriptor links](https://man7.org/linux/man-pages/man5/proc_pid_fd.5.html)
