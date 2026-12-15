# Does an exact solution identify a conditional distribution?

This optional research tool checks *part* of an existing statistical calculation after both processes have exited. Nothing imports it from ASC. It supplies no distribution, fallback, history append, restore token, service or production route.

## Try a counterexample

From the repository root, with the ASC developer Python:

```sh
python3.14 -I -B -S research/statistical_certificate/example.py
python3.14 -I -B -S research/statistical_certificate/test_certificate.py -v
```

The example uses only standard Python. Its two analytical cases share a factor binding but have different root hashes. These are predictions from exact arithmetic. No specialist or generic solver runs in the example.

Let a centered Student-t parent have five coordinates, three degrees of freedom and scatter diagonal `(1,1,r,1,1)`. Observe A at 4 and B at 0. The two equations have identity coefficient matrix and right sides `[(4,0),(0,0),(0,0),(0,0)]`, independent of r. The innovation distance squared is 16. The conditional law has five degrees of freedom. At C, the conditional scatter is 19r/5 and the variance is 19r/3.

For r = 1 the variance is easily represented. For r = 2^1022 the parent variance 3r and conditional scatter still fit in binary64. Both 19r/3 and the product of the separately rounded scatter and covariance factor exceed the finite rounding limit. This is a child covariance refusal. Any shortcut that authorizes a statistical result from the linear equations alone loses that distinction.

## Scope and trust

Version 1 is locked to the original 386 trusted direct requests in the shadow experiment. They have dimensionless Gaussian or Student-t parents with 3 or 4 coordinates and 2 observations, or 5 or 6 coordinates and 2 or 3 observations. The component has no X44 scope. A future population requires new enrollment and review. Its small public example and unit tests do not require any archived observations.

`observe(law, shadow, specialist, enrollment=entry, book=registry)` returns canonical ASCII JSON bytes or raises `Refusal`. `verify(receipt, ...)` recomputes the observation and requires exact bytes. It returns no authorization. Pass only independently authenticated, decoded and bounded historical records using the original wire and process checks. Neither function accepts file paths or parses arbitrary inputs. Do not use these routines as an untrusted input boundary.

* The pinned registry is a 386-entry integer ordinal map to pairs of SHA-256 hex strings. The first authenticates the reconstructed enrollment with original request hash, named parent, ordered observations, projection, ordered column hashes, independent target and expected stage, both original sources and distinct launch identities. The second binds `["ASC-E-EXIT-1", approval, shadow, specialist]` after completion, including output, process, guard, cleanup and timing evidence. The registry is a retrospective audit of previously approved runs. It gives no fresh execution authority.
* Hashes use ASCII JSON with sorted keys, compact separators and finite values. The outer request and schedule preserve signed input words even when exact arithmetic projects them to zero. The pinned registry, supplied by a separate reader from the frozen inputs and observations, prevents a replacement receipt from enrolling itself. Authenticating the tool and historical enrollment remains an external responsibility.
* The observer checks the signed request and observed coordinates, reconstructs the exact dyadics, tests positive definiteness, derives every solution column with small determinants and tests the original equations. It reconstructs row scaling and pivot records from bordered minors and compares the scaled proof binding, rank, signed full minor, work envelope and original unscaled answers. An exclusion records zero generic columns. Diagnostic mathematics never turns an exclusion into generic eligibility.
* The statistical check uses the Schur complement, location shift and Student-t scale on the direct path. It separately evaluates rounded representations and stored covariance. Every numerical predicate uses exact rational comparison or exact binary64 words. A statistical refusal carries no terminal or history. Existing authorization, isolation, historical replay, sequential and detached restoration predicates remain independent.
* Matrix size is fixed. For parent size n and observed size q the positive-pivot check is cubic in n, the permutation determinants grow factorially in q and q is at most 3. Fixed finite inputs, bounded frames and authenticated book size are essential. All state is per call.

## What the retained cohort demonstrates

Of 386 projections, 297 yielded 926 individually checked linear columns. Statistical refusal was still required in 48. A further 89 projections exceeded the generic coefficient envelope, of which 63 had valid specialist results. The two routes have different admissibility conditions.

For 352 directed substitutions sharing linear inputs, compare the stored fields after sorting axes by name. Reorder the location vector and both axes of every matrix, including covariance. Preserve observation order and placement in the signed historical record. The correction to the earlier total of 116 unequal stored records is:

* 96 still differ numerically after alignment.
* 12 change coordinate placement alone.
* 8 more become equal after the corresponding vector and matrix permutations.

Another 88 have identical stored output and different provenance, and 148 are pairs of refusals. All remain invalid substitutions. No route may inherit another launch's authority.

The independent arithmetic check shares Python, archive inputs and mathematical definitions with the review process. It does not establish independent hardware execution or external human certification.
