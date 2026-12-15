# Resource registration · ASC-DYADIC-FACTOR-1

For n rows and p RHS columns the admitted profile is 2 ≤ n ≤ 12 and 1 ≤ p ≤ 6. Reduced dyadic exponent and absolute numerator width are at most 256. The input ceiling is 16,384 bytes. In isolated qualification use at most 512 MiB address space, five seconds for any one case and a 512 KiB diagnostic ceiling. A child timeout, unobserved receipt or unexpected resource refusal cannot qualify. The following bounds apply to one completed, authenticated mathematical request under the fixed algorithm. They are analytical bounds, independent of elapsed time.

## Forecast and integer growth

Before scaling, compute h_i as the maximum of 1 and the bit lengths of all nonzero entries of row i of [A′ | B′]. Derive each length from bit_length(abs(x)) + r_i + k_j − e, taking k=0 for a matrix entry. Include a height of one to accommodate the identity columns used for witnesses. Set M = sum_i h_i + ceil(log₂(n!)). Reject the entire enrolled workload if M > 6,096. This is a preflight guard even on a system whose final answers could fit. No alternate strategy is tried.

For any q×q submatrix, its Leibniz determinant has q! terms bounded in magnitude by the products of the distinct row bounds. Thus every augmented minor, including a column of the identity, has bit length at most M. In a fraction-free update, the bordered minor identity gives

    Δ(S) Δ(S+i+j) = Δ(S+i) Δ(S+j) − Δ(S+i, S+j) Δ(S+j, S+i)

where S is the prior ordered pivot set and the cross terms use the opposite final column. For each trailing row and surviving column the new entry is exactly the next bordered minor. The prefix determinant Δ(S) is a previous nonzero pivot or one. Swapping a trailing row chooses the order of the next minor. A skipped column is zero below the pivot prefix, so continuing with a later column preserves the identity. This reasoning applies separately to each replayed RHS and each identity column.

An unreduced product or difference fits 2M+1 bits. Every update checks the remainder. If L is the last nonzero pivot, the selected pivot-row and pivot-column minor of A′ is L. For rank zero take L=1. Dividing out the selected row scales yields the original unscaled minor L/2^sum(r_selected), with denominator width at most 3,073. The independent checker tests this exact minor and the full nullspace dimension.

Cramer's identity on the selected square subsystem with all free coordinates fixed to zero bounds each determinant-unit solution numerator by M bits. The same argument with the negative free column as the RHS gives the nullspace solution with a unit free entry. Each back solve accumulates at most n+1 products of M-bit quantities, safely within 2M+5 bits. Consistency at nonpivot rows follows from the residual checks. A contradictory row w of the transformed identity is a vector of minors with at most M bits per coefficient. Forming the original witness numerators by shifting each component by k_j+r_i costs at most M+512 bits. Its common denominator is the nonzero contradiction. A solution denominator L·2^k_j fits M+256 bits.

Independently clear original inputs on a 2^256 grid (at most 512 bits per entry). Check the scale reversal, solution, homogeneous basis and witness equations on this grid using the unreduced result numerators and one signed common denominator. These dots and products fit within M+1,024+5 bits. No product of unrelated rational denominators is necessary. Normalization by gcd and checked exact division cannot increase the bound. The maximum of these bounds is at most 12,197 bits, below the separate hard stop of 12,288. The bound covers correct arithmetic on the registered domain, outside deliberate fault injection.

## Arithmetic work

A work tick counts a materialized scaled arithmetic integer, shift, product, sum, difference, gcd, quotient or remainder. Both quotient and remainder are metered. Sign changes, parsing, indexing, small integer counters, policy and exponent metadata, hashing, formatting and interpreter internals are excluded. They remain part of total request time. The prospective calculation covers all factorizations, all enrolled columns, the possible identity augmentation and a complete nullspace.

| Stage | Conservative charge |
|---|---:|
| Scaling and grid checks, 3n²+4np | 720 |
| p factors at most, 5p times the sum of squares from 1 to n−1 | 15,180 |
| At most n+p applications, 5(n+p)n(n−1)/2 | 5,940 |
| At most n+p back solves, (n+p)n(2n+3) | 5,832 |
| Original equations and normalizations of yᵀb, (n+p)(2n(n+1)+1) | 5,634 |
| At most n(n+p)+1 shifts and 5 ticks per rational including the minor | 1,302 |
| **Total** | **34,608** |

The shared-factor strategy makes one factor, while row-repeat recomputes it per column. The transformed identity is computed at most once in each call, since repeated factors must agree. A skipped pivot cannot increase the count of trailing updates. No route raises the independent hard stop of 65,536 work units. Exact verification beyond the internal residual checks runs in a separate mathematical checker.

For output, at most np + rank·(n−rank) + 1 ≤ 109 rational pairs can have full-width components, including the minor. Their worst combined widths fit 3,330 ASCII bytes per encoded pair by the M+512 bound, with signs, prefixes, quotes and delimiters. At most n² = 144 remaining unit or zero basis entries each fit 24 bytes. Allowing 16 KiB for the fixed keys, measurement counters, input and factor identities, indexed pins and small dimensions gives at most 382,810 bytes. Emit no arithmetic result after a bound failure. No large factor or cache is serialized.
