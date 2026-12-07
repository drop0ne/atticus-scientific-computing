# Developer log

## 2026-12-07 — ASC-DEV-001 / foundation proposal
Initial repository established with Apache-2.0, Python ignore rules and README. This change proposes public governance, architecture, candidate dependency inventory, scientific verification specification, continuity records, validation utilities and CI. Scientific runtime, physics checks, manuscript audit, dependency approval and private documentation synchronization remain incomplete. No private source data or private locators are included. Verify PR head and CI before acceptance; Git and CI are authoritative for actual status.

## 2026-12-07 — ASC-DEV-001 / maintainer documentation reference
Maintainer explicitly authorized the restricted Google Drive archive link in README. Folder readback showed owner-only access. No manuscript content or other private locator was authorized. This changes the PR head; all required gates must be verified again.

## 2026-12-07 — ASC-DEV-003 / initial license evidence
Reconciled completed foundation and documentation initialization from PR #1, merged revision e099bbd44ad4d0b0f2c49820b878525d4aa6202a, Linux/Windows pre- and post-merge CI, and authorized archive verification. Recorded seven top-level license observations at immutable source and blob revisions; no dependency approval, installation, copied code or scientific capability. Added validation and negative regression tests for observation provenance. Public repository access is not equivalent to write access; collaborator and deploy-key enumeration was unavailable, and main had no branch protection or rulesets at the time of review. No permissions were modified. Private archive details remain restricted apart from the previously authorized README link.

## 2026-12-07 — ASC-DEV-003 / complete initial license inventory; public documentation policy
Maintainer clarified that ASC is fully open source and the linked project documentation is intentionally available to anyone with the link as commenters. Keep private research sources separate. Recorded remaining sixteen immutable top-level source-license observations; all 23 initial candidates have evidence, none approved or installed. Added explicit release-level acceptance contract, contribution policy, and completeness checks. Full release, transitive licensing, platform and benchmark audit is pending. No private source references or manuscript content were added.

## 2026-12-07 — ASC-DEV-003 / runtime selection
Operator requested the newest Python version supported by the dependency stack. Observed current Python 3.15.2 and release constraints excluding 3.15 for PyMC and SageMath plus the Python-FLINT 3.14 upper support bound. Pin CPython 3.14.10 x64 standard build as provisional development and CI target. Stable SymPy support and mpmath version constraints require direct validation, and native/Julia/Lean profiles and transitive resolution are incomplete. Record all 23 candidate runtime observations and enforce exact runtime in CI. No packages approved or installed by this change.

## 2026-12-07 — ASC-DEV-006 / language-neutral backend design
Operator expressly permitted whatever programming languages fit the task. Establish proposed language-neutral interface and eleven non-executable evaluation profiles covering all 23 candidates. Python 3.14.10 remains the provisional orchestration target; specialist environments are evaluated independently. Add metadata validation and negative tests. Draft request/result semantics distinguish execution from scientific verification; no transport, scientific execution, dependency installation or approval delivered. ASC-DEV-006 remains partial; release-level dependency audit is still the next task.

## 2026-12-07 — ASC-DEV-003 / symbolic release trial
Selected stable SymPy 1.14.0 with mpmath 1.3.0 under its declared dependency range. Read exact release licenses and source packaging metadata; recorded PyPI wheel checksums, publisher provenance limitations and preliminary advisory screening. Added bounded wheel inspection, temporary environment and fixed analytic benchmarks on pinned CPython 3.14.10. Evaluation only; read back both CI workflows at the exact head before merge. No production approval, public solver, or full stack compatibility claim.

### ASC-TRIAL-SYMBOLIC-001 — corrective iteration
PR #6 head 412f27654110ac81ab035092831cfc5f6b14aaeb: foundation run 47909644834 passed Linux/Windows; symbolic trial run 47909644919 failed on both platforms before installing scientific packages. Wheel downloads passed pip's locked hashes, but a documented optional mpmath gmpy2 marker was not recognized. Corrected this narrow marker case after checking release metadata, added negative regression tests and moved state validation ahead of download. Do not infer benchmark success from the first run. Both workflows must be reverified at the new head.
