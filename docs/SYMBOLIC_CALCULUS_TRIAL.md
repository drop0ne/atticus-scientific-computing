# Exact calculus and equation fixtures

The locked symbolic trial runs four fixed calculations through SymPy 1.14.0 on CPython 3.14.10 x64. Each has a separate analytic or standard-library reference. The four observations are recorded under `ASC-SYMBOLIC-CALCULUS-001`. The original 11 symbolic benchmarks continue to run and report their own count.

## Reproduction

From the repository root with the pinned base interpreter, run:

```sh
python tools/check_runtime.py
python tools/run_symbolic_trial.py
```

The runner verifies and installs the two locked wheels in a temporary environment, runs the original suite, then starts a fresh isolated-mode interpreter for [the calculus fixtures](../trials/symbolic_calculus.py). The calculus subprocess has a 120-second timeout. Its final JSON line contains each case name, exact observed and expected values, and PASS or FAIL. A wrong value or invalid result type exits unsuccessfully, failing the enclosing workflow. The process accepts only the four compiled-in examples, each dimensionless and real.

| Case | Computation | Independent check |
| --- | --- | --- |
| `derivative_samples` | Differentiate $(2x-3)^4+x^2/2$. Require exact rational polynomial coefficients and degree three. | Apply the five-point centered derivative formula in standard-library Fraction arithmetic directly to the original quartic. At -1, 0, 1 and 2 it gives -1001, -216, -7 and 10. Four distinct points determine a cubic. |
| `piecewise_integral` | Evaluate the definite integral of $\lvert 2x-1\rvert$ from -1 to 3. | Split at 1/2. The two triangles have areas 9/4 and 25/4, giving 17/2. |
| `jump_limits` | Compute both limits of $\lvert 2x-2\rvert/(x-1)$ at 1. | On the left the quotient is -2 and on the right it is 2. The two-sided limit does not exist. |
| `admissible_roots` | Solve $(x^2-4)(x-3)/(x-2)=0$ over the reals. | The numerator has exactly the three roots -2, 2 and 3. Removing the denominator's zero leaves the complete set {-2, 3}. |

The derivative check uses the identity:

$$
p'(t) = \frac{p(t-2)-8p(t-1)+8p(t+1)-p(t+2)}{12}.
$$

The weights give the correct derivative on every monomial of degree zero through four, so there is no finite-difference approximation error for this quartic. The other comparisons use exact rational encodings. Floating approximations, unevaluated limits and incomplete solution sets cannot pass these checks.

## Dependency decision

The exact release evidence still supports a trial-only decision. SymPy 1.14.0 declares Python >=3.9 and mpmath >=1.1.0,<1.4. Its release classifiers name Python versions through 3.13. The mpmath 1.3.0 release classifiers name versions through 3.9. The newer mpmath 1.4.1 falls outside SymPy's declared range for this pair. These classifiers and the fixed examples leave explicit upstream support for CPython 3.14.10 unresolved. [SymPy release](https://pypi.org/project/sympy/1.14.0/) · [Pinned SymPy configuration](https://github.com/sympy/sympy/blob/16fa855354eb7bcabd3fe10993841e03b1382692/setup.py) · [mpmath 1.3.0](https://pypi.org/project/mpmath/1.3.0/) · [mpmath 1.4.1](https://pypi.org/project/mpmath/1.4.1/)

PyPI lists publish provenance for the locked SymPy wheel and no provenance for the locked mpmath wheel. The project verified the SymPy signature, the two wheel licenses and hashes, and all 87 mpmath package files against pinned Git source. The mpmath publisher and reproducible whole-wheel build remain unverified. Project-tested compatibility would require an explicit scope decision. Production also requires a typed adapter, controls for the intended inputs and capability-specific acceptance. The trial emits scientific evidence only for its fixed mathematical cases. [Construction dependency review](CONSTRUCTION_DEPENDENCY_REVIEW.md) · [Release acceptance state](../state/release_acceptance.json) · [SymPy calculus documentation](https://docs.sympy.org/latest/tutorials/intro-tutorial/calculus.html)
