# Symbolic release acceptance — ASC-ACCEPT-SYMBOLIC-001

Decision: **HOLD_PRODUCTION**. The bounded release review is complete; the fixed synthetic trial remains permitted. No package/profile/capability is promoted. See [machine-readable decision](../state/release_acceptance.json) for exact identities, hashes, evidence, status and next verification.

SymPy 1.14.0 and mpmath 1.3.0 passed the no-extras CPython 3.14.10 trial on Linux and Windows (11 tests each), including wheel hashes, source-license comparison and dependency consistency. This demonstrates tested behavior, not general mathematical correctness, official upstream support or full-stack compatibility.

The top-level and bundled license observations support the existing no-vendoring trial. Preserve original notices and revisit actual distribution obligations if packages are redistributed. Public advisory screening found OSV's historical mpmath issue fixed in 1.3.0 and no direct selected-version issue in the consulted Snyk screens; this is a limited review, not a vulnerability-free declaration. PyPI reports SymPy publish provenance; independent attestation verification is pending and mpmath 1.3.0 lacks a publish attestation. Review stable upstream support and provenance before release approval. The execution boundary also remains unresolved; see [request contract prototype](REQUEST_CONTRACT.md). Do not use eval-based symbolic string parsing for untrusted input.

The next independent work packet is ASC-WP-006A. The symbolic kernel remains blocked until actual acceptance, contract, resource and scientific verification gates pass.
