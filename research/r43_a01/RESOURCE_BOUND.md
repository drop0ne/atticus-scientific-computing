# R43-A01-SUP · Integer arithmetic and resource contract

This registration covers the entire finite-word C0 domain including refusals.
It applies to the particular expressions below. It does not assume bounds for
arbitrary evaluation trees of mathematically equivalent rational expressions.
The prior C0 and C1 records remain unchanged.

## Boundary and interfaces

* Each canonical compact ASCII request, words result and event has its own
  16,384-byte and depth-eight limit, counting the outer container. The wire
  preflight has separate lexical and shape guards. Core inputs are decoded
  plain Python data with C0 field sets, dimensions 3 or 4, two ordered
  observations, up to four distinct ASCII coordinate names of 1–32
  characters, and up to 22 real words of exactly 16 lower-case hex digits.
  Gaussian df is null. Student df is a strict integer 1–998. Internal df
  reaches at most 1000. Recheck shape and scalar type before computation.
  No supplied numeric expression or unrestricted precision input.
* asc/block_conditioning.py uses only the standard library (itertools, math,
  re, json). validate_request(request) validates structure through finite
  words and numeric symmetry. condition_block(request) repeats validation,
  checks observed SPD before parent SPD, then parent covariance where defined,
  solves and checks representability. BlockRefusal(ValueError) carries a
  C0 code or RESOURCE. The wire adapter distinguishes domain, trust,
  representability and resource refusals. An internal arithmetic invariant
  failure is a qualification error. No automatic fallback or input change.
* The mathematical function returns C0 direct, condition_inf and residuals
  plus meter with max_bits and work. Only direct.words is the result on
  the wire. The additional research-only tools/block_scalar_check.py imports
  asc.block_conditioning and independently follows the ordered scalar path
  on SPD requests. sequential(request) returns sequential_exact (both
  steps), sequential_stored (successful prefix), sequential_guard (OK or
  UNREPRESENTABLE) and its own meter. No 4-D legacy call. The candidate law
  never consumes the comparison. No historical interface or runtime dispatch
  changes. Verification of legacy APIs is separate.
* Per numerical invocation (direct or comparison), enforce at most 65,536
  bits per mathematical integer, 16,384 work units and 262,144 compact ASCII
  diagnostic bytes including the words. These diagnostics are separate
  offline records, outside the three wire objects. Every rational is a
  two-string array of Python hex numerator and positive hex denominator in
  lowest terms, including ["0x0","0x1"]. No decimal conversion of large
  integers, no interpreter limit changes. Rounded residuals may instead be
  "UNRESOLVED". A resource guard never counts as a scientific success.

## Exact integer evaluation

Let b(x) denote the bit length of |x| with b(0)=0. Products have at most
the sum of operand bounds, sums/differences at most one plus their maximum.
Use D=2^1074. An exponent field E=0 gives signed integer fraction bits,
and 1≤E≤2046 gives signed (2^52 + fraction) shifted left E−1. E=2047 is
NONFINITE. Thus b(input)≤2098 and b(innovation)≤2099 in D units.
Keep raw signed words intact. Both zero words denote integer zero.

For every required SPD test, apply Sylvester's criterion to the exact
symmetric integer matrix, after clearing the common positive denominator.
For each leading order j≤4 sum signed products in permutation order.
Every partial product has at most 2098j bits. The absolute value of any
partial sum is less than j! times 2^(2098j), so the bound is 8397 bits
even for an invalid matrix. This covers all *rounded* Schur, scatter and
covariance tests by decoding the words again. Exact Schur positivity follows
by congruence of the parent, and positive scaling preserves it. No SPD test
on the large exact terminal numerators is needed.

Write the symmetric observed integer block as rows (u,v), (v,w).
Strict pivots require u>0 and H=uw−v²>0, with b(H)≤4197. For each integer
right side f=(f1,f2) from the innovation or a retained cross row, eliminate
the first coordinate and back-substitute using the common denominator H.

    y2 = u f2 − v f1
    y1 = (H f1 − v y2) div u
    solution = (y1,y2) / H

The division has zero remainder by expansion. Its dividend has at most
6297 bits. After exact cancellation y1 equals w f1 − v f2, hence both
components have at most 4198 bits. This is a symmetric two-pivot solve.
It constructs no inverse. Use T=D H, at most 5271 bits. For innovation d,
cross rows r_i, retained entries a_ij and means m_i, the following table
bounds every unreduced fraction. Each dot product has two terms. Let y(d)
and y(r_j) denote the solved integer numerators.

| Quantity | Numerator expression | Numerator bits | Denominator | Denominator bits |
| --- | --- | ---: | --- | ---: |
| δ | d·y(d) | 6298 | T | 5271 |
| location | m_i H + r_i·y(d) | 6298 | T | 5271 |
| Schur C | a_ij H − r_i·y(r_j) | 6298 | T | 5271 |
| Student multiplier | νT + numerator(δ) | 6299 | (ν+2)T | 5281 |
| scatter V | numerator(C) times multiplier numerator | 12597 | product | 10552 |
| exact covariance | (ν+2) numerator(V) | 12607 | ν denominator(V) | 10562 |

Gaussian scaling and covariance use unity. δ is nonnegative by positivity.
For each solve require the integer residual B y − H f exactly zero. Its
components use ≤6298 bits. The infinity norm s=max(u,w)+|v| has ≤2099
bits. The exact condition diagnostic s²/H needs ≤4198/4197 bits even when
binary64 cannot represent it. For a representable rounded solve decode
its vector q in D units. The normalized infinity residual is

    max_i |(B q)_i − D f_i| / (s max_i |q_i| + D max_i |f_i|).

Each part needs ≤4198 bits. Use zero for the all-zero case. A nonzero
solution component rounding to zero or infinity leaves this diagnostic
unresolved without changing the law. No residual is a forward-error test.

## Word conversion

For n/t with t>0, return +0 on exact zero. Form N=|n|D. Let
j=max(0,bit_length(N div t)−53). Reject j>2045 before any shift by j.
Otherwise set L=t shifted left j. Divide N by L. Increment the quotient
if twice the remainder exceeds L or ties with odd quotient. The unsigned
payload is the rounded quotient plus j times 2^52. This includes gradual
underflow and the normal-bin carry. Reject zero payload for nonzero n
and payload ≥ 0x7ff0000000000000, including the overflow midpoint.
Insert the sign only after these checks. At j=0 the spacing is exactly
1/D, so the half-minimum subnormal tie goes to zero and is refused.

Direct targets use independent rounding of exact location, C and V, also
one-round exact covariance as required by C0. Separately round the factor
df/(df−2), decode it and the stored scatter, then round their product over
D². Preserve the original stored word when it is zero. No covariance for
Student df≤2. The product has ≤4196 numerator and 2149 denominator bits.
Consequently N has ≤13681 bits and L has ≤12607 bits on every direct or
stored call, and twice the remainder needs ≤12608. Recheck SPD on stored
Schur, scatter and covariance. Reject any failed required representation
as UNREPRESENTABLE. Never round an unrounded sequential intermediate
through this converter except for the independent stored branch.

## Ordered comparison only

For a scalar pivot a in D units use integer innovation e, cross column r
and T1=D a. Mean and Schur numerators are m_i a + r_i e and
s_ij a − r_i r_j. Innovation numerator is e². Each needs ≤4198 bits over
T1 (≤3173 bits). Student factor (νT1+e²)/((ν+1)T1) needs ≤4199/3183
bits, scatter ≤8397/6356, exact covariance ≤8407/6366. This applies
again to the second stored step, whose parent has fresh binary64 words.

For an *unrounded* second scalar step carry first means M/U and scatter
P/V with the common denominators above. U=T1. For second observed index
j let a=P_jj, r_i=P_ij and e=observation_integer (U div D) − M_j.
The exact quotient U div D is the first pivot, so e has ≤4199 bits.
The following bounds hold before any reductions.

| Quantity | Formula | Numerator bits | Denominator bits |
| --- | --- | ---: | ---: |
| location | (M_i a + r_i e)/(U a) | 12597 | 11570 |
| Schur | (P_ik a − r_i r_k)/(V a) | 16795 | 14753 |
| innovation | e² V/(U² a) | 14754 | 14743 |
| factor at current df h | (h U² a + e² V)/((h+1)U² a) | 14755 | 14753 |
| scatter | Schur times factor | 31550 | 29506 |
| covariance | scatter times (h+1)/(h−1) | 31560 | 29516 |

GCD is needed only for rendering. math.gcd operates on bounded integers.
The ordinary Euclidean remainder sequence never increases the maximum,
and at most two consecutive divisions halve the smaller nonzero operand.
Thus ≤63,122 Euclidean divisions per reduction suffice even for the
largest pair. Exact quotient and remainder cannot enlarge either bound.
The meter counts a library GCD as one operation. CPython limb work,
allocation and time are separate from these mathematical bit bounds.

After reduction terminal location, scatter and covariance obey the direct
bounds by the C0 elimination identity. The second unscaled Schur is the
first multiplier times C, ≤10497/8454 bits before reduction in this
equivalent expression. These identities only bound serialization.
Compute the sequential records from their own equations.

## Operation, serialization and space budgets

Count work by metered integer results (including both quotient and
remainder for a metered divmod and one GCD result). Track maximum absolute
bit length across decoded integers and arithmetic results. Sign, abs,
comparisons, container operations, indexing and small control arithmetic
are outside work. Large dot products and individual signed determinant
products and sums are metered. The code also checks the caps at runtime.

* Each SPD test requires at most 1+2+6+24=33 terms and ≤165 metered
  product/sum results. Allow 12 such tests per invocation, including
  validation or repeated tests. There are at most 96 word conversions to
  binary64 per invocation, each budgeted 24 results, and 240 decodes with
  four results each. Direct has at most three solves and six exact plus
  six rounded residual coordinates. Scalar has at most three updates of
  at most nine entries each. Allow 1500 results for all solves, updates
  and diagnostics (under 40 per updated scalar entry plus 420 for pivots,
  scales, locations and checks). Allow 64 reduced pairs at eight results
  each. The total 7256 leaves margin under 16,384. No retries, recursive
  numerical expansion or dimension-dependent input outside this profile.
* A pair bounded by b/c bits takes at most ceil(b/4)+ceil(c/4)+16
  ASCII bytes. Direct has ≤28 pairs (14 law, six solves, δ, condition,
  six residuals), each ≤5810 bytes. Scalar has ≤30 first pairs at ≤3710
  bytes each and ≤14 terminal pairs at ≤5810. In either record allow a
  further 32 KiB for field names, punctuation, words, coordinates, meters
  and statuses (fewer than 256 names or words, each ≤32 characters, and
  fewer than 1024 structural tokens). Both fit independently under 256 KiB.
* Fixed shapes retain fewer than 4096 live mathematical integer slots.
  Even allowing 64 simultaneous matrices/vectors of 16 entries with two
  integers each, 1024 auxiliary scalar slots and 1024 transient values
  fits this envelope. Each integer up to the guard needs ≤9 KiB on
  64-bit CPython with 30-bit digits (≤2185 four-byte digits plus header),
  hence ≤36 MiB for those integers. Arrays, bounded strings, compact JSON
  copies, library workspaces and the interpreter are additional. This is
  an algorithmic storage bound. Verify process footprint separately under
  a 256 MiB isolated-process budget. No platform-independent RSS or
  latency guarantee follows from integer bounds.
* Qualification supervisor limits are 5 seconds per independent case and
  600 seconds aggregate local R43 qualification excluding historical
  replay and CI. Use the frozen campaign inventory, no adaptive search.
  Include process startup in independent wall checks. Preserve any breach
  as a resource or execution disposition and hold the gate. Measured peaks
  characterize executed requests only. The auxiliary oracle, offline
  sensitivity study and legacy suites do not extend the producer domain.
