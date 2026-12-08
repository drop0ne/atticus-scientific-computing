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
