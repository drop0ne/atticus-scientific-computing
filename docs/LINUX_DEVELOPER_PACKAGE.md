# Offline Linux exact SDK package

The installation trial packages the 20 mathematical operation IDs and 21 revision contracts of ASC-LOCAL-1, the reviewed scalar fixtures, and the existing worker on standard-GIL CPython 3.14.10 on Linux x86-64. Its development-only distribution version is `0.0.0.dev0+g<12-hex-commit-prefix>`. The inventory binds all source bytes to the full 40-character Git commit. A formal alpha designation, publication and production acceptance remain separate decisions.

## Build and exercise

Use the pinned interpreter and a clean, authorized checkout. Set `out` to an unused path. The command creates an offline wheel and a JSON qualification report. It compares two complete builds, installs the wheel in a disposable venv from a local file with indexes and dependency installation disabled, checks every revision, exercises the installed CLI, uninstalls the distribution, and verifies package absence. The test directory and installed probe are outside the source checkout. The wheel needs no online build backend, numerical wheel or third-party Python runtime library.

```sh
out="$(mktemp -d)/qualification"
python -I -B tools/qualify_linux_devkit.py --revision "$(git rev-parse HEAD)" --directory "$out"
```

To install the resulting wheel in a dedicated clean venv on the same supported platform, use `python -m venv /path/to/asc-venv`, then `/path/to/asc-venv/bin/python -Im pip install --no-index --no-deps /path/to/the.whl`. Run `/path/to/asc-venv/bin/python -Im asc.local discover`. Remove it with `/path/to/asc-venv/bin/python -Im pip uninstall -y atticus-scientific-devkit`. Keep the system CPython, its standard library and mapped runtime, Linux kernel, procfs, and util-linux `/usr/bin/prlimit` available. Each computation must establish the existing limits, Linux controls and runtime/source identity. The wheel bundles the ASC Apache-2.0 LICENSE and NOTICE. Its data-only .pth entry makes a private directory available to the interpreter so the worker can read and hash its exact code, registry and runtime pin under its original relative paths.

| Function | Inputs, output and verification |
| --- | --- |
| `from_commit` and `build` in `tools/build_linux_devkit.py` | Full Git SHA plus an existing destination directory for build. Read an explicit inventory from immutable Git objects. Return exact source bytes or the new wheel path, SHA-256 and size. Content order, ZIP store method, timestamps and modes are fixed. RECORD binds installed bytes, and a separate inventory preserves original source digests. Existing outputs fail closed. Tests compare two builds, every RECORD digest and each source entry. |
| `qualify` and `installed` in `tools/qualify_linux_devkit.py` | Exact producer revision and fresh destination, then the existing hand-derived examples passed to an isolated installed process. Compare all returned exact integer, rational, polynomial and matrix values with the reference and independently verify their request binding. Each revision must reject malformed arguments. CLI checks exercise stdin, offline replay, zero division and a held Windows request. Report the actual wheel hash, requests, receipts, process controls, host observations and uninstall result. |
| `transport_request` in `asc/reviewed_requests.py` | One of seven named public scalar examples. Emit the original v0.1 request bytes used by both local and Windows callers. The special cases cover wide integers, divide-by-zero and result overflow. Unknown fixture names raise a contract error. |

All numerical examples in this distribution use exact dimensionless values. Size, timing and host resource observations apply only to the measured fixture, operating system and interpreter. The held Windows fixture returns its existing no-launch disposition. The fixed native scientific, symbolic, independent Debian-boot and Windows routed-peer profiles have their own qualification procedures. No dependency release, alpha tag, public service or expanded dispatch follows from this installation test.

## Measured installation and replay

The [original Debian userland receipt](../evidence/linux_exact_devkit_001/debian_userland.json) is 127,501 bytes, SHA-256 `40883381621ae3b669290e6bbffeaf95f4ac41cca89465de7189cdb601abeccc`. Producer `0cd416a66d24f1830eb6ec5f007b22058e17233f` built two byte-identical 189,799-byte wheels, SHA-256 `f0f9097bddbbf74124b30870063e740502e94bf1b0f8694a7759316774998b76`. All 21 contracts returned and replayed their hand-derived values. All 21 malformed requests were rejected. Five installed CLI checks and the subsequent uninstall check passed.

The observed host was Debian 13.7 x86-64 userland, kernel 6.18.64, virtualization detector `container-other`, with no `/dev/kvm`. No independently booted Debian host, VM or offline Windows peer pair was available to this run. Ubuntu CI produces a separate package result for its own commit and environment. The 3,000 ms readiness probe runs under its original deadline in a separate lifecycle qualification; these standard-budget package examples do not diagnose the PR #39 timeout.

Use `python -I -B tools/verify_linux_devkit.py evidence/linux_exact_devkit_001/debian_userland.json --revision 0cd416a66d24f1830eb6ec5f007b22058e17233f` in a checkout with the immutable producer available. The bounded replay reads the recorded bytes, rebuilds the wheel from Git, checks its hash and sizes, verifies every request/result against the exact examples, and compares installed worker source digests with their original files. Host identity and process observations retain their recorded status on replay.

A fresh installation at the [published producer](https://github.com/drop0ne/atticus-scientific-computing/commit/7eae2163f359e35d7289485b4bd1dbe3a5a01b21) independently passed the same qualification on Debian 13.7 userland. Its [127,400-byte report](../evidence/linux_exact_devkit_001/published_debian_userland.json) has SHA-256 `95d67724899675c0b488714c5f0a8e30d852b6e98576d454546289c453ee0c48`; its 189,799-byte wheel has SHA-256 `177dcc16013a04b2f2f1d14183c9a73eb95a70191e02fdf8211fe26db2f0f612`. Use that report and its public SHA with the same verifier. Changing the producer changes the version suffix and distribution inventory.

The two producers have identical Git tree `42741c39f8cadc7fa8119052e21fd64470552908`. When the original local commit is absent, `source_revision` verifies the [original commit bytes](../evidence/linux_exact_devkit_001/producer.json) against their Git object ID and compares the embedded tree with the published commit. It reads Git blobs from that verified tree and retains the original SHA in the wheel being replayed. The clean-repository regression restores both wheels from the public commit alone, then checks that a changed continuity record fails.

## R38 installation and public recovery

At the R38 scientific producer `7012cc263ebfdecca0b1b8062a742dfff79f2d69`, two builds produced the same 190,063-byte wheel with SHA-256 `2d5d0520f05a208f3b017651e22a2afa1ff95d463aabaaff576d2b0b839c1e6a`. The first qualification stopped before package installation. When launched through the uv command alias, the copied virtual-environment executable looked under `/install/lib/python3.14` and could not import `encodings`. Repeating at the same revision using the resolved interpreter passed installation, 21 revision contracts, five CLI cases and removal. The qualification now links the pinned Linux interpreter into its temporary environment. [Original attempts](../evidence/r38_linux_devkit_001/attempts.json) · [Passing receipt](../evidence/r38_linux_devkit_001/qualification.json)

From a current checkout, recover the hosted package receipt using the downloaded machine checkpoint, its event, and that event's full Git revision. Use fresh directories. Replay the receipt against a detached checkout at the same revision. The example selects the merged event.

```sh
python -I -B tools/recover_numerical_checkpoint.py "$checkpoint" --event push --revision "$revision" --component devkit --output "$output"
git worktree add --detach "$source_dir" "$revision"
(cd "$source_dir" && python -I -B tools/verify_linux_devkit.py "$output/qualification.json" --revision "$revision")
```

Set `output` to an absolute path so the replay command can find the recovered receipt from the detached checkout. The verifier rebuilds the wheel and rechecks the installed examples recorded for that event.
