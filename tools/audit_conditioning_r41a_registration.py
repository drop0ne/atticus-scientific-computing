"""Exercise the frozen A02 comparators against reference-only adversarial inputs."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path

from tools.conditioning_r41a_reference import check_output, load_cases
from tools.conditioning_r41a_registration import check_case

ROOT = Path(__file__).resolve().parents[1]


def reference_responses(case):
    result = case["expected"]["result"]
    axes = case["coordinates"]
    named = {k: deepcopy(result[k]) for k in ("location", "scatter", "covariance", "df")}
    named.update(schema="ASC-ELLIPTICAL-LAW-1", coordinates=[axes[i] for i in result["remaining"]],
                 units="1", family="GAUSSIAN" if case["df"] is None else "STUDENT_T",
                 marginals=["IDENTITY"] * len(result["remaining"]),
                 scatter_convention="ELLIPTICAL_SCALE_MATRIX",
                 covariance_convention="GAUSSIAN_EQUALS_SCATTER_OR_STUDENT_DF_OVER_DF_MINUS_TWO",
                 conditioning={"coordinate": axes[case["observed_index"]],
                               "value": case["observed_value"], "parent_df": case["df"]})
    return {"indexed": {"status": "ACCEPT", "result": deepcopy(result)},
            "named": {"status": "ACCEPT", "result": named}}


def audit():
    cases = load_cases()
    counts = Counter(c["expected"]["status"] for c in cases)
    assert counts == {"ACCEPT": 29, "REFUSE": 16}
    for case in cases:
        if case["expected"]["status"] == "ACCEPT":
            check_case(case, reference_responses(case))
    case = next(c for c in cases if c["id"] == "registered_gaussian")
    for mutation in ("16_steps_below_one", "one_sided_scatter", "absent_convention"):
        sample = reference_responses(case)
        if mutation == "16_steps_below_one":
            value = 1.0
            for _ in range(16):
                value = math.nextafter(value, 0.0)
            sample["indexed"]["result"]["location"][0] = value
        elif mutation == "one_sided_scatter":
            mat = sample["indexed"]["result"]["scatter"]
            mat[0][1] = math.nextafter(mat[0][1], 0.0)
        else:
            del sample["named"]["result"]["scatter_convention"]
        check_output(case, sample)
        try:
            check_case(case, sample)
        except ValueError:
            continue
        raise AssertionError("supplement failed to detect " + mutation)
    return {"counts": dict(counts), "archived_false_acceptances_rejected": 3,
            "source_inputs": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in
                              ("trials/conditioning_r41a_v1.json", "tools/conditioning_r41a_reference.py")}}


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True))
