# Fixed transient heat conduction in one dimension

ASC-SCI-S1 starts with a homogeneous, insulated-sided rod 1 m long with cross-section 0.01 m². The specified synthetic material has density 2,500 kg/m³, specific heat 400 J/(kg K) and conductivity 100 W/(m K), giving diffusivity 0.0001 m²/s. Both ends are maintained at 293.15 K. There is no source, convection, radiation or phase change. The solved scalar is temperature difference from the end temperature. Its initial profile is a half sine wave of amplitude 10 K. The benchmark tests a specified idealized model. Empirical material and apparatus validation are outside its scope.

## Specification fixed before the first calculation

The [versioned fixture](../trials/heat_rod_v1.json) sets every dimensional constant, mesh, step count, observation time and acceptance threshold. The Crank–Nicolson update uses the centered Dirichlet second difference and one sparse LU factorization per run. The simulation must compute each field by time stepping. The separate verifier may use the analytic sine eigenmode. Time samples are at 0, 250, 500, 750 and 1,000 seconds.

| Study | Independent variable | Fixed quantity | Maximum field error, kelvin |
| --- | --- | --- | --- |
| Space | 7, 15, 31 interior nodes | 256 equal steps over 1,000 s | 0.060, 0.015, 0.004 vs continuum |
| Time | 8, 16, 32 equal steps over 1,000 s | 31 interior nodes | 0.006, 0.0015, 0.0004 vs semi-discrete evolution |

The maximum spans all saved nodes and times. Both successive halving orders must lie in [1.9, 2.1] for each study. Time error must stay below 1% of the measured continuum error on each spatial mesh. All six histories must match the discrete Crank–Nicolson sine solution within 3e-11 K. The initial field must match within 2e-13 K, have exactly zero boundary differences and decay positively in the interior. Each observed interval must close its discrete heat budget within 1e-6 J. Independently computed heat leaving either end must match the recorded end heat within 5e-7 J. A separate three-step budget must interrupt the 256-step fixture without returning an accepted field.

The continuum rate is α(π/L)². The semi-discrete rate is 4α sin²[π/(2(n+1))]/h², where h=L/(n+1). For semi-discrete rate λ and timestep Δt, the Crank–Nicolson multiplier is (1−λΔt/2)/(1+λΔt/2). These references independently separate time error, total discretization error and disagreement with the specified algebraic update.

Stored heat above the reference is ρ c A h times the sum of the interior temperature differences. The two outward powers are k A times the adjacent interior temperature difference divided by h. Summing the interior discrete equation cancels all internal face fluxes. Trapezoidal time integration of the two outward powers therefore balances each change of stored heat for this scheme. Heat is reported in joules, power in watts and time in seconds. Continuous and discrete rod integrals have distinct quadrature and boundary-gradient errors.

## Implementation and independent checks

For every numerical run the worker constructs the positive Dirichlet stencil K and solves (I + rK/2)u_new = (I − rK/2)u_old, with r = αΔt/h². It factors the left matrix once and uses the computed interior field for each subsequent right-hand side. At every internal step it trapezoidally integrates each end's Fourier power independently. [Sparse factorization API](https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.linalg.splu.html)

| Function | Inputs and output | Assumptions, limits and verification |
| --- | --- | --- |
| `quantity_array`, `unpack_quantity` | Ordered shapes, named axes and SI units for binary64 arrays. Return an encoded quantity or its shape and values. | Only registered units, canonical finite binary64 values, unique axes, up to three axes of extent 64 and 4,096 values. Replay checks the expected unit and exact shape at each use. Dimensionless arrays retain their original schema. |
| `dirichlet_operator` | Interior node count 2–64. Returns a dimensionless positive three-diagonal CSR operator. | Uniform grid and homogeneous Dirichlet boundaries. R34 checks its matrix and products against integer differences. The heat fixture independently checks its scaled eigenvalue. |
| `heat_rod.run` | The fixed, hashed JSON specification. Returns six time-indexed SI fields, coordinates, per-end cumulative heat and an interrupted case. | Trusted Linux native fixture. Field shapes are [time, space], including both boundary nodes. Interrupted solves return no accepted field. Time stepping and serialization obey existing quotas. |
| `verify_heat_rod.verify` | Parsed fixed-fixture result. Returns six error summaries, halving orders and disposition. | Standard-library replay with a 70-digit decimal sine/exponential reference. Reconstructs all grid samples and checks each face integral against a closed geometric sum. Invalid units, grids, source binding, traces, heat budgets or convergence raise a validation error. |

The time-discrete reference uses a reflected sine Taylor series evaluated at angles up to π/2. After the retained term of degree 85 the first omitted term is at most (π/2)^87/87!. Decimal rounding and the recorded π precision are far below the binary64 comparison thresholds. Reflection enforces exact zero at both boundaries. For each face the verifier sums the trapezoids of the predicted geometric power sequence, independently of the worker's step loop and independently of the internal-energy change.

The initial condition is a single symmetric eigenmode. This fixture exercises time evolution, discretization and physical units on that mode. Swapping two identical end histories is unobservable here. An asymmetric fixture with independent left and right values is the next spatial-modeling check. Material constants and boundary data are prescribed, with no fitted parameters or experimental uncertainty estimate.

## Reproduce

Use the locked Linux environment and the run and verify commands in the [cycle guide](NUMERICAL_CYCLE.md). The worker checks the heat result before returning success, and the supervisor runs a separate replay. The current cycle also repeats the existing dense, sparse, decay and execution controls.

To replay the archived Debian run, use a checkout at the manifest's producer commit and the eight original files. The disjoint checkout matters because the verifier validates the recorded source tree.

```sh
repo=$(git rev-parse --show-toplevel)
evidence="$repo/evidence/heat_rod_001"
producer=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["revision"])' "$evidence/manifest.json")
replay=$(mktemp -d)
git worktree add --detach "$replay/source" "$producer"
(cd "$replay/source" && python -I -B tools/numerical_cycle.py verify --directory "$evidence" --revision "$producer")
```

For field-only replay, extract the `result` object from `heat.json` to a fresh JSON file and pass it to `python -I -B tools/verify_heat_rod.py`. This reads the data without importing NumPy or SciPy. The complete cycle additionally verifies dependency preparation, process measurements, hashes and source-tree identity. Offline replay retains execution authenticity as unknown.

## Observed Debian result

Producer `6ecaf8f6d632bf51a19aa5c93cde6066a5bb0ac3` completed all six histories and all 13 native control trials on Debian 13.7 userland with a shared kernel. The finest spatial mesh gave a maximum continuum error of 0.00295019 K and a centerline difference of 3.73002858 K at 1,000 s. The cumulative heat leaving the left end was 19941.906288 J. Both ends independently passed the flux integral check. [Original native receipt](../evidence/heat_rod_001/heat.json) · [All capture digests](../evidence/heat_rod_001/manifest.json)

| Interior nodes | Time steps | Max continuum error (K) | Max semi-discrete error (K) | Max interval heat imbalance (J) |
| ---: | ---: | ---: | ---: | ---: |
| 7 | 256 | 0.047323511 | 4.4393809e-06 | 3.18e-10 |
| 15 | 256 | 0.011817081 | 4.5268428e-06 | 7.867e-11 |
| 31 | 256 | 0.0029501919 | 4.5488843e-06 | 5.552e-10 |
| 31 | 8 | 0.0017110351 | 0.0046657758 | 2.648e-11 |
| 31 | 16 | 0.0017897461 | 0.0011649946 | 4.222e-11 |
| 31 | 32 | 0.0026635825 | 0.00029115825 | 8.706e-12 |

The spatial orders were 2.00168 and 2.00199. The temporal orders were 2.00179 and 2.00045. On the fixed 31-interior-node mesh the eight-step result happens to be closer to the continuum solution than the 32-step result. The space and time errors partly cancel in this sine mode. The independent semi-discrete comparison resolves the actual improvement under time refinement.

The heat process used 73.82 MiB peak RSS and 799.93 ms elapsed, including native startup, numerical work, in-worker verification and cleanup. The serialized result occupied 20,844 bytes. The initial physical receipt was rejected for a missing status field. Its original bytes and producer remain available in the [failed observation](../evidence/heat_rod_001_attempts/initial_heat.json).

The [checkpoint recovery tool](../tools/recover_numerical_checkpoint.py) takes the R35 machine archive, event, 40-character producer revision and a new output directory. It checks the eight allowed filenames, compressed and original byte counts, SHA-256 digests and revision identity before writing. Use `--event pull_request` for the submitted scientific reports or `--event push` for merged main. Then run the full verifier at that event's producer.
