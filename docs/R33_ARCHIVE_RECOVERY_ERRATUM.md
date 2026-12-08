# R33 archive recovery erratum · revision 1

**ASC-ERR-R33-001 · December 8, 2026.** The first extraction loop in the R33 development report writes three reports to the literal filename `r33-merged-main-debian-worker.json.json`. Each iteration overwrites the previous one. The original machine checkpoint contains five complete captures. Use the recovery example below to extract each capture once and verify its exact bytes. [Original development report](https://drive.google.com/open?id=1cW2h9haQkQXCRT6vzuw5NZnsx0Ei3Avy) · [Original machine checkpoint](https://drive.google.com/open?id=15d3DYEKhkKHquITUDyKjHsOO5a1-Svbc)

| Downloaded R33 source | Bytes | SHA-256 |
| --- | ---: | --- |
| `ASC_PUBLIC_ARCHIVE_STATE_R33.json` | 97,828 | `886a3bb2a53470e51983faefda0d51659a10cafe83598fc30f3f5a6c40bdeec3` |
| `46_PUBLIC_DEVELOPMENT_UPDATE_20261208_R33.md` | 13,737 | `eaa0663839361dec5863a3bb6cfde01cc23ce91cb97319ca5f98452513395ba5` |

## Recover all five captures

Download the original machine checkpoint to the root of a checkout at R33 merged revision `c331f6646be66d9dfba2971770dc938659e58d76`. Run the following Python from that directory. It checks the checkpoint and all five payloads before it creates the fresh output directory `r33-recovery`. An existing directory causes the example to stop before writing any files. [Pinned R33 checkout](https://github.com/drop0ne/atticus-scientific-computing/tree/c331f6646be66d9dfba2971770dc938659e58d76)

```python
import base64
import gzip
import hashlib
import json
from pathlib import Path

def check(data, size, digest):
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Capture size or digest mismatch")

source = Path("ASC_PUBLIC_ARCHIVE_STATE_R33.json").read_bytes()
check(source, 97828, "886a3bb2a53470e51983faefda0d51659a10cafe83598fc30f3f5a6c40bdeec3")
state = json.loads(source)
hosted = state["original_reports"]["push"]
debian = state["debian_merged_readbacks"]
entries = {
    "r33-merged-reuse.json": hosted["reuse"],
    "r33-merged-chain.json": hosted["chain"],
    "r33-merged-f1.json": hosted["f1"],
    "main-debian-foundation.log": debian["main-debian-foundation.log"],
    "main-debian-worker.json": debian["main-debian-worker.json"],
}

captures = {}
for filename, item in entries.items():
    if item["encoding"] != "gzip+base64":
        raise ValueError("Unexpected encoding")
    compressed = base64.b64decode(item["payload"], validate=True)
    if len(compressed) != item["compressed_bytes"]:
        raise ValueError("Compressed length mismatch")
    raw = gzip.decompress(compressed)
    check(raw, item["bytes"], item["sha256"])
    captures[filename] = raw

target = Path("r33-recovery")
target.mkdir()
for filename, raw in captures.items():
    path = target / filename
    with path.open("xb") as handle:
        handle.write(raw)
    check(path.read_bytes(), entries[filename]["bytes"], entries[filename]["sha256"])
```

| Recovered file | Bytes | SHA-256 |
| --- | ---: | --- |
| `r33-merged-reuse.json` | 239,599 | `bece8aa77c16a6ee2f8fa3793effcf064817d2974e89d3cc98ff6e6e4cdc2128` |
| `r33-merged-chain.json` | 82,139 | `e101b254ab7ed90e29749090148194a1c930398c464d5492329dc97f54b5d152` |
| `r33-merged-f1.json` | 22,797 | `644b638cd4b1fdd4badd99847291df2a4ab853420497906cc6ef472f70dc247e` |
| `main-debian-foundation.log` | 75,996 | `d75841168be82d948ce5c129dcd660b5c2a1dc5da23969a36c118269a05f214d` |
| `main-debian-worker.json` | 24,982 | `69bcd8c9ccf4251c13293bd1c5da7284e63129ffb6f27c0b09372ee7ee0c7636` |

## Replay the three hosted reports

Use standard CPython 3.14.10 at the pinned R33 checkout. All three commands consume the recovered files.

```sh
revision=c331f6646be66d9dfba2971770dc938659e58d76
python tools/verify_research_reuse.py r33-recovery/r33-merged-reuse.json --revision "$revision"
python tools/verify_scalar_chain_comparison.py r33-recovery/r33-merged-chain.json --expected-revision "$revision" --require-clean
python tools/verify_numerical_f1.py r33-recovery/r33-merged-f1.json --revision "$revision"
```

The hosted reports replayed with results `VERIFIED`, `PASS` and `VERIFIED`, respectively. The dense-solve replay checked six successful vectors and fifteen expected rejections. The recovered Debian test log recorded 514 tests and 23 skips. Its worker capture identified the merged revision and recorded four exact examples, seven control probes and five successful cancellation/reuse pairs. The checksums cover complete original file bytes. Offline replay leaves original host identity, timing and native enforcement as recorded observations.
