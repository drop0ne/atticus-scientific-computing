# Three calculations to check by hand

**Developer demonstration • synthetic, dimensionless inputs.** A covariance of exactly 8/3 produces two different stored numbers depending on when rounding occurs. You can verify the discrepancy with pencil and paper and then run the existing ASC kernels. The [review assignments](RESEARCH_PREVIEW.md) describe the limits of this exercise.

## Reproduce locally

Use a clean, reviewed source checkout containing this page and [the fixed program](../tools/run_review_examples.py). Record the full review commit. The commands below assume Linux x86-64 and that `python` names the standard-GIL CPython 3.14.10 interpreter. Run as an unprivileged user in an offline scratch environment, with no secrets or private files mounted. Inspect the code first. Stop if the runtime check fails or the checkout is dirty.

```sh
git rev-parse HEAD HEAD^{tree}
git status --porcelain
git diff --exit-code f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa HEAD -- asc
python -B tools/check_runtime.py
python -I -B -S tools/run_review_examples.py
python -B -S -m unittest discover -s tests -p test_review_examples.py -v
```

The base revision above is the [R45 merge](https://github.com/drop0ne/atticus-scientific-computing/commit/f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa). The examples use unchanged mathematical source plus a separate review driver. To inspect just the earlier public code, run the existing tests for `test_large_conditioning.py` and `test_matrix_inconsistency_witness.py` at that merge. The new driver exists only in the review revision.

Expected outcomes are a JSON object with status `PASS` and six passing tests. An exception or nonzero exit invalidates the demonstration. This program has no input channels for custom requests. It uses the source checkout and Python standard library, with no numerical wheels, account, network or service. Isolated interpreter mode reduces accidental import exposure. It provides no operating-system sandbox.

## 1. Why the last bit changes

Take a six-coordinate Student-t law with location zero, identity **scatter** and two degrees of freedom. Observe the final three coordinates at (1, 2, 1). The parent has no finite covariance. Its identity scatter is still well defined.

The observed block is the identity and the cross block is zero. The squared distance is therefore 1² + 2² + 1² = 6. The retained location stays zero, and the Schur complement is the three-dimensional identity. Conditioning raises the degrees of freedom to 5. Each diagonal scatter entry becomes (2 + 6) / 5 = 8/5. The conditional law now has finite covariance. Its diagonal is (8/5) × (5/3) = 8/3. All off-diagonal entries remain zero.

Let RN be binary64 round-to-nearest, ties-to-even. The [kernel](../asc/large_kernel.py) retains both representations.

| Calculation | Positive diagonal word |
|---|---|
| RN(8/5) | `3ff999999999999a` |
| RN(8/3) | `4005555555555555` |
| RN(RN(8/5) × RN(5/3)) | `4005555555555556` |

**Independent check.** In [2, 4), adjacent binary64 values differ by 2⁻⁵¹. Multiply the exact target by 2⁵¹. The fractional part is 1/3, so it rounds down. The two stored operands have integer significands 7205759403792794 and 7505999378950827 in units of 2⁻⁵². Multiply these integers and divide by 2⁵³ to express their product in units of the result spacing. Its fractional part exceeds one half. The product rounds to the upper neighbor. The following short check uses only integer arithmetic.

```python
n, rem = divmod(8 * 2**51, 3)
assert rem == 1
m, rem = divmod(7205759403792794 * 7505999378950827, 2**53)
assert m == n and rem > 2**52
```

The one-step word distance is specific to this fixture. It provides no general error allowance. This example concerns reconstructing covariance from stored scatter. Conditioning a second time on a previously rounded law is a separate source of numerical sensitivity.

## 2. What a solution certificate proves

The [exact matrix kernel](../asc/dev_matrix.py) can solve several right-hand sides at once. For these two columns the same triangular matrix applies.

```math
\begin{pmatrix}1&2\\0&1\end{pmatrix} X
=\begin{pmatrix}2&0\\1&3\end{pmatrix},
\qquad X=\begin{pmatrix}0&-6\\1&3\end{pmatrix}.
```

Read each column separately. The second equation fixes the bottom unknown. Subtract twice that value from the top right-hand side to obtain the top unknown. Substitute the two columns to check the answer. The determinant equals one, so both solutions are unique. For a larger matrix, **factorization** records elimination steps once so several right-hand sides can use them. Exact rational operations avoid rounding during elimination. They can grow expensive as integer lengths increase.

Now replace the coefficient rows by (1, 2) and (2, 4). **Rank** counts independent constraints. The second row is twice the first, so rank is one. For a right-hand side of (3, 6), all solutions are (3, 0) + t(−2, 1). The **nullspace** contains directions that produce zero change in the output. Direct multiplication verifies the direction. One free coordinate accounts for the full nullspace because there are two columns and rank one.

Change only the right-hand side to (3, 7). Subtract twice the first equation from the second and obtain 0 = 1. The coefficients (−2, 1) now serve as a left witness. Their product with the matrix is zero and with the new right-hand side is one. The right-null vector and left witness happen to match in this symmetric example. They play different roles. The [revision-2 certificate tests](../tests/test_matrix_inconsistency_witness.py) include a rectangular example.

## 3. The same fitted line can hide different errors

Use x = (−1, 0, 1). The first response is (1, 2, 3). Its three points lie on the line y = 2 + x. Add the error (1, −2, 1) to get a second response (2, 0, 4). These errors sum to zero. Their products with x also sum to zero. The intercept and slope therefore see no change.

For either response, the normal matrix is diagonal with entries 3 and 2. The right-hand side is (6, 2), so both fits give intercept 2 and slope 1. Yet the first fit leaves no residual and the second leaves a sum of squared errors of 1 + 4 + 1 = **6**. The sum of squared responses changes from 14 to 20. The equation certificate alone lost that information.

### A larger cross-check

For a degree-five polynomial at x = 0 through 20, the [Wampler1](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/DATA/Wampler1.dat) and [Wampler3](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/DATA/Wampler3.dat) reference problems have the same six unit coefficients. At the least-squares solution the residual is orthogonal to every design column. Subtract the squared length of the fitted vector from the response energy to recover SSE. From the two enrolled energies 26,990,173,657,159 and 26,990,257,211,427 the program recovers **0** and **83,554,268**. Adding 2 − 3x changes the first two coefficients to 3 and −2 while leaving the residual unchanged.

The short example checks every generated row. The polynomial illustration uses supplied aggregate moments and coefficient identities. It cannot authenticate a dataset or independently prove its supplied projections. For an independent challenge, acquire the originals under applicable terms, parse decimals exactly and recompute the projections and residuals by row. Keep the two response identities distinct. No raw NIST observations or certification are supplied here.

## Questions to take away

**How sensitive is a solve?** Consider rows (1, 1) and (1, 1 + ε). Subtract the first equation from the second. The second unknown is (b₂ − b₁) / ε. With ε = 2⁻⁵², the exact right-hand side (2, 2 + ε) gives (1, 1). Store that second right-hand side in binary64 and it rounds to 2 at a tie, giving (2, 0). An exact solver cannot restore an input bit lost before it ran. Numerical conditioning measures this kind of sensitivity. Statistical conditioning above means incorporating observations into a law.

**Does a correct result establish physical truth?** Substitution proves an equation was solved. A rod with specified conductivity and end temperatures also permits an analytic heat-flow check. Predicting measured heat flow requires independently characterized materials, boundary conditions, calibration and uncertainty. A synthetic example alone cannot establish that agreement.
