# Asymmetric rod with two spatial modes

The registered [fixture](../trials/asymmetric_rod_v1.json) specifies a synthetic, constant-property rod of length 1 m and cross-section 0.01 m². Density is 2,500 kg/m³, specific heat is 400 J/(kg K), conductivity is 100 W/(m K), and diffusivity is 0.0001 m²/s. The lateral surface is insulated and volumetric generation is zero. The left end is fixed at 293.15 K and the right at 308.15 K.

With ξ = x/L, the initial temperature is the sum of the affine boundary lift ℓ = 293.15 + 15ξ K and the two temperature excesses 10 sin(πξ) and 2 sin(2πξ) K. Since ℓ has zero second derivative, u = T − ℓ satisfies the homogeneous Dirichlet problem. The solver constructs the nodal initial excess, then advances u on the interior uniform grid using the existing centered second-difference sparse matrix and one SuperLU factorization per resolution. The Crank–Nicolson right-hand side uses the previous computed field. Adding the lift at each sample recovers absolute temperatures at both ends and every interior node.

## Signed power, integrated heat and storage

The outward normal points along −x on the left and +x on the right. Fourier conduction gives Pₗ = kA Tₓ(0) and Pᵣ = −kA Tₓ(L). The steady gradient supplies +15 W to the left outward meter and −15 W to the right one. For mode m with amplitude a, the instantaneous continuum left power adds kA a mπ/L times exp(−λₘt), with λₘ = α(mπ/L)². The modal right power multiplies this by (−1)^(m+1). Integrating the exponential yields a factor (1−exp(−λₘt))/λₘ. At time zero the continuum powers are approximately +58.9823 and +3.8496 W. At 1,000 s they are +26.9514 and −3.5335 W. The right end supplies heat to the rod at the final observation.

The discrete face gradients use adjacent interior and prescribed endpoint temperatures, divided by the node spacing h. Each end power is integrated over every internal step by trapezoidal quadrature. Stored energy relative to the left end temperature equals ρcA times the composite spatial trapezoid of T−293.15 K, including both boundary half-volumes. The fixed endpoint contributions cancel in every interval's energy change. The two fluxes telescope in the interior second difference so ΔE + ΔQₗ + ΔQᵣ = 0 up to floating-point roundoff.

## Independent reference and registration

The [published registration](https://github.com/drop0ne/atticus-scientific-computing/commit/f9c67ca7b93a42f99b13e8ebcb650c97ba5cf77b), corresponding to original local commit `58e0f453b9582995b20c31a1d5c665baa4d56f41`, fixes all methods, thresholds and five observation times (0, 250, 500, 750 and 1,000 s). Spatial refinement uses 7, 15 and 31 interior nodes with 512 timesteps. Temporal refinement holds 31 interior nodes and uses 32, 64 and 128 timesteps. The first comparison uses continuum fields, the second uses exact continuous-time evolution of the space-discretized modes. For each mode the semi-discrete rate μₘ is 4α sin²(mπ/[2(n+1)])/h². The time-stepped mode independently has multiplier gₘ = (1−μₘΔt/2)/(1+μₘΔt/2).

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

## Recover the original phase 1 gate

The [manifest](../evidence/spatial_heat_001_phase1/manifest.json) binds the original rod and cancellation receipts and their [five Git commit objects](../evidence/spatial_heat_001_phase1/producer_objects.json). Both initial supervised attempts passed. The step budget stopped the numerical run after three solves, and the separate cancellation case observed the first computed step, cancelled the child and completed a fresh traits probe. The later full-cycle receipts are a separate observation.

Git publication created different commit metadata for the same file trees. The [published producer-equivalent commit](https://github.com/drop0ne/atticus-scientific-computing/commit/d2510129b245e18e799e44a2aa084c8b1646a5d5) and its ancestors supply the trees and blobs. The following recipe reconstructs the five original producer IDs in a disposable clone, checks their parent chain and tree equality, and replays both envelopes and the mathematical verifier at the original producer. The recovery requires Git and a standard Python interpreter. It does not require NumPy, SciPy or a native worker launch. The procedure was exercised in an independent clone where Git initially had none of the original five commit IDs.

Start in a checkout containing the phase 1 evidence and make a fresh clone. Fetching the named published revision also covers a later checkout made after squash merge.

```sh
archive="$(git rev-parse --show-toplevel)/evidence/spatial_heat_001_phase1"
scratch=$(mktemp -d)
git clone --no-checkout https://github.com/drop0ne/atticus-scientific-computing.git "$scratch/replay"
git -C "$scratch/replay" fetch origin d2510129b245e18e799e44a2aa084c8b1646a5d5
python -I -B - "$archive" "$scratch/replay" <<'PYTHON'
import hashlib
import json
from pathlib import Path
import subprocess
import sys

archive, checkout = map(Path, sys.argv[1:])
manifest_bytes = (archive / "manifest.json").read_bytes()
if hashlib.sha256(manifest_bytes).hexdigest() != "21e4266883950180696659de1b06a64937db3664b15f00fd1b2919803553d8c1":
    raise ValueError("phase-1 manifest digest")
manifest = json.loads(manifest_bytes)
for name, expected in manifest["files"].items():
    data = (archive / name).read_bytes()
    if (len(data), hashlib.sha256(data).hexdigest()) != (expected["bytes"], expected["sha256"]):
        raise ValueError(name)

def git(*args, raw=None):
    return subprocess.check_output(["git", "-C", checkout, *args], input=raw).decode().strip()

objects = json.loads((archive / "producer_objects.json").read_bytes())
parent = published_parent = manifest["base"]
for item in objects["commit_objects"]:
    published = item["published_equivalent_tree_commit"]
    raw = item["raw_commit_utf8"].encode("utf-8")
    tree = git("rev-parse", published + "^{tree}")
    if (git("rev-parse", published + "^") != published_parent
            or not raw.startswith(f"tree {tree}\nparent {parent}\n".encode("ascii"))
            or git("hash-object", "-t", "commit", "-w", "--stdin", raw=raw) != item["sha"]):
        raise ValueError("commit tree, parent or ID")
    parent, published_parent = item["sha"], published
if (parent != manifest["producer"] or published_parent != manifest["published_equivalent_tree_commit"]
        or git("rev-parse", parent + "^{tree}") != manifest["tree"]):
    raise ValueError("producer identity")
git("checkout", "--detach", parent)
for operation in ("asymmetric", "spatial_controls"):
    subprocess.run([sys.executable, "-I", "-B", "tools/run_native_science.py", "--verify",
                    (archive / (operation + ".json")).resolve(), "--revision", parent], cwd=checkout, check=True)
sys.path.insert(0, str(checkout.resolve()))
from tools.verify_asymmetric_rod import verify
checked = verify(json.loads((archive / "asymmetric.json").read_bytes())["result"])
print(checked["status"], checked["field_values"], checked["orders"])
PYTHON
```
