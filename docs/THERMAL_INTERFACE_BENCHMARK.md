# Conservative conduction through a material interface

This fixed rectangular specimen is 1 m × 0.5 m × 0.025 m. Two slabs of equal width meet at x = 0.5 m with perfect thermal contact. The left and right conductivities are 50 and 200 W/(m K), respectively. Their volumetric heat capacities are 500,000 and 2,000,000 J/(m³ K). Choosing equal diffusivities α = 10⁻⁴ m²/s allows an independent transient reference while retaining unequal heat storage, unequal temperature gradients and a finite conductivity jump. A separate fixed partition replaces the right material with the left one. The y edges and both out-of-plane faces are insulated.

The [versioned registration](../trials/thermal_interface_v1.json) binds the geometry, units, material coefficients, forcing parameters, time/space refinements, tolerances, contact law and payload limits. It preceded the first solver run. Published registration history is available at [the public preregistration commit](https://github.com/drop0ne/atticus-scientific-computing/commit/ecaa81135e90aa33d08031df1e42568b2e172673).

## Manufactured transient

Define the areal thermal resistance R(x) = ∫₀ˣ ds/k(s), R = R(1 m), and the dimensionless fraction r(x) = R(x)/R. Set D(t) = (15 K)(1 + t/1,000 s), A = 4 K, H = 0.5 m, σ = 0.002 s⁻¹ and λ = α(π/H)². The prescribed continuum temperature is

```math
T(x,y,t) = 293.15\,\mathrm K+D(t)r(x)+A\exp(-\sigma t)\cos(\pi y/H).
```

The initial cells sample this function at time zero. Within either material with volumetric heat capacity C, the imposed volume source is Q = C[D′(t)r(x)+(λ−σ)A exp(−σt) cos(πy/H)] in W/m³. Substituting in C∂T/∂t = ∇·(k∇T)+Q gives the manufactured field. Its normal derivative jumps as 1/k, while kTₓ = D(t)/R and T itself are continuous. The x-directed heat flux density is −D(t)/R in W/m². The prescribed transient Neumann powers are +D(t)H·thickness/R at the left end and the negative of that at the right. Their cancellation leaves the volume source as the net thermal input. Power at the internal contact uses positive left-to-right orientation, with opposite contributions to the two material budgets.

## Spatial conservation and time stepping

The control volumes have uniform width Δx, height Δy and physical thickness. Unknowns lie at their centers. The signed heat rate from cell i to j is Gᵢⱼ(Tᵢ−Tⱼ) with Gᵢⱼ = Aface/(dᵢ/kᵢ+dⱼ/kⱼ) in W/K, where dᵢ and dⱼ are the center-to-face distances. Conductances are shared by adjoining cells. Each interior pair contributes +G to its two matrix diagonals and −G to its two off-diagonals. The resulting positive semidefinite K has insulated exterior faces. Half-cell material resistances explicitly represent the aligned contact. Material boundary nodes carry no additional DOF or heat capacity.

Let M contain C Δx Δy thickness in J/K on its diagonal and b(t) hold prescribed heat generation and signed inward boundary loads in W. The solver factors (M+Δt K/2) once per transient case. At each step it applies (M−Δt K/2) to the preceding field, adds Δt [b(tₙ)+b(tₙ₊₁)]/2, and solves for T−293.15 K. It publishes absolute temperatures and actual trapezoidal means over successive observation intervals, together with separately integrated cell source heats. These interval means allow an independent verifier to reconstruct and integrate every conductive face rate, including those between unobserved timesteps, because the conductance operator is linear and constant. Stored sensible energy relative to 293.15 K is Σ Mᵢ(Tᵢ−293.15 K). For each cell and material, ΔE + Qout − Qgenerated = 0 within the registered tolerance.

A separate steady solve prescribes 293.15 K at the left, 308.15 K at the right, insulated y faces and zero volume source. It assembles the same interior two-material conductances, adds each Dirichlet boundary's half-cell conductance to the diagonal, and solves the resulting positive definite system. Its cell temperatures are independently given by 293.15 K + 15 K·r(x). The signed left/right continuum powers are +15/−15 W for the heterogeneous specimen and +9.375/−9.375 W in its homogeneous limit.

## Independent verification and refinements

The manufactured profile is piecewise affine in x. Series resistance reproduces this part, including its time-linear ramp, exactly on the registered face-aligned meshes up to roundoff. The y dependence is a transverse Neumann cosine. Its semi-discrete decay rate is μₕ = 4α sin²(π/(2nᵧ))/Δy². The independent temporal coefficient satisfies a′ = −μₕa + (λ−σ)A exp(−σt) and a(0) = A. Variation of constants gives a continuous-time mesh reference. A scalar Crank–Nicolson recurrence with trapezoidal forcing provides a third, fully discrete check, independent of sparse matrix construction, factorization or the producer's solver.

Space refinement uses 4×3, 8×6 and 16×12 cells, each with 256 steps. The study separately bounds temporal contamination and checks measured continuum orders between 1.6 and 2.15. The looser coarse-grid lower bound accounts for sampling a cosine on cell centers that move relative to its extrema. The exact interface alignment and special affine axial component restrict this result to this manufactured case. Time refinement uses 8, 16 and 32 steps on 16×12 cells, comparing against the exact semi-discrete field with registered orders between 1.85 and 2.15. All runs retain snapshots at 0, 100 and 200 s. The homogeneous control uses 8×6 cells and 32 steps.

For contact continuity, the verifier independently extrapolates temperature to the interface using two cells on each side, and compares the two one-sided slopes after multiplying by their respective conductivities. This tests contact continuity without presuming equal derivatives. Cell heats and interval means are checked against independent scalar references before evaluating cell, regional and specimen-wide energy conservation. Both signs of the interface transfer are included independently in the regional balances.

## Function and field contracts

| Function | Inputs and outputs | Applicability, units and verification |
| --- | --- | --- |
| `trials.thermal_interface.face_conductance` | Positive finite face area in m², two positive finite center-to-face distances in m and conductivities in W/(m K). Returns scalar W/K. | Steady normal conduction along two homogeneous segments with perfect contact. O(1) binary64. Checks positive finite resistance and result. Replayed from the two constituent half-cell resistances. |
| `assemble_conduction` | Bounded `RectangularMesh`, positive thickness in m, column-wise positive conductivity vector. Returns the CSR graph Laplacian K in W/K. | Scalar isotropic materials constant in each column, orthogonal cell-centered mesh, zero boundary conductance until boundary loads are applied. O(nₓnᵧ) assembly. The verifier independently constructs every face flux from the interval-mean field. |
| `solve_steady` | Same geometry and conductivities, finite cell source array (nᵧ,nₓ) in W, two finite end values in K. Returns absolute cell temperatures in K. | Uses sparse LU, x Dirichlet half-cell faces and insulated y sides. Each preregistered mesh resolves the contact exactly. Checks finite inputs and geometry. Independent series-resistance solution and both signed end powers test the zero-source case. |
| `run` | One fixed operation ID. Returns a bounded, versioned result with computational method, source specification, geometry, fields and flux/energy data. | Mathematical producer uses binary64; each result is capped at 62,000 compact JSON bytes before worker framing. The existing worker applies its independent 64 KiB aggregate stdout ceiling. `cancel_probe` starts the same coarse solve and supplies a callback with the completed first step and absolute lower-left cell temperature. |
| `tools.verify_thermal_interface.verify`, `verify_study` | Consume each original result and the map of all seven unique operations. Return mathematical errors, contact jumps, energy residuals and refinement orders. | Standard-library scalar replay reconstructs single-mode evolution, every cell budget, boundary integrals, both materials and steady conduction. It validates source and operation identity, mesh location and shape. `check_cancel_sample` independently checks the first fully discrete coarse-cell sample. |

`vertices` describes the geometric grid and exterior edges. `x_centers` and `y_centers` describe the field locations. `temperature` and `steady_temperature` are absolute K in row-major y,x order. The leading time axis on a field contains three observations. The two entries along the leading time axis of `interval_mean_temperature` and `interval_source_heat` correspond, in order, to [0,100] and [100,200] s. Each contact sample is per transverse face strip; the reported cumulative contact heat is the sum across strips in J. Side powers and heats are whole-side totals. Material inventories and sources are indexed by geometric left/right region, including the equal-material control. File-level and field-level hashes bind the replay input. All physical data are synthetic.

## Original material gate

All seven partitions and the mid-solve cancellation/recovery suite passed at [producer 41a65c5](https://github.com/drop0ne/atticus-scientific-computing/commit/41a65c5e0b57a74f49e5435e3df9ae46a99cc31a) on Debian 13.7 userland sharing the executor kernel. The first invocation used a CPython 3.12 supervisor and returned `UNSUPPORTED_PROFILE` before a child started. Repeating with pinned CPython 3.14.10 yielded the first scientific receipts. The [attempt and capture manifest](../evidence/interface_gate_001/manifest.json) gives the original diagnostic, capture lengths and digests.

Across 2,628 transient cell samples, spatial refinement relative to the continuum had orders 1.83816 and 1.96156, and temporal refinement relative to exact continuous-time mesh evolution had orders 2.00093 and 2.00023. On the finest spatial run the maximum absolute continuum temperature error was 0.0099271 K. Across all runs the greatest independently reconstructed contact jump was below 5.69 × 10⁻¹³ K in temperature and 2.80 × 10⁻¹² W in normal power per face strip. Maximum interval heat imbalances were below 8.97 × 10⁻¹⁰ J per cell, 1.41 × 10⁻⁹ J per material and 1.62 × 10⁻⁹ J for the whole specimen.

The largest compact result occupied 34,176 bytes, with at most 35,117 bytes on the worker's stdout across any science case. The cancellation control observed the computed lower-left cell at 299.6119762502904 K after its first step, terminated the child and obtained a fresh successful traits receipt. The [portable tests](../tests/test_thermal_interface.py) rejected all 21 challenges to coverage, coefficients, face laws, contact continuity, array meaning, reported sources/heat and the cancellation sample.

To replay the originals, create a detached checkout of the producer above. In that checkout, run the following with the absolute path of the archived gate directory as the first argument. The source revision is explicit, which lets the verifier check each original envelope's source closure.

```sh
archive=/absolute/path/to/evidence/interface_gate_001
python -I -B - "$archive" <<'PYTHON'
import hashlib, json, pathlib, subprocess, sys

archive = pathlib.Path(sys.argv[1])
manifest = json.loads((archive / "manifest.json").read_bytes())
for name, metadata in manifest["files"].items():
    raw = (archive / name).read_bytes()
    if len(raw) != metadata["bytes"] or hashlib.sha256(raw).hexdigest() != metadata["sha256"]:
        raise ValueError(name)
sys.path.insert(0, str(pathlib.Path.cwd()))
from tools.verify_thermal_interface import verify_study

results = {}
for row in manifest["operations"]:
    path = archive / row["envelope"]
    subprocess.run([sys.executable, "-I", "-B", "tools/run_native_science.py", "--verify", path,
                    "--revision", manifest["producer"]], check=True)
    if row["operation"] != "interface_controls":
        results[row["operation"]] = json.loads(path.read_bytes())["result"]
print(json.dumps(verify_study(results), indent=2))
PYTHON
```
