# Symbolic release acceptance — ASC-ACCEPT-SYMBOLIC-001

**HOLD_PRODUCTION.** The fixed, no-extras SymPy 1.14.0 and mpmath 1.3.0 trial remains permitted. It passed 11 checks per platform on CPython 3.14.10 in the original Linux and Windows CI runs. The [machine-readable decision](../state/release_acceptance.json) preserves the tested revisions, platform evidence and production holds.

The December 7 C001-D review repeated wheel, closure and license checks, independently verified the SymPy wheel's publisher signature and compared all 87 mpmath package files with the pinned source. Exact-version OSV and PyPI queries returned no published matches on the review date. mpmath publisher authentication, explicit upstream support for these releases on CPython 3.14.10, and capability-specific resource and scientific acceptance remain open. Preserve original BSD and bundled MIT notices and review distribution obligations if the project later redistributes either wheel. [Reproduction, sources and limitations](CONSTRUCTION_DEPENDENCY_REVIEW.md)

The developer-only exact arithmetic path uses Python's standard library and makes no use of the symbolic profile. Keep symbolic parsing and production dispatch outside the trial. Follow the [current construction packet](WORKSPACE_CONSTRUCTION_001.md) for the active work and required approval gates.
