# Scaled dense binary64 trial

`ASC-F1-DENSE-SOLVE-2` solves fixed dimensionless systems using the reviewed NumPy 2.5.5 wheel in the candidate native fixture profile. `ASC-F1-DENSE-SOLVE-1` remains available for its original 1–4 dimensional contract. ASC-LOCAL-1 retains its separate exact-math scope. [R33 numerical profile](NUMERICAL_F1_TRIAL.md)

## Inputs and outputs

The reusable representation `ASC-F64-ARRAY-1` holds a scalar, vector or row-major rectangular tensor of up to three axes. Every record specifies `dtype` equal to `float64`, dimensionless `units` equal to `1`, an ordered `shape`, matching distinct `axes` and flat finite `values`. Each dimension spans 1–64, with at most 4,096 elements in total. The scalar has an empty shape and axes and one value. In the dense trial A has axes `equation,unknown`, B has `equation,rhs`, and X has `unknown,rhs`, including the one-column case. The trajectory profile can use `time,component`. Arrays encode point values. Numerical error bounds and check outcomes belong to the surrounding result certificate. Physical-parameter and measurement uncertainty are inapplicable to these fixtures.

| Reusable function | Contract and verification |
|---|---|
| `array(shape, axes, values)` and `unpack(obj, axes)` | Construct or validate the dimensionless array. Construction accepts finite floats and exactly representable integers, normalizes signed zero, and rejects booleans, unknown or repeated axes, wrong size and excess rank. Unpacking checks canonical finite floats and returns copies of shape and values. |
| `binding(obj)` | SHA-256 of finite ASCII JSON with sorted keys and compact separators. Dense requests bind the actual binary64 arrays, solver identity, version and fixed infinity-norm tolerance policy. The native receipt binds the fixed request and complete result. |
| `matvec_bounds(a, x, subtract=b)` | Two typed vectors enclose each exact binary64 dot product or residual in a rectangular matrix. Optional b has the equation axis. It checks shapes and raises `INTERVAL_OVERFLOW` if a bound becomes unbounded. Cost is proportional to rows × columns. |
| `vector_inf_norm(obj, axis)` | Returns the maximum component magnitude as a dimensionless typed scalar. Taking an absolute value and selecting the maximum are exact for finite binary64 inputs. Invalid shape or precision raises a contract error. |
| `problem(f)`, `certificate(p, result)`, `outward_residual(p, result)` | Reconstruct the fixed rational problem and rounded inputs, then independently check a returned matrix column by column. Results retain exact fractions or binary64 upper bounds. A wrong axis, length, type or nonfinite result fails replay. |
| `run()`, `verify_case(f, row)`, `verify(report)` | Execute the fixed trial, check one fixture, or replay the complete report without NumPy. Replay verifies the exact fixture list, three result/condition bindings per native case, error dispositions, mathematics, nonnegative timings and timing sums. It leaves execution authenticity unknown. |

[Array and vector functions](../asc/numerical_arrays.py) · [Exact reference families and error checks](../trials/dense_scaled_cases.py) · [Scientific driver](../trials/dense_scaled.py) · [Offline verifier](../tools/verify_dense_scaled.py)

## Independent numerical references

The solver calls LAPACK through `numpy.linalg.solve`, with `numpy.linalg.cond(A, np.inf)` for the computed condition estimate. Reference construction uses exact rational arithmetic and the explicit inverse of each family. For the rank-one family A = I + 1 vᵀ/n, the inverse is I − 1 vᵀ/(n + Σv). Choosing v = 1 gives the symmetric positive-definite family with infinity-norm condition 3 − 2/n. Choosing alternating 1 and 2 yields a nonsymmetric case. For a row-reversed matrix the inverse columns reverse. For the row-scaled matrix its inverse columns divide by the corresponding row factors. For the lower triangular family with diagonal 2 and subdiagonal −1, inverse entries on and below the diagonal are 2⁻⁽ⁱ⁻ʲ⁺¹⁾. For a diagonal matrix, reciprocals directly give the inverse. All condition comparisons use the same induced infinity norm, with relative agreement to the exact value within 10⁻¹¹. The trial refuses conditions above 10⁸. [NumPy solve](https://numpy.org/doc/stable/reference/generated/numpy.linalg.solve.html) · [NumPy condition norms](https://numpy.org/doc/stable/reference/generated/numpy.linalg.cond.html)

Every accepted fixture has a manufactured rational solution. Dyadic families preserve the exact input system through binary64 conversion. In the decimal diagonal case, the exact quotient of the independently rounded right-hand side and diagonal yields a separate reference for the problem supplied to LAPACK. The certificate retains errors against both original and rounded systems, along with their reference-solution displacement. Known matrices range through sizes 8, 16, 32 and 64. The SPD systems and the nonsymmetric systems use two right-hand sides. Each column must pass individually.

For each binary64 solution column, recompute r = ‖Ax − b‖∞ and s = ‖A‖∞‖x‖∞ + ‖b‖∞ over exact integer ratios. Record the absolute residual, relative residual r/‖b‖∞ and backward error r/s. With a zero denominator, zero error yields zero and positive error yields `UNBOUNDED`. Require r ≤ 10⁻¹³ + 10⁻¹² s. Both forward comparisons require ‖x − x*‖∞ ≤ 10⁻¹³ + 10⁻¹² ‖x*‖∞ with the corresponding reference. The dimensionless constants are exact rationals. A deliberately wrong vector on the diagonal problem with κ∞ = 2⁴⁵ has backward error 2⁻⁴⁶ and forward error 1. It passes the residual criterion and fails forward verification.

The independent binary64 enclosure starts each row at −b. For each nonzero product it extends the rounded product in both directions using `nextafter`, then rounds each sum outward again. Monotonicity of addition gives an enclosure of the exact residual under IEEE-754 round-to-nearest and gradual underflow. The largest absolute endpoint bounds the residual infinity norm. The verifier checks that the exact residual is inside this bound and that the bound satisfies the residual tolerance. Per RHS this costs O(n²) bounded floating-point operations and avoids growing rational intermediates. It can be conservative for long rows or severe cancellation. [Python nextafter](https://docs.python.org/3.14/library/math.html#math.nextafter)

The 17 cases include eleven accepted systems, a rank-deficient matrix with a zero equation, a nearly singular matrix, and four input/output representability rejections. A nonzero exact input that rounds to zero is refused. Exact values overflowing finite input or result range are refused. A computed zero whose nonzero reference is at or below half the least positive subnormal is recorded as result underflow. This last decision depends on the known fixture reference. Rejected cases carry no accepted solution.

## Reproduction and scaling

In the prepared NumPy environment, these commands exercise the scientific calculation and its standalone replay. The native cycle runs this same fixed driver with its separate controls and records initialization, operation timing, memory and cleanup.

```sh
OPENBLAS_NUM_THREADS=1 OPENBLAS_DEFAULT_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  python -I trials/dense_scaled.py > dense-scaled.json
python -I tools/verify_dense_scaled.py dense-scaled.json
python -m unittest tests.test_dense_scaled
```

Three solve-plus-condition timings for each representable input share a process, native library and arrays. Separate fields measure fixture construction, exact verification and interval verification. Absolute times depend on the host. The interval checks and Fraction checks both consume the returned vectors. Independently replay the original producer receipt before comparing costs. The fixed 64-dimensional ceiling bounds both JSON and verification cost.

For the next heat benchmark a uniform one-dimensional stencil needs three diagonals. A banded representation would store O(n) coefficients versus O(n²) in the dense array. A general CSR candidate would additionally need bounded row pointers, sorted column indices, shape and dtype validation, duplicate semantics, and manufactured residual and convergence checks. Its solver and factorization also require independent numerical and native resource evidence. The analytic time-evolution fixtures use dense vectors already supported by this trial.
