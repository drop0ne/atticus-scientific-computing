# Runtime compatibility and acceptance — 2026-12-07

ASC targets the newest stable CPython release compatible with its approved dependency profiles. The present **provisional development and CI target is CPython 3.14.10 (standard GIL, x64)**, pinned in `.python-version` and `state/runtime.json`. Python 3.15.2 is the latest observed stable release, but the stable PyMC and SageMath releases exclude 3.15 and Python-FLINT's supported range ends at 3.14. Reference: [Python version index](https://www.python.org/doc/versions/), [3.14.10 release](https://www.python.org/downloads/release/python-31410/).

A target is not a claim that all candidates, let alone the complete resolved environment, are supported. The table records release metadata, classifiers or artifacts, not execution results. Stable SymPy 1.14.0 does not explicitly classify support for 3.14. Its release [setup.py](https://github.com/sympy/sympy/blob/16fa855354eb7bcabd3fe10993841e03b1382692/setup.py) requires mpmath >=1.1.0,<1.4, so the latest mpmath 1.4.1 cannot be used with that SymPy release in one resolved environment. Assess the 1.14.0 / 1.3.0 pair before any approval; if it fails or lacks required support, reassess the candidate releases or runtime, record the decision and do not silently downgrade or install prereleases.

Julia and Lean backends use separate toolchains. Native specialist packages (DOLFINx, SageMath) require independently tested platform profiles; do not confuse an isolated backend with a proven compatible in-process Python dependency.

| Candidate | Observed release | Metadata observation | Source |
|---|---|---|---|
| sympy/sympy | 1.14.0 | METADATA_PERMITS_UNCONFIRMED: Requires Python >=3.9; classifiers explicitly stop at 3.13. Release source requires mpmath >=1.1,<1.4. Test exact supported pair before approval. | [Source](https://pypi.org/project/sympy/1.14.0/) |
| numpy/numpy | 2.5.5 | DECLARED_OR_WHEEL_EVIDENCE: 3.14 and 3.15 classifiers/wheels; exact dependent version constraints not resolved. | [Source](https://pypi.org/project/numpy/2.5.5/) |
| scipy/scipy | 1.18.1 | DECLARED_OR_WHEEL_EVIDENCE: CPython 3.14 Windows and Linux wheels; resolve compatible NumPy. | [Source](https://pypi.org/project/scipy/1.18.1/) |
| mpmath/mpmath | 1.4.1 | DECLARED_OR_WHEEL_EVIDENCE: 3.14 classifier. SymPy 1.14.0 requires <1.4, so its shared environment instead needs a 1.3.0 compatibility trial. Do not assume the latest mpmath is compatible with stable SymPy. | [Source](https://pypi.org/project/mpmath/1.4.1/) |
| hgrecco/pint | 0.26.2 | DECLARED_OR_WHEEL_EVIDENCE: 3.14 classifier; dependencies not resolved. | [Source](https://pypi.org/project/Pint/0.26.2/) |
| flintlib/python-flint | 0.9.0 | DECLARED_OR_WHEEL_EVIDENCE: Published CPython 3.10–3.14 range; Windows/Linux 3.14 wheels. Native FLINT licensing remains a separate hold. | [Source](https://pypi.org/project/python-flint/0.9.0/) |
| JuliaDynamics/Attractors.jl | Not selected | SEPARATE_RUNTIME_REQUIRED: Julia backend; pin and test independent environment and adapter. | [Source](https://github.com/JuliaDynamics/Attractors.jl) |
| JuliaDynamics/DynamicalSystems.jl | Not selected | SEPARATE_RUNTIME_REQUIRED: Julia backend; independently resolve Julia and package compatibility. | [Source](https://github.com/JuliaDynamics/DynamicalSystems.jl) |
| SciML/DifferentialEquations.jl | Not selected | SEPARATE_RUNTIME_REQUIRED: Julia solver stack; independently resolve version and native packages. | [Source](https://github.com/SciML/DifferentialEquations.jl) |
| pymc-devs/pymc | 6.4.0 | DECLARED_OR_WHEEL_EVIDENCE: Requires >=3.12,<3.15 and classifies 3.14. Resolve PyTensor and remaining dependency tree. | [Source](https://pypi.org/project/pymc/6.4.0/) |
| networkx/networkx | 3.7 | DECLARED_OR_WHEEL_EVIDENCE: Requires >=3.12, excludes 3.14.1; 3.14.10 is not excluded. | [Source](https://pypi.org/project/networkx/3.7/) |
| FEniCS/dolfinx | 0.11.0 | PLATFORM_RESOLUTION_REQUIRED: DOLFINx development CI includes 3.14, but that does not certify released 0.11.0 binary availability; independently resolve conda/container/native MPI and PETSc environments. | [Source](https://anaconda.org/conda-forge/fenics-dolfinx/files) |
| leanprover/lean4 | Not selected | SEPARATE_RUNTIME_REQUIRED: Lean toolchain, not a CPython dependency. | [Source](https://github.com/leanprover/lean4) |
| leanprover-community/mathlib4 | Not selected | SEPARATE_RUNTIME_REQUIRED: Pin matching Lean toolchain and library revision. | [Source](https://github.com/leanprover-community/mathlib4) |
| Z3Prover/z3 | 5.5.0.0 | METADATA_PERMITS_UNCONFIRMED: Generic Python 3 platform wheels observed; no exact 3.14 execution evidence collected. | [Source](https://pypi.org/project/z3-solver/5.5.0.0/) |
| qutip/qutip | 5.3.1 | DECLARED_OR_WHEEL_EVIDENCE: 3.14 Windows/Linux artifacts reported; resolve NumPy/SciPy constraints. | [Source](https://pypi.org/project/qutip/5.3.1/) |
| einsteinpy/einsteinpy | 0.5.0 | DECLARED_OR_WHEEL_EVIDENCE: Project reports testing Python 3.10–3.15; Numba, Astropy and other constraints require independent resolution. | [Source](https://pypi.org/project/einsteinpy/0.5.0/) |
| astropy/astropy | 8.0.3 | DECLARED_OR_WHEEL_EVIDENCE: 3.14 classifier; exact compatible artifact and transitive versions not checked. | [Source](https://pypi.org/project/astropy/8.0.3/) |
| scikit-hep/particle | 1.1.0 | DECLARED_OR_WHEEL_EVIDENCE: 3.14 and 3.15 classifiers; separately assess data provenance. | [Source](https://pypi.org/project/particle/1.1.0/) |
| modelcontextprotocol/python-sdk | 2.3.0 | DECLARED_OR_WHEEL_EVIDENCE: 3.14 classifier; resolve transport dependencies later. | [Source](https://pypi.org/project/mcp/2.3.0/) |
| HypothesisWorks/hypothesis | 6.170.32 | DECLARED_OR_WHEEL_EVIDENCE: 3.14 Windows/Linux wheels observed; development candidate only. | [Source](https://pypi.org/project/hypothesis/6.170.32/) |
| pytest-dev/pytest | 9.2.0 | DECLARED_OR_WHEEL_EVIDENCE: 3.14/3.15 classifiers; development candidate only. | [Source](https://pypi.org/project/pytest/9.2.0/) |
| sagemath/sage | 10.10 | DECLARED_OR_WHEEL_EVIDENCE: Requires >=3.12,<3.15, 3.14 classifier. Separate native environment, no assumption of native Windows support; licensing and distribution review remain pending. | [Source](https://pypi.org/project/sagemath/10.10/) |

## Verification gate
The CI workflow installs the exact version from .python-version using a reviewed immutable setup-python action revision and verifies CPython, exact patch, stable release, x64 and non-free-threaded build before running foundation tests. This only verifies ASC foundation execution. For each selected dependency profile resolve and lock the full graph, verify package hashes, licensing and platform compatibility, test import and independent mathematical benchmarks on supported platforms, and store exact-head evidence before approval. Recheck upstream support on upgrades. Full dependency compatibility: NOT_VERIFIED; approved dependencies: zero.

## Linux-first deployment direction (R32)

Debian is the preferred Linux target, Ubuntu retains CI. Debian compatibility remains NOT_VERIFIED. Add a pinned supported Debian test environment and reproduce applicable mathematical, scientific and worker-control checks; record OS/kernel/ABI and runtime identities and actual prerequisites. Linux x86-64 uses standard kernel facilities and util-linux prlimit, but their availability alone does not establish enforcement. Keep Windows evidence and admission independent. Later numerical/simulation profiles need separately pinned compatible toolchains, justified resource budgets and actual enforcement. [Scientific roadmap](SCIENTIFIC_ROADMAP.md)
