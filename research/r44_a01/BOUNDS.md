# Bounds for the R44 developer integer kernel

This proof concerns the fixed finite input grid for the four allowed larger shapes and the R43 comparison route. It assumes the framing and shape checks in [the registration](DIRECT.md). The runtime counters measure large arithmetic work. They cannot establish a host latency or a total memory guarantee by themselves.

## Derivation

Set D = 2^1074. Decode words as integers in units of 1/D. Let A, B, C be the retained, observed and cross blocks of that integer scatter and d the integer observation minus integer parent location on the observed axes. Solve for all right-hand sides at once. Write L = det(B), t = Lz and U = LW, so B[t U] = L[d Cᵀ]. All solution numerators are integers by the determinant formula. Define

- H = DL and h = dᵀt, giving delta = h/H.
- M = μ_ret L + Ct, where μ_ret is the retained integer location. The result is M/H.
- N = AL − CU. The Schur complement is N/H.

Gaussian scatter equals N/H. For Student df ν, scatter is N(νH+h)/[(ν+k)H²] and df becomes ν+k, with k observations. The condition follows by completing the square in the partitioned quadratic form. Exact positivity follows because eliminating B by a congruence of the positive parent leaves the Schur complement positive, and h is nonnegative. Positive df and positive multiplier preserve this property. Ideal covariance uses df/(df−2) for Student and identity for Gaussian. All terminal Student degrees are at least three. Parent and stored terminal covariance use the rounded multiplier acting on stored scatter, with one more rounding. Stored matrix positivity is checked separately.

## Fraction-free elimination

After i eliminations each trailing augmented entry is a bordered minor of order i+1 about the leading i rows and columns. This holds for the first step by direct expansion. In the induction step the determinant identity for a two-row and two-column border gives the new entry as (pivot × entry − column × row) divided by the preceding leading minor, initially one. Each added right-hand side enters as its own last column. The pivots are the leading minors, so strict positivity is equivalent to positive definiteness for each symmetric matrix. Stop at a nonpositive pivot before using it as a divisor. Check every remainder. Back substitution in determinant units uses the integrality of t and U and checks exact division at every cell. Independently substitute every answer into the original system and require N symmetric.

## Bit envelopes

An envelope b means absolute value less than 2^b. A finite grid integer has at most 2,098 bits and an innovation at most 2,099. Bound a minor of order q by q! times 2^(2099q), using the expansion into signed products.

1. Through order six the largest minor needs at most 12,604 bits. No two minors multiplied before division exceed order five, hence each is at most 10,502 bits. Subtraction needs at most 21,005. This includes all rounded matrix positivity tests and early rejection paths.
2. Since k is at most three, L, the solved integer components and transformed observed minors take at most 6,300 bits. A triangular back solve uses at most three products per dividend, hence at most 12,602 bits. Original residuals, M, N and h have at most four terms bounded by 2^(2099+6300), giving 8,401 bits. H needs 7,374. With df below 2^10, νH+h needs at most 8,402. Student scatter needs at most 16,803 numerator bits and 14,758 denominator bits. Covariance adds at most ten bits to either.
3. For positive denominator, multiply the absolute numerator by D, needing at most 17,887 bits. Select shift s as the bit length of the resulting integer quotient minus 53, floored at zero. Reject s above 2,045 before shifting the denominator. The shifted divisor takes at most 16,813 bits and twice the remainder at most 16,814. Round the significand up at a strict majority or an odd tie. Adding s shifted by 52 to the rounded significand incorporates exponent carry. Reject an infinite payload or any nonzero rounded away. A computed exact zero returns positive zero. Products of two stored words need no more than 4,196 bits before rounding.
4. Only for k=2 and n at most four, let T be the observed maximum row sum, also the maximum row sum of its adjugate. The exact infinity condition is T²/L. For rounded grid solution y the residual is ‖By−D·rhs‖∞/(T‖y‖∞+D‖rhs‖∞) with denominator one for the all-zero case. A solution outside the representation domain gives UNRESOLVED for that diagnostic. These extra integers need at most 4,200 bits.

All arithmetic envelopes lie below the 65,536-bit guard. Signs, loop indices, bit counts, packing, comparisons and hashes are control operations. Mathematical integer results include pre-division products, differences, quotients and remainders. Interpreter scratch storage is outside this count.

## Operation and size ceilings

At most 55 updates per six-axis positivity check, 14 per four-axis check and 20 for the observed augmented elimination suffice. Two large checks, three retained checks and one solve total 172 updates of five metered units. Back substitution needs at most 15 cells of seven units. The 15 original residuals and 21 terminal dot products use at most eight units each including final scale and sum. Count at most 256 each of word decoding, pair reduction, rounding and stored multiplication at 3, 4, 12 and 3 units respectively. There are at most 45 input words, 52 stored covariance entries, 84 rounded matrix re-decodes, two df factors, 68 principal exact pairs and five exact residuals. The overlap diagnostics add at most six word re-decodes, six rounds and four pairs. Reserve 4,096 further ticks for other grid values, scales, products, diagnostic norm calculations and field construction. The total is below 11,000 and the guard is 65,536. Meter after materializing each large arithmetic result, refusing excess immediately. GCD and division count as fixed operations in this work index. Bit complexity and physical execution cost vary.

A reduced hex pair fits in the sum of both bit envelopes rounded up independently to hex digits plus 12 bytes. Bound 32 scatter and covariance pairs by 7,908 bytes each, 21 location, Schur and delta pairs by 3,957 each, 15 solved ratios by 3,162 each, four overlap pairs by 2,112 each and five exact zero pairs by 16 each. Less than an additional 16,384 bytes covers all 68 stored or one-round words, four short names, fixed tags, meter, arrays, labels and punctuation. The diagnostic stays below 410,000 bytes and has a separate 524,288-byte guard. The terminal and event each fit the 16,384-byte wire ceiling. Each child receives independent address-space, time and output checks. This fixed-shape argument gives no admission for larger systems.
