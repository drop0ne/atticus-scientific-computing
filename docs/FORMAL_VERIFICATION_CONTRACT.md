# Formal proof and counterexample evidence — v0.1

[asc/formal.py](../asc/formal.py) implements ASC-CHECK-BOOLEAN-001, a bounded exhaustive classical propositional logic checker for explicitly synthetic fixtures. Unlike an unverified proof receipt, this check actually recomputes the finite truth table. It is not a general theorem prover or an external Lean/Z3 integration. Production capabilities remain disabled.

## Formalization and criterion

A record supplies a structured object containing `premises` (a list of formulas) and `conclusion` (one formula). The AST uses only var, const, not, and, or, implies, iff and xor nodes. Each node has exact fields: var has name, const has Boolean value, not has arg, and binary operators have left and right. No expression strings, eval, quantifiers, numeric terms or executable content are accepted. Limits are eight distinct variables, eight premises, 128 total AST nodes and depth 12. Enumeration is at most 256 assignments, including one assignment for a constant-only formula.

The formalization digest is SHA-256 of ASCII JSON with lexicographically sorted object keys, compact separators, and the validated restricted AST. Premise order remains significant to identity, even though order does not change the logical consequence. The checker derives the variable set and evaluates every assignment. In the following table a premise model satisfies all premises.

| Scientific record status | Formal outcome | Meaning |
|---|---|---|
| PASS | NONVACUOUS_ENTAILMENT | At least one premise model; every premise model satisfies the conclusion. |
| FAIL | COUNTEREXAMPLE | At least one premise model falsifies the conclusion. |
| UNKNOWN | VACUOUS_ENTAILMENT | No premise model; classical entailment holds vacuously, but ASC does not count this as a nonvacuous pass. |

A supplied witness must contain exactly all derived variables, each with a Boolean value, satisfy every premise, and falsify the conclusion. Invalid witnesses are rejected rather than treated as evidence that the claim is true. For a failing claim, the result independently returns the first counterexample in deterministic sorted-variable, false-before-true order. A record may omit a witness by providing null. A status that disagrees with the recomputed outcome is rejected.

For example, from p and (p implies q), q follows in every premise model. The converse pattern, (p implies q) and q therefore p, has the counterexample p=false, q=true. Contradictory premises p and not p produce vacuous entailment, not a nonvacuous pass. Only formal premises constrain truth-table evaluation; prose assumptions are recorded context, not additional enforced axioms.

## Evidence and limits

The fixture requires the existing check identity/revision, scope, target, regime, assumptions, reference/evidence identities, method and limitations, plus the formalization digest and optional witness. The output retains separate satisfiability, entailment and counterexample counts. This is a complete finite decision procedure for its bounded propositional fragment, not verification of the translation from an informal theorem, axioms beyond this fragment, a scientific theory or an evidence source. No external checker run or manuscript correspondence is inferred. References and evidence hashes are structural declarations; no source bytes are retrieved or authenticated.

## Future external proof receipt (design, not implemented)

A general theorem or solver result must bind an immutable formal statement and explicit assumptions/axiom policy to the actual checker/toolchain and dependency revisions, proof or model artifact digest, invocation and verified execution evidence, checker outcome and limitations. An UNSAT result is not automatically a theorem proof; document the negation/reduction, soundness assumptions and whether an independently checked certificate exists. A model is a counterexample only after checking the applicable premises and the falsified conclusion. Preserve UNKNOWN, timeout, missing certificates, inconsistent assumptions and unsupported theories separately. For Lean, record imported axioms, unresolved obligations and proof-kernel/toolchain evidence; for Z3, record the theory, encoding and actual result/certificate/model checks. Do not infer proof authenticity from a digest format, an AI statement or successful transport. External checker approval, execution isolation and formalization correspondence remain separate gates.

Run `python -m unittest discover -s tests -v` and `python tools/validate_state.py`. Fixtures include entailment, counterexamples, vacuous entailment, every supported binary connective, exact assignment limits, malformed trees, false claims and digest binding. Both existing CI workflows remain mandatory. No dependency or callable capability is promoted.
