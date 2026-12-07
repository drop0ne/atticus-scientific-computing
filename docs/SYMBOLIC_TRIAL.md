# ASC-TRIAL-SYMBOLIC-001 — bounded release evaluation

Evaluate the stable SymPy 1.14.0 and mpmath 1.3.0 pair on standard CPython 3.14.10 x64. SymPy's release requires mpmath >=1.1.0,<1.4. mpmath 1.4.1 is therefore not a substitute in this environment. Neither upstream's old classifiers certify 3.14; this trial tests the exact selected artifacts. No production dependency approval or callable capability is implied.

## Artifact and license evidence

- **sympy 1.14.0:** [PyPI release](https://pypi.org/project/sympy/1.14.0/), [release source license](https://github.com/sympy/sympy/blob/16fa855354eb7bcabd3fe10993841e03b1382692/LICENSE), [release metadata](https://github.com/sympy/sympy/blob/16fa855354eb7bcabd3fe10993841e03b1382692/setup.py); wheel SHA-256 `e091cc3e99d2141a0ba2847328f5479b05d94a6635cb96148ccb3f34671bd8f5`. BSD-3-Clause plus bundled BSD-3-Clause and MIT notices. Publish provenance: PUBLISH_ATTESTATION_REPORTED_BY_PYPI.
- **mpmath 1.3.0:** [PyPI release](https://pypi.org/project/mpmath/1.3.0/), [release source license](https://github.com/mpmath/mpmath/blob/b5c04506ef0cd4a1f1213f8389ee21c9c3551582/LICENSE), [release metadata](https://github.com/mpmath/mpmath/blob/b5c04506ef0cd4a1f1213f8389ee21c9c3551582/setup.cfg); wheel SHA-256 `a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c`. BSD-3-Clause source text. Publish provenance: NO_PUBLISH_ATTESTATION_AVAILABLE.

SymPy's release license includes notices for Diofant, multipledispatch, PyDy and latex2sympy. Preserve upstream notices; the trial installs original wheels, does not vendor them, and does not change their license. The mpmath source license uses three BSD clauses notwithstanding differing third-party classifiers. The original wheel's license file is compared with the pinned Git blob before installation; mismatch is a hold. The published digest is not proof of a reproducible source build. Source-license inspection and public advisory screening are limited, not a full security audit. The upstream [mpmath 1.3.0 release notes](https://github.com/mpmath/mpmath/releases/tag/1.3.0) report fixing CVE-2021-29063; see [OSV](https://osv.dev/vulnerability/PYSEC-2021-427). No arbitrary external expressions or untrusted parser inputs are accepted.

## Reproducible procedure

On an authorized disposable runner with the pinned runtime:

```sh
python tools/check_runtime.py
python tools/run_symbolic_trial.py
```

The runner creates a temporary virtual environment, downloads only the two hash-locked wheels from PyPI (no dependency discovery or source builds), verifies SHA-256, metadata, source-license blob and the declared mandatory dependency names, installs only from the verified wheel directory, runs pip check, then executes fixed fixtures in a fresh isolated-mode interpreter. The temporary environment is removed after completion. CI runs only for same-repository PRs and main pushes, with read-only permissions, no persisted checkout credentials or project secrets, and bounded job/subprocess times. This is not a hard network or memory sandbox. The evaluation never accepts user data or arbitrary executable expressions. No dependency downloads occur in the normal foundation test job.

## Synthetic benchmark scope

Exact rational arithmetic; polynomial factorization; derivative of a cubic; definite integral of a polynomial; analytic limit; real quadratic roots; matrix inverse/determinant; singular matrix error; arbitrary-precision square root compared with the standard library Decimal result; polynomial quadrature with analytic value. The fixtures use exact analytic expected values or independent arithmetic, not the same solver to produce both actual and expected results. See the test code for tolerances and domains. Results establish only the selected fixtures on the reported runtime and OS, not universal mathematical correctness, upstream official support or physics validation.

Record exact PR-head CI results in the developer log and public checkpoint after verification. Candidate profiles and production dispatch remain disabled. Further approval requires broader conformance, licensing and security evidence, and appropriate execution controls.

### Dependency-marker correction
The first exact-head trial stopped before scientific package installation because the checker rejected mpmath 1.3.0's compound optional `gmpy` marker. The [release metadata](https://pypi.org/pypi/mpmath/1.3.0/json) confirms this is a gmpy2 requirement conditioned on a requested extra and a non-PyPy implementation. ASC requests no extras. The correction recognizes only this reviewed package/version/specification/marker conjunction; unexpected conditional requirements still fail closed. Regression tests cover the accepted extra, unknown conditions, disjunctions and wrong package. Hash and license gates are unchanged.
