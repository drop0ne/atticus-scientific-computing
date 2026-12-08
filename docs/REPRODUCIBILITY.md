# Academic attribution and reproducibility

ASC is an unreleased scientific research prototype with verified developer capabilities; target `0.1.0-alpha.1`. See [project maturity](PROJECT_STATUS.md). Cite Jacob Dougherty, *ATTICUS Scientific Computing*, repository https://github.com/drop0ne/atticus-scientific-computing, with the exact Git commit or future released version and retrieval date. Use [CITATION.cff](../CITATION.cff) for metadata. No DOI, ORCID, release date or peer-reviewed validation is asserted. Cite relevant original algorithm, mathematical/physical reference edition and upstream software independently of ASC. Preserve the Apache-2.0 LICENSE and NOTICE; imported libraries and datasets retain their own applicable terms. The existing SymPy/mpmath wheels are CI evaluation artifacts, not vendored code or production dependencies. Preserve their release licenses and bundled notices as specified in [SYMBOLIC_TRIAL.md](SYMBOLIC_TRIAL.md) and [RELEASE_ACCEPTANCE.md](RELEASE_ACCEPTANCE.md). A source license is not a data license.

## Reproduce the verified foundation

For the ASC-WP-005A trusted Linux benchmark, the frozen workload, separate in-process baseline, full worker receipts, cost breakdown and commands for running and replaying the three repetitions are in the [research reuse benchmark](RESEARCH_REUSE_BENCHMARK.md).

Use an authorized checkout at an immutable commit, standard CPython 3.14.10 x64, a clean understood worktree, and record OS/architecture/toolchain. Run:

```sh
python tools/check_runtime.py
python tools/validate_state.py
python -m unittest discover -s tests -v
python tools/resume.py
```

These commands validate the foundation and synthetic fixtures. The separate locked symbolic trial requires an authorized disposable environment and network access to the reviewed PyPI artifacts; see the exact trial instructions. The explicit reference acquisition trial is separate, uses fixed public source URLs, and records metadata rather than redistributing data. [Observed reference receipt registry](../state/reference_artifact_receipts.json) stores the initial hashes; rechecks compare against those observations and stop on mismatch. Matching bytes do not prove publisher authenticity or dataset approval.

For every future result, record exact input bytes and hash, mathematical domain, assumptions, units, precision, algorithm, actual backend/toolchain and locked artifact versions, seed if applicable, platform, resource controls and measured usage, reference edition and source identities, independent benchmark expected values and tolerances, actual check results and limitations. Preserve the negative and inconclusive results. Store raw private inputs and any restricted reference artifacts only in separately authorized locations. Verification of software, mathematical statements, physical consistency and empirical confirmation remain separate. Distinguish exact reproduction, independent implementation and independent scientific replication.

The construction packet [ASC-CONSTRUCT-001](WORKSPACE_CONSTRUCTION_001.md) records the scope and evidence for the trusted executable milestone. No publication or package release is authorized by this guide.

## Exact development arithmetic

From the repository root, run `python tools/run_arithmetic_examples.py` and `python -m unittest discover -s tests -p test_dev_arithmetic.py -v`. The examples capture reviewed inputs and analytic answers. The tests also compare rational outputs by integer cross-products and GCD by a repeated-remainder implementation. [Function reference](DEVELOPER_ARITHMETIC.md).

## Measured Linux worker

Run `python tools/run_worker_examples.py` under the pinned interpreter. Compare request digests and exact values with the [recorded Linux sample](../evidence/construction_001/linux_worker_examples.json). Timings, RSS, kernel and binary identities depend on the host. The [worker documentation](DEVELOPER_WORKER.md) defines each control and measurement. Foundation CI prints a fresh receipt for its exact revision on both platforms. Windows records denial. Read both workflow matrices and the current public checkpoint before attributing a result to a particular commit.

## Windows Job Object trial

Run `python tools/run_windows_job_trial.py` from the repository root. Retrieve the receipt for the tested revision from the Windows foundation job log. [Trial scope and interpretation](WINDOWS_WORKER_CONSTRUCTION.md).

## Windows access checks

Run `python -m asc.dev_windows_appcontainer` on the pinned Windows host. Read the token, file, loopback and cleanup observations independently. The [AppContainer guide](WINDOWS_APPCONTAINER_TRIAL.md) describes the supported status values and historical failures.

The [fixed Windows GCD example](WINDOWS_COMBINED_GCD.md) runs with `python -m asc.dev_windows_combined` on pinned Windows x64. The source, executable identities, native measurements and independent mathematical verdict are in its JSON output.

Reproduce the [Windows CPython arithmetic trial](WINDOWS_PYTHON_ARITHMETIC.md) from the exact checkout. Compare typed values and request digests across runs. Read each run’s process identifiers, times and memory measurements from its own receipt.

Run `python -m unittest discover -s tests -p test_dev_polynomial.py -v` and `python -m unittest discover -s tests -p test_dev_matrix.py -v` from the pinned checkout. Run `python tools/run_symbolic_trial.py` for the original 11 and four further fixed calculus cases.

Run `python tools/run_local_math_examples.py` to reproduce all 20 exact operation IDs and 21 advertised capability-revision contracts with the interface and platform semantics from the [SDK guide](LOCAL_INTERFACE.md).

## Held Windows default-deny candidate (R29/R30)

The [candidate guide](WINDOWS_DEFAULT_DENY_PROFILE.md) distinguishes successful hosted diagnostics, offline receipt replay and actual admission. The [peer lab guide](WINDOWS_DEFAULT_DENY_PEER_LAB.md) requires a verified disposable offline Hyper-V host and guest. On build 26100 the final PR #31 merged measurements passed four required localhost cells, two supplemental mapped-loopback cells and 37 filesystem/handle/environment checks per arithmetic case; all eight lifecycle checks passed. The six required routed cells were NOT_RUN, so ordinary candidate execution remains refused. Reproduce on the intended target with the exact source/runtime, strict peer requirement and a separately prepared repeat. Preserve each original native receipt's bytes and integer timestamps, audit and cleanup evidence, failed attempts and explicit per-build admission review. Do not run privileged diagnostics on ordinary production or personal systems. At that historical milestone, 19 Linux developer capabilities were available within their trusted local scope; no new production or reference-data approval follows.

## R33 Linux scientific foundation

The [construction state](../state/workspace_construction.json) records the SHA-256 digest, exact byte length and producer revision for each of the three Linux scientific reports. Use the corresponding producer checkout and the pinned interpreter to replay historical files. [Research reuse](RESEARCH_REUSE_BENCHMARK.md) covers versioned exact outputs. [Scalar composition](SCALAR_CHAIN_TRIAL.md) covers per-step checks and resource measurements. [Numerical dense solve](NUMERICAL_F1_TRIAL.md) gives the locked wheel, provenance, offline installation and quantitative reference checks. [Debian foundation](DEBIAN_FOUNDATION.md) specifies the userland and host kernel for the recorded native runs.

The Ubuntu foundation log publishes the original research report in numbered `ASC_REUSE_PART` fragments. For the composition and numerical reports, concatenate the base64-decoded `ASC_TRIAL_PART` fragments for each named trial in numeric order. Check exact byte size and SHA-256 against its `ASC_TRIAL_FILE` line. Both public checkpoint records are linked from the merged PR.

## R34–R36 scientific cycle

[Fixed numerical cycle](NUMERICAL_CYCLE.md), [1D rod](HEAT_ROD_BENCHMARK.md), [asymmetric rod](ASYMMETRIC_ROD_BENCHMARK.md) and [2D plate](HEAT_PLATE_BENCHMARK.md) describe the actual computed fields and independent checks. R36 retains 16 captures per hosted event; replay each event at its exact producer. [Public R36 machine checkpoint](https://drive.google.com/file/d/1SpeVMmOVOP0d1n3KjUkhtXejKmVkqzMd/view). Do not overwrite archived historical bytes. The new [statistical roadmap](STATISTICAL_BEHAVIORAL_ROADMAP.md) specifies seed and parameter provenance; no new statistical trial has been run.
