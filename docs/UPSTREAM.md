# Upstream software policy

Prefer importing maintained libraries and using their public APIs to copying implementations. Candidate records in state/upstream.json are discovery only, not approved dependencies. Verify current source release, SPDX license and full transitive distribution implications; preserve copyright/NOTICE and attribution; audit platform, Python and backend compatibility, security, correctness, precision, maintenance, reproducibility and benchmark evidence. Pin approved versions and hashes in a lock or equivalent artifact. Copyleft, dual licensing, patents and bundled data require explicit review before incorporation or redistribution. Use separate optional adapters where appropriate; process separation does not automatically resolve licensing.

Acceptance: explicit purpose, pinned source and license evidence, supported environments, reproducible test, independently reviewed limitations, provenance and maintainer decision. Candidate libraries are not automatically installed or executed. No dependencies have been approved in this foundation.

## Top-level license observations — 2026-12-07

All 23 initial candidate repositories have immutable source-license observations in `state/upstream.json`. These are observations of default-branch snapshots, **not selected releases, distribution clearance, or dependency approvals**. A candidate's version and approved license remain null, and its complete review remains NOT_RUN until packaging, transitive/native licenses, notices, compatibility, security and benchmarks are assessed. Candidate observation URLs and blob hashes support independent readback. GitHub license detection alone is not sufficient.

| Candidate | Observed license family | Source text | Remaining licensing work |
|---|---|---|---|
| sympy/sympy | BSD-3-Clause | [LICENSE @ 82631a22492f](https://github.com/sympy/sympy/blob/82631a22492fb580b410927e17593b7d6b6fdac0/LICENSE) | Top-level text follows the three-clause BSD form; audit third-party notices and selected package. |
| numpy/numpy | BSD-3-Clause | [LICENSE.txt @ c7ec8415ddf6](https://github.com/numpy/numpy/blob/c7ec8415ddf60962cea8a183baaaa25fca4aea35/LICENSE.txt) | Audit bundled libraries, wheel notices, BLAS/LAPACK implementation and native distribution. |
| scipy/scipy | BSD-3-Clause | [LICENSE.txt @ b8d0ded7ec9a](https://github.com/scipy/scipy/blob/b8d0ded7ec9a98e8effc1b6396597c1da6ad870b/LICENSE.txt) | Audit bundled native libraries and selected wheel distribution. |
| mpmath/mpmath | BSD-3-Clause | [LICENSE @ dfcd449c983d](https://github.com/mpmath/mpmath/blob/dfcd449c983d8634619bdaac99fd4f622579026c/LICENSE) | Audit selected release and optional backends. |
| hgrecco/pint | BSD-3-Clause-style | [LICENSE @ 072281c5f1b3](https://github.com/hgrecco/pint/blob/072281c5f1b3d5fe30d097cbb0791be03ee24d45/LICENSE) | Text includes software and documentation; verify exact SPDX classification and selected release obligations. |
| flintlib/python-flint | MIT | [LICENSE @ 328221a46d66](https://github.com/flintlib/python-flint/blob/328221a46d669118dbfa0668d48f590b1ca840a6/LICENSE) | Python wrapper license is not the license of FLINT or other native dependencies; inspect selected distribution separately. |
| pytest-dev/pytest | MIT | [LICENSE @ 26a3e489cd50](https://github.com/pytest-dev/pytest/blob/26a3e489cd504a7302540d0fd929fa91c54b0b20/LICENSE) | Development-only candidate; audit selected release and dependencies. |

### Remaining sixteen observations

| Candidate | Observed license family | Source text | Remaining licensing work |
|---|---|---|---|
| JuliaDynamics/Attractors.jl | MIT | [LICENSE.md @ 41248aef215d](https://github.com/JuliaDynamics/Attractors.jl/blob/41248aef215d24cf10a889586301cf5fa4b4981d/LICENSE.md) | Review selected Julia release and all solver, plotting and native transitive artifacts. |
| JuliaDynamics/DynamicalSystems.jl | MIT | [LICENSE.md @ f5d5ad3ad6a6](https://github.com/JuliaDynamics/DynamicalSystems.jl/blob/f5d5ad3ad6a6dc16a9a9ec3a7072071b3670b381/LICENSE.md) | Review component packages and version-compatible Julia environment. |
| SciML/DifferentialEquations.jl | MIT | [LICENSE.md @ 315408726434](https://github.com/SciML/DifferentialEquations.jl/blob/315408726434ae798ed778f76f15b143adccbda5/LICENSE.md) | Metapackage; audit the actual solver graph and native libraries. |
| pymc-devs/pymc | Apache-2.0 with MIT and historical AFL notices | [LICENSE @ 2175bce566b5](https://github.com/pymc-devs/pymc/blob/2175bce566b50d3a451e542505103f4e1fb97102/LICENSE) | Preserve AePPL MIT and historical copyright/license notices; audit selected release, computational backends and dependencies. |
| networkx/networkx | BSD-3-Clause | [LICENSE.txt @ b09a78d3536e](https://github.com/networkx/networkx/blob/b09a78d3536eb08b0874abe621c22eb7771a5c7c/LICENSE.txt) | Review selected package and optional backends. |
| FEniCS/dolfinx | LGPL-3.0 license text; GPL-3.0 companion text | [COPYING.LESSER @ e0814276fe73](https://github.com/FEniCS/dolfinx/blob/e0814276fe73a9f77f24f6cf10fc644a68ba7798/COPYING.LESSER) | Companion COPYING blob 85f73fd70a9c642529e8aeb726c3109eab8c6fea at same revision. Verify source-file terms, combined-work obligations and native stack; no incorporation approval. |
| leanprover/lean4 | Apache-2.0 | [LICENSE @ 533c87d270e3](https://github.com/leanprover/lean4/blob/533c87d270e34c5697ee71305d66dcbd863ea8dc/LICENSE) | Review LICENSES directory, compiler/toolchain artifacts and bundled notices. |
| leanprover-community/mathlib4 | Apache-2.0 | [LICENSE @ 475d1b919b5e](https://github.com/leanprover-community/mathlib4/blob/475d1b919b5edd716dfb8217c4495a632616e700/LICENSE) | Pin compatible Lean toolchain and library revision; review imported dependencies and proof assumptions. |
| Z3Prover/z3 | MIT | [LICENSE.txt @ 8d800bdedf13](https://github.com/Z3Prover/z3/blob/8d800bdedf13cc745ae4ad80c91eeac374631b47/LICENSE.txt) | Review native executable, bindings, optional dependencies and solver limitations. |
| qutip/qutip | BSD-3-Clause | [LICENSE.txt @ ee9bdce5de23](https://github.com/qutip/qutip/blob/ee9bdce5de2357b0d46a83ee59893f5dd51a52be/LICENSE.txt) | Review native and optional quantum solver backends; benchmark defined physical models. |
| einsteinpy/einsteinpy | MIT | [COPYING @ 677dfefd3b9b](https://github.com/einsteinpy/einsteinpy/blob/677dfefd3b9baab7e62245021f38d8717041f45b/COPYING) | Review current package compatibility, maintenance and independent relativistic benchmarks. |
| astropy/astropy | BSD-3-Clause | [LICENSE.rst @ 997ece3d2a7f](https://github.com/astropy/astropy/blob/997ece3d2a7f4de84a60e3bcb1580859a0c3a946/LICENSE.rst) | Audit licenses directory, bundled data and native extensions; pin constant reference versions. |
| scikit-hep/particle | BSD-3-Clause | [LICENSE @ 791f5b499e21](https://github.com/scikit-hep/particle/blob/791f5b499e211e73e010d0ff5dd2a4ffc5136772/LICENSE) | Review data-table attribution, data rights, edition and units separately from software license. |
| modelcontextprotocol/python-sdk | MIT | [LICENSE @ 77001c96f950](https://github.com/modelcontextprotocol/python-sdk/blob/77001c96f9507be0f4d009b83210a384a5e08bda/LICENSE) | Review protocol version, dependency graph and explicit transport/authentication boundaries. |
| HypothesisWorks/hypothesis | MPL-2.0 with explicitly noted exceptions | [LICENSE.txt @ 67f037206e73](https://github.com/HypothesisWorks/hypothesis/blob/67f037206e731f0b5f5d3de9c3ea0c038c25bb6c/LICENSE.txt) | Development-only candidate; preserve file-level copyleft and third-party notices as applicable; audit selected package. |
| sagemath/sage | GPL-3.0 distribution; GPL-2.0-or-later original library; CC BY-SA 3.0 documentation | [COPYING.txt @ 8c9249af83a5](https://github.com/sagemath/sage/blob/8c9249af83a5625d04deba682e7771ba2937b55c/COPYING.txt) | Mixed component and optional-package terms. Treat as a separate candidate backend; assess actual integration and distribution before approval. Process isolation alone is not a legal conclusion. |

### Dependency acceptance

A completed top-level observation inventory does not establish release compatibility. No runtime package is approved. For the next step, choose an exact stable release; resolve the supported Python/Julia/toolchain matrix, immutable source and artifact hashes, dependency lock, distribution-specific licenses, provenance/attribution, security review, independent mathematical benchmarks and known limitations. Record the resulting evidence before any promotion. See [DEPENDENCY_ACCEPTANCE.md](DEPENDENCY_ACCEPTANCE.md).

Recommended first integration assessment: SymPy and mpmath for symbolic/exact and high-precision work; NumPy and SciPy for numerical operations; Pint for units. Python-FLINT is a specialized optional candidate and must undergo native-library license review. pytest is a potential development dependency. No package is installed by this change.
