# Human and machine operations — foundation

Human: clone the public repository and follow README, AGENTS and RESUME. Run metadata validation and tests in an isolated checkout. Read CI and actual branch state before work. Developers can run the fixed, exact [arithmetic examples](DEVELOPER_ARITHMETIC.md) from the checkout.

AI: inspect state/capabilities.json before proposing code; use stable identifiers rather than inferred function names. Read only relevant metadata; follow the actual provider's execution capabilities and operator authorization. If a capability is absent, report unavailable; do not invent a result. Future SDK/CLI/MCP interfaces will return structured results with evidence. No automatic execution of imported code.

Developer: use small PRs, typed interfaces, docstrings covering purpose, inputs, outputs, units, domain, assumptions, exceptions and examples; add reference and test IDs. Generate function docs from metadata when callable registry exists. Keep tests deterministic where possible, include negative tests and independent checks. Update state, logs and documentation; never publish private evidence or identifiers. Read actual CI evidence. External synchronization requires scoped consent, verified target, revision linkage and readback; no credentials in code or CI.

Runtime: use the pinned `.python-version` and run `python tools/check_runtime.py` before foundation testing. The runtime record is a provisional target, not proof of a resolved scientific stack. Scientific dependencies are not yet installed or approved.

Specialist language backends are independently selected and pinned. Read the proposed backend contract and profile registry; currently no profile may execute scientific requests. Python foundation CI does not validate Julia, Lean or native toolchains.
