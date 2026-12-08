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

## Numerical representation and independent checks

| Function | Inputs, outputs and limits | Verification |
| --- | --- | --- |
| `RectangularMesh(length_x,length_y,nx,ny)` | Positive finite binary64 lengths in metres and 3–63 intervals per axis. Stores geometry with spacings `dx=Lx/nx`, `dy=Ly/ny`. The x axis runs from left to right, y from bottom to top. | Rejects integer/bool lengths, invalid counts, nonfinite lengths and underflowing spacing. Replay regenerates coordinates and enumerates every boundary node and normal. |
| `mesh.as_record()`, `mesh.nodal_history(count,values,unit)` | Produce explicit one-dimensional node coordinates, side membership, outward normals, and a complete row-major `[time,y,x]` nodal quantity. Boundary corners belong to both incident sides. Existing SI array limits apply, including 4,096 values and 64 entries per axis. | Replay checks coordinate, unit, node membership, shape, dtype, ordering and field hash. It compares field samples with independent scalar reference temperatures. |
| `rectangular_operator(mesh)` | Positive second-difference operator in m⁻² on interior unknowns, all precision binary64. Kronecker sum `Iy⊗Kx/dx² + Ky⊗Ix/dy²`, for fixed homogeneous excess. Rejects unrepresentable stencil weights. Memory grows with interior node count. | A hash of every sorted row, column and coefficient from the actual assembled matrix is compared with direct grid-neighbor enumeration. |
| `outward_powers(interior,mesh,conductivity,thickness)` | For a finite numerical interior excess-K array, W/(m K) conductivity and thickness in metres under the registered assumptions, gives four edge powers in W. First differences approximate outward gradients; the tangential sum is the trapezoidal edge integral with zero corner excess. | Replay uses independent index sums. An additional non-symmetric algebraic probe with interior values `1+i+j(j+1)` K and zero edge excess sends four distinct powers through the producer's measurement function, distinguishing opposite-side association errors. |
| `heat_plate.run(operation)` | One allowlisted case. Sparse LU of the implicit Crank–Nicolson matrix and repeated solves evolve the actual interior array. Returns the computed temperatures, mesh, times, operator digest, probe, four powers and four integrated heats, and stored excess energy. | The fixed fixture, full numerical field, case identity and SI budgets must verify before success. The native supervisor separately binds the request, response digest, controls and software. |
| `verify_heat_plate.verify(result,operation)` | Uses scalar standard-library arithmetic. Returns maximum field errors (K), per-face errors (W, J), interval imbalance (J) and serialized sizes. A supplied operation must equal the payload identity. Runtime is linear in saved values and stencil entries. | Checks the continuum exponential, semi-discrete exponential and fully discrete geometric sequence at each recorded time, with tolerances fixed before execution. Each heat integral uses the closed-form sum of all trapezoids. Each energy is recomputed from the recorded field. |
| `verify_heat_plate.verify_study(results)` | Accepts exactly six operation-keyed results, reruns each check and computes two base-two log error ratios for each study. | Missing, transposed or duplicated partitions fail. Spatial study additionally bounds time contamination and direct continuum heat-flow error. |

The continuum outward power at the left and right is `2 k d U₀ Ly/Lx exp(−βt)`; the bottom and top use `Lx/Ly` instead, with d the thickness. Their time integrals follow from integrating that exponential. A sum of measured excess temperatures times ρ c d dx dy checks each reported stored energy. Each change in measured stored energy plus the four increments of outward heat must vanish within the preregistered tolerance.

For independent field-only replay, extract the native receipt's `result` object and run `python -I -B tools/verify_heat_plate.py RESULT.json --operation plate_space_1` (use the requested operation for each partition). The full cycle also checks process and source bindings and requires the six-way convergence result.

## First measured partitions

All six locked native runs at producer `14fecd4301f04041e079f9c5ab8f4859f3e4b32f` passed individual receipt replay and the complete independent convergence check. The maximum error on the three spatial grids was 0.103026, 0.0256708 and 0.00640730 K. The observed space orders were 2.00480 and 2.00234. Time refinement against the semi-discrete solution gave 0.00711420, 0.00177543 and 0.000443662 K, with orders 2.00254 and 2.00063. The maximum interval energy imbalance across all six was 4.26 × 10⁻¹⁰ J. The finest spatial grid's normalized per-face continuum discrepancy was 0.7832%.

The six complete fields contain 5,556 values. Each finest-grid case has 10,200 bytes of raw field samples and a total serialized scientific payload of 25,393–25,401 bytes, including geometry, independent per-side measurements, metadata and the fixture. Each native stdout was measured separately under the 65,536-byte ceiling. The local results concern a shared-kernel Debian userland. See the [capture manifest](../evidence/spatial_heat_001/manifest.json) and the cycle replay for the retained construction baseline.

| First supervised partition | Field values | Scientific JSON (bytes) | Total stdout (bytes) | Max continuum error (K) | Max semi-discrete error (K) |
| --- | ---: | ---: | ---: | ---: | ---: |
| plate_space_1 | 105 | 5,383 | 6,323 | 0.10302565 | 0.00000661 |
| plate_space_2 | 351 | 9,358 | 10,298 | 0.02567083 | 0.00000687 |
| plate_space_3 | 1,275 | 25,394 | 26,335 | 0.00640730 | 0.00000693 |
| plate_time_1 | 1,275 | 25,400 | 26,341 | 0.00069997 | 0.00711420 |
| plate_time_2 | 1,275 | 25,401 | 26,342 | 0.00463881 | 0.00177543 |
| plate_time_3 | 1,275 | 25,393 | 26,334 | 0.00597057 | 0.00044366 |

## Restore the separate first plate gate

The [phase-two manifest](../evidence/spatial_heat_001_phase2/manifest.json) records the six first-run originals, per-case readbacks, convergence and the incremental source bundle. Begin in a clone containing the reconstructed [phase-one producer](../evidence/spatial_heat_001_phase1/manifest.json). The bundle is ASCII-armored and contains the three subsequent commits and their tree changes. Git validates its phase-one prerequisite. Keep the evidence directory outside the clean replay worktree.

```sh
archive_dir=$(realpath evidence/spatial_heat_001_phase2)
scratch_dir=$(mktemp -d)
python - "$archive_dir" "$scratch_dir/producer.bundle" <<'PY'
import base64, hashlib, json, pathlib, sys
folder, output = map(pathlib.Path, sys.argv[1:])
manifest = json.loads((folder / "manifest.json").read_bytes())
def identity(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
for name, expected in manifest["files"].items():
    assert identity((folder / name).read_bytes()) == expected, name
data = base64.b64decode(b"".join((folder / "producer.bundle.b64").read_bytes().split()), validate=True)
assert identity(data) == manifest["incremental_bundle_decoded"]
output.write_bytes(data)
PY
git bundle verify "$scratch_dir/producer.bundle"
git fetch "$scratch_dir/producer.bundle" HEAD
git worktree add --detach "$scratch_dir/replay" 14fecd4301f04041e079f9c5ab8f4859f3e4b32f
(cd "$scratch_dir/replay" && python -B - "$archive_dir" <<'PY'
from pathlib import Path
import sys
from tools.numerical_cycle import verify_operation, verify_plate_study
from trials.spatial_operations import PLATE_OPERATIONS
directory = Path(sys.argv[1])
for op in PLATE_OPERATIONS:
    verify_operation(directory, op, "14fecd4301f04041e079f9c5ab8f4859f3e4b32f")
verify_plate_study(directory)
PY
)
```
