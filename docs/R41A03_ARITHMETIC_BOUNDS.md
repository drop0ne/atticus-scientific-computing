# R41-A03 exact conditioning arithmetic

The indexed and named interfaces condition one observed coordinate of a two- or three-dimensional Gaussian or Student law. The scalar solve operates on the exact rational values of the input binary64 coefficients. This proof bounds the bit lengths of those rational intermediates for every admissible finite input. The accompanying experiment measures both APIs on a fixed set of original and extreme cases. [Resource registration](../trials/r41a03_resource_registration.json) · [Measurement tool](../tools/measure_r41a03_conditioning.py)

## Bounds from the input representation

Write every finite coefficient as an integer divided by the common denominator $D=2^{1074}$. This includes subnormal numbers and all integers admitted by the public converter. Since a finite binary64 magnitude is strictly less than $2^{1024}$, the scaled signed integers have magnitude strictly below $L=2^{2098}$. The denominator of any one reduced input has at most 1,075 bits. Bit counts below exclude the sign bit. The count for zero is zero.

Let $V/D$ be the strictly positive observed variance, with integer $1\le V<L$. Denote the scaled cross-scatter coefficients by $A_i$, the retained scatter coefficients by $C_{ik}$, and the retained locations by $M_i$. The observed innovation is $T/D$, where $T$ is the difference of two scaled input integers, so $|T|<2L$. The Student degree count is an integer $1\le\nu\le999$. These integer forms yield the following ceilings before cancellation of common factors.

| Expression | Integer form or bound | Maximum numerator bits | Maximum denominator bits |
|---|---|---:|---:|
| Binary64 input | $N/D$ | 2,098 | 1,075 |
| Innovation | $T/D$ | 2,099 | 1,075 |
| Scalar gain | $A_i/V$ | 2,098 | 2,098 |
| Shifted location | $(M_iV+A_iT)/(DV)$ | 4,198 | 3,172 |
| Schur entry | $(C_{ik}V-A_i A_k)/(DV)$ | 4,197 | 3,172 |
| Squared innovation | $T^2/D^2$ | 4,198 | 2,149 |
| Standardized squared innovation | $T^2/(DV)$ | 4,198 | 3,172 |
| Student multiplier | $(\nu DV+T^2)/((\nu+1)DV)$ | 4,199 | 3,182 |
| Scaled conditional scatter | Schur entry times Student multiplier | 8,396 | 6,354 |

For example, the Schur numerator has magnitude below $2L^2$, and $DV<2^{3172}$. The conditional multiplier numerator is below $2^{4199}$ because $T^2<2^{4198}$ and $\nu DV<2^{3182}$. Multiplication adds the two numerator bit ceilings and the two denominator ceilings. The unscaled Gaussian output uses multiplier one. Scalar solves, the intermediate products in the shifted location and Schur update, and division by the positive child degrees of freedom obey these same envelopes.

The input classifier checks symmetry and all principal minors. For order two a difference of products has numerator magnitude below $2L^2$ over $D^2$. For order three the determinant has six signed triple products when the doubled off-diagonal product is counted twice. Their partial sums have magnitudes below $6L^3$, which requires at most 6,297 numerator bits. The common denominator $D^3$ has 3,223 bits. This also covers classification of the rounded Schur matrix, the rounded scatter and the finite rounded Student covariance of either parent or child because those entries are binary64 again. Student covariance uses the version-one binary64 multiplier on the emitted scatter. A child with undefined covariance retains its existing representation.

Every **reduced exact rational** in these calculations therefore fits the registered limits of 8,400 numerator and 6,360 denominator bits. For one elementary arithmetic step on operands bounded in this way, a numerator product or square requires at most 16,800 bits. A denominator product requires at most 12,720 bits. A mixed product in division or comparison fits 14,760 bits. The sum or difference of two cross-products fits 14,761 bits. The CPython fraction helpers cancel common factors using greatest common divisors. Their inputs, quotients and remainders fit these integer bounds. This 16,800-bit bound covers the mathematical integer temporaries in a single rational operation. It does not bound an interpreter's total allocation, its internal multiplication or division workspace, or conversion machinery implemented in C.

The dimension limit fixes the number of entries, pivots and principal minors. The size of a greatest-common-divisor, multiplication or division operation can still vary with the coefficients. The proof concerns the conditioning computation after size and type admission. Oversized external Python objects, arbitrary caller metadata, process startup and serialization are outside the algebraic bound.

## Observable quantities and acceptance

The registration partitions all 45 inherited cases and adds five finite inputs fixed with hexadecimal binary64 constants. They include the largest finite magnitude, the least positive subnormal, positive-definite scatter with mixed scales, a correlation immediately below one, and a Student case whose correct disposition is explicit overflow refusal. The reference uses bordered minors. The implementation uses scalar elimination. Both indexed and named calls are checked for the frozen disposition and the existing field accuracy, degree, order, covariance and schema constraints.

Each group launches one clean and one instrumented Linux process. The clean child makes three observations per case. Each observation times input preparation by the frozen harness, the indexed call, parent creation, and the named call together. Independent oracle validation follows each timed interval. Wall time uses the monotonic performance counter and CPU time uses the process clock. The tool records process high-water RSS in bytes, converting Linux KiB by 1,024. It records the high-water value after setup and again after the group. The latter includes interpreter startup, imports, fixtures, validation, and any previously attained high-water value. It is an absolute process observation. It cannot isolate bytes allocated by one formula.

The instrumented child makes one additional observation per case. During the actual public calls it traces line and return events in the implementation and the pinned interpreter's Python fraction module. It records the largest normalized numerator and denominator seen in completed fractions, direct Python integer locals and returns, and counts of successful `_add`, `_sub`, `_mul`, `_div`, and `__pow__` helper returns. The broader fraction-return count also includes wrappers. The recorded fraction-module digest identifies the traced implementation. The trace is disabled for independent reference checks.

Python line tracing can miss short-lived evaluation-stack values, including products passed directly into a comparison. The generic integer inequalities above cover such mathematical intermediates. No observed maximum is used as a substitute for the finite-domain proof. The two modes separate the cost of the observer from the clean workload.

Completeness, oracle agreement, all five arithmetic helper classes, and the registered bit-width ceilings are acceptance gates. A 60-second per-child watchdog bounds this experiment. Timings and peak RSS are environment-specific observations. They do not establish worst-case latency or memory on another interpreter or host, production admission, or a broader scientific domain.

Run the tool from the committed candidate with the project's pinned standard-GIL CPython on Linux. Supply a new output path outside the checkout for each attempt.

```sh
python -I -B tools/measure_r41a03_conditioning.py /path/to/new-resource-receipt.json
```
