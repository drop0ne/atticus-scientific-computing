# Asymmetric rod with two spatial modes

The registered [fixture](../trials/asymmetric_rod_v1.json) specifies a synthetic, constant-property rod of length 1 m and cross-section 0.01 m². Density is 2,500 kg/m³, specific heat is 400 J/(kg K), conductivity is 100 W/(m K), and diffusivity is 0.0001 m²/s. The lateral surface is insulated and volumetric generation is zero. The left end is fixed at 293.15 K and the right at 308.15 K.

With ξ = x/L, the initial temperature is the sum of the affine boundary lift ℓ = 293.15 + 15ξ K and the two temperature excesses 10 sin(πξ) and 2 sin(2πξ) K. Since ℓ has zero second derivative, u = T − ℓ satisfies the homogeneous Dirichlet problem. The solver constructs the nodal initial excess, then advances u on the interior uniform grid using the existing centered second-difference sparse matrix and one SuperLU factorization per resolution. The Crank–Nicolson right-hand side uses the previous computed field. Adding the lift at each sample recovers absolute temperatures at both ends and every interior node.

## Signed power, integrated heat and storage

The outward normal points along −x on the left and +x on the right. Fourier conduction gives Pₗ = kA Tₓ(0) and Pᵣ = −kA Tₓ(L). The steady gradient supplies +15 W to the left outward meter and −15 W to the right one. For mode m with amplitude a, the instantaneous continuum left power adds kA a mπ/L times exp(−λₘt), with λₘ = α(mπ/L)². The modal right power multiplies this by (−1)^(m+1). Integrating the exponential yields a factor (1−exp(−λₘt))/λₘ. At time zero the continuum powers are approximately +58.9823 and +3.8496 W. At 1,000 s they are +26.9514 and −3.5335 W. The right end supplies heat to the rod at the final observation.

The discrete face gradients use adjacent interior and prescribed endpoint temperatures, divided by the node spacing h. Each end power is integrated over every internal step by trapezoidal quadrature. Stored energy relative to the left end temperature equals ρcA times the composite spatial trapezoid of T−293.15 K, including both boundary half-volumes. The fixed endpoint contributions cancel in every interval's energy change. The two fluxes telescope in the interior second difference so ΔE + ΔQₗ + ΔQᵣ = 0 up to floating-point roundoff.

## Independent reference and registration

Registration commit `58e0f453b9582995b20c31a1d5c665baa4d56f41` fixes all methods, thresholds and five observation times (0, 250, 500, 750 and 1,000 s). Spatial refinement uses 7, 15 and 31 interior nodes with 512 timesteps. Temporal refinement holds 31 interior nodes and uses 32, 64 and 128 timesteps. The first comparison uses continuum fields, the second uses exact continuous-time evolution of the space-discretized modes. For each mode the semi-discrete rate μₘ is 4α sin²(mπ/[2(n+1)])/h². The time-stepped mode independently has multiplier gₘ = (1−μₘΔt/2)/(1+μₘΔt/2).

The standard-library verifier reconstructs analytical references at each reported node, time and resolution. It independently predicts single-face discrete powers using sin(mπ/[n+1])/h and integrates each modal power sequence with the finite geometric sum Δt(1+gₘ)(1−gₘˢ)/(2(1−gₘ)) over s steps. The steady contribution integrates separately with its own sign. It checks each face's cumulative heat against these values, recomputes stored energy from the emitted absolute temperatures, and checks every interval. On the finest spatial grid an additional tolerance applies to the continuum fluxes and their continuum time integrals. The fixed case uses binary64 NumPy/SciPy arithmetic and independent binary64 scalar math for replay. These differ by bounded roundoff. All tolerances are fixed in the fixture.

## Function reference

| Entry | Inputs and outputs | Assumptions, limits and verification |
| --- | --- | --- |
| `trials.asymmetric_rod.dirichlet_lift` | Ordered finite coordinates in m including endpoints, positive rod length in m and two finite end temperatures in K. Returns a binary64 vector in K with the same length. | One spatial axis, strictly increasing grid from 0 to L, constant end values. Evaluates the affine interpolant in O(n). Rejects malformed geometry or a nonfinite result. Independent nodewise reference includes both the lift and the evolving modes. |
| `trials.asymmetric_rod.run` | No variable request data. Returns six registered time-by-space fields, coordinates, times, stored energies, signed face powers and heats with typed SI array metadata. | Fixed homogeneous material and uniform interior nodes. Each O(n)-banded step advances the previous solution. The interrupted run stops before step four and returns zero accepted fields. The outer envelope binds result and source hashes. |
| `trials.asymmetric_rod.cancel_probe` | Takes one supervisor callback. After one successful step, reports completed step count and first interior absolute temperature in K. | Fixed coarsest mesh and spatial-study time step. The native lifecycle trial synchronizes cancellation to this sample. |
| `tools.verify_asymmetric_rod.check_cancel_sample` | Reads the two-element observation and returns normally only for step one and the registered analytic fully discrete temperature at x = L/8. | Uses the independent spectral formula under the fixture's fully discrete field tolerance. Mistyped steps, nonfinite values and wrong samples raise a validation error. |
| `tools.verify_asymmetric_rod.verify` | Takes the unwrapped fixed result and returns per-case maximum errors, signed endpoint diagnostics and refinement orders. | Standard-library offline replay consumes all 790 field values, typed quantities and individual face histories. Rejects incorrect geometry, boundary identity, lift, modal fields, swapped histories, signs and balanced compensating corruption. A successful replay establishes the mathematical checks on those bytes. Experimental validation remains open. |

For a live run, use the pinned developer environment and the native `asymmetric` and `spatial_controls` operations. For field-only replay, extract the envelope's `result` to a fresh JSON file and run `python -I -B tools/verify_asymmetric_rod.py result.json`. Use the cycle manifest and immutable producer checkout for source, process and byte-level verification.


## Observed fixed-profile result

At producer `448306e8a7f7b1098fa3f2ce38358f6e6cbb2556` on Debian 13.7 userland, the fixed worker returned 24,793 result bytes and used 25,734 bytes of its aggregate stdout allowance. All 790 field samples passed. Spatial halving orders were 1.94850 and 2.00432, and temporal orders were 2.00162 and 2.00040. Across all six cases the maximum interval imbalance was 7.03 × 10⁻¹⁰ J or less.

| Finest spatial grid, 31 interior nodes | Computed | Independent continuum reference |
| --- | ---: | ---: |
| Left outward power at 1,000 s (W) | +26.94342 | +26.95145 |
| Right outward power at 1,000 s (W) | −3.54457 | −3.53352 |

The largest absolute temperature error on this grid over all five times was 0.0036393 K. Across those observations and both faces, the maximum continuum boundary-power error was 0.13104 W and the maximum continuum integrated-heat error was 36.250 J. The independent fully discrete face integrals matched that grid's original records within 6 × 10⁻¹¹ J.
