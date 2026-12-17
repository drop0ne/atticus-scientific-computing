# First independent scientific review

ASC is experimental scientific software. A small review can test a mathematical claim without installing a numerical stack, collecting data or operating a service. Begin with one calculation. Decide what would disprove it before looking at the program output.

## A five-minute example

Fit a line with an intercept at x = −1, 0, 1. Use observations (1,2,3) for the first fit and (2,0,4) for the second. Each response sums to 6 and has inner product 2 with x. Because the design columns are orthogonal, the intercept is 6/3 and the slope is 2/2. The fitted values in both cases are (1,2,3). The residuals are (0,0,0) and (1,−2,1). Their squared lengths are 0 and 6. Reversing all residual signs gives a third response (0,4,2) with the same fit and squared error as the second. Which stored observation proves which experiment ran?

For an independent control compute the sums by hand or in a separate program before using ASC. Record the exact ordered inputs and expected residuals separately. On a clean, reviewed Linux checkout, with standard CPython 3.14.10 and no network or credentials, follow [the three demonstrations](REVIEW_EXAMPLES.md). The shortest check from the repository root is

```sh
git status --porcelain
git rev-parse HEAD HEAD^{tree}
python -B tools/check_runtime.py
python -I -B -S tools/run_review_examples.py
```

Stop on a dirty checkout, wrong source, failed runtime check or unexplained output. Preserve attempted commands and outputs. Check the regression field against the hand calculation. Confirm a swapped response cannot use the original ordered evidence. Treat these as synthetic demonstrations. No benchmark authority follows.

## Choose a claim

- Mathematics requires rational linear algebra. Check the rank, free directions and original-equation contradiction witness. Allow 2–4 volunteer hours or 12–20 hours for a commissioned audit.
- Numerical analysis requires binary64 error analysis. Locate the first differing rounded intermediate, report exact words, and check the independently rounded target. Allow 2–4 volunteer hours or 12–20 hours for a commissioned audit.
- Statistics requires conditional distributions and regression. Reconstruct covariance from scatter with the correct degrees of freedom and test a same-slot response substitution. Allow 3–5 volunteer hours or 14–24 hours for a commissioned audit.

[Review briefs](REVIEW_BRIEFS.md) give detailed scopes, numerical-analysis estimates and acceptance criteria. No engagement or compensation is implied. Record relevant relationships and payment independently of the result. Distinguish use in independent work, a one-off review and a contributed change.

## Record a correction

A useful review identifies the claim, source commit and tree, environment class, method, derivation, expected and observed results, failed attempts and remaining gaps. Accept a negative finding with a reproducible counterexample. Reject a circular reference, missing provenance or a conclusion based solely on passing tests. Keep incomplete work explicitly open.

Recheck a disagreement by hand, isolate the smallest counterexample and have a second reviewer reproduce it from the original inputs. Retain the first result, log each correction, add a failing regression before the fix and repeat both controls. Do not weaken a tolerance to obtain agreement.

Follow [CONTRIBUTING](../CONTRIBUTING.md) for any separately authorized proposal. Preserve [Apache 2.0](../LICENSE), [notices](../NOTICE), authorship, source revisions and compatible third-party obligations. Use synthetic examples or authorized materials only. Omit raw observations, private paths, identifiers and credentials. Public review conveys no write, merge or release authority.

## Review the integrated candidate

Use a separately approved source revision. Run the state validator in the reviewed checkout and check the [numbered map](DOCUMENTATION_INDEX.md) independently. In the [Linux laboratory](INDEPENDENT_LAB.md), reconcile 810 names, 806 offline selections and four deferred network controls. Ask for actual outcomes, including every skip. Keep the [Hyper-V procedure](HYPERV_R46.md) bound to its own registered producer.

For a manufactured rod, a midpoint sensor and an integral can both miss a sign reversal in a second sine mode. Compare temperatures at one quarter and three quarters after removing the moving affine boundary contribution. Check early and late times, then vary grid spacing and time step separately. A smaller combined error may result from cancellation. This is a synthetic review exercise only.

## Check visibility and experimental identity

Open the rendered guide and find the Current source map heading. Confirm one table with 16 visible rows and 194 source links. Compare the order and destinations with the machine inventory. Keep the 163 supplementary objects in the verification inventory. A text search alone can return links inside comments or code.

Distinguish the approved draft from main at 7520887, which lacks six registrations. For a transient rod calculation, record the initial field and sensor response as well as the boundary history. Independently compare partial heat integrals and interior temperatures before inferring full-field agreement. Keep fresh solver runs separate from exact replay of a recorded event.
