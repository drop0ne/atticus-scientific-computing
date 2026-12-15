# Scientific review briefs · experimental ASC

These are estimates for scoping a review. No engagement, payment, solicitation or agreement is implied. A volunteer can examine one claim. A commissioned review would require separate authorization and written terms, including independence and disclosure. Compensation must never depend on a favorable conclusion.

Start with the [three reproducible examples](REVIEW_EXAMPLES.md). Use a clean, reviewed checkout and a separate calculation that does not import ASC to derive its targets. Record commit, tree, interpreter build, platform class, commands, units, input and output digests, elapsed time and all failed attempts. Identify assumptions and work that remains unverified. Omit credentials, machine addresses, private paths and external observations.

## Mathematics · exact arithmetic

Experience in rational linear algebra and elimination is appropriate. Can a witness certify a contradiction in the original, unscaled equations? Does the free direction span the full kernel?

- Volunteer, 2–4 hours. Derive the rank-one example by row reduction. Supply the independent derivation and a deliberately invalid witness.
- Commissioned scope, 12–20 hours. Review pivot and scaling invariants, mutation coverage and one arithmetic-bound case. Supply executable reference checks, minimized counterexamples and a short proof audit.
- Accept the review when rank and nullity, solution substitution and witness normalization are all addressed. Demonstrate rejection of a changed sign or give a reproducible defect.

## Statistics · conditional laws and regression

Experience with elliptical distributions and regression diagnostics is appropriate. When does covariance exist? Which response identities are lost by projecting onto the design?

- Volunteer, 3–5 hours. Derive the Student-t degrees and covariance, and both residual sums in the three-point example. Supply annotated calculations.
- Commissioned scope, 14–24 hours. Independently acquire and verify the two cited reference files under their terms. Recompute all moments and residuals with separate response identities. Audit the transformed response and supply a substitution test.
- Accept the review when it distinguishes scatter, covariance, fit and raw-response evidence, checks the transformed case and identifies any unresolved provenance gap. Do not submit raw observations.

## Numerical analysis · sensitivity and rounding

Experience in floating-point error analysis is appropriate. Which intermediate operation changes the stored covariance? Which algebraic transformations preserve the mathematical fit but alter sensitivity?

- Volunteer, 2–4 hours. Supply an independent rational derivation and both final binary64 words.
- Commissioned scope, 12–20 hours. Trace intermediate rounding and independently bound sensitivity before and after reversible scaling. Supply code, arithmetic assumptions and a case in which a small perturbation has a large effect.
- Accept the review when another developer can reproduce the first diverging word or the defect and separate conditioning of a problem from error in its implementation. No tolerance change follows.

## Correction standard

Use the [contribution procedure](../CONTRIBUTING.md). State the first unsupported claim, expected value, observed value, review method and confidence. Provide the smallest fixed failing case and a separate proposed patch. Preserve original receipts, tests, failures, source pins and definitions. Identify AI assistance. A maintainer reviews the new red and green runs and a separate reviewer checks the mathematics before changing an acceptance statement. Report sensitive defects through the repository security process. No project-wide certification follows from a completed brief.
