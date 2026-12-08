# F1 — bounded dense numerical solve

`ASC-F1-DENSE-SOLVE-1` evaluates one NumPy function on fixed, public, dimensionless systems. Its only entry point is the separate trusted fixture launcher. ASC-LOCAL-1 discovery, the exact worker, general native execution, numerical production acceptance and untrusted execution retain their prior scope. Fresh Debian 13 deployment qualification is a separate gate.

## Replay

Use the pinned standard-GIL x86-64 CPython 3.14.10 and a Linux kernel with procfs. Git, a readable checkout, Python's venv and ensurepip modules, and a compatible glibc runtime are required. From the checkout root run:

```sh
python tools/run_numerical_f1.py --output numerical-f1.json
python tools/run_numerical_f1.py --wheel-dir /path/to/wheel-cache --output offline-f1.json
python -m unittest tests.test_numerical_f1
```

The first command fetches exactly one published wheel. The second uses the identical cached filename. Both inspect the complete wheel before installing it with hash enforcement, with package indexes and dependency resolution disabled. Both start a new temporary venv and check its package dependencies. An existing system NumPy has no role. Compare mathematical outcomes and error categories across runs. Timings and peak RSS are host observations. Each receipt includes the Git revision, scoped clean/dirty flag and source digests. Use a clean candidate checkout for archival repeats.

## Mathematical and resource contract

| Item | Bound or meaning |
| --- | --- |
| Operation | Solve a real, square system with one right-hand side via `numpy.linalg.solve` (LAPACK GESV). Compute the infinity-norm condition estimate via `numpy.linalg.cond(A, np.inf)`. |
| Domain | Dimension 1 through 4. Finite real binary64 inputs with magnitude at most 1,048,576. Integer literals in that range convert exactly. One compact array has fields `dtype: "float64"`, `shape` and flat row-major `values`. A scalar has `dtype: "float64"` and `value`. Booleans, nonfinite values and malformed shapes are rejected before native allocation. |
| Request | Exactly `a`, `b`, `atol`, `rtol`. A has shape [n,n], b and the result [n]. Each dimensionless tolerance is finite in [0, 0.000001]. |
| Approximate result | A typed binary64 vector is emitted only for an accepted residual and condition. Condition estimates above 100,000,000 are rejected. This cutoff is a conservative fixture policy. |
| Residual and forward acceptance | Reconstruct every binary64 value with Python Fraction. Set r = ‖Ax−b‖∞ and s = ‖A‖∞‖x‖∞ + ‖b‖∞. Require r ≤ atol + rtol × s. Record r/s, taking 0 when s = 0. For each success independently require ‖x−x*‖∞ ≤ atol + rtol × ‖x*‖∞. The receipt records exact reduced fractions for errors and thresholds. |
| Independent references | The six successful systems have analytic answers and an exact ASC rational solve, verified with the existing matrix checker. The reference check consumes the returned binary64 vector. Direct calls into the exact kernel compare algorithms inside the trusted trial. |
| Rejections | Stable codes cover invalid request shape/type/number/tolerance, native linear algebra failure, nonfinite native output, ill-conditioning and failed residual. An expected rejection can pass its fixture while execution is NOT_RUN or its numerical residual check is FAIL. Physical consistency and empirical confirmation are NOT_APPLICABLE for every synthetic fixture. |
| Bounds | 512 MiB address space, 10 CPU seconds, 25 seconds supervised wall time, 64 KiB per regular output file and disabled core dumps on the computation child. Three standard BLAS/OpenMP controls plus OPENBLAS_DEFAULT_NUM_THREADS request one thread; the child checks both the bundled OpenBLAS thread query and Linux task count after solves. The fixed-fixture process needs ordinary native-loader and filesystem access. These controls do not establish containment for untrusted input. |
| Cost | Per fixture, elapsed solve-plus-condition time and exact residual verification time where exercised. Per successful reference, an independent exact verification time. Whole process elapsed time includes Python and NumPy startup, while fixture elapsed and CPU time start after import. Linux peak RSS includes startup. |

For example, the system with rows [3,1], [1,2] and right-hand side [1,0] has exact solution [2/5,−1/5] and condition 16/5. Binary64 approximations have a nonzero exact residual. Default tolerances pass, while zero tolerances reject the same native calculation. Row permutation preserves the solution and doubling the right-hand side doubles the solution. A zero right-hand side exercises the zero denominator in the backward error definition. A distinct diagonal fixture has condition 2⁴⁰ and is rejected before residual acceptance. A deliberately incorrect vector must fail both residual and forward checks. The 21 fixtures include singular, malformed and bounded extreme cases. They do not estimate accuracy for arbitrary large systems, different precisions or machine-dependent numerical workloads.

## Verified local measurement

The archived raw receipt comes from clean detached producer `09ea275a05b1952d2e3b2a80121b0d0d3ca24111`, tree `b0cc7498d00044ddfeb8f5aeb023b0c1d66e9dbc`, on CPython 3.14.10 x86-64 with glibc 2.41. Run the offline replay command above from that revision, then verify the archived bytes with `sha256sum evidence/numerical_f1_001/local.json` in the evidence checkout. The preserved file is 22,420 bytes with SHA-256 `d5e7f82d4f4845379f23ff47f1d490b6c73ab13c24a3f7d6aff1b9373aa110fb`. A second new venv fetched the wheel online and reproduced all 21 case records after excluding measured times. Both runs reported one OpenBLAS thread and one Linux task after solving. All six solutions passed the exact residual and independent forward-error criteria. All 15 expected rejections and the additional wrong-vector mutation matched their expected outcomes. A separate same-size corrupted wheel was rejected during setup with `wheel identity mismatch`.

| Measurement | Cached wheel | Fresh download |
| --- | ---: | ---: |
| Child wall time including startup | 116.13 ms | 115.84 ms |
| Fixture wall time after NumPy import | 8.41 ms | 8.11 ms |
| Fixture CPU time | 8.18 ms | 7.91 ms |
| Process peak RSS | 31,136 KiB | 31,164 KiB |
| Median solve plus condition across six successes | 53.02 µs | 39.35 µs |
| Median exact residual check across six successes | 43.15 µs | 38.71 µs |
| Median analytic and ASC reference check across six successes | 130.64 µs | 139.33 µs |

The two columns describe separate local trial processes. Child costs exclude wheel retrieval, venv creation and installation. Readback independently rehashed the artifact, publisher bundle and scoped source files, checked the success and rejection records, recomputed forward error for all six vectors and recomputed the exact residuals for the rounded, row-swapped and scaled systems. All five portable contract tests passed on the same producer. [Raw local receipt](../evidence/numerical_f1_001/local.json)

## Artifact and native review

| Item | Review determination |
| --- | --- |
| Candidate | NumPy 2.5.5, `numpy-2.5.5-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, 15,718,051 bytes, SHA-256 `c48960d420e90cf305cb1fde0d4e6082cc90512cda87a9acf0b6e04e91cf4abe`. Standard CPython 3.14 ABI, glibc floor 2.27, x86-64, no other mandatory Python distributions. Wheel version module reports source revision `afcbc6d21a88a7b59c5bfe115198e24ed51b3dae`. |
| Publisher | PyPI publish attestation identifies GitHub `numpy/numpy-release`, workflow `wheels.yml`, environment `pypi`. The decoded subject names the exact wheel and digest above. Signed bundle archived in `evidence/numerical_f1_001/pypi_provenance.json`, SHA-256 `aa32f4377b8fbd127376e04a23c79b84e405a35e13083868da13f89ba9dc646b`. |
| Candidate size comparison | The SciPy 1.18.1 standard cp314 Linux wheel is 35,329,183 bytes, SHA-256 `ac0333bdf38309aa3dcbe7e3fa7ea29e7a2c37c6ea306a757b700ded8e4596ad`. Its installation also requires NumPy (>=2.0.0 and <2.8). NumPy alone supplies F1's solve and condition estimate, so SciPy adds no required function to these fixtures. The SciPy row is a package-metadata comparison. |
| Native libraries | The tested wheel contains 20 shared object members including its bundled `numpy.libs/libscipy_openblas64_-4b78795a.so`. The BLAS is scipy-openblas 0.3.34.237.2 (ILP64, dynamic architecture). The bundled BLAS ELF directly needs libc, libm, libpthread and the x86-64 loader. The tested process also mapped libstdc++, libgcc_s, libdl, librt and libutil. Debian runtime package candidates are libc6, libgcc-s1 and libstdc++6. Installed package ownership and minimal clean-install requirements remain for Debian qualification. No system SciPy, external BLAS development headers or compiler was needed for the wheel execution. |
| License | METADATA declares BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0. The wheel LICENSE.txt separately inventories OpenBLAS (BSD-3-Clause), LAPACK (BSD-3-Clause-Open-MPI) and statically linked GCC libgfortran (GPL-3.0-or-later WITH GCC-exception-3.1). The launcher compares the advertised notice list with all 17 embedded notices and requires inventory digest `7e8a10e6e8dd8c2f3371f02d4d641cab84537f4f306d6866888a5ab613ff6d7c`. Per-file hashes are in the receipt. External redistribution and production approval remain open decisions. |

The publisher check used pypi-attestations 0.0.32 in a separate tooling environment. Direct online verification initially failed to resolve PyPI inside that tool. The public bundle was fetched separately from PyPI. The following check passed against the local wheel and the verifier's offline trust configuration. It performed no fresh TUF trust-root update.

```sh
pypi-attestations verify pypi --offline \
  --provenance-file evidence/numerical_f1_001/pypi_provenance.json \
  --repository https://github.com/numpy/numpy-release \
  /path/to/wheel-cache/numpy-2.5.5-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl
```

[NumPy 2.5.5 distribution](https://pypi.org/project/numpy/2.5.5/) · [SciPy 1.18.1 distribution](https://pypi.org/project/scipy/1.18.1/) · [NumPy solve](https://numpy.org/doc/stable/reference/generated/numpy.linalg.solve.html) · [NumPy condition numbers](https://numpy.org/doc/stable/reference/generated/numpy.linalg.cond.html) · [PyPI digital attestations](https://docs.pypi.org/attestations/)

## Verify a retained numerical receipt offline

Run the standard-library verifier from a reviewed checkout that contains the producer commit. For a shallow clone, fetch the producer revision or pass `--source-root` pointing to a local clone containing that commit.

```sh
python tools/verify_numerical_f1.py evidence/numerical_f1_001/local.json --revision 09ea275a05b1952d2e3b2a80121b0d0d3ca24111
```

Replay checks the pinned wheel and source identities, all 21 fixture dispositions, and the exact residual and forward-error calculations for the six accepted binary64 vectors. The zero-tolerance rejection retains metrics and withholds the rejected vector. Process timing and native containment cannot be authenticated from the report alone. [Offline verifier](../tools/verify_numerical_f1.py)
