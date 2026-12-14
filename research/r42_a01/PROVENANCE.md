# Sequential law provenance · R42-A01 design for review

REV-R40-003 remains open. In R41, `condition_law` writes the most recent coordinate, value and parent degrees of freedom into a new `ASC-ELLIPTICAL-LAW-1` descriptor. Earlier observations disappear. Distinct parents can lead to the same child. Recovering a parent from that child is underdetermined.

The proposal pairs the **unchanged v1 descriptor** with an external [sidecar](provenance.schema.json) for trusted synthetic fixtures. The sidecar stores the original unconditioned 3-D law and one or two scalar observations, with each resulting law. It permits inspection or restoration at 2-D and 1-D. The original root and ordered prefix travel with every saved result. One source and runtime apply throughout. A partial chain can only continue under that same binding and an approved schedule. A change requires a fresh qualification.

## Encoding and meaning

* The sidecar wire is canonical ASCII JSON. Define `C(x)` as the ASCII bytes of `json.dumps(x, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)` under the pinned CPython convention. No BOM, whitespace between tokens, terminal newline or duplicate keys at any depth. Parse with strict field types, reject unknown fields, noncanonical integer tokens and alternate encodings, and check the bytes against `C(parsed)`. Bound a single wire object to 16,384 bytes and eight nested containers before materializing it. This limit is proposed for the small sidecar. Human-readable registration files contain enclosing structures and formatting.
* `H(x)` means lowercase hexadecimal SHA-256 of `C(x)`. Git commit and tree fields are the repository's full 40-digit lowercase object IDs. File hashes cover unmodified bytes. No hash includes its own field.
* A real number in the sidecar is exactly 16 lowercase hex digits giving its big-endian IEEE 754 binary64 word. Reject exponent 2047, decimal approximations and nonfinite values. Preserve the zero sign throughout the recorded representation. Only a mathematical projection normalizes both zero signs to positive zero. This encoding leaves every historical wire contract in force.
* Names are distinct, case-sensitive ASCII identifiers of at most 32 characters. Preserve axis order in the descriptor and snapshots. An observation names a coordinate in the immediate parent. Its index is resolved anew at that step. Retain the parent's other names in order. Require one location per name, square symmetric strictly positive-definite scatter of that dimension and dimensionless unit `1` for all axes and observations. Location and scatter carry unit and squared unit respectively. Identity marginals and elliptical scale-matrix scatter are fixed by this version.
* Gaussian df is null and covariance equals scatter. Student df is a strict integer in 1…1000. A parent must have df below 1000 to condition. Advance it by one per observation. Thus a full two-step Student chain starts at most at 998. Covariance is undefined through df 2. Above 2 derive v1 covariance by multiplying **stored** scatter by the rounded binary64 factor df/(df−2), rounding each product. Require representability and retention of positive definiteness, including the R41 unscaled Schur check. See [numerical references](DERIVATIONS.md).

## Identity rules

| Field | Required calculation |
| --- | --- |
| `law_id` | Sort names by ASCII byte order, applying the same permutation to location and both scatter axes. Normalize zero words in that copy. Hash `["ASC-LAW-1", normalized_law]`. Include family, df and units. |
| `descriptor_id` | Hash the complete ordered v1 descriptor in the pinned v1 JSON binding convention. This includes derived covariance, conventions, marginal names and the last conditioning object. |
| Root `history_id` | Hash `["ASC-ROOT-1", root.law_id, root.descriptor_id]`. |
| Step links | `parent_law_id`, `parent_descriptor_id` and `prior_history_id` equal the immediately preceding node's three IDs. At the first step this node is the root. |
| Step `history_id` | Form `link` from all step members except `law` and `history_id`. Hash `["ASC-STEP-1", root.law_id, root.descriptor_id, link]`. The link commits to the observed name, exact word, parent identities, preceding history and both child identities. |

For `descriptor_id`, decode words as binary64 floats including integer-valued coefficients. Expand the snapshot with `schema = ASC-ELLIPTICAL-LAW-1`, `marginals` containing one `IDENTITY` per axis, `scatter_convention = ELLIPTICAL_SCALE_MATRIX`, `covariance_convention = GAUSSIAN_EQUALS_SCATTER_OR_STUDENT_DF_OVER_DF_MINUS_TWO` and the corresponding `covariance` or null. Set `conditioning` to null at the root. Else use exactly `{coordinate, value, parent_df}` with the immediate parent's df. Compare the complete expanded descriptor with the actual v1 bytes under canonical binding. Retain original capture digests separately.

The mathematical ID identifies exact named parameters under this convention. Coordinate permutations can preserve it. Distinct rounding paths may produce different parameter IDs for equivalent exact conditional laws. Evaluate the independent order-specific references and direct mathematical identities separately. Hash equality never grants numerical acceptance. No approximate comparison applies to identifiers or replay bytes.

## Source and trust boundary

The source records role, revision, tree, closure digest and runtime fingerprint. The four static vectors use the accepted R41 implementation as a reference target. `closure_sha256` is `H` of the object mapping the four paths below to lowercase SHA-256 of their Git blob bytes at that revision.

* `asc/__init__.py`
* `asc/contracts.py`
* `asc/elliptical.py`
* `asc/numerical_arrays.py`

This is the scoped project source set for the v1 descriptor binding. The R41 process fingerprint describes a reference runtime. `STATIC_VECTOR` makes no execution claim. Before a future `CAPTURED` record can qualify, independently register the complete actual source/import inventory, including the sidecar writer and validation paths, approved interpreter and dependency receipts, process fingerprint and observed invocation. Require exact agreement against that inventory and observed runtime before and after the operation. Registration A01 approves zero captured producers. Mathematical identity deliberately excludes deployment details.

Require a detached trusted anchor with exactly `root_law_id`, `root_descriptor_id`, `observations` (ordered pairs represented as objects with `coordinate` and `value`), `source_sha256 = H(source)` and `sidecar_sha256 = H(sidecar)`. Establish root, schedule and approved source independently before computation. Retain the full sidecar digest in an independently authenticated receipt on capture. Bind any prefix as its own receipt and verify its schedule against the approved prefix. Substituting another valid chain and rehashing it locally fails against the original anchor. The [examples](examples.json) display the expected anchors alongside each object for testing. Their trust comes from the externally pinned registration, never from a submitted file's own claimed hashes.

## Proposed validation sequence

1. Enforce byte bounds, canonical form, schema, finite words, exact shapes, family rules and permitted source. Missing external evidence blocks verification. Reject mismatched evidence.
2. Reconstruct and validate the complete root and its anchor. Rebuild each step from the preceding stored parameters and registered observation. Reject missing or repeated coordinates, link or order changes, invalid df, convention changes, numerical refusal or failure of the independent reference checks. Check each stored snapshot, descriptor and history binding. Include the independently verified original bytes and source when checking historical replay.
3. Check the terminal descriptor supplied with the sidecar, final schedule, source and detached whole-record digest. Reject any mismatch before returning a verified result. Restore only a fully verified prefix. A failed extension leaves the prior prefix intact.
4. Legacy v1-only descriptors retain their original uses. Their last observation alone cannot establish a verified chain. A conditional legacy result without an independently complete lineage must remain unverified for this purpose. Never synthesize missing parents or rewrite legacy captures.

For both dyadic families the YZ and ZY paths in the example file end at X with location 3/4 and scatter 11/16. Each pair shares a terminal mathematical ID, with distinct descriptor IDs, history IDs and sidecar digests. Student df advances 6 → 7 → 8. Its final mathematical covariance is 11/12. The v1 representation follows the two-rounding rule above.
