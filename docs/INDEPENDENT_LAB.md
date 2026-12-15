# Local ASC qualification laboratory

**Experimental developer utility.** An operator controls this offline runner. No service, login, AI account, remote instructions or scientific admission is involved. A profile result covers one approved source, plan and machine. A Debian guest boot decision, independent review and production security remain separate.

## First-run checklist

1. Prepare the disposable Debian guest below. Stage the compiler, linker, runtime and reviewed source before disconnecting. Keep the virtual disk and evidence directory separate from personal files.
2. Check the approved commit and tree against the fetched objects. Use the absolute PY path from section 2 in each new shell. Stop on a mismatch or missing prerequisite.
3. From a terminal in the clean checkout, run the guided SDK command in section 2. Compare the plan and limits with your approved inputs. Enter the displayed digest only after review. Any other entry cancels.
4. Keep the report digest separately. Require PASS, clean shutdown and all 21 contracts. Review the reduced export before sharing. Keep the complete run private and preserve a failed attempt in its original directory.
5. Independent boot needs its own reviewed evidence. The offline suite is optional and separate from the first SDK run. The A03 inventory contains 804 identities. It schedules 800 offline and defers four network controls. No routed peer is authorized.
6. Check the 800 selected names against SHA-256 `5eeb96d02ffb4e05406198b801ba5fb5799b50ec307ada2971d765af396f76d3` using sorted ASCII names, each ending in LF. Verify every verbose row, method, identity and approved skip reason. Count passes separately. Compare the count, elapsed-time line and single terminal status with the rows. Keep diagnostics on their assigned stream. Stop on unknown output, added skips or conflicting summaries.

## 1. Prepare a clean guest

1. Create a dedicated x86-64 VM. Four to eight vCPUs, 8–16 GiB of RAM and 80–100 GB of disk are suggested starting resources. They are not minimums. Use a dedicated virtual disk with no host shares, credentials, forwarded agents, clipboard bridge or other users' data.
2. Follow the [Debian 13 amd64 installation guide](https://www.debian.org/releases/trixie/amd64/). Verify signed installation media against the [Debian instructions](https://www.debian.org/CD/verify). Boot the installed guest kernel. Use a nonprivileged laboratory account. During a separate administrator-controlled acquisition window install the supported security updates and distribution packages for Git, Bubblewrap, util-linux, dpkg, tar, gzip, xz-utils and their libraries. For the launcher build also stage Debian gcc, binutils, libc6-dev and the compiler runtime development files from the same reviewed snapshot. Confirm that cc, ld and GNU tar are available in the build workspace. Record their versions and digests. Keep them outside the sandbox. Preserve the package lock, trusted origin and snapshot identifier offline. The runner does no acquisition.
3. Stage a reviewed, self-contained standard-GIL CPython 3.14.10 in a dedicated prefix, with its original base executable, relocatable libpython, standard library, venv and ensurepip. Keep the bundled pip wheel. Use no third-party site startup files. Use the resolved base binary, never a venv or PATH shim. Check the build provenance, hashes, library resolution and version before approving this interpreter. Keep Debian's own interpreter intact. See [runtime compatibility](RUNTIME_COMPATIBILITY.md) and [SDK qualification](LINUX_DEVELOPER_PACKAGE.md).
4. Use a clean full Git clone of reviewed ASC history. Fetch and authenticate the expected source out of band before testing. The candidate must contain the laboratory tool and descend from the accepted integrated R45 source. A branch name alone does not establish authority. Take a clean snapshot. Disconnect the VM network adapter before running any mathematical profile.
5. Separately record operator confirmation of a boot from the VM disk, timestamp, a redacted console or boot log identifying the guest kernel and the VM boundary. Keep this outside the evidence directory. Redact identifiers, IP addresses and machine IDs. Environment metadata cannot establish independent boot. A container uses a shared kernel even if its distribution is Debian.

### Verify and stage a base runtime

During acquisition, obtain a full clean clone and record an independent reviewer's approved commit and tree. Fetch the experimental branch with Git before disconnecting the guest. Check the exact objects. A moving branch is only a locator.

```sh
git fetch --no-tags origin refs/heads/asc/r46-a02-integration
REV='<reviewed full commit>'
TREE='<reviewed full tree>'
test "$(git rev-parse FETCH_HEAD)" = "$REV" || exit 1
test "$(git rev-parse "$REV^{tree}")" = "$TREE" || exit 1
git switch --detach "$REV"
git status --porcelain
git fsck --full
```

Require clean status and successful integrity checks. The SDK does not need scientific wheels. For a manually staged base matching the development path, obtain the `python.filename` archive from the registered `python.urls` in [the historical acquisition record](../state/r41_reference_inputs.json) during separate administrator-reviewed acquisition. The archive is a Linux x64 GitHub Actions binary with an Ubuntu build, tested here against Debian libraries. Verify publisher provenance, license conditions, hash, security review and compatibility for this guest before use. Do not run the archive installer. Keep Debian's system Python intact.

One reproducible example uses the Debian compiler and linker from the approved build snapshot with GNU tar. In a new private working directory, place only that verified archive. Use the following offline as the laboratory user. A two-line launcher links the supplied libpython with a relative library path so the same runtime can run at a different path in a temporary sandbox. The runner stages only the necessary interpreter, vetted libraries and filtered standard library, leaving the compiler and source file outside the sandbox.

```sh
set -eu
umask 077
TAR=python-3.14.10-linux-24.04-x64.tar.gz
printf '%s  %s\n' d67d217db8480fd474bac19db80f6b956362432cca30ed6ac6fbe5a2bba6b4cd "$TAR" | sha256sum -c -
mkdir -p stage/bin
tar --extract --gzip --file="$TAR" --directory=stage --no-same-owner --no-same-permissions \
  --exclude='*/site-packages' --exclude='*/test' --exclude='*/__pycache__' \
  --exclude='*/tkinter' --exclude='*/idlelib' ./lib/libpython3.14.so.1.0 ./lib/python3.14
cat > launcher.c <<'C'
extern int Py_BytesMain(int, char **);
int main(int argc, char **argv) { return Py_BytesMain(argc, argv); }
C
cc -O2 launcher.c -Lstage/lib -Wl,-rpath,'$ORIGIN/../lib' -l:libpython3.14.so.1.0 -o stage/bin/python3.14
PY="$PWD/stage/bin/python3.14"
sha256sum "$PY" stage/lib/libpython3.14.so.1.0
```

Development executable SHA-256 was `b8f17b596bada6ca87f18b15a24d6c98e9b6bfdf7006e9570f8d777559d74ed3`. The filtered Python base in the SDK plan was `f39637b5ae1e5f4916e1df7461e796c49895d2a6ed944dbba98d578bd9588d7f`. Compiler differences can change the executable. Stop on any difference and obtain separate source and runtime review. Record the verified toolchain, source archive and executable hashes. After verification, return to the clean checkout without changing the absolute PY path. Record the inspected guest independently and keep the network disconnected. The mandatory SDK profile is independent of the optional loopback tests.

## 2. Review the exact plan

Use a fresh shell in the reviewed checkout. Supply the full authorized laboratory commit and replace /absolute/path/to/stage with your reviewed staging directory. Restore PY in every new shell. The example pins the development launcher hash. A different launcher requires review before use.

```sh
umask 077
REV='<approved 40-character commit>'
STAGE="$(cd /absolute/path/to/stage && pwd -P)" || exit 1
PY="$STAGE/bin/python3.14"
test "$(sha256sum "$PY" | cut -d' ' -f1)" = b8f17b596bada6ca87f18b15a24d6c98e9b6bfdf7006e9570f8d777559d74ed3 || exit 1
test -x "$PY" || exit 1
git switch --detach "$REV"
test "$(git rev-parse HEAD)" = "$REV" || exit 1
git status --short
"$PY" -I -B -S tools/asc_lab.py inspect
"$PY" -I -B -S tools/asc_lab.py plan sdk --revision "$REV" > ../sdk.plan.json
cat ../sdk.plan.json
sha256sum ../sdk.plan.json
```

Inspect the source tree, digest of the runner and staged interpreter, commands, limits, dependencies and expected evidence. Resolve any blockers first. Approve only a locally generated plan for a reviewed checkout. The runner rebuilds its command list from the local profile and refuses changed plans even with a matching caller-supplied hash. Approval is a local operator action, not a digital signature.

### Guided local run

For the mandatory SDK check, use the reviewed variables above in the disconnected guest. Run one profile per new directory. The guide shows the proposed actions and their exact plan. Inspect the approved sources, runtime, costs and isolation policy before copying the full displayed plan SHA-256 into the terminal. Enter an empty line to cancel. Missing tools or mismatched identities stop execution. No network access is needed.

```sh
"$PY" -I -B -S tools/asc_lab.py guide sdk --revision "$REV" --out ../sdk-first
```

Retain the report SHA-256 separately before doing anything else. The guide verifies local evidence after an approved run. Enter `SAVE` to write a minimized review alongside the directory. Keep the original directory intact. The manual plan/run procedure below remains available for local automation with separate approval.

The four additional offline choices are `r45`, `x44`, `batch` and `external`. Substitute the profile name and choose a different output location each time. They require the same R45 source ancestry and use fixed synthetic inputs. They need neither external data files nor scientific wheels. Each is an independently approvable check of selected identities. The full original scientific event campaigns remain separately bound to their respective execution environments.

## 3. Run, check and share

```sh
APPROVED='<SHA-256 of the plan personally reviewed>'
"$PY" -I -B -S tools/asc_lab.py run --plan ../sdk.plan.json --approve "$APPROVED" --out ../sdk-run-001
```

Retain the printed report SHA-256 independently. Use the same runner for offline readback. A successful verification means the archived bytes match their anchor. Read the separate qualification disposition.

```sh
ANCHOR='<independently retained report SHA-256>'
"$PY" -I -B -S tools/asc_lab.py report ../sdk-run-001 --anchor "$ANCHOR"
"$PY" -I -B -S tools/asc_lab.py verify ../sdk-run-001 --anchor "$ANCHOR"
"$PY" -I -B -S tools/asc_lab.py export ../sdk-run-001 --anchor "$ANCHOR" > ../sdk-summary.json
cat ../sdk-summary.json
```

The minimized export includes source and plan identifiers, aggregate step status, cleanup and digest. It omits original logs, host details, PIDs and namespace records. Share only after personal review. Independent scientific review requires a separate authorized transfer of the original evidence. Neither an exported hash nor a replay authenticates execution by itself.

Keep all failures. An unmet prerequisite produces NOT_RUN or HOLD. Command failure, interruption, loss of containment and evidence errors preclude a pass. An abrupt power loss may leave only a partial directory. Preserve it as incomplete, restore the clean guest snapshot, regenerate a new plan and use a new output directory. Never reuse a previous approval for changed inputs.

### Evidence for a reviewer

Use this option for a successful SDK, R45, X44, batch or external run. As with the guide, the reviewer needs the original plan and report digests from an independent channel. Preserve the source, guest snapshot, all failures, stderr and complete originals locally. Reproduce the projection against its retained report before sending any authorized copy.

```sh
"$PY" -I -B -S tools/asc_lab.py review ../sdk-run-001 --anchor "$ANCHOR" > ../sdk-review.json
sha256sum ../sdk-review.json
```

Inspect the JSON personally. It includes approved source and runtime digests, limits, wall intervals, per-step exit, cleanup and stream digests. It excludes raw paths, console text, names, machine identifiers, namespace identifiers and network details. The SDK adds all exact targets and observed outputs, refusal status, worker costs, two-build wheel identity, uninstall status and individual lifecycle results. Other profiles expose registered classifications and proof digests. The factor profile also includes structural controls. The kernel is represented by a digest so a reviewer with the separately reviewed guest kernel version can check it. The body digest uses sorted ASCII JSON, two-space indentation, finite numbers and a single final LF. The full-file digest is a separate binding.

The reviewer compares the externally retained whole-file digest, source, plan, runner, runtime and report digests before checking classifications and recomputing the fixed cases. Digests alone cannot establish truthful local execution or show boot provenance. Request a separately authorized local review if more evidence is necessary. Keep original evidence private.

### Optional guest witness

Only an operator who actually booted the clean, independently installed guest disk, inspected the boot console and kernel and reviewed privacy may issue this separate testimony. Do not run this step in a container. Preserve the dated console evidence locally. Reviewers check this record against the independently retained boot observations and exact SDK report. An unconfirmed, self-asserted or conflicting record leaves the hold unchanged.

```sh
"$PY" -I -B -S tools/asc_lab.py boot ../sdk-run-001 --anchor "$ANCHOR" \
  --operator-boot --disk-boot --clean-guest --kernel-reviewed --privacy-reviewed > ../guest-witness.json
sha256sum ../guest-witness.json
```

The five flags are explicit human attestations. Known shared-kernel indicators cause refusal. Absence of those indicators proves nothing about the boot. Even complete testimony emits `NOT_QUALIFIED` pending independent review. Do not send any data automatically.

## 4. Profiles

| Profile | Coverage |
|---|---|
| sdk | Mandatory first run. Double build, offline isolated installation, 21 exact revision contracts, hand-derived results, malformed requests, CLI checks, removal, independent receipt replay and worker lifecycle tests. |
| lifecycle | Worker limits, cancellation under the original 3,000 ms readiness deadline, process cleanup and successful recovery. No dedicated readiness campaign. |
| foundation | Runtime, state and local discovery suite. Review all platform skips separately. |
| foundation_offline | Explicit offline subset with complete discovery and deferred controls recorded. |
| local_controls | Four fixed socket controls in a separate loopback-only namespace. No routed peers. |
| symbolic | Verified SymPy and mpmath wheels in an ephemeral environment, followed by three registered benchmark programs. |
| r41 | Original fingerprinted two-instance reference qualification with historical replay and controls. |
| r42, r43, r44 | Local regression subsets for conditional provenance, block conditioning and direct conditioning. Full archived scientific event qualification remains separate. |
| r45 | Two tiny exact systems cover unique, affine and inconsistent cases. Twelve structural and fault checks. |
| x44 | Six diagonal Gaussian and Student-t results for the three admitted shapes. Both 8/3 refusals and request and source substitutions. |
| batch | Four-slot fixed smoke check with private request state, whole-batch refusal and five adverse cases. Five-second step and five CPU seconds, with a 512 MiB inner limit. |
| external | Three generated Wampler response aggregates share a design. Two controls reject altered evidence. No raw observations or certification claim. |
| thermal | Locked numerical install, independent environment verification, numerical F1 and thermal regression subset. |
| inventory | Host information and tool identities. No scientific execution. |

For dependency profiles, inspect the artifact list with `plan` first. Acquire only reviewed bytes in the separate acquisition environment. Bind the same dedicated cache directory with `--cache /path/to/cache` on both `plan` and `run`. The runner checks exact filenames and digests and stages only enrolled files. See [symbolic lock](../requirements/symbolic-trial.txt), [numerical lock](../requirements/numerical-evolution-linux-x86_64.txt) and [R41 reference inputs](../state/r41_reference_inputs.json). An unavailable cache or unsuitable profile does not authorize network fallback.

### Two-profile discovery

The [original registration](LAB_R45_A02_REGISTRATION.md) is historical. See the [R46 integration review](R46_INTEGRATION.md) for the current split. Each plan uses the same source and interpreter and a different nonce. Prepare and run `foundation_offline` using the SDK planning and approval pattern. Review its explicit deferral of four names. Preserve the printed report digest as `OFF_HASH`. Full `foundation` stays available unchanged for diagnosis and may return a real nonzero socket failure.

Only after separate authorization, on an otherwise disconnected disposable VM with fresh network namespace support, prepare the other four controls. No outside interface or routed peer is needed. Check and hash the new plan personally before using its digest. Use fresh directories for every attempt.

```sh
"$PY" -I -B -S tools/asc_lab.py plan local_controls --revision "$REV" > ../local.plan.json
cat ../local.plan.json
sha256sum ../local.plan.json
LOCAL_APPROVED='<reviewed local control plan SHA-256>'
"$PY" -I -B -S tools/asc_lab.py run --allow-isolated-loopback \
  --plan ../local.plan.json --approve "$LOCAL_APPROVED" --out ../local-run
```

When local setup is unavailable, preserve the nonzero status and inspect the report if present. A refused namespace cannot be replaced by direct host socket access. Use separately retained report digests to reconcile both attempts. `../offline-run` below denotes the original offline output directory. A HOLD returns a nonzero status.

```sh
LOCAL_HASH='<retained local control report SHA-256>'
"$PY" -I -B -S tools/asc_lab.py coverage \
  --offline ../offline-run --offline-anchor "$OFF_HASH" \
  --local ../local-run --local-anchor "$LOCAL_HASH"
```

Offline qualification uses the full discovery inventory minus the four named controls. The runner checks the historical inventory digest and registered additions and binds the actual selected IDs and deferred names. It refuses changes to either partition. Platform skips remain visible. The local profile runs only the four controls and requires zero skips before it can complement the offline result. Complete ID accounting grants no Windows qualification.

## 5. Scope, isolation and interpretation

The supervisor uses a clean Git object snapshot and stages a filtered Python base, named runtime libraries, selected tools and reviewed input bytes. It runs only as a non-root account. It invokes [Bubblewrap](https://manpages.debian.org/trixie/bubblewrap/bwrap.1.en.html) with private mounts, user, IPC, UTS and PID namespaces, no effective capabilities, an empty writable scratch area, a separately controlled artifact directory and fixed child environment. For the ordinary offline profiles a [seccomp filter](https://www.kernel.org/doc/html/latest/userspace-api/seccomp_filter.html) rejects socket creation and network operations. The offline entry guard tests IPv4, IPv6 and local socket denial before launching each job. Only the separately approved local_controls plan uses a new network namespace with just loopback, restricted Internet-family stream or datagram sockets, anonymous UNIX stream pairs and three negative socket probes. There is no host fallback. This is a developer harness for reviewed inputs. Keep the VM disconnected and do not treat it as containment for untrusted code.

An isolated process can consume at most 1,536 MiB address space and 120 CPU seconds per process. The supervisor applies a 240-second step deadline and 600-second plan cutoff, a 128 MiB file limit, a 512 MiB scratch filesystem and 2 MiB per command stream. The same host may still incur additional staging, cleanup and filesystem cost. Inner experimental bounds remain in force. No machine-wide CPU or disk quota is inferred. A blocked user namespace, incompatible runtime or absent Bubblewrap is grounds to stop, never a reason to disable isolation.

**REV-R45-002 — process identity.** The registration binds an attempt, approved plan and ordered step before launch. A blocked namespace init lets the host bind the supervising process, wrapper, child ancestry and kernel [start ticks](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html). The internal entry guard records its own parent, PID and start before exec. Boot and PID-namespace context is pseudonymized per report. Exit and process-group cleanup are recorded separately. Numeric PIDs may repeat across namespaces. A different PID is insufficient proof of independent creation. Neither these controls nor the synthetic tests determine the cause of the historical R44 collision. Preserve that finding for independent review.

Local utility checks use `python -B -m unittest discover -s tests -p test_asc_lab.py -v` from the repository root. No new platform, dependency, release or producer is admitted.

## 6. Development log and outstanding checks

R45-A02 adds explicit split accounting and prospective stage instrumentation. The CLI retains the original full profile. The launch receipt distinguishes wrapper creation, namespace receipt, release, entry validation and, for the three symbolic programs, interpreter, program and first mathematical entry observations. A fixed runpy wrapper records first entry using a transient profile callback. Launch timing includes instrumentation. The last confirmed boundary limits a diagnosis. It does not identify why a missing observation failed. Keep every nonzero result. Even a successful new launch cannot resolve the earlier 5.49 ms pre-entry failure. This is separate from the unresolved historical SDK readiness issue. Preserve the 3,000 ms readiness deadline and all cleanup assertions.

An incomplete identity record blocks acceptance. If an artifact cache, runtime library, namespace or required privilege is unavailable, record the blocker, return to a clean guest snapshot and begin a new approved attempt only after resolving it. Never enable host networking, elevate the runner or relax checks to continue. If a step fails, retain the original folder, inspect report.json, the two numbered streams and the last startup observation, then use a fresh folder. Recover with the exact branch revision and approved runtime. Verify prior evidence with its original runner revision.

This branch is rooted in the scientific R44 event. The reviewed launcher precedes later Git integration and is independent of the documentation on the moving main branch.

The first developer trial at `b282dd9e2254538352163a1279669cd7c34a7fe9` passed the mandatory SDK profile. Its full discovery run failed when a clean-source Git transfer and two Windows socket controls were denied. Its R41 trial stopped on a missing isolated tool. The original failures stand.

The corrective candidate allows file-only Git transport inside the foundation and R41 sandboxes. The existing clean-source fixture uses local Git upload-pack and a system shell. No plan can supply shell commands. Full discovery still runs every selected test. When exactly the two recorded permission errors occur, expect a nonzero command exit, a nonzero runner exit and a **HOLD** with both test names. Review the skipped controls too. Keep networking disabled. A separate authorized environment must satisfy the outstanding socket checks before claiming a full suite pass.

The R41 preflight also exposed a host libc hash outside the registered B03 controls. Its dedicated profile stages the registered Debian native control inside the sandbox from the existing pinned libc6 package, checking six exact files before subsequent steps. Host libraries remain untouched. The plan shows both the actual host hashes and the explicit reconstruction. Two fresh reference instances still undergo the original fingerprint, accuracy and negative controls. This exercises a reconstructed reference environment only. Cross-platform equivalence remains deferred.

Pending work includes review of the candidate, independent guest boot evidence and operator execution of the mandatory SDK plan. Keep prior attempts and the exact plan, report and evidence together. This utility changes no scientific fixture or admission status.

The first R45-A02 utility at `5c4018f70834196798b8d4251d034ab39fe4e209` passed the SDK profile. Two qualification readers stopped after successful child exits. A diagnostic from the Git fixture shared a line with a test name. The first symbolic work marker shared the unittest progress line. Both original attempts stay on HOLD. The successor writes split-profile test progress to stdout and keeps diagnostics on stderr. It starts each symbolic marker on a fresh line. The same tests, staging, resource ceilings and exact evidence predicates apply. The local network namespace was unavailable in the developer environment.
