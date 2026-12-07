"""Bounded finite Boolean entailment and counterexample evidence fixtures.

No external proof checker, general theorem prover, expression evaluator,
or scientific worker is invoked. The implemented semantics are classical
two-valued propositional logic over a bounded, explicitly structured AST.
"""
import hashlib
import itertools
import json

from .contracts import fields, identifier, require
from .verification import common

MAX_VARIABLES = 8
MAX_PREMISES = 8
MAX_NODES = 128
MAX_DEPTH = 12
BINARY_OPS = ("and", "or", "implies", "iff", "xor")

def _compile(node, variables, budget, depth=1):
    """Validate and compile an allowlisted tree into inert tuples.

    Node and depth limits are checked before recursion. The shared node
    budget covers all premises and the conclusion, including repeated nodes.
    """
    require(depth <= MAX_DEPTH and budget[0] > 0, "Formalization budget exceeded")
    budget[0] -= 1
    require(type(node) is dict, "Expected structured Boolean node")
    op = node.get("op")
    require(type(op) is str, "Invalid Boolean operator")
    if op == "var":
        fields(node, {"op", "name"})
        identifier(node["name"], r"[A-Za-z][A-Za-z0-9_]{0,31}")
        variables.add(node["name"])
        require(len(variables) <= MAX_VARIABLES, "Too many Boolean variables")
        return (op, node["name"])
    if op == "const":
        fields(node, {"op", "value"})
        require(type(node["value"]) is bool, "Boolean constant required")
        return (op, node["value"])
    if op == "not":
        fields(node, {"op", "arg"})
        return (op, _compile(node["arg"], variables, budget, depth + 1))
    if op in BINARY_OPS:
        fields(node, {"op", "left", "right"})
        return (op, _compile(node["left"], variables, budget, depth + 1),
                _compile(node["right"], variables, budget, depth + 1))
    require(False, "Unsupported Boolean operator")

def _prepare(formalization):
    """Validate one finite proposition sequent and derive its variables."""
    fields(formalization, {"premises", "conclusion"})
    premises = formalization["premises"]
    require(type(premises) is list and len(premises) <= MAX_PREMISES, "Invalid premise count")
    variables, budget = set(), [MAX_NODES]
    compiled_premises = tuple(_compile(p, variables, budget) for p in premises)
    conclusion = _compile(formalization["conclusion"], variables, budget)
    # Only validated ASCII identifiers, Boolean values, fixed keys and
    # allowlisted operators reach this serialization.
    raw = json.dumps(formalization, sort_keys=True, ensure_ascii=True,
                     separators=(",", ":"), allow_nan=False).encode("ascii")
    return compiled_premises, conclusion, tuple(sorted(variables)), hashlib.sha256(raw).hexdigest()

def formalization_digest(formalization):
    """Hash the validated, canonical ASC Boolean AST representation."""
    return _prepare(formalization)[3]

def _evaluate(node, assignment):
    """Evaluate a compiled Boolean tree; never execute source text."""
    op = node[0]
    if op == "var":
        return assignment[node[1]]
    if op == "const":
        return node[1]
    if op == "not":
        return not _evaluate(node[1], assignment)
    a = _evaluate(node[1], assignment)
    b = _evaluate(node[2], assignment)
    if op == "and":
        return a and b
    if op == "or":
        return a or b
    if op == "implies":
        return (not a) or b
    if op == "iff":
        return a == b
    if op == "xor":
        return a != b
    raise AssertionError("Compiled operator invariant violated")

def validate_boolean_fixture(record):
    """Recompute bounded entailment and verify an optional counterexample.

    PASS means the premises are satisfiable and every satisfying Boolean
    assignment also satisfies the conclusion. FAIL means an assignment
    satisfying every premise and falsifying the conclusion exists.
    Inconsistent premises entail every conclusion vacuously in classical
    logic; ASC records UNKNOWN for the nonvacuous verification criterion.
    The function verifies only this exact formalization, not its translation
    from a manuscript, the authenticity of sources, or other theories.
    """
    common(record, {"criterion", "formalization", "formalization_sha256", "witness"},
           allowed_statuses=("PASS", "FAIL", "UNKNOWN"))
    require(record["criterion"] == "FINITE_BOOLEAN_ENTAILMENT", "Unsupported formal criterion")
    premises, conclusion, variables, digest = _prepare(record["formalization"])
    require(record["formalization_sha256"] == digest, "Formalization identity mismatch")
    witness = record["witness"]
    if witness is not None:
        fields(witness, variables)
        require(all(type(v) is bool for v in witness.values()), "Boolean witness values required")
        require(all(_evaluate(p, witness) for p in premises) and not _evaluate(conclusion, witness),
                "Witness does not satisfy premises and falsify conclusion")
    premise_models = 0
    counterexample_models = 0
    first_counterexample = None
    for values in itertools.product((False, True), repeat=len(variables)):
        assignment = dict(zip(variables, values))
        if all(_evaluate(p, assignment) for p in premises):
            premise_models += 1
            if not _evaluate(conclusion, assignment):
                counterexample_models += 1
                if first_counterexample is None:
                    first_counterexample = assignment
    if premise_models == 0:
        status, outcome = "UNKNOWN", "VACUOUS_ENTAILMENT"
    elif counterexample_models:
        status, outcome = "FAIL", "COUNTEREXAMPLE"
    else:
        status, outcome = "PASS", "NONVACUOUS_ENTAILMENT"
    require(record["status"] == status, "Declared formal outcome disagrees with exhaustive check")
    return {
        "record_scope": "SYNTHETIC_FIXTURE",
        "status": status, "formal_outcome": outcome,
        "formalization_sha256": digest,
        "variables": list(variables),
        "assignments_examined": 2 ** len(variables),
        "premise_models": premise_models,
        "counterexample_models": counterexample_models,
        "entails_in_classical_boolean_semantics": counterexample_models == 0,
        "premises_satisfiable": premise_models > 0,
        "counterexample": first_counterexample,
        "submitted_witness_verified": True if witness is not None else None,
        "source_authenticated": False,
        "external_checker_verified": False,
        "manuscript_claim_equivalence_verified": False,
    }
