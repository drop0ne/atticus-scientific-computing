# ASC release acceptance

## R38 installed SDK evidence

The offline Linux wheel passed a fresh install, exact outputs and malformed-input checks for 21 capability revisions, installed CLI smoke and uninstall in Debian 13.7 userland. The first setup attempt and successful retry are both retained. The local platform survey could not identify an independent guest or host. Formal alpha approval, broader native dispatch and production remain held. [R38 package evidence](../evidence/r38_linux_devkit_001/qualification.json) · [Original attempts](../evidence/r38_linux_devkit_001/attempts.json) · [Platform inventory](../evidence/r38_platform_availability/local.json)

## R37 Linux exact SDK development package

**Unreleased · scoped acceptance proposed December 8, 2026.** The tested artifact is an installable trusted-developer package for standard-GIL CPython 3.14.10 and Linux x86-64. The scientific and symbolic fixtures have separate execution profiles. The production registry contains zero admitted capabilities. [Package scope and reproduction](LINUX_DEVELOPER_PACKAGE.md) · [Production registry](../state/capabilities.json)

| Evidence or decision | Current disposition |
| --- | --- |
| Exact SDK | Debian 13.7 userland on a shared 6.18.64 kernel passed offline installation, all 21 exact capability revisions, 21 malformed requests, five installed CLI checks and uninstall. The report binds each request, result and observed process controls. [Direct receipt](../evidence/linux_exact_devkit_001/published_debian_userland.json) |
| Package integrity and licensing | Two builds from published source `7eae2163f359e35d7289485b4bd1dbe3a5a01b21` produced a 189,799-byte wheel with SHA-256 `177dcc16013a04b2f2f1d14183c9a73eb95a70191e02fdf8211fe26db2f0f612`. The distribution includes the ASC Apache-2.0 license, NOTICE and source inventory. CPython, procfs, the Linux kernel and util-linux prlimit are host prerequisites. [Inventory and recovery](LINUX_DEVELOPER_PACKAGE.md) |
| Independent platform qualification | A separately booted Debian system or VM with matching per-run runtime, controls, cleanup and installed-package evidence remains open. The Windows candidate retains its offline routed-peer prerequisite. DOLFINx/PETSc/MPI requires its own reviewed Debian-native profile. [Platform qualification](R34_RUNTIME_QUALIFICATION.md) · [FEM review](DOLFINX_BACKEND_REVIEW.md) |
| Scientific admission | Bounded synthetic interface, Poisson, statistical and synthetic measurement fixtures have separate numerical evidence. Ordinary native dispatch, empirical reference-data acceptance, untrusted execution and production dependency approval remain on hold. [Scientific manifest](../evidence/interface_statistics_001/manifest.json) |

A **proposed Linux-only alpha decision** would name the exact SDK operations and revisions, immutable source and wheel, supported runtime and hosts, independently verified installation/control evidence, license inventory, and explicit exclusions. The maintainer would then authorize that versioned scope and record the applicable transition in the packet registry and validator before issuing a release tag or publishing the package. The existing broad integration and validation packets ASC-WP-008A/009A remain blocked. The wheel carries a development version and this R37 record confers no release approval. [Work packet registry](../state/resumption.json) · [Release objective](../docs/NEXT_CONSTRUCTION_PACKET.md)

## Symbolic release acceptance — ASC-ACCEPT-SYMBOLIC-001

**HOLD_PRODUCTION.** The fixed, no-extras SymPy 1.14.0 and mpmath 1.3.0 trial remains permitted. It passed 11 checks per platform on CPython 3.14.10 in the original Linux and Windows CI runs. The [machine-readable decision](../state/release_acceptance.json) preserves the tested revisions, platform evidence and production holds.

The December 7 C001-D review repeated wheel, closure and license checks, independently verified the SymPy wheel's publisher signature and compared all 87 mpmath package files with the pinned source. Exact-version OSV and PyPI queries returned no published matches on the review date. mpmath publisher authentication, explicit upstream support for these releases on CPython 3.14.10, and capability-specific resource and scientific acceptance remain open. Preserve original BSD and bundled MIT notices and review distribution obligations if the project later redistributes either wheel. [Reproduction, sources and limitations](CONSTRUCTION_DEPENDENCY_REVIEW.md)

The developer-only exact arithmetic path uses Python's standard library and makes no use of the symbolic profile. Keep symbolic parsing and production dispatch outside the trial. Follow the [current construction packet](WORKSPACE_CONSTRUCTION_001.md) for the active work and required approval gates.
