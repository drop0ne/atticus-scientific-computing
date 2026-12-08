# Linux runtime qualification and startup observations

R34 used the available Debian 13.7 (trixie) x86-64 userland, glibc 2.41, standard-GIL CPython 3.14.10 and the shared Linux 6.18.64 kernel. The executor reported `container-other` through `systemd-detect-virt --container`. No independently booted Debian host or guest was accessible in the authorized workspace. The local KVM device and libvirt control socket were absent. No remote hosts were contacted by the availability check. Independent Debian-kernel qualification is **NOT_RUN**. Its next prerequisite is access to a separately booted Debian installation identified by its OS, kernel, architecture, glibc and interpreter. The Debian container measurement and GitHub Ubuntu measurements retain their own platform scopes. [Debian foundation and controls](DEBIAN_FOUNDATION.md)

## Interpreting the readiness failures

On R33 PR head `b925c7ce09b0fe024ba8a1b1dd3e7bbcca31829b`, the cancellation fixture exceeded its 3,000 ms deadline before readiness. A live sample of the worker identified a read of the CPython shared library. The worker had emitted zero stdout or stderr bytes. It was killed and reaped with exit −9 at 3,003,585,168 ns. The measured child CPU time was roughly 73 ms. The same-revision retry passed the complete Ubuntu job. The read target is known for that sample. The duration of that individual read, page-cache state and cause of the delay remain unknown. The earlier R33 failure on the superseded head lacked this read-target evidence. [Original job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48109347713/job/147629775919) · [Successful retry](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48109347713/job/147631246335) · [Earlier observations](../evidence/debian_foundation_001/r33_ubuntu_readiness.json)

## Reproduce the timing diagnostic

Use the isolated interpreter from the reviewed NumPy/SciPy profile in a clean ASC checkout. Each diagnostic uses three fresh pinned scientific interpreters and three separately confined exact workers. The existing fixed four-operation chain supplies an actual verified readiness handshake and measured process cleanup. Fixture order alternates to reduce systematic order bias. Run the standard-library verifier at the corresponding producer source. [Diagnostic and verifier](../tools/measure_runtime_startup.py) · [Native dependency profile](NUMERICAL_EVOLUTION_DEPENDENCIES.md)

```sh
"$PROFILE_PYTHON" -I -B tools/measure_runtime_startup.py --output /tmp/asc-startup.json
python -I -B tools/measure_runtime_startup.py --verify /tmp/asc-startup.json
```

| Recorded observation | Measurement and scope |
| --- | --- |
| Interpreter launch | Parent monotonic start through the first child script timestamp, including the launcher, dynamic loader and interpreter bootstrap. The following script-initialization interval covers the timing driver's standard-library imports. These records cannot apportion all early startup costs. |
| Runtime identity I/O | Hash the executable, then each actually mapped libpython or the installed configured libpython if none is mapped. Report the measured byte count, SHA-256, monotonic elapsed time and CPU time separately. The executable and mapped library digests must match the independent exact worker. Debian's pinned binary maps no separate libpython during this check. The installed library is explicitly labeled as unmapped when sampled. |
| Scientific imports | Measure fresh NumPy 2.5.5, then SciPy 1.18.1, then `scipy.integrate` imports in one process. A later stage includes only work still outstanding in that interpreter. Record peak process RSS, the kernel thread count after imports and the thread count returned by each loaded OpenBLAS library. |
| Scheduling and I/O | Per stage record user+system process CPU, page faults and voluntary/involuntary switches. When available, Linux supplies main-thread run-queue delay, logical bytes read and storage bytes charged to the process. Counter readback adds overhead. A difference between wall and CPU time does not independently identify its cause. Page-cache residency is unknown. |
| Native exit | Final child timestamp through parent return includes JSON serialization, interpreter finalization, exit, reap and parent wake-up. It is an upper bound on isolated native teardown time. Each trusted diagnostic child runs under 512 MiB address space, 10 CPU seconds, a 25-second supervised deadline and 64 KiB regular-file limits. |
| Actual exact worker | Original private scalar chain with four independently verified steps, the unchanged 5 s and 128 MiB ceiling, verified readiness through exchange, reap/pipe closure, process-group absence, receipt hashes, and the independently checkable answer 7/15. These intervals cannot time the failing 3 s cancellation fixture retrospectively. |

The full merged and submitted numerical-cycle captures are available through their CI and public checkpoint. The retained local sample includes each native measurement, three exact worker receipts and their intermediate verifications. The standalone verifier checks the source and runtime identities, package pins, actual receipt bindings, reported cleanup, thread counts and timing consistency. Offline replay leaves execution authenticity and delay causality UNKNOWN. Treat elapsed times and resource use as observations on the measured hosts. [Local record](../evidence/numerical_cycle_001/startup.json) · [Cycle replay](../tools/numerical_cycle.py) · [Worker contract](DEVELOPER_WORKER.md)

On a separate Debian host, prepare the same pinned dependencies, run `tools/check_runtime.py`, the complete foundation suite, `tools/run_worker_examples.py` and the full numerical cycle. Preserve the clean revision, raw receipts, OS/kernel identity, run order and any failures. Confirm nominal and cancelled worker cleanup and the measurements on the computational worker. The external qualification remains open until those runs are available.

## R36 follow-up on the earlier Ubuntu timeout

The six R35 hosted startup diagnostics provide a comparison for the mapped CPython library read observed during the R33 timeout. On the PR host the three fresh-interpreter `hash_1.wall_ns` samples spanned 26.07–26.13 ms. On merged main they spanned 20.43–20.52 ms. All six recorded zero block-read bytes charged to the process in this stage. These measurements used the numerical runner's own Ubuntu hosts. The historical timeout occurred on a different runner while the confined exact worker was starting. The available measurements do not identify that timeout's cause. Recover `startup.json` for each event and compare `samples[*].native.stages.hash_1` with the corresponding `native.files` records before comparing other platforms. The R36 cycle repeats the same per-stage and actual exact-worker diagnostics under the existing admission deadlines. [R35 CI](https://github.com/drop0ne/atticus-scientific-computing/pull/37) · [Numerical cycle](NUMERICAL_CYCLE.md)

## Three-second cancel/recover measurements from R37

`tools/measure_exact_readiness.py` repeats the original 3,000 ms cancellation test three times with exactly the same request bytes, interpreter and worker. Each repeat includes the real post-cancellation arithmetic request, which must return −9/35. The parent timestamps launch and the worker's verified input acknowledgement with a monotonic clock. A separate parent thread samples the known child approximately every 25 ms until acknowledgement, with a ceiling of 130 samples. The worker and its input protocol are unchanged. The original supervisor enforces the wall deadline, beginning before the OS launch. The reported post-launch interval excludes time spent inside the launch call. All six processes must be reaped and their process groups absent.

| Interface | Measurement and limits |
| --- | --- |
| `observe(pid)` | Samples Linux state, allowlisted read targets, scheduler CPU and queue times in nanoseconds, and byte counters for the freshly launched child. Unavailable procfs counters are omitted. Paths, raw syscall arguments and environment contents are excluded. Asynchronous snapshots cannot establish the duration of a single read. |
| `measure_pair()` | Runs the exact fixture, records bounded pre-acknowledgement samples, both original receipts and elapsed times, and checks cleanup. The sampler can affect scheduling and may miss a short-lived event. |
| `check_samples(rows, launched, ack_elapsed)` and `verify(report, revision)` | Check source bindings, original request bytes, process controls, monotonic observations, the bounded post-launch acknowledgement interval, domain of every exported metric and the fresh exact result. Offline replay leaves execution authenticity and the historical delay cause unknown. |

The initial Debian trial could not enumerate a child through the kernel's per-thread `children` file. The corrected diagnostic receives the exact PID directly from the parent after the fixed launch. This works on kernels that omit that procfs entry. For a failed repeat the producer writes the available records with FAIL and stops the cycle. The parent decodes results at their matching source revision.

### Recover the initial sampling failure

The [original failed measurement](../evidence/exact_readiness_001_attempts/missing_children.json) keeps all three cancellation and recovery pairs. The sampling arrays are empty. The [attempt manifest](../evidence/exact_readiness_001_attempts/manifest.json) binds the exact bytes and gives the raw Git commit objects needed to recover the local producer from the public history. Public commit `41a65c5e0b57a74f49e5435e3df9ae46a99cc31a` has the identical original source tree. In a disposable clone with the full PR branch, run the following from the repository root. It checks the capture hash and reconstructs each local commit without checking out or executing its code.

```python
import hashlib, json, subprocess
from pathlib import Path

directory = Path("evidence/exact_readiness_001_attempts")
record = json.loads((directory / "manifest.json").read_bytes())
capture = record["capture"]
data = (directory / capture["name"]).read_bytes()
assert len(data) == capture["bytes"] and hashlib.sha256(data).hexdigest() == capture["sha256"]
for item in record["commit_objects"]:
    public = item["published_equivalent_tree_commit"] + "^{tree}"
    tree = subprocess.check_output(["git", "rev-parse", public], text=True).strip()
    raw = item["raw_commit_utf8"].encode("utf-8")
    assert raw.startswith(("tree " + tree + "\n").encode("ascii"))
    actual = subprocess.check_output(["git", "hash-object", "-w", "-t", "commit", "--stdin"], input=raw)
    assert actual.decode().strip() == item["sha"]
assert json.loads(data)["revision"] == record["producer"]
```
