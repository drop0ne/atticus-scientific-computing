# Local verification of the R41-A03 elliptical sampling verifier

The active checkout verifier identifies its shard and family results as `ASC-ELLIPTICAL-REPLAY-R41A03-1`. It reconstructs the fixed two- and three-dimensional scatter matrices from leading and bordered minors, taking square roots with 80-digit Decimal arithmetic. The covariance and conditional scatter expected for each of the four registered laws are derived from the common parent. The archived integers, binary64 coefficients and ranks are preserved. Factor tests compare LLᵀ with scatter. The fixed source-word to sample mapping separately uses the registered lower-triangular, positive-diagonal convention.

The complete family comprises 32 original shards, eight per law. Its deterministic checks include the Philox words, saved and restored suffixes, transformed sample values, and signed coordinate relabelings. The 64 statistical comparisons exercise counts, marginal distributions and moments on those fixed synthetic rows. Independently rebuilding a factor or reproducing a finite sample family has a narrower scope than verifying a distribution for arbitrary inputs.

The rational conditioning oracle and active reference share Python's binary64 conversion and rational arithmetic. Their algorithms and imports are distinct from the production conditioning implementation. Independent analytic checks cover zero and signed correlations, coordinate changes, variance bounds, conditional degrees of freedom and undefined covariance. The scalar sample reference uses standard-library inverse normal and small-matrix arithmetic. NumPy and SciPy are used by the existing producer and selected supplemental checks. Separate interpreter processes isolate source selection. The operating system, CPU and runtime remain shared.

## Local operator commands

Use the project's pinned interpreter and a clean checkout at the candidate revision. Keep output files outside the checkout. The immutable registration is commit `24f0121596daad2806575482708cf17ca037e68a`. The producer-side factor controls were registered in descendant commit `acdf4b80f6e7de10e543b75ad23318e2e7acd4e8` before execution. The worker checkpoint supplies exact revisions, observed results and command logs.

- `python -B -m tools.qualify_r41a03 /absolute/new-adversarial.json` executes the registered controls and invariants.
- `python -B -m tools.measure_r41a03_conditioning /absolute/new-resources.json` measures independent fresh worker processes with and without tracing. [Arithmetic bounds](R41A03_ARITHMETIC_BOUNDS.md)
- `python -I -B tools/replay_r41a03.py --revision REV --supplemental-python /absolute/pinned/python --output /absolute/new-replay.json` selects the exact historical source and explicitly versioned active source in separate processes. The original producer is `19aee8d3bac46e9794591beb63f9e2b8880243f3`. The clean accepted capture inventory comes from R40 at `883ea16517d04dc79c773da7b60c37c437d326c6`. Their Git objects must be present.
- `python -B -m tools.run_conditioning_r41a /absolute/new-conditioning.json` reruns the A02 fixed numerical matrix. Existing stochastic and restoration tests are included in `python -B -m unittest discover -s tests -v`.
- `python -B -m tools.validate_state` validates the original R40 evidence identities and explicitly identifies its fresh compatibility check with current verifier code.

The worker return ends at a local candidate. R40 remains the accepted scientific checkpoint. Parent-law provenance, production and release admission, dependency admission, ordinary native dispatch, empirical and external-data admission, independent platform qualification, FEM and untrusted execution retain their previous dispositions.
