# Second registered thermal problem and steady Poisson gate

This second fixed study is scheduled after the transient two-material interface gate. Its [preregistered descriptor](../trials/thermal_poisson_v1.json) fixes geometry, coefficients, source law, boundary conditions, measurement limits and thresholds before execution. Each grid contains 4 rows. Its 8, 16 and 32 x-cells place the contact at the face 3/8 of the way across the 1.5 m width. The two layers have different conductivities and capacities. Capacity is recorded for compatibility with transient models; in steady state it drops out of the equation.

Let R = ℓ₁/k₁ + ℓ₂/k₂ and s(x) = ∫₀ˣ dx/k(x) divided by R. The steady field (K) is T = 283.15 + 20 s + 25 s(1−s). With constant conductivity inside each material this gives a volumetric generation rate Q = 50/(k R²) W/m³. Temperature and normal power density are continuous at the interface. The source is positive and differs by material. The x-ends are held at 283.15 K and 303.15 K. All other sides are insulated.

Reuse the cell-centred conservative steady solve. Compute three full 2D fields, physical cell powers and both signed x-end and contact powers. The continuum comparison uses the quadratic solution. The independent discrete check integrates the source from the left boundary to find the heat flow at each face, then enforces the prescribed temperature drop across the sum of half-cell resistances to determine the integration constant. It checks every cell/face and its energy residual. Require continuum absolute errors below 1.5, 0.38 and 0.095 K with two orders in [1.85, 2.15]. The y-invariant solution isolates normal conduction; y refinement is outside this one-dimensional-in-space reference. All three grids fit inside one fixed native result (32,768 bytes of JSON). The profile's original stream limit is unchanged.

## Function reference

| Function | Scientific contract and independent verification |
| --- | --- |
| `asc.thermal_descriptor.validate(d)` | Accepts a bounded version-1 SI description of either registered model family. Checks two ordered positive material records, physical lengths and contact alignment, fixed field location and boundary conventions, steady or bounded transient schedules, units, array extents and finite thresholds. Returns a SHA-256 digest of the canonical description. Validation creates no execution path. Cell temperatures are binary64. The transient family fixes its initial state analytically from its five supplied model parameters; the steady family requires no initial state. |
| `from_interface_fixture(fixture)` | Converts the registered heterogeneous transient problem and its six refinement configurations into the versioned descriptor and validates it. The homogeneous control remains an independent auditable partition in the original fixture. Requires the recorded cell-centered temporal and spatial axis ordering. |
| `trials.thermal_poisson.run()` | Loads only the fixed hash-bound steady descriptor. Evaluates its piecewise volumetric source, assembles each cell power in W, and calls the existing finite-volume `solve_steady` on each rectangular grid. Returns three complete SI temperatures, coordinates, per-cell source powers and signed contact and end powers. The payload is limited to 32,768 bytes. |
| `tools.verify_thermal_poisson.verify(result)` | Checks original problem identity and full field/sample hashes. Independently integrates cumulative source in the x-direction, enforces both endpoint temperatures and uses exact stratified face resistances for each boundary/center temperature drop. Checks analytic field error, cell balance of all four heat flows in W and separately signed outgoing powers. Returns dimensional maxima and measured orders, or rejects the input. |

## Measured second instance

The [original gate manifest](../evidence/thermal_poisson_001_gate/manifest.json) preserves the first supervised result, its process measurements and independent replay at [producer 0b1b1ac](https://github.com/drop0ne/atticus-scientific-computing/commit/0b1b1acb46ffedbcf93433753915c829b56c486f). The three full temperature arrays contain 224 values. The largest field disagreement with the independently integrated discrete heat flow was 1.71 × 10⁻¹³ K. The complete result used 12,475 bytes.

| Cells (x,y) | Maximum continuum error (K) | Maximum cell power imbalance (W) |
| --- | ---: | ---: |
| 8,4 | 0.18903592 | 6.77 × 10⁻¹⁴ |
| 16,4 | 0.04725898 | 1.37 × 10⁻¹³ |
| 32,4 | 0.01181474 | 2.32 × 10⁻¹³ |

Both halving orders were 2.00000. On the finest grid, total generation was 10.43478261 W. The left and right ends carried 9.39130435 and 1.04347826 W outward. The −8.03024575 W contact power indicates flow toward the left material. Within each layer the source is nonzero, so the axial power varies with x.

To replay the original, check out the exact producer above and set `RECEIPT` to the absolute path of the archived `thermal_poisson.json`. Run these commands using the project's pinned CPython. The field verifier itself uses only the standard library.

```sh
python -I -B tools/run_native_science.py --verify "$RECEIPT" --revision 0b1b1acb46ffedbcf93433753915c829b56c486f
python -B - "$RECEIPT" <<'PY'
import json, sys
from pathlib import Path
from tools.verify_thermal_poisson import verify
print(json.dumps(verify(json.loads(Path(sys.argv[1]).read_bytes())["result"]), indent=2))
PY
```
