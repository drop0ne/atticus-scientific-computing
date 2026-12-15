# Internal dyadic systems · contract ASC-DYADIC-FACTOR-1

This registration precedes scientific execution. Development drafts, the R44-A01 kernel study and independently generated predictions precede the registration. The study established a motivation to test reuse for multiple columns. Its timing ratios do not transfer to this implementation. A new source or evidence binding needs separate review.

## Enrollment and validation

This is one request under an externally controlled developer experiment. The controller approves the actual code, runtime, raw request SHA-256, ordered RHS pins and isolated invocation. No producer issues its own admission. The standard input format is compact, ASCII-escaped, key-sorted JSON bytes without BOM, whitespace or trailing newline. The only keys are A and B, each a row-major array of rows. Each scalar [x,e] represents x/2^e in reduced form. Values are dimensionless.

The enrollment for column j is the lowercase hex SHA-256 of the same canonical encoding applied to ["ASC-DYADIC-RHS-1", raw_request_sha256, j, B_column_j], indexed from zero. A different request with the same A, numerical columns or scaled integers has no access to the original request's factor. Distinct orders of the same columns or repeated columns in the same request still require separate indexed bindings.

Consume trusted bytes only. The refusal order is

1. MODE for an unknown strategy. BYTES for nonbytes or over 16,384 bytes. AUTH if the independent whole-request digest fails.
2. WIRE for JSON syntax, noncanonical encoding, non-ASCII, excessive nesting (more than five array or object levels), a wrong top-level type or incorrect field set. Number tokens beyond the parser's integer safety limit, nonfinite number tokens and duplicate keys cannot be admitted.
3. ARRAY if either operand is not an array or there is no first B row of array type. SHAPE unless A is square with order 2 through 12, B has the same row count and one through six columns, and every row has its declared width.
4. In row-major order over A then B, require a two-element array of integers (strict types, PAIR), absolute numerator width at most 256 and exponent 0 through 256 (COEFFICIENT), and odd numerator if the exponent is nonzero (NONCANONICAL).
5. Compute the selected scaling and the complete enrolled forecast. Refuse FORECAST if M exceeds 6,096. Then verify the independently supplied tuple of column digests in full before scaling or elimination (RHS_PIN).
6. Abort on any subsequent failed invariant. Reject changed or expired enrollment (STALE_FACTOR), substituted column (STALE_RHS), nonexact division (INEXACT_DIVISION), invalid rank, nullspace or residual data, or over-budget computation (RESOURCE or OUTPUT). A failed request yields no columns, factor, certificate or partial answer. Unexpected supervisor or implementation failure blocks the run.

## Fixed strategy and mathematics

The developer default is row-share throughout, including cases where common scaling predicts fewer bits. It avoids expanding the matrix rows to the largest denominator exponent of any other row. It also avoids selecting a new scaling after a refusal. The two explicit comparison modes are matrix-share and row-repeat. Every mode is separately enrolled. No retry or fallback exists. One full forecast is computed before the first shift, including every RHS and possible witness columns. See [BOUNDS.md](BOUNDS.md).

Let r_i equal the maximum A exponent in row i for row strategies, or the common maximum for matrix-share. For column j let k_j = max(0, max_i(e_ij − r_i)), with e_ij taken from B. For either choice, D = diag(2^r_i) is nonsingular and A′ = DA is integral. The entire transformed j-th column b′ = 2^k_j D b is integral. A′x′ = b′ implies Ax′ = 2^k_j b, so x = x′/2^k_j. A contradiction wᵀA′ = 0, wᵀb′ = c ≠ 0 yields y = 2^k_j D w / c. Consequently yᵀA = 0 and yᵀb = 1. Check scaling, all solution and nullspace residuals, and both witness identities directly against the original dyadics cleared on the fixed 2^256 grid. Neither pivot magnitudes nor measured errors define tolerances.

Use fraction-free Bareiss elimination. Visit columns in ascending order. Skip a column if no nonzero pivot remains. Prefer the lowest bit length of the absolute pivot and then the first current row. Record the exact row permutation, pivots, prior divisors and update weights. Honor every recorded row swap for the RHS and identity columns. Every arithmetic division boundary requires a nonzero divisor and a zero remainder.

For a consistent RHS, fix all free coordinates to zero, solve in determinant units and divide out the column shift. Return UNIQUE at full rank, AFFINE otherwise. A contradiction returns INCONSISTENT with a normalized y. A different exact witness is permissible if independently valid. Emit a basis in ascending free-coordinate order with identity restriction on the free coordinates. Report rank r with the selected r original row indices in pivot order, r pivot columns in ascending order, and the determinant of that original unscaled minor. Use determinant 1 for the empty minor. Independent review must recompute it, require nonzero, and confirm n−r independent exact right-null vectors. The minor supplies the lower rank bound and the basis the upper bound.

The immutable state binds the version, ordered A and B, full input digest, strategy, row and RHS shifts, indexed pins, forecast and elimination metadata. It is local to one live request. It expires on failure and on return. No import, persisted representation, external factor parameter or shared cache is supported. A mathematical answer and its opaque binding are insufficient to authorize a new request.

## Observations and controls

Use canonical compact JSON. The common fields are input, policy and metrics. The policy is [guard, M] for EXACT and FORECAST, and [guard, null] otherwise. The strategy is row or matrix on EXACT and FORECAST. For EXACT also include scaling.row, scaling.rhs, ordered rhs_pins, binding and answer. The latter has rank, free, basis, minor (rows, cols, det) and ordered columns. Each column has status and x or y. Rationals are reduced pairs of Python hex strings with positive denominator and one representation for zero. Record total work, staged work, peak arithmetic bits, division checks and factor count. Timings are collected outside the deterministic response.

Enroll both successful and refusal outcomes. Before scientific comparisons freeze actual bytes and run bindings. The producer receives no oracle data, case labels or expectation digests. The independent assessment must compare every mathematical and resource outcome, repeated response bytes, checked rank minor, complete nullspace and certificates. Preserve the existing SDK and original domain on the overlap. Include all request costs, comparisons in registered rotating order and separate startup-inclusive measurements. The optional elapsed counter measures factorization, RHS replay, contradiction construction and determinant-unit solves. It excludes external verification, serialization, input and strategy checks, scaling, residuals and rational normalization. No speed threshold determines acceptance.

The additional source tests must check

- rank zero, a skipped pivot, row swaps, normalized affine and inconsistent columns, and reversal of positive RHS shifts,
- request pin changes and indexed RHS substitution including identical-valued columns,
- same A with a changed request, equal scaled matrices from distinct dyadic inputs, cross-invocation or expired factors and wrong internal RHS identity,
- both nonzero remainder and zero divisor, invalid solution or witness residuals, invalid nullspace coordinates and a corrupted rank record,
- exact and over-limit arithmetic meters, no answer after a late resource failure, and input/output framing,
- semantic equality and factor counts across the three strategies, canonical response bytes and untouched historical SDK behavior.

Only trusted research and developer qualification are in scope. All existing holds, including production, release, dependency admission and untrusted execution, continue to apply.
