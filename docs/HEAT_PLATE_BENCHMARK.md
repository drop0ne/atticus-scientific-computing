# Rectangular plate with four fixed edge temperatures

## Preregistered problem and gates

The [fixed fixture](../trials/heat_plate_v1.json) specifies a 1 m by 0.5 m rectangular plate, thickness 0.025 m. Four edges are maintained at 293.15 K. The two broad faces are insulated. Density, specific heat and isotropic conductivity are fixed at 2,500 kg/m³, 400 J/(kg K) and 100 W/(m K), respectively. There is no internal heat source. These are synthetic constants. The nodal scalar is absolute temperature in kelvin. The initial excess over the fixed edge temperature is a 10 K product of one sine wave on each axis.

Use uniform centered differences on the interior, indexed by row y and then column x with x fastest. Assemble the positive operator as the sum of an x and a y Kronecker term. Step the excess field to 250 s with sparse Crank–Nicolson and a single direct factorization per mesh and timestep. Save every node at 0, 125 and 250 s, including edge and corner values. Compute each outward face power by summing the adjacent interior excess times conductivity, edge-length increment and thickness divided by the normal mesh spacing. Integrate each power with the trapezoidal rule at every internal step. Stored energy above the boundary reference is the sum of nodal excess times volumetric heat capacity, the dual-cell area and thickness. Fixed edge nodes contribute zero excess. This discrete conservation law follows by summing the stencil over all interior rows.

| Study | Mesh intervals (x, y) | Steps | Absolute max error bounds |
| --- | --- | --- | --- |
| Space | (4,6), (8,12), (16,24) | 256 | 0.16, 0.04, 0.010 K vs continuum |
| Time | (16,24) | 8, 16, 32 | 0.015, 0.00375, 0.00094 K vs semi-discrete |

Keep the space-study time error below 1% of its continuum error. Both halving orders for each study must be in [1.85, 2.15]. The continuum decay rate is α π² (1/Lx² + 1/Ly²). The semi-discrete rate replaces each (π/L)² with 4 sin²(π/(2N))/h². The fully discrete factors are powers of (1−r)/(1+r) with r equal to half the timestep times the semi-discrete rate. Verify every field, the actual operator's topology and weights, all four instantaneous powers, cumulative heats, internal energies and interval balances independently. The per-face continuum power and integrated heat error bounds for the three space levels are 17%, 4.5% and 1.2% of the initial continuum power or that power times elapsed time, respectively. Remaining absolute tolerances are fixed in the fixture. Double precision throughout.

Each of the six fixed requests returns one complete three-dimensional array. The largest field is 3 × 25 × 17, or 1,275 binary64 values (10,200 raw bytes before serialization). The 65,536-byte worker output ceiling applies separately to every run. Require all six distinct receipts for convergence. Capture the serialized byte counts and hashes. Deliberately corrupt a coordinate/axis, mesh size, boundary identity, interior value, operator or heat record and require rejection. Equal opposite-face histories on this symmetric mode are physically indistinguishable by scalar values alone. Preserve topology and normals for each named face, and compare x and y fluxes separately.

The benchmark tests one initial mode of a constant-property rectangular domain. Empirical validation, nonlinear transport, general PDE dispatch and platform admission have independent gates.
