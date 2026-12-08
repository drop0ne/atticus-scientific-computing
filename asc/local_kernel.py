"""Version 1 developer-local mathematical capabilities and exact input contracts."""
from .contracts import ContractError, _decode_envelope, fields, require, validate_exact
from .dev_arithmetic import _compute_validated
from .dev_definite_integral import integrate_definite, verify_definite_integral
from .dev_matrix import compute_matrix, verify_matrix
from .dev_polynomial import compute_polynomial, verify_polynomial


VERSION = "ASC-LOCAL-1"
# Each entry specifies its ordered argument types and output type.
SIGNATURES = {
    "math.rational.add": (("scalar", "scalar"), "rational"),
    "math.rational.multiply": (("scalar", "scalar"), "rational"),
    "math.rational.divide": (("scalar", "scalar"), "rational"),
    "math.integer.gcd": (("integer", "integer"), "integer"),
    "math.polynomial.add": (("polynomial", "polynomial"), "polynomial"),
    "math.polynomial.subtract": (("polynomial", "polynomial"), "polynomial"),
    "math.polynomial.multiply": (("polynomial", "polynomial"), "polynomial"),
    "math.polynomial.evaluate": (("polynomial", "scalar"), "rational"),
    "math.polynomial.differentiate": (("polynomial",), "polynomial"),
    "math.polynomial.integrate": (("polynomial",), "polynomial"),
    "math.polynomial.integrate_definite": (("polynomial", "scalar", "scalar"), "rational"),
    "math.matrix.add": (("matrix", "matrix"), "matrix"),
    "math.matrix.subtract": (("matrix", "matrix"), "matrix"),
    "math.matrix.multiply": (("matrix", "matrix"), "matrix"),
    "math.matrix.transpose": (("matrix",), "matrix"),
    "math.matrix.determinant": (("matrix",), "rational"),
    "math.matrix.rank": (("matrix",), "integer"),
    "math.matrix.inverse": (("matrix",), "matrix"),
    "math.matrix.solve": (("matrix", "matrix"), "matrix"),
    "math.matrix.solve_general": (("matrix", "matrix"), "linear_solution"),
}


ADDITIONAL_REVISIONS = {"math.matrix.solve_general": ["2"]}


def argument_names(capability):
    """Return the closed wire keys in signature order."""
    if capability == "math.polynomial.integrate_definite":
        return ("a", "lower", "upper")
    return ("a", "b")[:len(SIGNATURES[capability][0])]


def validate_local_acceptance(record):
    """Bind the versioned local-only registry to the exact reviewed operations."""
    require(record.get("decision") == "TRUSTED_LOCAL_DEVELOPER_ONLY"
            and record.get("interface") == VERSION
            and record.get("supervised_platforms") == ["linux_x86_64"]
            and record.get("capability_revisions") == dict.fromkeys(SIGNATURES, "1")
            and record.get("additional_capability_revisions") == ADDITIONAL_REVISIONS
            and all(record.get(k) is False for k in ("production_enabled", "public_dispatch", "untrusted_execution")),
            "Local acceptance record disagrees with the implementation")


def _argument(value):
    require(type(value) is dict, "Expected typed argument")
    kind = value.get("type")
    if kind == "matrix":
        fields(value, {"type", "rows", "columns", "values"})
        m, n = value["rows"], value["columns"]
        require(all(type(d) is int and 1 <= d <= 4 for d in (m, n)), "Matrix dimension outside 1..4")
        require(type(value["values"]) is list and len(value["values"]) == m, "Invalid matrix rows")
        for row in value["values"]:
            require(type(row) is list and len(row) == n, "Invalid matrix columns")
            for scalar in row:
                validate_exact(scalar)
    elif kind == "polynomial":
        fields(value, {"type", "coefficients"})
        coeffs = value["coefficients"]
        require(type(coeffs) is list and 1 <= len(coeffs) <= 33, "Invalid polynomial degree")
        for scalar in coeffs:
            validate_exact(scalar)
        require(len(coeffs) == 1 or coeffs[-1].get("value", coeffs[-1].get("numerator")) != "0",
                "Trailing zero coefficient")
    else:
        validate_exact(value)


def decode_local(payload):
    """Validate exact request bytes and the operation's argument signature."""
    request = _decode_envelope(payload, VERSION, _argument)
    require(request["assumptions"] == [], "Local exact operations require empty assumptions")
    capability = request["capability_id"]
    if capability not in SIGNATURES:
        raise ContractError("Capability unavailable in this local interface")
    revision = request["capability_revision"]
    require(revision == "1" or revision in ADDITIONAL_REVISIONS.get(capability, ()), "Unsupported capability revision")
    signature, _ = SIGNATURES[capability]
    args = request["arguments"]
    names = argument_names(capability)
    fields(args, names)
    for key, kind in zip(names, signature):
        actual = args[key]["type"]
        require(actual == kind or (kind == "scalar" and actual in ("integer", "rational")),
                "Wrong argument type for " + key)
    if capability == "math.matrix.solve_general":
        require(args["b"]["rows"] == args["a"]["rows"] and args["b"]["columns"] == 1,
                "General solve requires one right-hand-side column with one entry per equation")
    return request


def compute(request):
    """Dispatch only a previously validated local request in the supervised child."""
    _, family, operation = request["capability_id"].split(".")
    args = request["arguments"]
    if family == "polynomial":
        if operation == "integrate_definite":
            return integrate_definite(args["a"], args["lower"], args["upper"])
        return compute_polynomial(operation, args["a"], args.get("b"))
    if family == "matrix":
        return compute_matrix(operation, args["a"], args.get("b"), revision=request["capability_revision"])
    return _compute_validated(request)


def verify(request, output):
    """Independently check one exact result with the selected family's reference method."""
    _, family, operation = request["capability_id"].split(".")
    args = request["arguments"]
    if family == "polynomial":
        if operation == "integrate_definite":
            return verify_definite_integral(args["a"], args["lower"], args["upper"], output)
        return verify_polynomial(operation, args["a"], args.get("b"), output)
    if family == "matrix":
        return verify_matrix(operation, args["a"], args.get("b"), output, revision=request["capability_revision"])
    from .dev_worker import _check_math
    return _check_math(request, output)
