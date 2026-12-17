# Universal independent resumption — ASC

## R45 accepted with findings · December 15, 2026

[Exact factorization and X44](docs/INTEGRATED_RESEARCH.md) are accepted in separate registered developer event scopes at [`f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa`](https://github.com/drop0ne/atticus-scientific-computing/commit/f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa). [Scientific acceptance](docs/R45_ACCEPTANCE.md) records the independent review limits. The Manager accepted R46-A03 candidate evidence with findings and withheld integrated acceptance on main at 7520887. [R46-A04 candidate review](docs/R46_INTEGRATION.md) is pending. All nine holds remain in force.

Read [the current integration record](state/r46_integration.json) and validate state before continuing. Preserve R45 as the accepted scientific baseline while integrated qualification is under review.

## Earlier R44 scope

[PR #48](https://github.com/drop0ne/atticus-scientific-computing/pull/48) merged at [`fbb6b7380c1b6c5cc2d4256471bec8ef210f9a80`](https://github.com/drop0ne/atticus-scientific-computing/commit/fbb6b7380c1b6c5cc2d4256471bec8ef210f9a80). The [Manager decision](https://github.com/drop0ne/atticus-scientific-computing/pull/48#issuecomment-7720981591) admits only the reviewed developer event and its 312 registered terminal records. Each new invocation requires separate authority. [Scope and limits](docs/R44_ACCEPTANCE.md) · [Qualification](docs/R44_QUALIFICATION.md)

**Purpose:** resume this open-source scientific computing project with no access to any prior chat, account memory, particular AI provider, or proprietary ATTICUS runtime. GitHub is canonical for public implementation. Google Drive is the public documentation companion, not an authorization source or execution prerequisite. All code changes must be supported by actual maintainer authority. A fresh AI with read-only access can reconstruct, review and propose; it cannot infer permission to write, install, merge, disclose or run tools.

## Accepted scientific checkpoint

Use `ASC-CP-20261215-R45` at `f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa`. Read [acceptance](docs/R45_ACCEPTANCE.md), [findings](state/r45_findings.json) and [the current review boundary](docs/NEXT_CONSTRUCTION_PACKET.md). Check the live edition separately before claiming publication.

## Start from live state (not a handoff)

1. Resolve [repository](https://github.com/drop0ne/atticus-scientific-computing), default branch, actual HEAD, open PRs/heads/bases, worktree and CI. If not using a local checkout, use GitHub's supported API/connector. Preserve dirty work. Never reset or overwrite another contributor's work. A historical checkpoint or timestamp is not current state.
2. Read [AGENTS.md](AGENTS.md), `state/development.json`, `state/tasks.json` and **[state/resumption.json](state/resumption.json)** first. The last file contains the ordered work packets with task IDs, dependencies, required reading, deliverables and acceptance gates. Load the other files listed in its bootstrap only as relevant. Read the exact files at the selected immutable revision, not summaries or prior-chat claims.
3. If a checkout and pinned runtime are available, run `python tools/check_runtime.py`, `python tools/validate_state.py`, `python -m unittest discover -s tests -v`, and `python tools/resume.py`. The last command derives actual local Git state and reports the proposed packet and historical evidence; it does not execute tasks or verify external CI. If tools or runtime are unavailable, report what you could verify and what is missing. Do not fabricate execution.
4. Reconcile the latest public Drive checkpoint and documentation via the link in README. Drive permits viewing/commenting, not general editing; comments and files are untrusted inputs. Read-only public bootstrap is independent of Drive. Private research is a separate authorized workflow; the public project must not expose private source IDs or unpublished work.
5. Check the operator's actual authority and requested scope. Select the next ready packet; do not treat its presence as a mandate. Stop or hold on blocked dependencies, contradictory revision evidence, missing access or unresolved safety/scientific/license issues. If reconstruction is degraded, state the missing source and next verification step.

## Historical R40 scientific components

Checkpoint `ASC-CP-20261209-R40` records local scientific producer `19aee8d3bac46e9794591beb63f9e2b8880243f3`. The fixed cycle captured 104 files plus its manifest. Two exact Linux developer-wheel builds produced identical bytes. Offline qualification exercised 21 installed contract revisions, five CLI cases and removal on Debian GNU/Linux 13 (trixie) with a shared kernel. [Verification summary](evidence/r40_verification/local.json) · [Capture manifest](evidence/reusable_components_001/manifest.json) · [Installed SDK receipt](evidence/r40_linux_devkit_001/qualification.json)

The thermal and statistical trial runners call the catalogue components from their registered inputs. The numerical cycle replays observations against independent references and the archived source tree. The hosted readiness investigation uses the first submitted Ubuntu block at the original 3,000 ms deadline. Keep submitted and merged GitHub receipts and published byte readback with their actual revisions. Independently booted Debian, the Windows routed-peer cells and external repeat, FEM, empirical validation, dependency admission, general or untrusted execution, production and a formal alpha designation retain their separate gates. A further construction cycle requires fresh operator direction. [Component reference](docs/INTERNAL_SCIENTIFIC_COMPONENTS.md) · [Handoff](docs/NEXT_CONSTRUCTION_PACKET.md)

## R39 local scientific evidence (historical)

Seven fixed thermal histories verified unequal material diffusivities, convergence and the equal-diffusivity control. A separate worker completed its first step before cancellation. The Student-t trial retained 6,912 pairs across 18 restored Philox shards. All 25 registered family comparisons passed. The local cycle archived 62 original captures and their manifest at producer `05f172201fbc6dc42d31d56e275f6f1ec2a4d3b3`. The separate SDK verifier checked all 21 installed revision contracts. Hosted events and publication readback each require their own revision-bound receipt. [Thermal benchmark](docs/UNEQUAL_DIFFUSIVITY.md) · [Student-t trial](docs/STUDENT_T_COPULA.md) · [Local verification](evidence/r39_verification/local.json) · [Original captures](evidence/unequal_diffusivity_student_t_001/manifest.json)

Run the cycle verifier from a clean checkout at the recorded public producer with the original capture directory. For published R39 volumes, check the separate publication and original-capture digests before invoking `tools/indexed_science_archive.py restore`. R35–R38 use their original monolithic recovery route. Return control to the operator after exact-revision hosted verification and published archive readback. [Operator handoff](docs/NEXT_CONSTRUCTION_PACKET.md)

## R38 direction (historical)

The complete 37-file Linux cycle (36 captures plus their manifest) captured six nonseparable thermal histories and three fixed Gaussian copulas along with earlier regressions. The source tree was `0bcedc3a441728e23b57d2e9091ad482851e16bf`. Run the complete verifier on the original producer with standard-GIL CPython 3.14.10. A separate current checkout supplies the archive. [Physical and statistical results](docs/PROJECT_STATUS.md) · [Manifest](evidence/nonseparable_copula_001/manifest.json)

```sh
repo=$(git rev-parse --show-toplevel)
captures="$repo/evidence/nonseparable_copula_001"
producer=7012cc263ebfdecca0b1b8062a742dfff79f2d69
scratch=$(mktemp -d)
git worktree add --detach "$scratch/source" "$producer"
(cd "$scratch/source" && python -I -B tools/numerical_cycle.py verify --directory "$captures" --revision "$producer")
```

Separate from the scientific replay, the R38 developer wheel was installed offline, checked through all 21 exact revision contracts and removed. The first trial stopped during `ensurepip`. Its copied interpreter tried to load `encodings` from an unavailable standard-library path. The retry using the resolved CPython 3.14.10 executable passed. Both runs used the shared host kernel. [Original package attempts](evidence/r38_linux_devkit_001/attempts.json) · [Successful qualification](evidence/r38_linux_devkit_001/qualification.json)

To recover hosted originals from a published checkpoint, use `tools/recover_numerical_checkpoint.py` with the event, its full producer revision, and a new directory. Use `--component devkit` to recover the separate installed-SDK record for the same event. The public R37 predecessor identifies PR #41, its source tree and all six required checks on both submitted and merged revisions. The original R37 statistics and derived measurement receipts still govern the two accepted downstream slices. [R37 predecessor](https://drive.google.com/open?id=1bQr-icCmvp_tTIfT5fYqw2Dn6le5tFQ8) · [Accepted slices](state/resumption.json)

ASC-WP-005A next proposes a transient with unequal material diffusivities and an independent coupled reference. ASC-WP-011A separately proposes a fixed Student-t copula with known tail probabilities. The independently booted Debian target, Windows peer lab and native FEM profile each require their own qualifying environment. Both are proposals. A successor trial requires separate maintainer authority and preregistration before execution. [Construction packet](docs/NEXT_CONSTRUCTION_PACKET.md)

## R37 direction (historical)

ASC-WP-005A / ASC-SCI-S2 remains the primary scientific packet. R37 measured the seven fixed material-interface partitions, a second steady Poisson problem, the statistical foundation trial, a synthetic scoring and simulation derivation, and three exact-worker readiness trials. The complete Debian userland producer was `c6696e9557c73f6ffd62be5555071aa9c8731cbb`. Its scientific verifier replayed the 27 original captures listed in the manifest. The producer ID identifies the measured source. Obtain submitted and merged revisions and their CI dispositions from the public milestone checkpoint and GitHub. [R37 manifest](evidence/interface_statistics_001/manifest.json) · [Project status](docs/PROJECT_STATUS.md)

To replay the complete cycle from a checkout containing the evidence, keep that evidence directory outside the producer worktree. Use the project's pinned standard-GIL CPython.

```sh
repo=$(git rev-parse --show-toplevel)
captures="$repo/evidence/interface_statistics_001"
producer=c6696e9557c73f6ffd62be5555071aa9c8731cbb
scratch=$(mktemp -d)
git worktree add --detach "$scratch/source" "$producer"
(cd "$scratch/source" && python -I -B tools/numerical_cycle.py verify --directory "$captures" --revision "$producer")
```

The first interface, Poisson and statistics gates also retain their original producer-specific captures and rejection cases. The developer wheel has a separate offline installation receipt. The recurring PR #39 pre-readiness deadline failure remains unresolved. [Interface](docs/THERMAL_INTERFACE_BENCHMARK.md) · [Poisson](docs/THERMAL_POISSON.md) · [Statistics](docs/STATISTICAL_FOUNDATIONS.md) · [Installation](docs/LINUX_DEVELOPER_PACKAGE.md) · [PR #39 failed job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48132844054/job/147713365030)

Preregister a nonseparable 2D heat problem whose normal flux changes with position along the interface. The separately gated statistical extension follows its own reference, seed and acceptance record. Keep independent Debian boot, the offline Windows peer lab and DOLFINx/PETSc/MPI qualification as distinct prerequisites. Resolve the authorized work against live state. [Next construction packet](docs/NEXT_CONSTRUCTION_PACKET.md) · [Statistical roadmap](docs/STATISTICAL_BEHAVIORAL_ROADMAP.md)

## R36 direction (historical)

Use the [current documentation index](docs/DOCUMENTATION_INDEX.md) and [next construction sequence](docs/NEXT_CONSTRUCTION_PACKET.md) alongside live packet state. The PR #39 post-merge readiness failure and passing retry are retained in `state/documentation.json`; no deadline change or root-cause resolution is asserted. The archived R36 scientific evidence remains distinct from later documentation commits.

Read [current project maturity](docs/PROJECT_STATUS.md). Supplementary operator-directed statistical track: [human roadmap](docs/STATISTICAL_BEHAVIORAL_ROADMAP.md) and [machine roadmap](state/statistical_roadmap.json). ASC-WP-011A is the ready bounded statistics entry; ASC-WP-012A and ASC-WP-013A depend on applicable accepted slices. Do not replace ASC-WP-005A or infer new execution, dataset or production authority. The current checkpoint remains the last verified merged R36 until a successor is verified.

ASC-WP-005A has entered ASC-SCI-S2. The fixed asymmetric rod and rectangular plate have verified fields, independent spatial and temporal convergence, signed boundary powers, integrated boundary heats and dimensional energy balances. The [construction record](state/workspace_construction.json) identifies both preregistrations and the complete Debian userland run. The [R35 predecessor checkpoint](https://drive.google.com/open?id=1EYya2dGnO1psPtMfSBAGxEj0SnLEYQd4) identifies the preceding main and CI jobs.

For offline replay, start from this repository and use a fresh checkout at the revision in the [original capture manifest](evidence/spatial_heat_001/manifest.json).

```sh
repo=$(git rev-parse --show-toplevel)
captures="$repo/evidence/spatial_heat_001"
producer=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["revision"])' "$captures/manifest.json")
scratch=$(mktemp -d)
git worktree add --detach "$scratch/source" "$producer"
(cd "$scratch/source" && python -I -B tools/numerical_cycle.py verify --directory "$captures" --revision "$producer")
```

The [rod](docs/ASYMMETRIC_ROD_BENCHMARK.md) and [plate](docs/HEAT_PLATE_BENCHMARK.md) guides also recover the original, separately staged measurements. The public R36 machine checkpoint carries the exact submitted and merged CI captures. Use `tools/recover_numerical_checkpoint.py` with its event, full producer SHA and a new output directory, then repeat the replay at the matching commit. Resolve live main and both CI workflows before continuing.

The proposed next scientific slice is a two-material plate with a manufactured interface. Specify conductivity, interface location, source, reference temperatures and face conductance before solving. Check heat-flux continuity and deliberately falsify the interface discretization. The [DOLFINx review](docs/DOLFINX_BACKEND_REVIEW.md) gives a parallel route to a fixed Poisson benchmark once a separate Debian-native dependency and execution profile qualifies. Independent Debian boot and Windows routed-peer measurements remain open.

## R35 direction (historical)

ASC-SCI-S1 has a fixed transient 1D heat-conduction benchmark. Recover the original Debian measurements from the [evidence manifest](evidence/heat_rod_001/manifest.json) and use the [heat guide](docs/HEAT_ROD_BENCHMARK.md) to check the actual fields, both end heats and separate refinement studies. The R35 public machine checkpoint records the exact submitted and merged CI evidence. Resolve those revisions and workflow outcomes live. [R34 predecessor](https://drive.google.com/open?id=15wKWjgwDiwBkSe9KdZHzQWCvKgSLqlEj)

The next bounded ASC-WP-005A scientific packet is the entry to ASC-SCI-S2. Start with an asymmetric manufactured 1D field with distinguishable left and right heat fluxes. Specify boundary lifting and independent references before extending the solver. Production, ordinary native dispatch, general external data and the independent Debian and Windows qualification gates retain their existing dispositions.

## R34 direction (historical)

Use ASC-WP-005A to construct the fixed one-dimensional heat benchmark in ASC-SCI-S1. R34 supplies the numerical array, error checks, adaptive scalar/vector trajectory and sparse second-difference evidence it needs. The physical initial/boundary-value model, units, spatial and temporal refinement and energy checks remain for S1. The [cycle guide](docs/NUMERICAL_CYCLE.md) gives exact recovery and replay commands. The [roadmap](docs/SCIENTIFIC_ROADMAP.md) specifies the continuous and semi-discrete references. Ordinary native numerical dispatch remains held.

Read the numerical cycle entry in [construction state](state/workspace_construction.json) for the immutable local measurement and the public checkpoint naming convention. Resolve the merged PR and CI again on live main. The [versioned R33 erratum](docs/R33_ARCHIVE_RECOVERY_ERRATUM.md) restores each original capture to a distinct file. [R33 public predecessor](https://drive.google.com/open?id=15d3DYEKhkKHquITUDyKjHsOO5a1-Svbc)

## R33 direction (historical)

Use ASC-WP-005A. The supervised Linux catalog has 20 exact operations. Request general solve revision 2 for the normalized inconsistency witness. Request `math.polynomial.integrate_definite` for a scalar integral. Revision 1 general-solver requests and historical result schemas remain supported. Reproduce the R33 benchmark from the measurement revision recorded under `scientific_foundations` in [construction state](state/workspace_construction.json). For the R31 report, run its original verifier at its producer commit.

Continue the F1 numerical trial by testing scaled dense systems and reviewing execution constraints before expanding beyond fixed fixtures. The [roadmap](docs/SCIENTIFIC_ROADMAP.md) defines the F2 analytic time-evolution case and entry criteria. The public R33 machine checkpoint records PR and post-merge evidence. R32 main was `fb98f1dcdd652e9f887226a6aa0af4991edd4270`. Its downloaded machine record has SHA-256 `abde38ec6dc862d1d39813a6152f810bb9aa388b6c494287079d0a8675c4b73f`. [R32 checkpoint](https://drive.google.com/open?id=1MZIX7CzoWxnf8_u6N1c0ZEK6dO_mb61C)

## R32 direction (historical)

Read [scientific roadmap](docs/SCIENTIFIC_ROADMAP.md) and [machine-readable phase plan](state/scientific_roadmap.json) before selecting work. Linux is primary; Debian is the preferred separately verified target, Ubuntu remains CI, Windows is maintained independently. Default next packet is ASC-WP-005A, starting with R31's exact inconsistency witness and scalar definite integral proposals. Develop numerical foundations, then time evolution, heat diffusion, PDE/finite elements and coupled multiphysics. No simulation has been implemented. Windows peer evidence remains conditional on the external lab with admission HOLD. Preserve production prerequisites and existing worker restrictions.

R31 PR #33 merged at `b9bda3721f46aa9369cbb56aaf0204aa1b805c62`; both merged workflows and all five jobs passed. [R31 machine record](https://drive.google.com/open?id=1Ol-cijGZFTvVjqzI2uFDrFFfBGKEYjSk) preserves benchmark and unavailable peer-lab evidence.

## R31 scientific verification and Windows evidence (retained baseline)

The predecessor is the R30 documentation merge `33d89144d9733b798cb8f13e11132c0cf7340346`. Its 5,408-byte public machine record has SHA-256 `e7de506b3a3ee3d862d8cae01bd9ce7d14e1c96f34dd72972038b53229487469`. [R30 pull request](https://github.com/drop0ne/atticus-scientific-computing/pull/32) · [R30 checkpoint](https://drive.google.com/open?id=1aeccoarWnxaWFg7p4ra6bOq_zVKhjYq0)

Under **ASC-WP-005A**, reproduce the synthetic polynomial, affine-system and arithmetic-chain workflows using the trusted Linux x86-64 SDK. In a clean checkout with the pinned CPython, run `python tools/run_research_reuse.py --repeats 3 --output reuse.json` with a new output path. Replay that file with `python tools/verify_research_reuse.py reuse.json --revision "$(git rev-parse HEAD)"`. Replay checks exact mathematics and request/receipt bindings. Execution authenticity remains unknown. [Research reuse benchmark](docs/RESEARCH_REUSE_BENCHMARK.md)

The retained local report contains 18 workflow samples and 33 supervised requests. At its original producer revision, check it with `python tools/verify_research_reuse.py evidence/research_reuse_001/local.json --revision 194047bfb2f5177aa0bedb447b98524f4f0f9821`. The first proposed extension is an independently checkable exact linear inconsistency witness. [Retained local report](evidence/research_reuse_001/local.json)

**ASC-WP-006A-PEER-EVIDENCE** requires a separately authorized disposable offline Windows host and guest. Both topology commands ran on the same Linux x86-64 executor and returned `NOT_RUN` with reason `WINDOWS_X64_REQUIRED`. The commands sent zero packets and performed no native host or guest inspection. This workspace had no access to the required pair. Its availability elsewhere is unknown. The six routed cells and the independent repeat remain open. Ordinary candidate dispatch continues to return `PROFILE_NOT_ADMITTED`. [Availability record](evidence/research_reuse_001/peer_availability.json) · [Strict peer procedure](docs/WINDOWS_DEFAULT_DENY_PEER_LAB.md)

## Windows candidate history through R30

The R29 Windows implementation started from R28 at `ef31df07178c3f8dd10a3414a7db7460428f7bd1`. The machine checkpoint is 86,775 bytes with SHA-256 `46b9bdf6d549dbb8f60dfbaaf2c6049a08da852eb90a36018e14b0595132d205`. Design PR #30 merged at `f63dacb40c1e3ebe8a43588977538dd4aa787d4e`. Its first Linux push job reached the deadline before the cancellation probe acknowledged readiness. The same-revision retry passed. [R28 machine checkpoint](https://drive.google.com/open?id=17jjhLFQuQpdURhfcrelkmulRbjTNy2ce) · [Original PR 30 job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48064851341/job/147472069153) · [Retry](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48064851341/job/147473577260)

Implementation PR #31 adds a separate held `windows-default-deny` candidate. Its measured head `1d328bb4c4cbfcf12c173c19f9246c66b3278d4f` passed both hosted Windows sections. All 37 filesystem checks and six localhost cells passed for each request. The six routed cells remain unexecuted, so the candidate withholds output. [Hosted evidence](evidence/construction_001/windows_default_profile_hosted.json). Use `python -m asc.local discover` to check the ordinary no-launch disposition. Read the profile’s per-cell tracker, then reproduce the arithmetic and lifecycle sections on the stated Windows target. Obtain routed evidence only on the verified offline two-system fixture. Verify the latest PR and main gates at their exact revisions and preserve failed attempts. [Implementation PR](https://github.com/drop0ne/atticus-scientific-computing/pull/31) · [Tracker and reproduction](docs/WINDOWS_DEFAULT_DENY_PROFILE.md) · [Peer lab](docs/WINDOWS_DEFAULT_DENY_PEER_LAB.md)

The final submitted PR #31 head `6aafc07e606d5ba2eb1db2c3a7e1218d56135824` merged at `b05df3206a3c4a2523721015a898aab3b1d0a419`. All five final main jobs passed ([foundation](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48071616908), [symbolic](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48071616673)); the earlier submitted-head structured GCD deadline miss and its same-revision retry remain in the R29 archive. The dedicated merged job repeated eight arithmetic and eight lifecycle cases. The candidate remains held. Read the [R29 report](https://drive.google.com/open?id=19uhUKaWpUNRQR1iOm6saY42F7taO3Wji) and [R29 machine checkpoint](https://drive.google.com/open?id=1zdjDfUNe2t9kYUl2AOsi9g5vlPSqYA-t). R30 verified both downloaded file hashes and the R28 predecessor link.

**Next gate: native peer evidence.** Read [the R30 next-action review](docs/NEXT_MILESTONE_R30.md). A verified disposable offline host and guest are required; availability was not established during the review. Do not repeat hosted loopback-only trials as substitutes for routed evidence. If the lab is unavailable, retain HOLD and proceed only with independent authorized work on the existing trusted Linux mathematical interface. This is not a production admission decision.

## Verified starting position (historical R06 evidence baseline)

PR #6 merged at `0df9c16146c182d114e80c36e9ab20e638fff4ed`. Its corrected head `e3486659c28033d65333f16a72d66e3135abcf94` passed Linux and Windows foundation and symbolic trial workflows. Main push runs 47910228102 and 47910228018 also succeeded. CPython 3.14.10 x64 is the provisional orchestrator; other languages are best-fit, separately pinned profiles. There are 23 candidate upstream packages, 11 proposed profiles, zero approved production dependencies and zero callable scientific capabilities. SymPy 1.14.0 and mpmath 1.3.0 passed hash, license, dependency and 11-test-per-platform bounded trial; official upstream support and broader approval are not established. The first trial failed before install on an optional marker and was corrected; preserve both results. The repository is pre-alpha/unreleased, not a validated physics engine.

## Current work queue

**ASC-CONSTRUCT-001.** The trusted development milestone implements exact arithmetic, 20 supervised Linux developer operations and distinct reviewed Windows trials. The Linux-specific worker returns `UNSUPPORTED_PLATFORM` on Windows; the separate reviewed-scalar fixtures remain available within their recorded scope. The new `windows-default-deny` candidate returns `PROFILE_NOT_ADMITTED` without launching in ordinary SDK/CLI use. Both paths use the pinned CPython 3.14.10 x64 standard-GIL interpreter in CI. From the repository root run `python tools/run_arithmetic_examples.py`, `python tools/run_worker_examples.py` and the foundation suite. The worker command emits request bytes, identities, mathematical checks and resource observations. See the [worker contract](docs/DEVELOPER_WORKER.md), [developer acceptance](state/developer_acceptance.json), [phase evidence](state/workspace_construction.json) and [local receipt](evidence/construction_001/linux_worker_examples.json).

Run `python tools/run_windows_job_trial.py` for the Windows Job Object control trial. Consult the [Windows construction record](docs/WINDOWS_WORKER_CONSTRUCTION.md), the Windows foundation job for the exact revision, and the R18 and R19 Drive checkpoints. Use `python -m asc.dev_windows_combined` to reproduce the fixed same-process GCD experiment on Windows x64. The [AppContainer trial](docs/WINDOWS_APPCONTAINER_TRIAL.md) records token identity, protected-file access and loopback observations separately. Read the exact Windows job and its explicit status for each control before expanding any claim. The [fixed Windows CPython arithmetic trial](docs/WINDOWS_PYTHON_ARITHMETIC.md) invokes the same reviewed kernel as the direct developer examples. Retrieve its receipt from the exact revision’s Windows foundation job. The general Windows worker and its acceptance decision remain separate. The [C001-D dependency review](docs/CONSTRUCTION_DEPENDENCY_REVIEW.md) records the separate symbolic production holds.

Reproduce the R21 framed request and result protocol, worker byte digest, negative outcomes and cleanup with `python tools/run_windows_structured_worker.py`. Read the [Windows structured worker guide](docs/WINDOWS_STRUCTURED_WORKER.md) before interpreting filesystem or network measurements.

Read the [per-flow Windows verification guide](docs/WINDOWS_NETWORK_VERIFICATION.md) and the exact Windows foundation receipt for the fixed TCP and UDP endpoints. On Linux, the cancellation test waits for the confined worker to acknowledge the probe before requesting termination. The first R23 post-merge Ubuntu job returned a generic error for the subsequent arithmetic request. Its original cause is unknown. [Failed first job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47982197422/job/147193931497) · [Same-revision successful rerun](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47982197422/job/147194503551)

Use the [polynomial](docs/POLYNOMIALS.md) and [matrix](docs/MATRICES.md) developer APIs for bounded exact work. The [four calculus cases](docs/SYMBOLIC_CALCULUS_TRIAL.md) run in the locked trial environment.

Start with `python -m asc.local discover`. The developer catalog includes `math.polynomial.integrate` with the normalization F(0)=0. Replay the [pinned Linux integration receipt](evidence/construction_001/normalized_polynomial_integral.json) on either host. The [independent benchmark](tests/test_polynomial_integral_benchmark.py) exercises the full representable output-degree range. Read the [Windows calibration guide](docs/WINDOWS_NETWORK_CALIBRATION.md) and the exact CI receipts for independently attributed flows and cleanup. At the R26 PR head the dedicated Windows job matched Security event 5157 to both deliberate controls. After merge, two dedicated runs at the same revision matched UDP but missed the required TCP event. [First failed job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47990214694/job/147220380044) · [Second failed job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47990214694/job/147221184050). Both unforced worker denial verdicts remain on hold. R28 verified both deliberately installed filters on the arithmetic worker itself. See the current network assignment below. For rectangular or singular systems, run `math.matrix.solve_general` and replay the [pinned affine solution](evidence/construction_001/rectangular_linear_solve.json). The [local SDK and CLI guide](docs/LOCAL_INTERFACE.md) covers request construction, execution, evidence and offline mathematical verification.

ASC-WP-005A continues independently on reference-source authentication, rights, uncertainty and model applicability. ASC-WP-008A/009A production integration remains blocked. [Release acceptance](state/release_acceptance.json) retains the symbolic dependency holds. See [resumption](state/resumption.json) for all packets, dependencies, unfinished checks and authorized scope.

## Checkpoint discipline (no departing-chat handoff required)

At each material change and before stopping, update relevant code/docstrings, public specs/function reference, tests, task and packet state, developer log and changelog. On authorized branches preserve incomplete work and record exact branch/PR, worktree state, failures, results, decisions, source pins, unresolved items and next action; do not make a checkpoint pretend to be merged. Git/PR/CI are evidence; current HEAD is computed, never guessed or self-referentially embedded. Use immutable historical baseline and readback; compare actual HEAD. Keep resumption metadata current with the implementation, not just at session close. Archive a public documentation checkpoint bound to the actual revision, verify intended parent, sharing and hashes. Preserve revision lineage. Continuous sync is not yet configured. Do not write private records to this public folder. Do not merge unless both workflows and required scope/privacy/license gates pass at the exact intended PR head and current base.

A fresh agent should be able to generate its own resumption report from these sources. Independent fresh-provider end-to-end restoration remains to be tested; access and tool capabilities may vary.

Reproduce the R28 deliberately filtered fixture on the dedicated Windows runner with `python tools/run_windows_filtered_arithmetic.py --disposable-filtered-worker`. R28 measured the confined arithmetic worker under temporary loopback filters. TCP recorded FILTER_ID_5157_VERIFIED and UDP recorded FILTER_ID_5157_VERIFIED. The R29 candidate above requires separate native evidence and explicit admission. [R28 native receipt](evidence/construction_001/windows_filtered_arithmetic.json) · [Worker and audit controls](docs/WINDOWS_NETWORK_CALIBRATION.md)
