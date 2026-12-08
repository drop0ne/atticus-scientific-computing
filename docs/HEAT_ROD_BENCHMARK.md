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
