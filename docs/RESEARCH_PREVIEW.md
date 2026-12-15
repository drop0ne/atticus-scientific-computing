# Proposed ASC research preview

**Review draft. Unreleased.** The question for a reviewer is whether another person can reconstruct the stated mathematical results, identify the numerical limitations and detect a corrupted result using the public source alone.

Start with the [three worked examples and operator study](REVIEW_EXAMPLES.md). They call the trusted developer kernels for exact rational systems and direct conditioning of a six-coordinate synthetic Student-t law. One command exercises the calculations. Another deliberately changes a covariance word, a degree-of-freedom type and a witness. The expected answers come from short independent derivations. Contributors can inspect the tests and reproduce the derivations without an AI service or private evidence collection.

## Scope and evidence

| Topic | Boundary |
|---|---|
| Source | [R45 merge and unchanged kernels](https://github.com/drop0ne/atticus-scientific-computing/commit/f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa) plus the review driver. Record the exact review commit used. |
| Intended demonstration host | Linux x86-64 and standard-GIL CPython 3.14.10 from a clean, reviewed checkout. No Windows isolation or independent Debian boot claim follows. |
| Earlier qualification | [R44 decision](https://github.com/drop0ne/atticus-scientific-computing/pull/48#issuecomment-7720981591), [foundation](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/49442139821) and [symbolic trial](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/49442139837). The merged capture has 312 specific terminals. The new examples are separate local calculations. |
| Distribution | The existing [Linux exact SDK packaging trial](LINUX_DEVELOPER_PACKAGE.md) covers 20 operation identifiers and 21 revision contracts. The conditioning example requires the source tree. No new wheel, binary, tag or publication is proposed here. |
| Review record | AI-assisted authoring, code review and execution. The operator authorized the review preparation. No operator rerun or independent specialist certification of this preview is recorded. Historical project acceptance and external human replication are separate decisions. |

The example computes mathematical fields only. It issues no trusted event or receipt. Formal qualification requires isolated execution, independently supplied source and request bindings, a frozen comparison, and detached authority for restoration. Existing R43 and R44 workflows retain their registered scope. The one-word example creates no floating-point tolerance. Earlier readiness timeouts still have an unresolved cause. Keep the 3,000 ms readiness deadline and cleanup checks.

**Security restrictions.** Only inspected code and fixed inputs in a disposable, nonprivileged, offline development environment are in scope. Review patches statically before allowing execution. Keep secrets, private storage, personal data and host mounts out of the environment. Do not serve remote requests, grant privileged access, install arbitrary dependencies or use the code for consequential decisions. Production, release, dependency admission, ordinary native dispatch, empirical data, independent Debian qualification, Windows routed-peer qualification, FEM execution and untrusted execution remain held.

## Focused first reviews

[Review briefs](REVIEW_BRIEFS.md) scope voluntary and separately commissioned work in mathematics, statistics and numerical analysis. The third example tests whether a regression certificate identifies the underlying measurements. Work from the exact review commit. R45 covers fixed exact factorization and separately accepted X44 synthetic conditioning events. These demonstrations confer no event authority.

## Six independent review assignments

Each assignment starts at the [reproduction procedure](REVIEW_EXAMPLES.md). From the source root, the following commands select the corresponding checks. Use a separate clean checkout for each proposed correction. The thermal checks exercise analytic fixtures and descriptors. One optional numerical-library test can skip on a standard-library-only install. Report every skip and avoid treating it as coverage.

```sh
python -B -S -m unittest tests.test_dev_matrix tests.test_matrix_inconsistency_witness -v
python -B -S -m unittest tests.test_large_conditioning -v
python -B -S -m unittest tests.test_review_examples -v
python -B -S -m unittest tests.test_thermal_control_volume tests.test_verify_layered_thermal -v
python -B -S -m unittest tests.test_dev_worker.ProtocolTests -v
```

1. **Applied mathematician with exact linear algebra experience.** Derive the rank-one affine family and normalized contradiction in example 2. Inspect the [eliminator](../asc/dev_matrix.py) and [independent minor checks](../asc/dev_matrix_check.py). Reproduce the matrix and witness tests. Verify completeness by rank-nullity and challenge the convention for free columns on a rectangular example. These SDK checks cover at most four rows and columns.
2. **Statistician specializing in multivariate distributions.** Derive the location, Schur complement, degrees of freedom, scatter and finite child covariance in example 1. Check [the contract](../research/r44_a01/DIRECT.md) and [implementation](../asc/large_kernel.py). In the large conditioning tests, scrutinize the identity-scatter example and the distinction between an observation set and its order. The approved extension covers only five or six coordinates with two or three observations and trusted dimensionless inputs.
3. **Numerical analyst familiar with IEEE 754.** Prove the two rounding decisions independently, including the tie illustration. Audit [the arithmetic proof](../research/r44_a01/BOUNDS.md) and the kernel's rounding and exact division checks. Run the large conditioning and review example tests. Report the first divergent word and exact reference if a calculation differs. A one-word example cannot bound ill-conditioned systems.
4. **Computational physicist with finite-volume heat transfer experience.** Use [the three-layer input](../trials/layered_thermal_v1.json), [assembly](../asc/thermal_control_volume.py) and [analytic check](../tools/verify_layered_thermal.py). Sum each length divided by conductivity and cross section. Verify 0.95 K/W and signed positive-x power (293.15 − 313.15) / 0.95 W. Reproduce both thermal test modules. Isolate the effects of perfect contact, insulated sides and zero source. These tests do not model measurement uncertainty.
5. **Scientific software engineer experienced in reproducibility.** Inspect [the example driver](../tools/run_review_examples.py), [wire parser](../asc/large_wire.py) and [event code](../asc/large_event.py). Run the driver twice and compare its output. Reproduce the review example and large conditioning tests. Confirm duplicate-key refusal, deterministic framing, and rejection of substituted detached bindings. Synthetic test anchors never authorize a real event.
6. **Systems engineer with Linux process isolation and security review experience.** Trace [the supervisor](../asc/dev_worker.py) and [child](../asc/dev_worker_child.py). Run the protocol tests only. Check malformed request refusal before launch, environment restrictions and handling of incomplete bootstrap evidence. Review timeout and cleanup assertions statically in [the worker tests](../tests/test_dev_worker.py). Flag missing association between launch, process creation, exit and cleanup. These protocol controls cannot certify hostile workloads, establish the historical timeout cause or prove separate VM boot.

### Submit a review or correction

Fork the public project and branch from the exact reviewed commit. In a focused pull request include the component, role and relevant qualifications, conflicts of interest, source commit and tree, independent derivation, units, expected and observed results, commands, platform, failures, skips and unresolved limitations. Distinguish human-only, human-with-AI and AI-only work. A human review requires an actual human reviewer, a dated finding and an explicit scope.

For a correction include a minimal regression that fails on the old source and passes on the proposed source. Keep frozen inputs, thresholds and prior evidence intact. Request a separate reviewer for the change. The contributor cannot accept their own work on the project's behalf. Maintainers independently review provenance, privacy, licensing, scientific claims and required CI before any acceptance. Follow [CONTRIBUTING](../CONTRIBUTING.md). Report security or disclosure concerns through a private maintainer channel. Never post credentials, private evidence or personal information in public reports.

### Distribution and risk

Consult [LICENSE](../LICENSE), [NOTICE](../NOTICE), [upstream inventory](UPSTREAM.md) and [release gates](RELEASE_ACCEPTANCE.md). The repository specifies Apache-2.0. The [wheel builder](../tools/build_linux_devkit.py) includes both license files. Redistributors must supply the license, preserve applicable notices and attribution, mark modified files, and carry forward relevant NOTICE content under section 4. Review third-party code, runtime and data rights separately. No third-party artifacts ship with these examples.

Software is supplied **as is** under the license. Sections 7 and 8 address warranty disclaimer and limitation of liability, subject to applicable law and the exceptions in the license. No production fitness, empirical reliability, commercial equivalence, specialist certification or endorsement is claimed.
