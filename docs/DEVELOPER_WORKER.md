# Supervised local arithmetic

`asc.dev_worker.run_trusted(payload, *, cancel=None)` runs one reviewed synthetic request in a fixed worker and returns a measured Python dictionary. Use the project's pinned CPython, standard GIL, Linux x86-64 LP64, a mounted procfs and the host's `/usr/bin/prlimit`. Run from a trusted checkout with trusted OS and interpreter installations. The developer controls the local process, code and data. Public callers, hostile Python programs, dynamically loaded backends, shared-service use and production dispatch remain outside this execution scope.

From the repository root, run the four fixed examples and the enforcement tests. On pinned Linux, the worker runner also records five cancellation and recovery pairs. Each pair keeps the original 3,000 ms and 128 MiB per-process budgets. The receipt includes the child input acknowledgement, each process’s status, error code, limits, exit status, CPU and memory measurements, cleanup observations, and the fresh computation of $1/7 - 2/5 = -9/35$. A failed pair fails the gate.

```sh
python tools/check_runtime.py
python tools/run_worker_examples.py
python -m unittest discover -s tests -p test_dev_worker.py -v
```

For a single addition in a Python session, pass the exact request bytes.

```python
from asc.dev_worker import run_trusted

payload = (
    b'{"schema_version":"0.1","request_id":"add-1",'
    b'"capability_id":"math.rational.add","capability_revision":"1",'
    b'"arguments":{"a":{"type":"rational","numerator":"1","denominator":"2"},'
    b'"b":{"type":"rational","numerator":"1","denominator":"3"}},'
    b'"precision":{"mode":"exact"},"assumptions":[],'
    b'"limits":{"wall_time_ms":3000,"memory_bytes":134217728}}'
)
record = run_trusted(payload)
assert record["status"] == "SUCCESS", (record["status"], record["code"])
assert record["output"] == {"type": "rational", "numerator": "5", "denominator": "6"}
```

A local `threading.Event` supplied as `cancel` stops the worker when set. Malformed or oversized requests raise `ContractError` before launch. A schema-valid request to an unsupported operation or revision, an invalid argument domain or a reduced scalar exceeding the wire bound produces an error record with no output. Windows and other unsupported platforms return `UNAVAILABLE / UNSUPPORTED_PLATFORM`. A mismatched Linux interpreter returns `UNAVAILABLE / UNSUPPORTED_RUNTIME`. Missing OS controls or a memory ceiling too small for startup deny arithmetic.

A Linux address-space budget smaller than one system page returns `UNAVAILABLE / CONTROL_UNAVAILABLE` before launch. The receipt records a null worker PID.

## Control boundaries

The supervisor intersects the request's limits with ASC's checked-in ceiling. The default ceiling is 5 seconds, 128 MiB of virtual address space, and 65,536 bytes for combined worker output. The limits cover one worker. Supervisor validation, source measurement and independent verification run in the trusted parent.

| Control | Enforcement and observable evidence |
| --- | --- |
| Memory | The fixed util-linux launcher lowers both soft and hard `RLIMIT_AS` before exec of Python and disables core dumps. The child reads both values back. A fixed allocation exceeding the ceiling must fail. Per-process virtual address space and sampled resident memory are different quantities. |
| Time and cancellation | A monotonic deadline covers process launch and pipe handling. Nonblocking selector I/O lets the supervisor check the deadline and local cancellation while reading stdout and stderr together. Once stopped, the supervisor kills the private process group and reaps the worker. Scheduling and cleanup can extend the reported duration past the deadline. |
| Process tree | The supervisor creates a fresh session. The child requests and reads back `PR_SET_PDEATHSIG=SIGKILL`, checks its parent PID and verifies a single bootstrap thread. The filter denies all process/thread creation, exec and group changes. A harmless fork probe must return EPERM before any input is read. The one-member worker group is killed before reaping so its PID stays reserved through cleanup. |
| Files and network | The fixed isolated, no-site worker preloads reviewed code and measures trusted files. It closes inherited and bootstrap-opened descriptors other than its three pipes. It then requests `no_new_privs` and installs an x86-64 seccomp filter. The filter allows pipe I/O, allocator calls, time/sleep, signal return and exit. Unlisted calls return EPERM. Foreign architectures terminate. Actual file-open and socket-creation probes must return EPERM. The bootstrap itself needs filesystem access to load Python and read the reviewed sources. |
| Environment | No caller environment entries are forwarded. A shared-Python build may receive one bootstrap loader directory derived from the trusted interpreter prefix. The worker clears bootstrap and locale settings before filtering. Its allowlist during arithmetic is empty. |
| Byte limits | Input is bounded by the v0.1 request validator. The supervisor reads at most the remaining combined pipe budget plus one sentinel byte to detect overflow and abandons the run on overflow. Serialized result size is checked independently. |

The supervisor invokes fixed programs without a shell. The worker uses a strict default-deny syscall allowlist for this single-purpose program. Compromised hosts or checkouts, malicious native code, alternate kernel ABIs, arbitrary plugins, side channels and aggregate multi-job resource accounting require separate review. A kernel or interpreter change requires reproducing control evidence on that build.

Linux documents the address-space limit, syscall filtering and the launcher. The external host program `prlimit` comes from util-linux, whose upstream source file carries GPL-2.0-or-later. ASC invokes the installed program and records its binary digest. The Linux implementation uses Python's standard library and Linux UAPI constants. [getrlimit(2)](https://man7.org/linux/man-pages/man2/getrlimit.2.html) · [Linux seccomp filters](https://docs.kernel.org/userspace-api/seccomp_filter.html) · [prlimit(1)](https://man7.org/linux/man-pages/man1/prlimit.1.html) · [util-linux prlimit source](https://github.com/util-linux/util-linux/blob/master/sys-utils/prlimit.c)

## Reading a development record

The `ASC-DEV-WORKER-1` record identifies a trusted development arithmetic run or a control probe. The supervisor computes `request_sha256` from the exact request bytes. A validated terminal reply adds the matching digest computed by the child as `worker_request_sha256`. Interrupted runs and missing or mismatched replies leave that field null. Whitespace changes the digest. The readiness frame identifies the interpreter executable, mapped libpython where present, worker and supervisor source, arithmetic modules, policy and launcher. The supervisor independently reads and compares those hashes and checks every required control fact. These measurements identify local bytes. Source authenticity, reproducible builds and attestations remain separate questions.

`usage` contains monotonic elapsed nanoseconds, one-child Linux `wait4` peak RSS converted from KiB to bytes, user/system CPU seconds, observed pipe byte counts, worker PID and exit code. Peak RSS is the kernel's child high-water statistic across process startup and exit. Pipe counts cover the bytes observed up to the first excess byte. A denial before launch has no worker PID or child resource measurements. A failed launch or missing ready frame has no verified control facts.

The supervisor checks each completed arithmetic output against integer cross-products or Euclid's algorithm and validates the canonical output representation. An incorrect equality yields `VERIFICATION_FAILED`, a mathematical `FAIL` and no accepted output. The numerical approximation, physical and empirical dimensions are `NOT_APPLICABLE` for exact dimensionless arithmetic. A stopped or unavailable worker leaves scientific checks at `NOT_RUN`. The synthetic fixture validator and production preview keep their separate contracts.

`run_probe(kind, payload, *, cancel=None, started=None)` accepts one of six fixed local workload names, `timeout`, `memory`, `flood`, `io`, `descendant` or `environment`. The names select reviewed test code only in this local test function. Protocol requests cannot select a diagnostic workload. The same supervisor, hard limits and startup checks apply. For the timeout probe, a fresh local `threading.Event` passed as `started` signals when the confined child acknowledges the SHA-256 of its input just before its fixed wait. A caller may then set a separate cancellation event. An interrupted probe has no terminal reply. Its `worker_request_sha256` stays null. Probe success reports observations and makes no mathematical claim.

`measure_identity()` reads only the fixed execution prerequisites and returns their SHA-256 identities and runtime facts. Source hashing cost is linear in the size of those files. A mid-run source change that alters an identity invalidates the receipt. Keep a trusted, stable checkout for the duration of a run.

The cancellation fixture starts its caller thread after the supervisor checks both the child's ready frame and its exact-input acknowledgement. If that probe reaches its deadline with zero stdout, `usage.pre_ready_readback` records the available task state, seccomp and I/O counters, syscall number and wait class from the live PID before reaping. Missing fields indicate unavailable procfs observations. On x86-64 read syscall 0, `read_target` reports a closed public artifact label or `UNKNOWN`. The supervisor checks one descriptor of its own diagnostic child and repeats the syscall snapshot to discard a changed descriptor. Labels cover the launcher, the running CPython executable, configured libpython, the math/fractions modules, and the fixed worker source closure. It does not open the descriptor's target, read target bytes or export raw paths or syscall arguments. The original deadline outcome remains `DEADLINE_EXCEEDED`.
