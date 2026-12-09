# Bounded Linux numerical foundations and time evolution

ASC-WP-005A links the fixed numerical and physical workloads to a separately measured Linux native profile. The original NumPy one-to-four-dimensional trial and all 20 trusted exact developer operations remain available under their original contracts. Neither NumPy nor SciPy enters the exact worker.

| Fixed workload | Independent success criterion |
| --- | --- |
| Dense solve, dimensions 8 through 64 | Returned values meet both forward-error and backward-error criteria against manufactured references and actual binary64 coefficients. Expectations include singularity, overflow and underflow. [Dense functions](SCALED_DENSE_TRIAL.md) |
| Scalar and two-component adaptive decay | Actual RK45 trajectories satisfy independent absolute and relative global bounds at every requested time. Positivity, monotonicity, refinement and two negative controls are checked. [Time-evolution functions](TIME_EVOLUTION_TRIAL.md) |
| Sparse matrix-vector multiplication | Every entry in the fixed CSR operator and all nine returned products match an independently reconstructed integer stencil. [Sparse fixture](SPARSE_STENCIL_TRIAL.md) |

The R35 cycle also runs the fixed heat-conduction benchmark and preserves a separate heat receipt. Its eight files include the manifest. Older R34 archives retain the original seven-file format and replay at their own producer. [Heat benchmark](HEAT_ROD_BENCHMARK.md)

The R36 cycle adds the asymmetric rod, its cancellation/recovery suite and six individually bound plate runs. Replay checks the separate spatial and temporal orders from all six returned fields. A complete R36 archive contains 16 files, including the manifest. Each partial failed run retains the receipts that exist at its point of failure. An R35 checkpoint still recovers its original eight files and replays with the R35 verifier at its recorded producer.

R37 adds seven independently bound two-material plate partitions, interface-step cancellation and recovery, one fixed statistical trial and a synthetic measurement derived from that trial’s bound samples. The cycle runs the original exact-worker cancellation workload three more times and saves each cancellation, pre-acknowledgement observation and subsequent arithmetic recovery in `readiness.json`. Run the cycle from its producer checkout. For CI recovery, R37 uses the original byte counts, SHA-256 hashes and numbered `ASC_R37_FILE` and `ASC_R37_PART` log records. The separate installed Linux development-kit qualification uses the same framing with prefix `ASC_R37_DEVKIT`.

R38 adds six nonseparable heat partitions and three Gaussian copula partitions. Each selector retains its own original field or sample stream inside a single native response. The cycle checks the mathematical result at each partition and then uses all six fields for refinement and all three signed copula samples for the dependence study. A complete R38 archive contains 37 files, including the manifest. CI emits lossless `ASC_R38_FILE`/`ASC_R38_PART` records and the independent Linux development-kit receipt under `ASC_R38_DEVKIT`. An R37 checkpoint still restores its original 28 files.

R39 uses `ASC-NUMERICAL-CYCLE-6` for 58 fixed operations. It stores 62 capture files plus the manifest and a separate installed-SDK qualification. The indexed archive reader requires the published locator and the independently retained original capture inventory. Parallel historical formats keep their original inventories. [Thermal benchmark](../docs/UNEQUAL_DIFFUSIVITY.md) · [Student-t trial](../docs/STUDENT_T_COPULA.md) · [Local verification](../evidence/r39_verification/local.json) · [Original captures](../evidence/unequal_diffusivity_student_t_001/manifest.json)

## R40 cycle and source recovery

The local producer `19aee8d3bac46e9794591beb63f9e2b8880243f3` yielded 104 captures plus its manifest. Each finite selector uses the registered native envelope and the original per-process resource limits. The complete trial replays the steady rod first, then the layered transient histories and cancellation control, and independently verifies all 32 multivariate shards and their family. The grouped science and developer-kit archives each retain an event, producer, checksum index and exact inventory. Recover into a fresh directory and replay against the matching checkout. [Original capture inventory](../evidence/reusable_components_001/manifest.json) · [Independent checks](../evidence/r40_verification/local.json) · [Limits and examples](../docs/INTERNAL_SCIENTIFIC_COMPONENTS.md)

## Reproduce

Use a clean Git checkout on the pinned CPython 3.14.10 standard-GIL Linux x86-64 runtime with procfs and util-linux prlimit. The profile links its NumPy 2.5.5 and SciPy 1.18.1 wheel identities, license inventories and publisher proofs to the installation receipt. Space for a fresh venv, wheels and logs is required outside the checkout. Sources, fixtures and captures are public synthetic data. [Environment preparation](NUMERICAL_EVOLUTION_DEPENDENCIES.md) · [Native control checks](NATIVE_NUMERICAL_PROFILE.md) · [Debian scope and startup diagnostics](R34_RUNTIME_QUALIFICATION.md)

```sh
run_dir=$(mktemp -d)
python -I -B tools/prepare_numerical_evolution.py --venv "$run_dir/venv" --output "$run_dir/preparation.json"
python -I -B tools/numerical_cycle.py run --python "$run_dir/venv/bin/python" --preparation "$run_dir/preparation.json" --directory "$run_dir/results"
python -I -B tools/numerical_cycle.py verify --directory "$run_dir/results" --revision "$(git rev-parse HEAD)"
```

Pass `--wheel-dir /path/to/verified/wheels` to the first command for network-free setup. The runner verifies the selected environment, executes the controls first, and checks each scientific result before moving to the next operation. A failure stops the sequence and leaves the captures already written in the fresh results directory. The Linux CI job also publishes each available file's original length, SHA-256 and numbered gzip fragments. Every file has its own name and independent digest.

## Replay an archived run

The `revision` field in the manifest identifies the immutable producer. Obtain that commit in a clean checkout and supply the archived results directory separately. The verifier checks the producer tree and each individual capture. It replays resource and error dispositions as recorded, independently recomputes the mathematical checks and reconstructs startup-source bindings. Execution authenticity remains UNKNOWN in offline replay.

```sh
repo=$(git rev-parse --show-toplevel)
evidence="$repo/evidence/numerical_cycle_001"
producer=$(python -c 'import json,sys;print(json.load(open(sys.argv[1]))["revision"])' "$evidence/manifest.json")
replay=$(mktemp -d)
git worktree add --detach "$replay/source" "$producer"
(cd "$replay/source" && python -I -B tools/numerical_cycle.py verify --directory "$evidence" --revision "$producer")
```

The public R34 machine checkpoint indexes the submitted- and merged-revision CI jobs. It includes the complete merged numerical captures and recovery instructions. The R33 development report's filename example has a separate verified erratum and its original files are preserved. [R33 recovery correction](R33_ARCHIVE_RECOVERY_ERRATUM.md)

## Scope of acceptance

The candidate accepts only the fixed trusted fixture selectors. Each successful science receipt contains a typed result, a process receipt, and setup, computation, serialization and cleanup measurements. The Linux control qualification also covers a cancelled SciPy derivative evaluation followed by verified fresh execution. General native file reads during computation and native library loading before confinement remain open. Production dependencies, arbitrary inputs, remote/untrusted execution, Windows admission and reference-data approvals retain their separate gates.

In the R34 evidence below the scalar/vector problems are dimensionless. The spatial stencil has no temperature units or time integration. S1 must add a physical model, independently refined solutions, and energy or flux checks to support a heat-diffusion claim. [S1 entry criteria](SCIENTIFIC_ROADMAP.md)

## Measured Debian cycle

All six files replayed at clean producer `cefba31047a1965184f941095eafaa52d4ecdb3b`. Standard CPython 3.14.10 on Debian 13.7 x86-64 used the shared Linux 6.18.64 kernel. The manifest covers every original byte and records the immutable tree. [Evidence manifest](../evidence/numerical_cycle_001/manifest.json)

| Workload | Whole process (ms) | Launch to verified readiness (ms) | Native initialization (ms) | Result serialization and hash (ms) | Cleanup (ms) | Peak RSS (MiB) | Stored receipt (bytes) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense | 415.945 | 195.964 | 154.273 | 0.310 | 0.087 | 36.58 | 32,538 |
| Evolution | 1257.283 | 1121.026 | 1076.921 | 0.913 | 0.103 | 95.84 | 53,467 |
| Sparse | 674.520 | 632.108 | 583.276 | 0.246 | 0.072 | 55.98 | 14,391 |

The launch interval includes native initialization. Each table row describes one supervised process. Repeated costs for the scientific operations are retained inside each process receipt. Whole-process timings are observations on this host. Child peak RSS excludes the parent verifier.

| Dense SPD dimension, two right-hand sides | Median solve plus condition (µs, three runs) | Exact rational checks (ms) | Outward interval checks (ms) |
| ---: | ---: | ---: | ---: |
| 8 | 46.69 | 0.632 | 0.128 |
| 16 | 42.32 | 1.856 | 0.237 |
| 32 | 56.86 | 6.802 | 0.763 |
| 64 | 182.06 | 25.369 | 2.670 |

At 64 interior points the spatial operator used 190 nonzeros, with 2,540 bytes for CSR buffers and 32,768 bytes for the dense buffer. Each of nine products was timed five times in each representation and checked against exact integer differences. This supports the fixed spatial stencil needed for S1. Evidence for sparse factorization or a time-dependent physical solution remains open.
