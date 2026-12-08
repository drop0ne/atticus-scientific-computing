# F2 fixed adaptive time-evolution trial

`ASC-F2-DECAY-1` integrates two dimensionless initial-value problems over (0 ≤ t ≤ 1). The scalar solves (u′=-u), (u(0)=1). The vector solves (u₁′=-u₁), (u₂′=-4u₂) from ((1,1/8)). The physical and empirical verification fields are `NOT_APPLICABLE`. This fixed trial has no general initial-value-problem or production dispatch.

The candidate uses SciPy 1.18.1 `solve_ivp` with its adaptive Dormand–Prince RK45 method and NumPy 2.5.5. The callback computes only the derivative. With `t_eval=None` the returned mesh records accepted solver times. With `dense_output=True` the solver's interpolant evaluates the state at the five requested times 0, 0.25, 0.5, 0.75 and 1. The independent verifier evaluates the analytic reference separately. [SciPy solver and observation-time semantics](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.solve_ivp.html)

## Inputs, results and error policy

`ASC-F2-DECAY-REQUEST-1` identifies the model, level, method, time coordinates, rates, initial state, solver tolerances and RHS evaluation cap. Each request includes its own canonical JSON SHA-256 in the receipt. Every generated value uses `ASC-F64-ARRAY-1` with dimensionless units. Time uses shape `[5]` and axis `time`. Rate, initial state and absolute solver tolerances use axis `component`. The trajectory uses shape `[5,1]` or `[5,2]`, with row-major axes `[time,component]`. The rates, initial values, time bounds and observation coordinates of these IVPs are exactly representable in binary64.

| Refinement | Solver relative tolerance | Solver absolute tolerance per component | Independent global absolute limit | Independent global relative limit |
| --- | ---: | --- | ---: | ---: |
| Coarse | 1e-3 | 1e-6 × initial component | 0.002 | 0.01 |
| Medium | 1e-6 | 1e-9 × initial component | 0.000003 | 0.00002 |
| Fine | 1e-9 | 1e-12 × initial component | 0.000000004 | 0.00000003 |

The verifier converts the returned binary64 values exactly to Decimal and independently computes (u_j(0) exp(-k_j t)) at 80-digit, round-to-nearest-even precision. All reference values are positive. Relative error divides by that component's reference at the same time. The verifier reserves an absolute reference margin of 1e-74 in both acceptance tests. For these fixtures the correctly rounded decimal exponential of an exactly representable product and its rescaling by 1 or 1/8 affect the reference by less than 1e-77. It checks every component against both global limits, exact initial values, positivity and strict monotone decay at the observations. The report stores pointwise absolute and relative discrepancies in time-major order with 13 significant digits and full decimal maxima by component and trajectory. The thresholds apply before display rounding. [Decimal exponential and exact conversion](https://docs.python.org/3/library/decimal.html)

Each model runs at three progressively tighter configurations in three repetitions. Both maximum observed errors must decrease at each refinement for these particular IVPs. Each successful run preserves its accepted mesh, RHS evaluations counted by SciPy and the callback, and observed solver and reference-check durations. The public solver result omits rejected internal attempts, recorded as `UNKNOWN`. The driver records all 18 trajectories, containing 135 component values. The outer native profile measures process startup, resource use, native threading, cancellation and cleanup.

## Measured trajectories

The local pinned Linux run produced the following observations. Values are maxima across all five sample times and all components at a given level. Every actual trajectory is retained in the cycle's numerical receipt.

| Model | Refinement | Accepted steps | RHS evaluations | Maximum absolute error | Maximum relative error |
| --- | --- | ---: | ---: | ---: | ---: |
| Scalar | Coarse | 2 | 14 | 3.76073e-4 | 6.20039e-4 |
| Scalar | Medium | 6 | 38 | 9.49782e-8 | 2.58178e-7 |
| Scalar | Fine | 18 | 110 | 8.07584e-11 | 2.11851e-10 |
| Vector | Coarse | 5 | 32 | 2.24549e-5 | 3.20036e-3 |
| Vector | Medium | 17 | 104 | 1.07938e-8 | 1.51043e-6 |
| Vector | Fine | 64 | 386 | 4.77937e-12 | 1.24893e-9 |

A separate fixed negative control requests (y′=y²), (y(0)=1), through (t=2). The analytic solution diverges at (t=1). SciPy reported step-size failure, with its last accepted time approximately 1.000000286. That numerical location is an observation, not a revised singularity time. The control withholds an accepted trajectory. A second test stops before a fifth RHS evaluation under a four-call budget. Ordinary successful fixtures cap the RHS at 8,192 calls. Replaying a genuine fine vector trajectory also exercises three independent alterations. An incorrect late component that preserves positivity and monotonicity fails the analytic test. A shifted observation and a rehashed relaxed-tolerance request both fail their contract checks.

## Function and replay reference

| Entry | Input and output | Failure and verification |
| --- | --- | --- |
| `asc.dev_time_evolution.request_for(model, level)` | Fixed model name and zero-based level 0–2 produce the dimensionless version-1 request. | Unsupported model or level raises an exception. `check_request(req)` binds every field to one of the six approved fixtures. |
| `trials.time_evolution.solve_decay(req)` | Validated fixture produces time-major binary64 observations, adaptive trace and elapsed solve/interpolation/array-construction time in ns. | Refuses unsupported requests, enforces the RHS cap and requires the solver to reach the endpoint. |
| `asc.dev_time_evolution.check_trajectory(model, level, time, state)` | Typed arrays produce global and componentwise error metrics. | Raises on invalid layout, grid, initial state, nonpositive or nondecreasing state, or excessive absolute/relative error. |
| `asc.dev_time_evolution.check_sample(model, level, sample)` | Raw fixture result produces independently recomputed metrics. | Checks request SHA-256, diagnostics, mesh endpoints, callback counts and timing types. |
| `trials.time_evolution.run()` | Fixed trusted invocation returns the entire two-model JSON study. | Requires pinned library versions, successful refinements and both negative controls. |
| `tools.verify_time_evolution.verify(report)` | Raw report maps to independent mathematical verdict and alteration outcomes. | Rejects incomplete runs, changed data, invalid metrics and overwritten negative outcomes. Offline process authenticity and native enforcement remain `UNKNOWN`. |

From a reviewed checkout run `python tools/verify_time_evolution.py raw-evolution.json` on the extracted worker result and `python -m unittest discover -s tests -p test_time_evolution.py` for portable regression checks. The standalone replay has a 256 KiB input ceiling and rejects duplicate JSON keys. Use the outer numerical supervisor to reproduce the measured trials and their process limits.

## Entry to the first heat fixture

The time integration and time-indexed vector checks now support planning a spatial discretization. S1 still needs a declared one-dimensional domain and mesh, units and constant diffusivity, initial and boundary data, and a bounded discrete Laplacian with boundary and stability checks. Compare both the semi-discrete mode and a physical sine-mode analytic solution. Vary spatial and temporal resolution independently and retain full temperature fields and diagnostics. Physical-model consistency and empirical evidence have separate acceptance decisions.
