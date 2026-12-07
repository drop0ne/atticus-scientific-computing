# Language-neutral backend and execution contract — v0.1 proposal

Status: **PROPOSED**. ASC uses whichever programming language is most suitable for the scientific problem. CPython 3.14.10 is the provisional, CI-verified foundation/orchestration environment; it is not a restriction on specialist toolchains. All 23 existing upstream candidates are assigned to proposed evaluation profiles in `state/backend_profiles.json`. A grouping is not a dependency lock, compatibility claim, runtime configuration, executable adapter, or approval.

## ADR-005 — Best-fit languages and separate profiles

Use Python for orchestration and mature scientific adapters; Julia for nonlinear dynamics, basin analysis and differential equations; Lean for formal proofs. Reuse C/C++, Fortran and other native scientific kernels where justified. Rust and accelerator languages may be selected when measurable benefits justify the cost. Avoid unnecessary language rewrites and GPU work before benchmarking. New languages need the same evidence as existing languages. The choice of language is not a grant of authority.

Profiles are independently resolved, version-pinned and tested. A shared Python version is preferred where the selected Python packages support it; specialist native packages may need separate processes/environments and platform-specific constraints. Do not silently downgrade the main runtime or infer that a subprocess boundary resolves licensing or security. An approved profile must identify its toolchain, operating systems, architectures, lock/artifact hashes, license obligations, resource constraints and conformance/benchmark evidence. Candidate-only profiles must not execute.

## Provider-neutral interface

The public client API should discover registered capabilities by stable IDs and revisions, not by language, command name or model provider. A Python SDK or CLI is a client, not the wire contract; later MCP or other transports should delegate to the same contract. Prefer bounded, versioned JSON messages at process/service boundaries. Native calls through reviewed bindings may be selected when evidence supports them, but preserve the same semantic input/output contract. Use machine-readable function descriptors for argument shapes, units, domains, assumptions, precision, error behavior, reference and verification IDs, examples, backend ID and trust status. Inputs are structured data; never treat a request as executable source code or arbitrary shell command.

### Draft request envelope

```json
{
  "schema_version": "0.1",
  "request_id": "synthetic-demo-001",
  "capability_id": "example.exact_add",
  "capability_revision": "1",
  "arguments": {
    "a": {"type": "integer", "value": "2"},
    "b": {"type": "integer", "value": "3"}
  },
  "precision": {"mode": "exact"},
  "assumptions": ["integer arithmetic"],
  "limits": {"wall_time_ms": 1000, "memory_bytes": 67108864}
}
```

The example is synthetic and deliberately unregistered, not a callable function. Numeric semantics must not depend on accidental JSON binary-float coercion: carry exact integers, rationals and decimal values with typed string encodings; approximate values require explicit precision and rounding semantics. Array/tensor shape, complex values, units, missing/non-finite values and symbolic AST representations require defined per-capability schemas. Reject unknown or incompatible schema revisions and undeclared arguments. Backend selection comes from an approved registry and trusted operator policy, not a client-supplied executable, path or command. Limits are requests bounded by enforced policy; they are not claims of sandboxing.

### Draft result envelope

```json
{
  "schema_version": "0.1",
  "request_id": "synthetic-demo-001",
  "execution_status": "UNAVAILABLE",
  "capability_id": "example.exact_add",
  "capability_revision": "1",
  "output": null,
  "error": {"code": "CAPABILITY_NOT_REGISTERED", "message": "No approved capability"},
  "checks": {
    "mathematical": "NOT_RUN",
    "numerical": "NOT_RUN",
    "physical": "NOT_RUN",
    "empirical": "NOT_RUN"
  },
  "evidence": [],
  "limitations": ["Synthetic example; no solver was executed"]
}
```

Proposed execution statuses: SUCCESS, INVALID_REQUEST, UNAVAILABLE, DENIED, TIMEOUT, RESOURCE_LIMIT, BACKEND_ERROR, INTERNAL_ERROR. Execution success does not establish scientific validity. Keep individual verification statuses PASS, FAIL, UNKNOWN, NOT_APPLICABLE and NOT_RUN. A successful result needs exact input identity, method/algorithm, backend/toolchain and dependency revisions, reproducibility metadata (seed, precision, applicable platform, reference editions), actual checks and limitations. Failed or incomplete executions must be explicit; never convert UNKNOWN or NOT_RUN into PASS. Scientific evidence must remain distinct from runtime metadata. No publication or external side effect is authorized by a result.

## Acceptance sequence

1. Confirm capability semantics, requirements and input/output schemas.
2. Select the smallest suitable candidate release/profile; verify runtime, full dependency graph, licenses and provenance.
3. Implement a bounded adapter and common conformance fixtures; independently derived expected outputs and negative cases.
4. Execute tests on every claimed platform, including failure/timeout and invalid-input behavior; measure resource use.
5. Require documented approval and actual test evidence before capability registration; keep unavailable capabilities absent from dispatch.
6. Version the contract and keep backward-compatibility/migration tests when adding languages or transports.

This PR specifies the contract and validates profile metadata only. No JSON transport parser, scheduler, sandbox, native bindings, scientific solver or dependency is implemented or approved. Subsequent implementation must specify serialization rigor and hard execution boundaries before accepting untrusted inputs. See [scientific verification](SCIENTIFIC_VERIFICATION.md) and [dependency acceptance](DEPENDENCY_ACCEPTANCE.md).

## Synthetic success and resource policy extension
See [RESULT_RESOURCE_CONTRACT.md](RESULT_RESOURCE_CONTRACT.md). The success-record fixture contract binds exact request bytes, typed output, backend identity, separate scientific checks and planned resources. It cannot certify execution or accept production success. The local policy computes ceilings without granting permission; actual OS-level containment, memory/output limits, network/filesystem restrictions and platform acceptance are required before dispatch.
