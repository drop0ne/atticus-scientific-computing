# Upstream software policy

Prefer importing maintained libraries and using their public APIs to copying implementations. Candidate records in state/upstream.json are discovery only, not approved dependencies. Verify current source release, SPDX license and full transitive distribution implications; preserve copyright/NOTICE and attribution; audit platform, Python and backend compatibility, security, correctness, precision, maintenance, reproducibility and benchmark evidence. Pin approved versions and hashes in a lock or equivalent artifact. Copyleft, dual licensing, patents and bundled data require explicit review before incorporation or redistribution. Use separate optional adapters where appropriate; process separation does not automatically resolve licensing.

Acceptance: explicit purpose, pinned source and license evidence, supported environments, reproducible test, independently reviewed limitations, provenance and maintainer decision. Candidate libraries are not automatically installed or executed. No dependencies have been approved in this foundation.

## Top-level license observations — 2026-12-07

Seven candidate repositories have immutable source-license observations in `state/upstream.json`. These are observations of default-branch snapshots, **not selected releases, distribution clearance, or dependency approvals**. A candidate's version and approved license remain null, and its complete review remains NOT_RUN until packaging, transitive/native licenses, notices, compatibility, security and benchmarks are assessed. Candidate observation URLs and blob hashes support independent readback. GitHub license detection alone is not sufficient.

| Candidate | Observed license family | Source text | Remaining licensing work |
|---|---|---|---|
| sympy/sympy | BSD-3-Clause | [LICENSE @ 82631a22492f](https://github.com/sympy/sympy/blob/82631a22492fb580b410927e17593b7d6b6fdac0/LICENSE) | Top-level text follows the three-clause BSD form; audit third-party notices and selected package. |
| numpy/numpy | BSD-3-Clause | [LICENSE.txt @ c7ec8415ddf6](https://github.com/numpy/numpy/blob/c7ec8415ddf60962cea8a183baaaa25fca4aea35/LICENSE.txt) | Audit bundled libraries, wheel notices, BLAS/LAPACK implementation and native distribution. |
| scipy/scipy | BSD-3-Clause | [LICENSE.txt @ b8d0ded7ec9a](https://github.com/scipy/scipy/blob/b8d0ded7ec9a98e8effc1b6396597c1da6ad870b/LICENSE.txt) | Audit bundled native libraries and selected wheel distribution. |
| mpmath/mpmath | BSD-3-Clause | [LICENSE @ dfcd449c983d](https://github.com/mpmath/mpmath/blob/dfcd449c983d8634619bdaac99fd4f622579026c/LICENSE) | Audit selected release and optional backends. |
| hgrecco/pint | BSD-3-Clause-style | [LICENSE @ 072281c5f1b3](https://github.com/hgrecco/pint/blob/072281c5f1b3d5fe30d097cbb0791be03ee24d45/LICENSE) | Text includes software and documentation; verify exact SPDX classification and selected release obligations. |
| flintlib/python-flint | MIT | [LICENSE @ 328221a46d66](https://github.com/flintlib/python-flint/blob/328221a46d669118dbfa0668d48f590b1ca840a6/LICENSE) | Python wrapper license is not the license of FLINT or other native dependencies; inspect selected distribution separately. |
| pytest-dev/pytest | MIT | [LICENSE @ 26a3e489cd50](https://github.com/pytest-dev/pytest/blob/26a3e489cd504a7302540d0fd929fa91c54b0b20/LICENSE) | Development-only candidate; audit selected release and dependencies. |

Recommended first integration assessment: SymPy and mpmath for symbolic/exact and high-precision work; NumPy and SciPy for numerical operations; Pint for units. Python-FLINT is a specialized optional candidate and must undergo native-library license review. pytest is a potential development dependency. No package is installed by this change.
