# Physical reference source selection — 2026-12-07

The [reference catalog](../state/reference_sources.json) contains three source records and ten independently normalized numerical facts: seven exact SI definitions and three recommended CODATA values with their standard uncertainties. It is a reviewed transcription snapshot, not an approved or raw-byte-verified scientific dataset. No full upstream artifact is redistributed. Production scientific verification remains disabled.

## Sources and edition boundaries

- **BIPM/CGPM** — [Resolution 1 of the 26th CGPM (2018)](https://doi.org/10.59161/CGPM2018RES1E), [resolution text](https://www.bipm.org/en/committees/cg/cgpm/26-2018/resolution-1), effective 2019-05-20; cross-checked against [defining constants](https://www.bipm.org/en/measurement-units/si-defining-constants). The seven numerical definitions are exact, with specified physical conditions where applicable. This does not imply zero uncertainty for a laboratory realization.
- **CODATA/NIST** — E. Tiesinga, P. J. Mohr, D. B. Newell and B. N. Taylor, *The 2022 CODATA Recommended Values of the Fundamental Physical Constants* (2024), Web Version 9.0, NIST. [Version history](https://physics.nist.gov/cuu/Reference/versioncon.shtml), [constants database](https://physics.nist.gov/cuu/Constants/), [ASCII table](https://physics.nist.gov/cuu/Constants/Table/allascii.txt). NIST reports this as the latest available adjustment on the review date. The 2026 adjustment is pending. The three reviewed rows are G, alpha and electron mass, normalized from the individual listed values/standard uncertainties. Uncertainty is not an acceptance tolerance or proof of independence. Correlations are not ingested. A raw-byte download attempt was unsuccessful. NIST identifies the database as SRD 121; [specific SRD copyright and licensing policy](https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications) precludes a blanket public-domain assumption. Full-table redistribution remains on hold. Only individual numerical facts and source attribution are retained here, not a copy of the table.
- **PDG** — F. Takahashi et al. (Particle Data Group), *Review of Particle Physics*, Int. J. Mod. Phys. A 41, 2630011 (2026). [Edition](https://pdg.lbl.gov/2026/), [machine-readable downloads](https://pdg.lbl.gov/2026/html/computer_read.html), [mass/width file](https://pdg.lbl.gov/2026/mcdata/mass_width_2026.txt), [API and database versions](https://pdg.lbl.gov/2026/api/index.html). Selected the May 11, 2026 generated fixed-format file for evaluation, with API/database 2026.0 as a possible later richer source. The Review states CC BY 4.0 except where noted; confirm exact file-specific terms, attribution and bytes before distributing. Retain positive and negative errors separately, units, identifier mappings and absent values; not all particle-property records have the same statistical interpretation. No PDG values are included yet.

## Data semantics and integrity

Each observation carries a stable local ID, source edition, named constant, symbol, reported decimal text, uncertainty kind/value, unit, SI dimension signature and applicability note. Decimal parsing uses exact Fraction(Decimal(text)); the exactness of the encoding is independent of whether a physical quantity is exact. The SI entries use DEFINITION_EXACT and zero uncertainty; the CODATA entries retain positive STANDARD_UNCERTAINTY. Dimensional signatures are explicitly authored, not independently authenticated unit conversions. The current prototype does not propagate uncertainties or support comparisons with different units.

The SHA-256 from get_reference_observation identifies only the **local normalized observation JSON** (sorted keys, ASCII JSON, compact separators). It is not a raw-source checksum, signature or proof of authenticity. Git versioning preserves the curated records. All raw_artifact_sha256 fields remain null and source_bytes_status remains NOT_VERIFIED. The catalog validator checks schema and policy, not correctness against live data. Numerical regression fixtures separately lock the reviewed values; independent scientific review remains required.

```python
from asc.references import get_reference_observation, reported_decimal
record = get_reference_observation("si.speed_of_light")
value = reported_decimal(record["observation"]["value"])
```

This is metadata access and exact representation only; no scientific worker is launched, no production capability is enabled and no real check is marked PASS.

## Next acceptance gates

Acquire exact upstream bytes from an authorized source and record source-specific artifact hashes, retrieval date, precise edition and redistribution decision; keep raw artifacts out of public storage unless cleared. Confirm selected row transformations, missing/rounded/exact-value handling, units, uncertainties and covariance/interpretation against independently verified source data. Pin PDG artifact/API version and review rights before adding a parser. Treat changed bytes or unavailable editions as a hold rather than silently updating. Real check records must bind actual source/evidence bytes and actual execution, applicable model, uncertainty and independently justified tolerances.

Run the standard foundation tests, metadata validator and both platform CI workflows. No external reference retrieval occurs during normal tests.

## Source acceptance extension
[UNCERTAINTY_CONTRACT.md](UNCERTAINTY_CONTRACT.md) describes the new synthetic affine covariance checker and the [machine-readable acceptance holds](../state/reference_acceptance.json). This is separate from actual reference-data use. No CODATA covariance has been acquired, no upstream artifact is verified, and no source is approved. All six gates for each source remain HOLD.

## Artifact intake trial
See [REFERENCE_ARTIFACT_TRIAL.md](REFERENCE_ARTIFACT_TRIAL.md) for bounded offline inspection and explicit fixed-source acquisition evidence. The initial catalog remains reviewed-transcription-only; observed hashes do not automatically satisfy artifact authentication or source acceptance. No upstream table is included.
