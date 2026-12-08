# Fixed numerical trial dependency profile

The adaptive time-evolution trial uses SciPy's initial-value solver. The scaled dense trial uses NumPy's existing dense linear algebra. The separate Linux profile keeps the R33 NumPy wheel and adds SciPy to the isolated scientific environment. The orchestration interpreter remains standard-GIL CPython 3.14.10. This review authorizes fixed synthetic trials under the current construction assignment. Redistribution, ordinary native dispatch, untrusted input and production release each require their existing approvals.

## Reproduce the installation

Use Linux x86-64 with glibc 2.27 or later, procfs, the pinned Python with venv and ensurepip, and Git. Choose a new environment directory and a new receipt filename. Setup needs write access there and in its temporary directory. Online setup reads the two fixed reviewed HTTPS wheel URLs. Offline setup reads the two named wheels from the supplied directory. The launcher checks size, SHA-256, packaged metadata and license files before installing. Pip uses only those files with mandatory hashes, dependency resolution disabled, and no package index. The receipt records the actual imports and environment. [Installation tool](../tools/prepare_numerical_evolution.py) · [Hash lock](../requirements/numerical-evolution-linux-x86_64.txt) · [Portable artifact manifest](../evidence/numerical_evolution_001/artifacts.json)

```sh
python -I -B tools/prepare_numerical_evolution.py --venv /tmp/asc-science --output preparation.json
# Alternative for a new installation with the two already-downloaded wheels
python -I -B tools/prepare_numerical_evolution.py --venv /tmp/asc-offline --wheel-dir /path/to/wheels --output preparation-offline.json
python -I -B tools/prepare_numerical_evolution.py --verify preparation.json --revision "$(git rev-parse HEAD)"
# Pre-execution check of the specific environment passed to the numerical cycle
python -I -B tools/prepare_numerical_evolution.py --verify preparation.json --revision "$(git rev-parse HEAD)" --check-environment /tmp/asc-science/bin/python
```

The installation is a trusted provisioning step outside the computation worker. It starts a fresh venv without system-site-packages, checks the dependency graph with pip, imports NumPy and SciPy's solve_ivp, checks both runtime source revisions, and records one Linux task after import with both bundled OpenBLAS libraries loaded. The receipt includes end-to-end preparation nanoseconds. A replay checks the two artifact records, the archived attestations, observed values and the producer's source blobs. It cannot authenticate a prior native execution or establish continued integrity of an editable installed environment.

### Verify the environment selected for execution

The preparation-2 receipt binds two file inventories and the observed base CPython executable and mapped libpython hashes. Before launching the fixed workloads, the cycle compares the actual selected interpreter and installed scientific bytes with the preparation receipt and the pinned wheels. The check runs in the trusted supervisor and reads the proposed environment before running the science interpreter. The selected venv/bin/python must link to the same pinned interpreter used by the supervisor. An equivalent freshly prepared environment with the same verified bytes can be used.

| Wheel payload | Files checked | Uncompressed bytes checked | SHA-256 of canonical member inventory |
|---|---:|---:|---|
| NumPy | 923 | 52,679,992 | `05f6a55b278081084b212770dd07f21e7f5bb1a6280cc1b3ea7144f388f3c50d` |
| SciPy | 1,431 | 111,739,384 | `db188a30cec8b30622b09d4553b640b1ef64c8c1a6fd64fbc04dc3591a746f5f` |

For each wheel the preparer measures original member bytes directly from the frozen wheel and constructs a canonical ASCII JSON object mapping relative POSIX names to SHA-256 digests, sorted by key with no extra whitespace. The installed check independently builds the same mapping for the scientific package, its vendor-library directory and its original dist-info files. Pip rewrites RECORD and adds its own INSTALLER and REQUESTED metadata. These generated files are excluded from the original wheel mapping. Scientific files are identified from their actual content independently of the installed RECORD. Pip entry-point launchers in venv/bin are outside the numerical import path. Pip itself is trusted bootstrap software and is never the computation backend.

The preparation installs scientific wheels without bytecode compilation and numerical invocations use isolated Python with bytecode writes disabled. The comparison rejects additional or replaced scientific source, extensions, cached bytecode, vendor libraries, or import files. It checks pyvenv.cfg, isolated site layout, unexpected site entries such as .pth hooks, and the interpreter link. Native workers use their controlled loader environment. The operating system, standard library, approved source checkout, provisioner and filesystem must remain trusted. A live match is a point-in-time observation. It cannot establish continued integrity against concurrent modifications. Keep a qualified environment private to the fixed trial. A previously qualified venv in which an ordinary invocation wrote bytecode will need a fresh preparation.

A local Debian check on a newly provisioned environment matched all 2,354 installed original members. Separate reversible mutations changed one byte of the SciPy entry module and the bundled SciPy BLAS library, then added a sitecustomize.py, a .pth file, an extra SciPy integration module, and a .pyc file in six individual trials. Each preflight returned INVALID without executing the altered dependency. Restoring the original bytes returned MATCH. The archived clean run and these controlled falsifications serve different purposes.

## Wheel, dependency and source identity

Reviewed on 2026-12-08. The two wheels have standard cp314 ABI and x86-64 manylinux 2.27/2.28 tags. SciPy 1.18.1 requires Python 3.12 or later and NumPy in [2.0.0, 2.8). NumPy 2.5.5 requires Python 3.12 or later and has no required Python distributions. Pip is a venv bootstrap tool. Both distribution metadata and a clean physical installation established the direct graph. SciPy test, documentation and development extras were omitted.

| Wheel | Published bytes | SHA-256 | Verified upstream release commit |
|---|---:|---|---|
| NumPy 2.5.5 | 15,718,051 | `c48960d420e90cf305cb1fde0d4e6082cc90512cda87a9acf0b6e04e91cf4abe` | `afcbc6d21a88a7b59c5bfe115198e24ed51b3dae` |
| SciPy 1.18.1 | 35,329,183 | `ac0333bdf38309aa3dcbe7e3fa7ea29e7a2c37c6ea306a757b700ded8e4596ad` | `e4e854eaa8f18d807cd3496028e257e36caa93cc` |

The annotated NumPy tag v2.5.5 has object ID `6600eb2f42a5407ed6ef4681d043ebc8d1911c06`. SciPy v1.18.1 has tag object ID `c2df8ace0d9859f090e79058b2bd2ffc584f19e6`. Both resolved to the exact revisions reported by the installed wheels. The GitHub API reported valid tag signatures on readback. [NumPy tag](https://api.github.com/repos/numpy/numpy/git/tags/6600eb2f42a5407ed6ef4681d043ebc8d1911c06) · [SciPy tag](https://api.github.com/repos/scipy/scipy/git/tags/c2df8ace0d9859f090e79058b2bd2ffc584f19e6) · [NumPy on PyPI](https://pypi.org/project/numpy/2.5.5/) · [SciPy on PyPI](https://pypi.org/project/scipy/1.18.1/)

## Signed publisher evidence

A separate verification environment used pypi-attestations 0.0.32, sigstore 4.6.0, tuf 7.0.1 and cryptography 51.0.1. Both signed PyPI provenance bundles verified against the corresponding wheel using Sigstore's production verifier in offline mode. The packaged production trusted_root.json SHA-256 was `6494e21ea73fa7ee769f85f57d5a3e6a08725eae1e38c755fc3517c9e6bc0b66`. Offline mode disables fresh TUF updates. Using the NumPy repository as the expected SciPy publisher failed verification. This publication evidence scopes identity to the wheel and workflow. Independent scientific verification still applies.

| Distribution | GitHub publisher and environment | Original publisher bundle |
|---|---|---|
| NumPy | numpy/numpy-release, wheels.yml, pypi | [R33 publisher record](../evidence/numerical_f1_001/pypi_provenance.json) |
| SciPy | scipy/scipy-release, wheels.yml, pypi | [SciPy publisher record](../evidence/numerical_evolution_001/scipy_pypi_provenance.json), 10,100 bytes, SHA-256 `22e39838b244a83cdeb968357f5c2455264564f3c86bb49dc6a3aded1f4a9dac` |

Repeat detached signature verification using these commands in a separate tooling environment. Installation and report replay recheck the frozen publisher bundle hashes and exact subjects. Replaying the preparation receipt does not refresh trust roots or repeat the cryptographic certificate check. [PyPI attestations](https://docs.pypi.org/attestations/)

```sh
pypi-attestations verify pypi --offline --provenance-file evidence/numerical_f1_001/pypi_provenance.json \
  --repository https://github.com/numpy/numpy-release /path/to/wheels/numpy-2.5.5-*.whl
pypi-attestations verify pypi --offline --provenance-file evidence/numerical_evolution_001/scipy_pypi_provenance.json \
  --repository https://github.com/scipy/scipy-release /path/to/wheels/scipy-1.18.1-*.whl
```

## Native closure and licenses

Inspected ELF DT_NEEDED entries for the 20 NumPy and 111 SciPy shared objects, including versioned library members. The reviewed manifest records every distinct dependency name and every bundled vendor library's bytes by SHA-256 and direct shared dependencies. SciPy bundles a different OpenBLAS runtime from NumPy's ILP64 library, two named libgfortran builds and two libquadmath builds. The aggregate external ELF requirements include glibc and its loader, libstdc++, libgcc_s and zlib. Trial SciPy imports on Debian 13.7/glibc 2.41 mapped both BLAS builds and the bundled Fortran/quadmath libraries. The Debian package database in this container could not confirm minimal package ownership. Candidate package names for a clean Debian installation are libc6, libstdc++6, libgcc-s1 and zlib1g. Verify these on an independently provisioned installation. Thread count after importing libraries measures the sample instant. Computation-time observations belong to individual trial receipts.

NumPy's unchanged 17-file license inventory is covered by the R33 review. SciPy's METADATA includes free-text license terms. In this wheel the distribution-level LICENSE.txt and the four additional notice files are outside a PEP 639 licenses directory. The per-file hashes are retained in the artifact manifest. SciPy carries its BSD-style three-clause terms, and the distribution notice includes OpenBLAS BSD-3-Clause, LAPACK BSD-3-Clause-Open-MPI, GCC libgfortran GPL-3.0-or-later WITH GCC-exception-3.1 and libquadmath LGPL-2.1-or-later. Additional wheel notices cover uarray, duccfft, integration DOP code and Qhull with their own authorship and terms. No wheels or native libraries are included in the public ASC repository. Review applicable binary distribution obligations and corresponding source, notice and linking requirements before any redistribution decision. [NumPy artifact and notices](NUMERICAL_F1_TRIAL.md) · [SciPy license at the reviewed release](https://github.com/scipy/scipy/blob/e4e854eaa8f18d807cd3496028e257e36caa93cc/LICENSE.txt) · [Dependency acceptance gates](DEPENDENCY_ACCEPTANCE.md)

## Reusable functions

These functions operate on exact byte identities or integer counts and dimensionless metadata. Each raises a deterministic validation exception on a mismatched field or bound. I/O, network and process failures during preparation propagate to the caller. None establishes mathematical accuracy.

| Function | Inputs and output | Verification |
|---|---|---|
| reviewed_artifacts | Reads the frozen package manifest, two requirements and two signed publisher records. Returns the named artifact definitions. | Checks manifest digest, exact lock lines, attested wheel subject, digest and publisher. |
| inspect | Takes a wheel path and reviewed artifact definition. Returns normally only when the original bytes and embedded notice/metadata hashes agree. | Checks complete file size, SHA-256 and the reviewed zip members before starting pip. |
| prepare | Takes a new venv path and optional exact-wheel cache. Returns a preparation receipt with elapsed nanoseconds, runtime and actual imported distributions. | Releases a failed new venv, runs pip check and a fixed isolated import probe, and verifies the resulting report. |
| installed_inventory / check_environment | Take a trusted layout and a candidate environment path. Measure file and byte counts and SHA-256 identities without importing candidate scientific code. | Rebuild installed wheel inventories and compare to frozen membership and runtime identity. Reject substituted or additional scientific code. |
| verify / replay_file | Take a decoded preparation report or a file and an optional exact producer revision. Return status, two package versions and UNKNOWN execution authenticity. | File replay limits input to 65,536 bytes and rejects duplicate keys. Exact-revision replay requires clean producer sources. |

SciPy exposes sparse matrices and implicit solvers through this same versioned distribution. A heat benchmark using them needs fixed mesh and boundary semantics, a reviewed sparse structure such as CSR with bounded indices and nonzero count, and independent spatial and temporal convergence checks. The available wheel alone grants no sparse capability admission.


## Sparse factorization in the fixed rod

R35 uses CSC factorization and repeated SuperLU solves from the existing pinned SciPy wheel. The rod requires no additional wheel. Environment preparation resolves the verified base executable before creating the venv so CPython records the actual installation directory even when invoked via a PATH symlink. The full installed-file inventory and binary checks still apply. [SciPy sparse LU API](https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.linalg.splu.html) · [Heat fixture](HEAT_ROD_BENCHMARK.md)
