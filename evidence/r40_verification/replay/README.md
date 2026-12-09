# Independent R40 replay

Start with the evidence directory from this revision and a separate clean Git checkout at the original producer named in the manifest. Use standard-GIL CPython 3.14.10 and the pinned numerical trial environment. The scripts consume captured observations. None calls a native trial producer. Use normal interpreter assertion checking for these supplemental diagnostics.

Set `SOURCE` to the producer checkout, `SCIENCE` to the original `evidence/reusable_components_001` directory, `R39` to the predecessor's `evidence/unequal_diffusivity_student_t_001` directory, and `OUT` to a fresh empty directory. Run from the directory containing these scripts.

```sh
python check_actual_layered.py "$SOURCE" "$SCIENCE" "$OUT/layered.json"
python thermal_crosscheck.py "$SCIENCE" "$SOURCE" > "$OUT/thermal.json"
python thermal_reuse_crosscheck.py "$SCIENCE" "$R39" > "$OUT/reuse.json"
python elliptical_crosscheck.py "$SOURCE" "$SCIENCE" "$OUT/elliptical.json"
python elliptical_actual_mutations.py "$SOURCE" "$SCIENCE" "$OUT/statistical-mutations.json"
python elliptical_bridge_crosscheck.py "$SOURCE" "$SCIENCE" "$OUT/bridge.json"
python compare_prior_results.py "$R39" "$SCIENCE" "$OUT/prior-regressions.json"
python density_crosscheck.py "$SCIENCE" "$OUT/densities.json"
```

The capture manifest binds the original envelopes to the local producer. Each hosted event has separate archived originals and a separate producer revision. The primary acceptance path is `tools/numerical_cycle.py verify` on the corresponding original checkout. The fixed SciPy density comparison is a supplemental identity check.
