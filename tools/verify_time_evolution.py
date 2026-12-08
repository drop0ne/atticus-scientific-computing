"""Replay bounded scalar and vector trajectories with standard-library decimal arithmetic."""

import argparse
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import sys

if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asc.contracts import unique_object
from asc.dev_time_evolution import LEVELS, MAX_NFEV, MODELS, REPEATS, check_sample, positive_count, require
from asc.numerical_arrays import binding


def reject_alterations(sample):
    """Check three independently changed copies of an actual fine vector trajectory."""
    changed_value = deepcopy(sample)
    changed_value["state"]["values"][-1] *= 1.01
    changed_grid = deepcopy(sample)
    changed_grid["time"]["values"][2] = 0.625
    changed_request = deepcopy(sample)
    changed_request["request"]["rtol"] = 0.1
    changed_request["request_sha256"] = binding(changed_request["request"])
    checks = {}
    for label, altered, expected in (
        ("later_vector_component", changed_value, "analytic global error"),
        ("observation_coordinate", changed_grid, "trajectory grid or shape"),
        ("self_rehashed_tolerance", changed_request, "fixed request binding"),
    ):
        try:
            check_sample("vector", 2, altered)
        except ValueError as exc:
            require(str(exc) == expected, "unexpected mutation disposition")
            checks[label] = "REJECTED"
        else:
            raise ValueError("accepted mutation: " + label)
    return checks


def verify(report):
    """Return the scientific verdict for one fixed decay report or raise on a failed check."""
    require(type(report) is dict and set(report) == {
        "schema", "numpy", "scipy", "status", "models", "repeats", "controls", "work_wall_ns",
        "work_cpu_ns", "physical_consistency", "empirical_confirmation"}, "report fields")
    require((report["schema"], report["status"], report["scipy"], report["numpy"]) ==
            ("ASC-F2-DECAY-1", "PASS", "1.18.1", "2.5.5") and type(report["repeats"]) is int and
            report["repeats"] == REPEATS and report["physical_consistency"] ==
            report["empirical_confirmation"] == "NOT_APPLICABLE", "trial contract")
    require(type(report["models"]) is dict and set(report["models"]) == set(MODELS), "models")
    require(positive_count(report["work_wall_ns"]) and positive_count(report["work_cpu_ns"]), "trial timing")
    measured_ns = 0
    for model in MODELS:
        samples = report["models"][model]
        require(type(samples) is list and len(samples) == REPEATS*len(LEVELS), "missing trajectories")
        for repeat in range(REPEATS):
            previous = None
            for level in range(len(LEVELS)):
                sample = samples[repeat*len(LEVELS)+level]
                errors = check_sample(model, level, sample)
                measured_ns += sample["solver_wall_ns"] + sample["verification_wall_ns"]
                observed = [Decimal(errors[k]) for k in ("max_absolute_error", "max_relative_error")]
                require(previous is None or all(x < y for x, y in zip(observed, previous, strict=True)),
                        "global error did not decrease on refinement")
                previous = observed
    require(measured_ns <= report["work_wall_ns"], "overlapping work times")
    controls = report["controls"]
    require(type(controls) is dict and set(controls) == {"evaluation_limit", "finite_time_singularity"},
            "negative cases")
    require(binding(controls["evaluation_limit"]) == binding({
        "status": "RHS_BUDGET_EXCEEDED", "budget": 4, "completed_rhs_calls": 4,
        "accepted_trajectory": None}), "evaluation budget")
    f = controls["finite_time_singularity"]
    require(type(f) is dict and set(f) == {"status", "scipy_status", "reason", "requested_end",
            "last_accepted_time", "accepted_steps", "nfev", "observed_rhs_calls", "rejected_steps",
            "accepted_trajectory"}, "failure fields")
    require(f["status"] == "SOLVER_FAILED" and type(f["scipy_status"]) is int and f["scipy_status"] == -1 and
            f["reason"] == "Required step size is less than spacing between numbers." and
            type(f["requested_end"]) is float and f["requested_end"] == 2.0 and
            type(f["last_accepted_time"]) is float and abs(f["last_accepted_time"]-1.0) < 0.001 and
            positive_count(f["accepted_steps"], 2048) and positive_count(f["nfev"], MAX_NFEV) and
            type(f["observed_rhs_calls"]) is int and f["nfev"] == f["observed_rhs_calls"] and
            f["accepted_steps"] < f["nfev"] and f["rejected_steps"] == "UNKNOWN" and
            f["accepted_trajectory"] is None, "genuine solver failure")
    return {"status": "VERIFIED", "scalar_trajectories": 9, "vector_trajectories": 9,
            "observed_component_values_verified": 135, "negative_controls": 2,
            "falsification": reject_alterations(report["models"]["vector"][-1]),
            "execution_authenticity": "UNKNOWN", "native_enforcement": "UNKNOWN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", type=Path, help="raw ASC-F2-DECAY-1 JSON")
    args = parser.parse_args()
    try:
        with args.report.open("rb") as stream:
            data = stream.read(256*1024 + 1)
        require(len(data) <= 256*1024, "report size")
        result = verify(json.loads(data, object_pairs_hook=unique_object))
    except (ValueError, OSError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        result = {"status": "REJECTED", "error": str(exc)}
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return int(result["status"] != "VERIFIED")


if __name__ == "__main__":
    sys.exit(main())
