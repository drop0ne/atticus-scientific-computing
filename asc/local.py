"""Provider-neutral, versioned local SDK and CLI for supervised trusted development."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import struct
import sys
import sysconfig

from .contracts import ContractError, MAX_REQUEST_BYTES, decode_request, require, unique_object
from .dev_worker import _check_math, _run, run_trusted
from .local_kernel import ADDITIONAL_REVISIONS, SIGNATURES, VERSION, argument_names, decode_local, validate_local_acceptance, verify
from .resources import MAX_RESULT_BYTES


_PROFILE_CANDIDATE = "windows-default-deny"
_PROFILES = ("supervised", "reviewed-scalar", _PROFILE_CANDIDATE)
_POLICIES = {"interactive": 1000, "standard": 5000}
_FAMILIES = {
    "integer": ("dimensionless integers", "Euclidean remainder algorithm", "docs/DEVELOPER_ARITHMETIC.md"),
    "rational": ("dimensionless rationals", "integer cross-products", "docs/DEVELOPER_ARITHMETIC.md"),
    "polynomial": ("Q[x], degree at most 32", "exact independent polynomial reference", "docs/POLYNOMIALS.md"),
    "matrix": ("rational matrices, each dimension 1..4", "independent matrix identities and minors", "docs/MATRICES.md"),
}


def _availability():
    if sys.platform != "linux" or platform.machine().lower() != "x86_64" or struct.calcsize("P") != 8:
        return "UNAVAILABLE_PLATFORM"
    if (sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 14, 10)
            or sysconfig.get_config_var("Py_GIL_DISABLED") not in (None, 0, "0", "", False)):
        return "UNAVAILABLE_RUNTIME"
    return "REQUIRES_PER_RUN_CONTROLS"


def _accepted_registry():
    registry = Path(__file__).resolve().parents[1] / "state/local_capabilities.json"
    with registry.open(encoding="utf-8") as source:
        acceptance = json.load(source, object_pairs_hook=unique_object)
    validate_local_acceptance(acceptance)
    return acceptance


def discover():
    """Describe the local wire formats, limits, availability and verification methods."""
    _accepted_registry()
    capabilities = []
    for name, (arguments, output) in SIGNATURES.items():
        family = name.split(".")[1]
        domain, method, guide = _FAMILIES[family]
        descriptor = {"id": name, "revision": "1", "domain": domain,
                      "supported_revisions": ["1", *ADDITIONAL_REVISIONS.get(name, ())],
                      "arguments": dict(zip(argument_names(name), arguments)), "output": output,
                      "precision": "exact", "reference_method": method, "guide": guide}
        if name == "math.polynomial.integrate":
            descriptor.update(description="Return the unique polynomial F with F′ = a and F(0) = 0.",
                              normalization="F(0)=0", max_output_degree=32,
                              reference_method="Zero constant plus integer derivative coefficient cross-products",
                              output_limit_error="OUTPUT_LIMIT_EXCEEDED")
        elif name == "math.polynomial.integrate_definite":
            descriptor.update(description="Return the exact oriented integral from lower to upper.",
                              max_input_degree=32, output_limit_error="OUTPUT_LIMIT_EXCEEDED",
                              reference_method="Independent exact rational integral check")
        elif name == "math.matrix.solve_general":
            descriptor.update(description="Classify A x = b and return its exact solution set.",
                              argument_shapes={"a": "m by n", "b": "m by 1"},
                              revision_contracts={"1": "linear_solution", "2": "linear_solution_with_witness"},
                              reference_method="Minor ranks of A and [A|b], exact substitution and canonical free coordinates",
                              output_limit_error="OUTPUT_LIMIT_EXCEEDED")
        capabilities.append(descriptor)
    return {"schema_version": VERSION, "scope": "TRUSTED_LOCAL_DEVELOPER", "acceptance": "DEVELOPER_ONLY",
            "profiles": {"supervised": f"All {len(capabilities)} operations on verified Linux x86-64",
                         "reviewed-scalar": {"scope": "Seven fixed v0.1 request values on Linux and Windows x64",
                                            "cases": ["add", "multiply", "divide", "gcd", "wide", "division_zero", "overflow"],
                                            "windows_network_gate": "HOLD_PENDING_EXPLICIT_DENIAL"},
                         _PROFILE_CANDIDATE: {"scope": "Reviewed Windows x64 scalar fixtures",
                                              "acceptance": "HOLD", "ordinary_execution": False,
                                              "evidence": "docs/WINDOWS_DEFAULT_DENY_PROFILE.md"}},
            "host_availability": _availability(), "backend": "CPython stdlib, supervised Linux x86-64",
            "production_enabled": False, "untrusted_execution": False, "capabilities": capabilities,
            "held_backends": ["sympy/mpmath production", "general Windows execution"],
            "policies": {key: {"wall_time_ms": ms, "memory_bytes": 134217728} for key, ms in _POLICIES.items()},
            "types": {
                "integer": {"type": "integer", "value": "canonical signed decimal string"},
                "rational": {"type": "rational", "numerator": "signed decimal string",
                             "denominator": "positive decimal string coprime to numerator"},
                "scalar": ["integer", "rational"],
                "linear_solution": {
                    "type": "linear_solution", "classification": ["UNIQUE", "AFFINE", "INCONSISTENT"],
                    "rank": "rank of A", "augmented_rank": "rank of [A|b]",
                    "free_columns": "ascending zero-based column indices for an affine family",
                    "particular": "n by 1 rational matrix or null for an inconsistent system",
                    "nullspace_basis": "one n by 1 rational matrix per free column for an affine family",
                },
                "linear_solution_with_witness": {
                    "extends": "linear_solution", "inconsistency_witness":
                    "m by 1 canonical rational matrix y with y^T A=0 and y^T b=1 for INCONSISTENT, otherwise null",
                },
                "polynomial": {"type": "polynomial", "coefficients": "1..33 scalars, constant first"},
                "matrix": {"type": "matrix", "rows": "1..4", "columns": "1..4",
                           "values": "rectangular row-major arrays of scalars"},
            },
            "request_bytes": MAX_REQUEST_BYTES, "result_bytes": MAX_RESULT_BYTES,
            "component_digits": 128, "assumptions": [], "units": "dimensionless"}


def make_request(capability_id, arguments, *, request_id="local", policy="standard", capability_revision="1"):
    """Serialize typed arguments into validated UTF-8 bytes for execute or the CLI."""
    require(type(policy) is str and policy in _POLICIES, "Unknown local resource policy")
    request = {"schema_version": VERSION, "request_id": request_id, "capability_id": capability_id,
               "capability_revision": capability_revision, "precision": {"mode": "exact"}, "assumptions": [],
               "limits": {"wall_time_ms": _POLICIES[policy], "memory_bytes": 134217728}, "arguments": arguments}
    try:
        payload = json.dumps(request, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    except (ValueError, TypeError, RecursionError) as exc:
        raise ContractError("Arguments cannot be represented in the local wire format") from exc
    decode_local(payload)
    return payload


def make_reviewed_request(name):
    """Build one original v0.1 fixture for the reviewed-scalar execution profile."""
    from .dev_windows_transport import transport_request
    return transport_request(name)


def _reviewed(payload):
    from .dev_windows_transport import CASES
    request = decode_request(payload)
    require(any(request == decode_request(make_reviewed_request(name)) for name in CASES),
            "Request outside reviewed scalar fixtures")
    return request


def execute(payload, *, profile="supervised", cancel=None):
    """Execute exact request bytes under the worker's OS limits and return its receipt.

    Malformed requests raise ContractError. Unsupported platforms, failed controls,
    domain errors, cancellation and deadlines return a scoped result without output.
    """
    _accepted_registry()
    if profile == _PROFILE_CANDIDATE:
        request = _reviewed(payload)
        return {"schema_version": VERSION, "interface_profile": profile, "status": "UNAVAILABLE",
                "code": "PROFILE_NOT_ADMITTED", "request_id": request["request_id"],
                "capability_id": request["capability_id"], "capability_revision": request["capability_revision"],
                "request_sha256": hashlib.sha256(payload).hexdigest(), "worker_request_sha256": None,
                "output": None, "checks": {"mathematical": "NOT_RUN", "numerical": "NOT_APPLICABLE",
                                           "physical": "NOT_APPLICABLE", "empirical": "NOT_APPLICABLE"},
                "production_enabled": False}
    if profile == "reviewed-scalar":
        request = _reviewed(payload)
        if sys.platform == "win32":
            from .dev_windows_transport import run_structured_trial
            row = run_structured_trial(payload, cancel=cancel)
            row.update(request_id=request["request_id"], capability_id=request["capability_id"],
                       capability_revision=request["capability_revision"])
        else:
            row = run_trusted(payload, cancel=cancel)
        row["interface_profile"] = profile
        return row
    require(profile == "supervised", "Unknown execution profile")
    row = _run("local_math", payload, cancel)
    row["interface_profile"] = profile
    return row


def verify_result(payload, receipt, *, profile="supervised"):
    """Recheck a claimed scalar/aggregate and its byte binding without launching a worker.

    This offline calculation verifies mathematical agreement. A local receipt alone
    cannot authenticate the process, machine, timing or resource observations.
    """
    require(profile in _PROFILES, "Unknown execution profile")
    reviewed = profile in ("reviewed-scalar", _PROFILE_CANDIDATE)
    request = _reviewed(payload) if reviewed else decode_local(payload)
    digest = hashlib.sha256(payload).hexdigest()
    require(type(receipt) is dict, "Expected a receipt object")
    linux = (receipt.get("schema_version") == "ASC-DEV-WORKER-1"
             and receipt.get("kind") == ("ARITHMETIC" if reviewed else "LOCAL_MATH"))
    windows = (reviewed and receipt.get("scope") == "WINDOWS_STRUCTURED_TRANSPORT_TRIAL"
               and receipt.get("schema_version") == 1 and receipt.get("mode") == "arithmetic")
    bound = (profile != _PROFILE_CANDIDATE and receipt.get("interface_profile") == profile and (linux or windows)
             and receipt.get("request_sha256") == receipt.get("worker_request_sha256") == digest
             and all(receipt.get(key) == request[key] for key in ("request_id", "capability_id", "capability_revision")))
    verdict = "NOT_RUN"
    if receipt.get("status") == "SUCCESS":
        try:
            check = _check_math if reviewed else verify
            verdict = "PASS" if bound and check(request, receipt.get("output")) else "FAIL"
        except (ContractError, KeyError, TypeError, ValueError):
            verdict = "FAIL"
    return {"request_sha256": digest, "byte_binding": "MATCH" if bound else "UNCONFIRMED",
            "mathematical": verdict, "execution_authenticity": "UNKNOWN"}


def _read(path, maximum):
    if path == "-":
        content = sys.stdin.buffer.read(maximum + 1)
    else:
        with Path(path).open("rb") as stream:
            content = stream.read(maximum + 1)
    require(0 < len(content) <= maximum, "Input exceeds the supported byte range")
    return content


def main():
    """Print one JSON response; exit 0 on success, 1 on no result, 2 on invalid input."""
    parser = argparse.ArgumentParser(prog="python -m asc.local")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("discover")
    fixture = sub.add_parser("fixture")
    fixture.add_argument("name")
    run = sub.add_parser("run")
    run.add_argument("request", nargs="?", default="-")
    audit = sub.add_parser("verify")
    audit.add_argument("request")
    audit.add_argument("receipt")
    for command in (run, audit):
        command.add_argument("--profile", choices=_PROFILES, default="supervised")
    args = parser.parse_args()
    exit_code = 0
    try:
        if args.command == "discover":
            result = discover()
        elif args.command == "fixture":
            sys.stdout.buffer.write(make_reviewed_request(args.name))
            return 0
        elif args.command == "run":
            result = execute(_read(args.request, MAX_REQUEST_BYTES), profile=args.profile)
            exit_code = int(result["status"] != "SUCCESS")
        else:
            require((args.request, args.receipt) != ("-", "-"), "Only one input may use standard input")
            payload = _read(args.request, MAX_REQUEST_BYTES)
            receipt = json.loads(_read(args.receipt, MAX_RESULT_BYTES), object_pairs_hook=unique_object)
            result = verify_result(payload, receipt, profile=args.profile)
            exit_code = int(result["mathematical"] != "PASS")
    except (ValueError, UnicodeError, OSError, RecursionError) as exc:
        result = {"status": "ERROR", "code": "INVALID_INPUT", "detail": str(exc) if isinstance(exc, ContractError)
                  else "Unreadable input or invalid JSON"}
        exit_code = 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
