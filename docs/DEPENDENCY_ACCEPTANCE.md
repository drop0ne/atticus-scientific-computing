# Dependency acceptance contract — proposed

The initial 23 source-license observations are complete; dependency approval is not. Evaluate the smallest useful backend slice first: SymPy and mpmath (symbolic and arbitrary precision), then NumPy/SciPy (numerics), then Pint (units). These are priorities, not approvals. Optional specialist backends must not become unconditional dependencies.

## Required evidence for an exact candidate release
- Repository, package/distribution name, exact version, immutable source commit/tag resolution and platform-specific artifact SHA-256; trusted provenance and retrieval date.
- Declared Python or other runtime range, supported operating systems and architectures, reproducible installation environment and resolved direct/transitive dependency graph. Distinguish dev/test, optional, runtime and bundled components.
- License and notice files for the selected artifact, bundled libraries, data and transitive components; distribution plan and obligation assessment; unresolved terms block approval. A permissive wrapper does not clear native components. Copyleft can be compatible with an open project under conditions, but the applicable terms must be evaluated.
- Security and supply-chain assessment at the selected revision. No automatic execution of unreviewed upstream code. Installation and test execution must occur in an appropriately isolated authorized environment.
- Benchmarks with independently derived expected values, domain and boundary tests, numeric precision/tolerance, failure handling and reproducible test evidence; scientific checks independent of package installation success.
- Explicit maintainer-scope decision and recorded limitations. Dependency updates require a new evidence review. No automatic promotion by an AI or by passing tests alone.

## State transitions
CANDIDATE -> reviewed release evidence -> approval decision -> pinned integration PR -> verification -> callable capability registration. A missing required item is a hold, not an implicit pass. Existing foundation validator deliberately permits only CANDIDATE records until the approval contract is implemented. Public evidence must use synthetic or released inputs.

## Runtime selection gate
Use the newest stable compatible interpreter, based on `state/runtime.json` and the [runtime compatibility register](RUNTIME_COMPATIBILITY.md). Candidate metadata and interpreter-only CI do not satisfy full dependency support. Resolve compatible release pairs and transitive constraints, including platform-native dependencies. Block approval on unresolved compatibility, rather than silently switching runtime or accepting a pre-release. Optional backends require separate explicit profiles and integration tests.

## Language-neutral profiles
Candidate groupings in `state/backend_profiles.json` are for evaluation, not shared environment locks. Evaluate toolchains and platform/artifact/ABI compatibility for each approved profile. Use the best-fit language, not automatic porting to Python. Verify boundary conformance before adding any executable adapter. See [BACKEND_CONTRACT.md](BACKEND_CONTRACT.md).

## First release trial
[ASC-TRIAL-SYMBOLIC-001](SYMBOLIC_TRIAL.md) is a specifically scoped, hash-pinned CI evaluation. It is not production approval. Read back both foundation and symbolic trial workflows at the exact PR head before merging changes to this trial. Keep the release evidence and trial result separate from capability approval.
