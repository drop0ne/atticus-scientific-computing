# Sequential conditioning reference calculations

**ASC-WP-20261210-R42-A01** · Research registration for Manager review. The inputs are trusted, synthetic, dimensionless and identity-marginal. This appendix derives the mathematical references for two scalar observations. The joint calculation exists only as an independent check on these fixed research fixtures.

## Source and precision

The accepted source is `9b172a7b746fb6e2cc02eb4d0c25132b4ed6d6a1`, tree `bbc966ec09e027dcbb4906e20bf0b06216251ff9`. Relevant semantics are in [the v1 contract](../../docs/ELLIPTICAL_CONDITIONING_CONTRACT.md), [the R41 conditioning registration](../../docs/CONDITIONING_R41A_REGISTRATION.md) and [the bounded developer component](../../asc/elliptical.py). The R41 historical replay runtime and the A02 gate retain their original scope.

The [fixed generator](reference.py) imports only Python's standard library (argparse, fractions, itertools, json, math, pathlib, struct, typing). It loads no ASC module or runtime capture. Direct and sequential references use different algebra. They share exact rational primitives, input interpretation, the stated probability model and binary64 conversion. This establishes mathematical cross-checks with shared dependencies. No platform qualification follows from them.

From the checkout root, run `python -I -B research/r42_a01/reference.py --check` to recompute, compare the exact fixture bytes and leave the registration intact. With no flag, the script writes regenerated JSON to standard output. Its scope is fixed at the supplied dimensions, cases and observation values. It takes no external mathematical input. A domain mismatch, incorrect identity or altered fixture fails the check. This is an oracle for future qualification. Production execution is outside A01.

## Direct joint reference

Let $X$ remain and observe $Y=y, Z=z$. Start with location $m$ and symmetric strictly positive definite scatter

$$
S=\begin{pmatrix}s & c^T \\ c & B\end{pmatrix},
\quad B=\begin{pmatrix}a&h\\h&b\end{pmatrix},
\quad d=(y-m_Y,z-m_Z)^T.
$$

For $D=ab-h^2>0$ and $a>0$, solve $Bw=u$ by the two determinant ratios $w_1=(bu_1-hu_2)/D$ and $w_2=(au_2-hu_1)/D$. Use right-hand sides $d$ and $c$ to get $v$ and $w$. Then

$$
m_* = m_X+c^Tv,\qquad H=s-c^Tw>0,\qquad \delta=d^Tv\ge0.
$$

Completing the square in the original quadratic form gives $\delta+(x-m_*)^2/H$. The Gaussian exponential factors, leaving variance $H$. For Student degrees of freedom $\nu$, factor $1+\delta/\nu$ out of the kernel. The remaining power is $-(\nu+3)/2$, the one-dimensional Student exponent with $\nu_* = \nu + 2$. Its scale matrix is

$$
S_* = H\frac{\nu+\delta}{\nu+2}.
$$

The Gaussian uses $S_*=H$ with null degrees of freedom. Student covariance equals $\nu_* S_* /(\nu_*-2)$ only for $\nu_*>2$. Below or at that threshold the descriptor carries null covariance. Location is a parameter even where the mean is undefined.

## Independent scalar recursion and identity

Take $Y$ first. Define $d_1=y-m_Y$, $d_2=z-m_Z$, $p=S_{XY}$ and $q=S_{XZ}$. Write

$$
e=d_2-hd_1/a,\quad u=b-h^2/a,\quad
r=q-ph/a,\quad g=s-p^2/a.
$$

Here $u=D/a>0$. A second scalar elimination yields

$$
m_X+p d_1/a+r e/u=m_*,\quad
g-r^2/u=H,\quad d_1^2/a+e^2/u=\delta.
$$

Substituting $u=D/a$ in each expression gives the joint determinant ratios above. The same identities hold after swapping $Y,Z$ and their values. The generator evaluates each scalar Schur entry using a bordered minor and divides by the observed pivot.

For Student laws the first step multiplies the entire residual matrix by $k=(\nu+d_1^2/a)/(\nu+1)$. The second scalar gain uses $kr/(ku)$, so location is unchanged by that scale. Its innovation term is $e^2/(ku)$, and the final scatter is

$$
k H\frac{\nu+1+e^2/(ku)}{\nu+2}
=H\frac{\nu+d_1^2/a+e^2/u}{\nu+2}=S_*.
$$

This checks both the second Mahalanobis denominator and the two degree increments. Using the unscaled intermediate $u$ for the Student innovation or using covariance as scatter generally fails the identity. As an exact hand check, the two DYADIC fixtures have $m_*=3/4$, $H=11/16$, $\delta=2$. The Gaussian variance is $11/16$. The Student starts at 6 and ends at 8, with scatter $11/16$ and mathematical covariance $11/12$.

## Registered criteria

1. **Ideal mathematical equivalence.** Treat each input binary64 value as its exact dyadic rational. For each valid mathematical root the direct result and both exact scalar chains must agree as reduced rational laws after axis alignment. This also supplies the ideal target when a finite implementation must refuse. Mathematical equality never grants a missing operation or authorizes a larger dimension.
2. **Finite stored trajectory.** Compare the proposed per-step output with its own expected binary64 words. Use the rounded location and scatter of the first child as the second input. Each scalar step solves exactly on those entries, then rounds each required value once, nearest with ties to even. Check strict positive definiteness again for rounded scatter, raw Schur output and defined covariance. For v1 Student covariance, first round the multiplier $\nu/(\nu-2)$, then round its product with each **stored** scatter entry. Gaussian covariance equals stored scatter. The per-step Schur matrix is an indexed API observation. It is outside the named v1 descriptor. This bit criterion is a proposed finite-fixture output contract derived from the specified rounding operations. It creates no general error tolerance.
3. **Direct comparison.** Compute the exact signed deviations of the represented final location, scatter and defined covariance from the joint rational target. Require the fixture's exact fieldwise differences. This distinguishes an expected rounding trajectory from an unexplained error. A fieldwise mismatch, changed decision, missing refusal, altered coordinate association or missing step fails. Never average the paths or silently round inputs to decimal ideals.
4. **Historical replay.** Independently retain the six R41 CI gates and the [R41 reference replay contract](../../docs/R41_REFERENCE_REPLAY.md), including the original source bindings, input identities, exact statistical records, controls and accuracy evidence. Historical replay compares archived results under the fingerprinted runtime. The proposed scalar oracle addresses mathematical values and their finite representation. These checks do not grant general platform equivalence.

For G-ROUND and T-ROUND the two mathematically equal paths produce stored location words `3ff570a3d70a3d70` (YZ) and `3ff570a3d70a3d71` (ZY). T-ROUND also produces scatter words `3fe868db8bac710d` and `3fe868db8bac710c`. These are specific predicted values. The adjacent-word difference defines no allowance for any other value. A digest over the represented parameters can differ for these two paths. The DYADIC controls instead have identical represented terminal parameters despite their distinct histories.

## Reading the fixture register

[fixtures.json](fixtures.json) contains 14 roots and 48 named paths, comprising 42 successes and six explicit refusals. Each root supplies input axis names, location, scatter, degrees of freedom, derived covariance and observed values. Null df denotes Gaussian. An integer df denotes Student. Finite input and represented numeric fields use 16 lowercase hexadecimal digits encoding the big-endian IEEE 754 binary64 word. Exact direct fields and signed offsets are reduced rational strings, with denominator one omitted. The mathematical direct fields may exceed the API's representable or df domain.

For every `input_axis_orders` entry, permute the entire input by coordinate name, including both axes of each matrix. Apply the observations in the order named by `orders`, preserving the order of surviving coordinates. The stored steps are written once in XYZ root order. Reindex each expected child vector and both matrix axes by the current retained names before comparing. The expected step count is the number of successful transitions. A refusal identifies the next attempted coordinate and the mathematical cause. Refusal labels are categories for verification, independent of exception wording.

| Roots | Required behavior |
| --- | --- |
| G-DYADIC, T-DYADIC | Observe Y and Z in both orders. Equal final stored laws permit different ordered histories. |
| G-ROUND, T-ROUND | Nonzero centers, coupled observations, both correlation signs and all six axis permutations. Compare words per path and exact ideal identities. |
| G-MIXED, T-MIXED | Apply diagonal coordinate scaling $(2^{-500},2^{500},1)$ to the DYADIC inputs and to observations. Require the accordingly scaled location and scatter. |
| G-TINY, G-NEAR | Preserve the small-scale regression and a positive definite input with $\rho=1-2^{-53}$. The near-singular variance $2^{-52}-2^{-106}$ rounds to $2^{-52}$. |
| T-DF1, T-DF2, T-DF998 | Check 1→2→3, 2→3→4 and 998→999→1000. Enforce null covariance at df 1 or 2 and finite positive definite covariance thereafter. |
| T-DF999 | The first child at 1000 is valid. Refuse the next scalar call because a parent at 1000 cannot be conditioned. |
| G-UNDERFLOW | Conditioning on Y leaves X scatter $2^{-1074}-(2^{-537})^2/2=2^{-1075}$. It would round to zero. Refuse that step. |
| T-OVERFLOW | Observing $Y=2^{520}$ with identity scatter forces unrepresentable positive scatter. Refuse that step. |

For both range refusals Y is the first step of YZ and second step of ZY. A rejected step must yield no new accepted child or history. All calls operate on one surviving observed coordinate, with input dimension two or three, unique fixed ASCII coordinate identifiers and finite dimensionless entries. A generated one-dimensional child is terminal. For Student descriptors df is an integer from 1 to 1000, and each scalar call requires parent df at most 999. Singular, asymmetric, indefinite and nonfinite data lie outside the domain. Reused or unknown coordinate names, altered parent bindings and malformed histories require separate negative controls in the acceptance matrix. The generator builds only the fixed registered roots and outputs. It has no descriptor-writing, sampling, dispatch or provenance-verification role.
