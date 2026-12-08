# Nonseparable transient conduction across a material interface

## Preregistered model

The [fixed descriptor and tolerances](../trials/nonseparable_heat_v1.json) specify a 1 × 0.5 × 0.025 m insulated plate with perfect contact at x = 0.5 m. Conductivities are 50 and 200 W/(m K), and volumetric heat capacities are 500,000 and 2,000,000 J/(m³ K). The common diffusivity α = 10⁻⁴ m²/s enables an independent reference for this particular discontinuous material law. The absolute temperature is 293.15 K plus the sum of three manufactured components.

| Component | Spatial factor | Left amplitude (K) | Decay rate (s⁻¹) |
| --- | --- | ---: | ---: |
| 0 | cos(2πx/L) | 5 | 0.003 |
| 1 | c(x) cos(πx/L) | 3 | 0.0015 |
| 2 | c(x) cos(πx/L) cos(πy/H) | 8 | 0.002 |

Here L and H are the in-plane side lengths and c is 1 on the left and kL/kR on the right. Each amplitude is multiplied by exp(−γt). Component 0 has zero normal derivative at contact. The other two have zero temperature excess there and matched k times the one-sided derivative. The full temperature is continuous. The tangential variation of the third component produces simultaneous flows in opposite directions on different contact strips, with nonzero total contact power from component 1.

For a component with spatial factor f, amplitude A and harmonics m,n, let λ = απ²[(m/L)²+(n/H)²]. The volumetric forcing is the sum of C(λ−γ)A f exp(−γt), in W/m³, with C the local volumetric heat capacity. Each exterior normal derivative vanishes. Initially all exponentials are unity. Unit-area contact flux toward increasing x is kLπ/L times [3exp(−0.0015t)+8exp(−0.002t)cos(πy/H)]. Check pointwise flux density at each strip midpoint and its exact spatial integral over the strip separately. Time-integrating the exact strip expression gives the continuum cumulative heat.

## Registered numerical gates

Use cell-centred finite volumes and the half-cell resistances in series at every interior face. Advance the full 2D field by sparse Crank–Nicolson with a trapezoidal integral of the prescribed cell-centre source. Preserve all temperatures at 0, 100 and 200 s, both interval-mean fields and per-cell deposited heats, and the signed contact power and cumulative integrated heat for every strip.

| Study | Resolution | Maximum temperature error (K) |
| --- | --- | --- |
| Spatial | 4×4, 8×8, 16×16 cells, 256 steps each | 1.2, 0.40, 0.11 versus continuum |
| Temporal | 16×16 cells, 8, 16 and 32 steps | 0.035, 0.009, 0.00225 versus semi-discrete |

Require observed spatial orders in [1.15,2.35] and time orders in [1.85,2.15]. The moving cell centres change where the maximum is sampled on the coarse grids. Time contamination on the spatial meshes must be below 1% of the continuum error. The discrete cosine rates use 4α times the sum of sin²(mπ/2Nx)/dx² and sin²(nπ/2Ny)/dy². The aligned normal modes retain this spectrum across contact: even-mode adjacent values are equal; for the odd modes the weighting by inverse conductivity reproduces the homogeneous cosine ghost value separately in each material. The independent verifier uses these spatial rates and the continuum forcing for the exact semi-discrete solution and independently forced discrete amplitude recurrence.

Normalize continuum midpoint and area-integrated strip power errors by strip area times 11 kLπ/L. Normalize cumulative integral error by the same power scale times elapsed time. The spatial meshes must stay within 12%, 3.5% and 1.2%, respectively. Compare the measured harmonic contact power to the independent discrete reference on all six meshes/timestep schedules. Reconstruct left and right traces separately from the two local cosine basis functions and two cell samples on each side. Compare the one-sided contact temperatures (1e−8 K) and strip powers (2e−7 W) to the fully discrete modal reference. The harmonic, face-interpolated contact temperature has a separate finite-grid interpolation error from the reconstructed continuum-position trace.

The payload limit is 62,000 bytes per fixed operation, inside the existing 65,536-byte worker stdout ceiling. Every individual source, energy and contact check uses the tolerances in the fixture. Require a permuted contact history to fail even with identical total heat, along with compensating field, source and coefficient defects. These gates test an aligned contact at common diffusivity; they supply neither arbitrary PDE input nor experimental validation.

## Independent replay

The verifier solves the forced scalar equation a′=−λₕa+(λ−γ)A exp(−γt) by variation of constants. Separately, it solves the discrete update aᵢ₊₁=g aᵢ + b rⁱ, where g=(1−λₕΔt/2)/(1+λₕΔt/2), r=exp(−γΔt) and b=A(λ−γ)Δt(1+r)/[2(1+λₕΔt/2)]. Two geometric sums yield each observed amplitude and its accumulated trapezoids. This reference uses scalar standard-library arithmetic and never calls the trial solver.

Face interpolation across the two cell centers gives a different trace from extrapolating the smooth solution inside each material. In particular, the ψ contribution to the interpolated trace is −aψ cos(π/Nₓ), while extrapolation gives −aψ at the interface. At each tangential cell the verifier also solves a two-by-two system from two center temperatures on each side separately, fitting the known ψ and φ normal shapes. It then compares the two reconstructed temperatures and two physical fluxes to the independent modal result. This reconstruction specifically tests the fixed manufactured field and requires two cells per material.

For each observation interval, replay reconstructs conductive powers on every cell face from the reported trapezoidal mean temperature and the known half-cell resistances. Change of stored energy above T₀ must equal the integrated local source plus heat entering each cell. The equal and opposite contact heat cancels only in the budget of both materials combined. Each layer is also checked separately to expose compensating errors.

## Implementation and public field records

| Function | Inputs, outputs and verification |
| --- | --- |
| `asc.thermal_descriptor.validate` | Version 2 validates the fixed three cosine harmonics, material scaling, positive decay rates, coincident material diffusivities, midpoint contact and insulated cell-centred geometry. The (2,0) and (1,1) amplitudes must both be nonzero so that the spatial excess requires two independent x factors. The three spatial levels double both cell counts at a fixed timestep. The three temporal levels use the finest spatial mesh and double the step count at each level. The two axes may have different cell counts. Returns the canonical descriptor SHA-256. Version 1 retains its earlier input families. |
| `_sample_modes` | Given the descriptor, SI mesh, cell-centre coordinates, and per-column k and C, returns binary64 initial fields in K, rate coefficients for volumetric source divided by C in K/s, and each decay rate in s⁻¹. The verifier differentiates the registered modes independently. |
| `_solve`, `run` | The fixed operation selects one grid and timestep. A sparse LU factorization of the implicit cell-capacity/conductance matrix advances all interior unknowns together. Output carries coordinates, full absolute temperatures in K, interval means and cell source heat in J, each contact strip's W and J, material energies and source histories, and hashes. The strip array's second index is increasing y. Each value in the power array is a whole-strip power; dividing by its face area gives the midpoint flux-density estimate in W/m². The three observation times and two consecutive intervals share the declared [time,y,x] physical axis convention. |
| Independent replay | Modal forcing and a discrete scalar recurrence supply the references for every actual spatial sample and integrated observable. Each interval budget is independently recomputed from the measured field endpoints, interval means and source data. Per-material inventories are relative to 293.15 K. Exterior face powers are identically zero by the prescribed insulation. |

The read-only registration was published before the first solve. [Public preregistration](https://github.com/drop0ne/atticus-scientific-computing/commit/7ed3429e8247523517106e513c3661362e90bb30)

## Interfaces and reproduction

| Interface | Inputs, outputs and limits |
| --- | --- |
| `asc.thermal_descriptor.validate` | Validates the versioned, cell-centered three-mode description, aligned strip, physical coefficients, resolvable modes and bounded observation/refinement schedules. Returns a canonical descriptor hash. Only six named partitions are executable. |
| `trials.nonseparable_heat.run(operation)` | Given a fixed partition name, checks the fixture digest and steps the full 2D temperature in binary64. Returns absolute cell temperatures (K), interval means (K), cell heat inputs (J), oriented strip powers (W), cumulative strip heats (J) and per-layer energy above 293.15 K (J). Source and contact integration use all internal timesteps. |
| `tools.verify_nonseparable_heat.verify(result, operation)` | Consumes one complete returned partition. Validates field axes and hashes, independently evaluates the forced mode solutions, compares actual face records and local balances, and measures the compact result bytes. Returns maxima in K and J, three dimensionless continuum strip errors, and the terminal power range in W. Invalid signs, units, identities, layouts, thresholds and incomplete fields raise a validation error. |
| `tools.verify_nonseparable_heat.verify_study(results)` | Requires precisely six operation-keyed results. Computes successive base-2 error reduction orders for the three space and three time partitions. The spatial norm uses sampled cell centers and the temporal norm uses the exact semi-discrete field on the same mesh. |

Run the six fixed `nonsep_space_1` through `nonsep_space_3` and `nonsep_time_1` through `nonsep_time_3` selectors using the prepared interpreter and original producer checkout. The complete cycle verifies each native envelope, gathers the six actual result objects and applies `verify_study`. To independently repeat the mathematical checks alone, load those envelopes from the capture directory and pass the mapping from operation to envelope's `result` to `verify_study`. The latter uses the standard library. Replay checks the supplied observations and leaves execution authenticity unknown. [Cycle replay procedure](NUMERICAL_CYCLE.md) · [Independent verifier](../tools/verify_nonseparable_heat.py)

## Measured Debian userland result

All six Linux worker partitions at producer `7012cc263ebfdecca0b1b8062a742dfff79f2d69` passed independent replay, including the per-strip checks and interval budgets. On the finest spatial mesh, at 200 s the 16 strip powers ranged from −0.382953 to +0.927913 W. Opposite directions coexist along the same contact at the same instant. The largest individual cell energy residual across all six partitions was 2.06 × 10⁻¹⁰ J. The maximum difference between an actual temperature and its fully discrete reference was 1.71 × 10⁻¹³ K. [Six original receipts and checksums](../evidence/nonseparable_heat_001_gate/manifest.json)

| Cells | Steps | Maximum continuum error (K) | Maximum semi-discrete error (K) | Maximum normalized error in strip-integrated power | Result bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 × 4 | 256 | 0.482094 | 2.77722 × 10⁻⁷ | 1.99585% | 8,538 |
| 8 × 8 | 256 | 0.148934 | 8.36673 × 10⁻⁷ | 0.53219% | 15,578 |
| 16 × 16 | 256 | 0.0390849 | 1.02790 × 10⁻⁶ | 0.13517% | 42,169 |
| 16 × 16 | 8 | 0.0380323 | 0.00105360 | 0.13302% | 42,165 |
| 16 × 16 | 16 | 0.0388227 | 0.000263207 | 0.13464% | 42,144 |
| 16 × 16 | 32 | 0.0390201 | 0.0000657898 | 0.13504% | 42,191 |

The two spatial refinements gave orders 1.69465 and 1.92999. Time refinement on the fixed 16 × 16 mesh gave 2.00105 and 2.00026 against its semi-discrete solution. Eight portable tests replay the six fields and deliberately falsify strip order, local trace continuity, face conductivity, layer identity, axis order and cancelling cell heats. [Portable falsification tests](../tests/test_nonseparable_heat.py)
