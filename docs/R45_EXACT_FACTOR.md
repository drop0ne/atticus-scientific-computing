# Request-local exact factorization

This isolated developer candidate implements [ASC-DYADIC-FACTOR-1](../research/r45_a01/CONTRACT.md). Use it for independently enrolled, dimensionless, synthetic square systems with two to twelve rows and one to six RHS columns. No public API or existing SDK route changes. No external factor, persistent cache, production approval or unrestricted execution.

## Invocation and trust

The trusted controller separately freezes canonical request bytes, SHA-256, ordered RHS pins, invocation, source and runtime. In a bounded process call `asc.exact_factor.solve_wire(data, digest, rhs_pins=pins)`. The response is canonical JSON bytes. Passing a caller-computed hash without independent enrollment provides no authorization. Hash equality cannot prove a mathematical result. An isolated independent checker must validate every exact residual, rank minor, nullspace dimension and normalized inconsistency witness against the approved original request.

For example, this compact request uses dyadics [numerator, exponent] for numerator divided by two raised to exponent.

```json
{"A":[[[1,1],[0,0]],[[0,0],[2,0]]],"B":[[[1,3],[1,0]],[[1,1],[2,0]]]}
```

The row shifts are (1,0) and the RHS shifts are (2,0). Expect two UNIQUE solutions (1/4,1/4) and (2,1). Read the ordered `answer.columns` entries as reduced pairs of hexadecimal integer strings. AFFINE solutions use zero free coordinates. The common basis is in ascending free-coordinate order. An INCONSISTENT column reports a left witness with unit pairing against that RHS. If policy differs from EXACT, record the refusal and do not use an answer or try another strategy.

## Review scope

One immutable factor lasts for one call. The default row-share mode factors once. Explicit row-repeat and matrix-share are comparative controls only. The optional timing list receives one nanosecond duration for the factor and solves on success. Measure full requests and process startup separately. With order n and p columns, shared arithmetic grows as O(n³ + pn²), with O(n² + np) integer slots. See the [meter and proof](../research/r45_a01/BOUNDS.md) for bit widths, tick ceilings, exclusions and supervisor limits.

The module uses only the Python standard library. Run `python -m unittest discover -s tests -p test_exact_factor.py -v` for structural and fault controls. Qualification requires the independent frozen fixtures and original observation receipts on this candidate revision. Passing structural checks alone does not qualify the candidate. All prior scientific holds remain in force.
