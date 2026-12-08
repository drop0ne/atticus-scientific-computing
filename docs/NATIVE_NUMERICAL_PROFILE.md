# Fixed native numerical profile

The Linux x86-64 profile runs the repository's reviewed dense, sparse, time-evolution and dimensional rod and plate fixtures on standard CPython 3.14.10. Candidate admission for ordinary numerical dispatch is **HOLD**. The exact ASC-LOCAL-1 worker uses its own policy. Only a trusted developer can select the pinned, independently prepared trial environment.

## Running and checking a fixture

From the pinned repository checkout, run the dependency preparation procedure and use its venv interpreter. Choose a fresh evidence filename. The supervisor binds the finite operation ID, the worker independently checks the canonical input bytes and the supervisor checks the returned digest. The outer envelope retains the inner numerical report under `result`. Its units, shapes, precision, assumptions, tolerances and mathematical checks are specified by that operation. The worker accepts no equation strings, filenames, arbitrary scripts, executable arguments or externally supplied arrays. [Dependency preparation](../tools/prepare_numerical_evolution.py) · [Fixed trial entry point](../tools/run_native_science.py)

```sh
python tools/run_native_science.py --python /path/to/pinned/venv/bin/python --operation controls --output controls.json
python tools/run_native_science.py --python /path/to/pinned/venv/bin/python --operation dense --output dense.json
python tools/run_native_science.py --python /path/to/pinned/venv/bin/python --operation sparse --output sparse.json
python tools/run_native_science.py --python /path/to/pinned/venv/bin/python --operation evolution --output evolution.json
python tools/run_native_science.py --python /path/to/pinned/venv/bin/python --operation heat --output heat.json
python tools/run_native_science.py --verify evolution.json --revision "$(git rev-parse HEAD)"
```

The producer records the SHA-256 of its fixed code and dependency inputs and its Git tree. Strict envelope replay checks those digests against the immutable Git files at the supplied producer revision. Retain the dependency installation report and use the independent scientific verifier for the inner dense, sparse, evolution or heat report. Offline replay leaves execution authenticity UNKNOWN. The child’s binary64 solutions and the kernel’s control observations have separate acceptance criteria.

## Execution and control qualification

The trusted launcher starts one isolated Python interpreter in a new process group via util-linux prlimit. It sets equal hard/soft limits of 512 MiB virtual address space, 10 CPU seconds, 64 KiB per regular file, and zero core bytes. An absolute monotonic deadline covers startup, numerical execution and result exchange (25 s). The child checks the limits and loads the pinned libraries before evaluating a fixture. Numerical package import plus fixture-module bootstrap is timed separately. The child requests a parent-death signal, checks its parent identity and requires a single Linux task before installing the x86-64 seccomp filter. No fixture input is transferred until the supervisor validates the ready frame. There is a 512-byte protocol request cap, 64 KiB aggregate stdout cap and independent 8 KiB stderr cap. The largest of the original three scientific result streams was below 50 KiB. The separate supervisor envelope carries additional source bindings and measurements. Its replay input limit is 192 KiB. The supervisor discards diagnostics after counting bounded bytes. Failure rows preserve the failed stage's available readiness and terminal observations.

The computation filter permits read-only file opens, memory management, clocks, signals, process introspection and pipe output. On the computation process, a harmless synthetic read succeeds, an attempted file creation and unconnected IPv4/IPv6 socket creation return EPERM, and a fork returns EPERM. The filter denies process and thread creation and program execution. Both NumPy and, for sparse, evolution and heat, SciPy BLAS query functions must report one thread. The supervisor samples the child’s Linux task count, with separate observations after request acknowledgement. Startup before the filter and filesystem reads outside a confined data root remain open admission prerequisites. No external connection is attempted. Filter installation or failed readbacks stop request transfer. The single-threaded, trusted-fixture profile has no general host-filesystem or hostile native-code admission.

Each launched child is killed as needed and reaped with wait4. Cleanup records the exit disposition, peak resident bytes, CPU usage, closed pipes and the absence of the process group. Timing fields distinguish native initialization, launch to verified readiness, protocol exchange, child computation with fixture verification, child result serialization and hashing, and supervisor cleanup. CPU limits apply per process. The fixed child cannot create further processes after readiness. The wall deadline triggers termination, and final wait/reap latency is measured separately. The live control report belongs to its recorded host and interpreter.

`controls` runs 13 fixed child invocations, including successful recovery. It checks the exact observed error after requesting excessive memory, EFBIG and the actual size of a pre-opened synthetic file at its ceiling, and forced termination at a one-second hard CPU budget. Other trials independently exceed each protocol pipe limit, exceed the shorter 1.5 s qualification deadline during a fixed wait, cancel after an acknowledged request and reject malformed, unsupported or oversized requests before numerical work. A second cancellation trial enters SciPy's actual RK45 right-hand side, samples (t, u, u′) = (0, 1, −1) and pauses at that synchronization point. The supervisor terminates and reaps that process. A fresh confined worker then completes successfully. Complete numerical trajectories and solver-specific failures are measured separately by the evolution fixture.

## Interfaces

| Function | Inputs and output | Failure and independent check |
|---|---|---|
| `run(python, operation, cancel=None)` | Absolute or relative trusted venv interpreter, one fixed operation, optional local event. Returns a versioned JSON envelope with host, source, byte bindings, resource observations and fixture report. | Unsupported platform or role is rejected before launch. A cancellation, deadline, malformed child frame or scientific failure produces a failed scientific envelope; qualification expects specific failures for their exact probe. |
| `verify(report, revision=None)` | One decoded, bounded envelope and optional exact producer Git commit. Checks the operation's fixed request, observed limits/controls, digests, measured timing, error outcomes and cleanup. | Raises a validation error on mismatches. Supply the full revision for archive verification. Each mathematical verifier independently evaluates the inner result. |
| `check_case(row, role, result=None)` | One fixed operation's supervisor observations and its typed result, when applicable. Durations use nanoseconds or separately labelled seconds, sizes use bytes. | Tests the outcome against the fixed role; reproduces canonical byte bindings and checks expected rejection, control and lifecycle measurements. No scientific promotion follows from a process exit. |


The fixed `heat` selector loads the reviewed SciPy sparse linear algebra module and verifies one preregistered physical model. Its request and result use the same supervised limits as the preceding scientific workloads. Numerical acceptance checks all six histories. Ordinary solver dispatch remains held. [Rod model and evidence](HEAT_ROD_BENCHMARK.md)

## R36 spatial requests and cancellation

`asymmetric` returns the six unequal-boundary rod histories in a single request. The rectangular plate uses six separate worker processes. Their only accepted selectors are `plate_space_1` through `plate_space_3` and `plate_time_1` through `plate_time_3`. Each request returns its complete field with its mesh and observation times. The input cannot select dimensions, equations or step counts. Each child checks its fixed fixture and each supervisor receipt binds the canonical request and exact result bytes. For every successful numerical operation, replay reconstructs the complete ready, bound and result frames and compares their byte count, including newlines, to observed stdout. [Asymmetric rod](ASYMMETRIC_ROD_BENCHMARK.md) · [Rectangular plate](HEAT_PLATE_BENCHMARK.md)

`spatial_controls` starts the seven-interior-node, 512-step rod and waits for the first completed linear solve. The child reports the first interior temperature in kelvin. The supervisor independently checks the step index and sample against the registered discrete reference before cancelling. It requires terminal signal 9, closed pipes, absence of the process group and a successful request in a fresh process. The full-cycle gate requires these observations before any plate partition. The original control suite still measures its 13 invocations.

| Interface | Input, result and verification |
| --- | --- |
| `input_paths(operation, schema)` | Maps a fixed operation and envelope revision to the exact code, fixture and dependency files to hash. Field values and numerical tolerances come from the separately hashed fixture. Strict replay rehashes the original Git files. |
| `check_thermal_step(role, observation)` | Takes a completed integer step and one binary64 interior temperature in kelvin. The independent modal verifier checks both before the supervisor accepts the cancellation milestone. |
| `verify_spatial_studies(directory)` | Reads the six bound captures in a cycle directory and passes their complete computed results to the independent verifier. It prints measured refinement and error statistics or raises on any missing or inconsistent partition. |

## Material interface and statistics

The seven registered `interface_*` requests each return a complete fixed two-material field history. A fresh `interface_controls` sequence enters the real first time step, reports the lower-left cell temperature in kelvin and blocks. The parent compares the observation with the scalar interface reference before cancellation, termination and recovery. The statistical selector `statistics` imports the reviewed NumPy random module at startup. It accepts the fixed seeded fixture only. The parent checks the bound samples before running the separate measurement adapter. Both selectors use the original process, pipe, memory, CPU, file and wall-time ceilings. Strict replay binds the distinct source closure for each result to its immutable producer. Historical V1 and V2 envelopes retain their respective source closures.

## Nonseparable heat and Gaussian copula trials

Each R38 selector identifies one fixed registered partition. The six `nonsep_space_*` and `nonsep_time_*` selectors preload the reviewed sparse linear solver. The three copula selectors (`copula_negative`, `copula_independent`, `copula_positive`) preload NumPy random and SciPy special functions. Each process must report one Linux task and one thread from both pinned BLAS libraries. Per-case replay checks the complete numerical field or stream from the request-bound result frames. Combined replay requires each distinct operation before accepting the study. Existing strict bounds, source-closure verification and ordinary-dispatch holds also apply to these partitions. Archives from earlier versions replay from their corresponding producer.
