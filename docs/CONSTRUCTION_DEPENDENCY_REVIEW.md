# C001-D symbolic dependency review

Reviewed December 7, 2026 (America/Chicago). The symbolic profile remains **HOLD_PRODUCTION**. ASC's fixed, no-extras symbolic trial uses the following artifacts. Standard-library rational arithmetic and GCD have no dependency on either package. The decision and historical CI evidence are in the [release acceptance record](../state/release_acceptance.json).

| Check | SymPy 1.14.0 | mpmath 1.3.0 |
| --- | --- | --- |
| Wheel identity | SHA-256 `e091cc3e99d2141a0ba2847328f5479b05d94a6635cb96148ccb3f34671bd8f5` | SHA-256 `a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c` |
| Mandatory dependencies | `mpmath>=1.1.0,<1.4` | None for the no-extras profile |
| License in the wheel | Matches pinned source, including BSD and MIT notices | Matches pinned three-clause BSD license |
| Runtime evidence in these releases | Requires Python ≥3.9. Highest explicit Python version classifier is 3.13. | No Requires-Python constraint in release metadata. Highest explicit Python version classifier is 3.9. |
| Distribution origin | PyPI Publish signature verified against the exact wheel and expected repository | PyPI reports no provenance for this release. All 87 package files match the pinned Git tree byte-for-byte. |
| Production status | Upstream support for CPython 3.14.10, a verified symbolic adaptor and capability approval remain open. | The same runtime and capability gates apply. Publisher authentication also remains open. |

Release metadata and licenses are version-specific. The original CI trial installed the two wheels and performed 11 checks per platform on CPython 3.14.10. This review re-downloaded and inspected both wheels using the repository's `verify_wheel` function. mpmath 1.3.0 satisfies SymPy’s declared range. Optional extras and native backends are outside this review. The wheel licenses agree with Git blobs `0744f229d697ca3ed1b1b257bfdb70e3eecf0b9e` (SymPy) and `9ecdc7586d08805bc984539f6672476e86e538b6` (mpmath). The trial consumes the original wheels. Reassess attribution for any future redistribution. [SymPy metadata](https://pypi.org/pypi/sympy/1.14.0/json) · [SymPy license](https://github.com/sympy/sympy/blob/16fa855354eb7bcabd3fe10993841e03b1382692/LICENSE) · [mpmath metadata](https://pypi.org/pypi/mpmath/1.3.0/json) · [mpmath license](https://github.com/mpmath/mpmath/blob/b5c04506ef0cd4a1f1213f8389ee21c9c3551582/LICENSE)

## Reproduce the publisher checks

Download the exact wheel selected by filename in the PyPI release JSON, verify its SHA-256 against the table, then download the PyPI Integrity provenance JSON. The observed SymPy provenance response had SHA-256 `d2da0ad5d7125400fbf74cf6ca0869e15fd0ec3b1d16389f9db143501eb0fce8`. The signed certificate identifies `sympy/sympy`, tag `sympy-1.14.0`, release workflow, and source revision `16fa855354eb7bcabd3fe10993841e03b1382692`. The predicate is PyPI Publish v1. Source-to-wheel build reproducibility is a separate check. [Provenance JSON](https://pypi.org/integrity/sympy/1.14.0/sympy-1.14.0-py3-none-any.whl/provenance) · [Pinned workflow](https://github.com/sympy/sympy/blob/16fa855354eb7bcabd3fe10993841e03b1382692/.github/workflows/release.yml) · [Upstream publishing run](https://github.com/sympy/sympy/actions/runs/14691654964/attempts/1)

With `pypi-attestations==0.0.32` and `sigstore==4.6.0` in a separate verification environment, run the following from the download directory. This check ran on CPython 3.12.16 independently of the scientific runtime. The verifier returned exit 0 with the local files in both default and offline modes. Appending one zero byte to a disposable copy with the same filename returned exit 1 for a subject digest mismatch in offline mode. The initial verifier invocation using the wheel URL encountered a DNS failure. [PyPI verifier instructions](https://docs.pypi.org/attestations/consuming-attestations/)

```sh
pypi-attestations verify pypi --repository https://github.com/sympy/sympy \
    --provenance-file sympy-1.14.0-py3-none-any.whl.provenance.json \
    sympy-1.14.0-py3-none-any.whl
```

The mpmath wheel's Integrity endpoint returned HTTP 404, consistent with PyPI's release record. For the independent file comparison, check out `b5c04506ef0cd4a1f1213f8389ee21c9c3551582` and compare `git ls-files -- mpmath/` against the wheel members beginning with `mpmath/`. Both inventories had 87 files, with zero missing, additional or differing files. The other five wheel members were distribution metadata (`LICENSE`, `METADATA`, `RECORD`, `WHEEL` and `top_level.txt`). File comparison establishes package contents within this scope. Publisher identity and a reproducible whole-wheel build remain unverified. Obtain authenticated upstream release evidence, or present this comparison and a reviewed build to the maintainer for an explicit alternative provenance decision. [PyPI release](https://pypi.org/project/mpmath/1.3.0/) · [Pinned source tree](https://github.com/mpmath/mpmath/tree/b5c04506ef0cd4a1f1213f8389ee21c9c3551582/mpmath)

## Advisory and runtime gates

Two version-specific POSTs to the OSV query API, each with the PyPI ecosystem and the exact package name and version, returned HTTP 200 and `{}`. The versioned PyPI JSON responses each returned an empty `vulnerabilities` array. OSV records mpmath 1.3.0 as the first fixed release for PYSEC-2021-427. This is a dated screen of published records with overlapping coverage. Repeat it before any proposed promotion, and review newly reported findings. [OSV query schema](https://google.github.io/osv.dev/post-v1-query/) · [Historical mpmath advisory](https://osv.dev/vulnerability/PYSEC-2021-427)

Keep the selected pair trial-only. For the symbolic profile, obtain explicit release-specific upstream support for the target runtime or a documented maintainer decision accepting narrowly project-tested support, then verify a typed capability, its resource controls and independent scientific checks on each claimed platform. Production activation still requires a scope decision. The stdlib developer harness exercises its own operations and cannot establish symbolic capability acceptance. [Acceptance contract](DEPENDENCY_ACCEPTANCE.md) · [Scientific verification](SCIENTIFIC_VERIFICATION.md)
