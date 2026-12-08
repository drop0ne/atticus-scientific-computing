"""Validate the reviewed developer scope. This record cannot dispatch work."""
from .contracts import fields, require
from .registry import validate_catalog
from .resources import REQUIRED_CONTROLS


_OPERATIONS = {
    "math.integer.gcd": "1",
    "math.rational.add": "1",
    "math.rational.divide": "1",
    "math.rational.multiply": "1",
}
_PLATFORMS = {
    "linux_x86_64": {"direct": "TRUSTED_ONLY", "worker": "REQUIRES_ALL_CONTROLS"},
    "windows_x64": {"direct": "TRUSTED_ONLY", "worker": "UNAVAILABLE"},
    "other": {"direct": "UNVERIFIED", "worker": "UNAVAILABLE"},
}
_EVIDENCE = {
    "direct_entry_point": "asc.dev_arithmetic.compute_trusted",
    "worker_entry_point": "asc.dev_worker.run_trusted",
    "direct_tested_head": "45e143f51b0f816599a3ea9148715c486b5b4440",
    "direct_foundation_run": "47964212812",
    "direct_foundation_jobs": {"linux_x86_64": "147133939362", "windows_x64": "147133938978"},
    "examples_command": "python tools/run_arithmetic_examples.py",
    "arithmetic_tests": "python -m unittest discover -s tests -p test_dev_arithmetic.py -v",
    "worker_tests": "python -m unittest discover -s tests -p test_dev_worker.py -v",
    "worker_ci_gate": "Both exact-head foundation jobs; Linux runs enforcement probes, Windows verifies refusal",
}
_PROMOTION_GATES = [
    "independent_per_capability_verification",
    "platform_and_resource_acceptance_for_intended_inputs",
    "approved_backend_and_artifact_provenance",
    "maintainer_scope_decision_and_reviewed_registry_revision",
]


def validate_developer_acceptance(record, proposals):
    """Return the count of reviewed developer operations or raise ContractError.

    Check the fixed scope and evidence identities and reconcile each operation
    with its proposed argument and result contract. Validation grants no
    permission and performs neither a scientific check nor an OS-control test.
    """
    fields(record, {
        "schema_version", "id", "revision", "decision", "public_execution",
        "untrusted_execution", "production_enabled", "runtime", "backend", "operations",
        "platforms", "required_worker_controls", "evidence", "production_promotion_requires",
    })
    require(type(record["schema_version"]) is int and record["schema_version"] == 1
            and record["id"] == "ASC-DEV-EXACT-001" and record["revision"] == "1",
            "Unreviewed developer acceptance revision")
    require(record["decision"] == "TRUSTED_SYNTHETIC_DEVELOPMENT_ONLY"
            and all(record[k] is False for k in ("public_execution", "untrusted_execution", "production_enabled")),
            "Only trusted synthetic development is reviewed")
    require(record["runtime"] == "CPython 3.14.10 x64 standard GIL"
            and record["backend"] == "Python standard library: fractions.Fraction and math.gcd",
            "Unreviewed arithmetic backend or runtime")
    require(record["operations"] == _OPERATIONS, "Unreviewed operation or revision")
    require(record["platforms"] == _PLATFORMS, "Unreviewed developer platform scope")
    require(record["required_worker_controls"] == list(REQUIRED_CONTROLS), "Worker controls changed")
    require(record["evidence"] == _EVIDENCE, "Developer evidence differs from reviewed record")
    require(record["production_promotion_requires"] == _PROMOTION_GATES, "Production promotion gates changed")

    validate_catalog(proposals)
    descriptors = {(p["capability_id"], p["revision"]): p for p in proposals["proposals"]}
    for capability, revision in _OPERATIONS.items():
        item = descriptors.get((capability, revision))
        require(item is not None, "Missing reviewed descriptor")
        integer_only = capability == "math.integer.gcd"
        types = {"integer"} if integer_only else {"integer", "rational"}
        require(item["output_type"] == ("integer" if integer_only else "rational")
                and item["domain"] == "exact_arithmetic", "Reviewed result or domain changed")
        fields(item["arguments"], {"a", "b"})
        for name, spec in item["arguments"].items():
            nonzero = capability == "math.rational.divide" and name == "b"
            require(set(spec["types"]) == types and spec["nonzero"] is nonzero,
                    "Reviewed arithmetic operand contract changed")
    return len(_OPERATIONS)
