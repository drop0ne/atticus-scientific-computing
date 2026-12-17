# R46 integration review · December 17, 2026

The accepted scientific baseline is [R45](R45_ACCEPTANCE.md). Its exact factorization and X44 admissions cover separate registered developer experiments. The R46-A01 scientific results are accepted with findings for those developer experiments only. The Manager withheld integrated acceptance on main at 7520887. See [the active machine record](../state/r46_integration.json).

Git history shows four merges, [52](https://github.com/drop0ne/atticus-scientific-computing/pull/52), [53](https://github.com/drop0ne/atticus-scientific-computing/pull/53), [54](https://github.com/drop0ne/atticus-scientific-computing/pull/54) and [55](https://github.com/drop0ne/atticus-scientific-computing/pull/55). The source for this correction is [7520887](https://github.com/drop0ne/atticus-scientific-computing/commit/7520887b4879961bb9b1e790399ef75fa63fd531). The A01 scope covered draft preparation. Separate authorization for the four earlier merges remains unknown. No additional merge is authorized here.

The Manager accepted [A02 candidate evidence](https://github.com/drop0ne/atticus-scientific-computing/commit/8d689cbf90a11978a7a3d35c3815ab2673e46eb0) with findings. REV-R46-001 is resolved within its reviewed inventory and REV-R46-003 within the frozen population only. The subsequent [A03 candidate](https://github.com/drop0ne/atticus-scientific-computing/commit/f849d4428f37b332059e7ecadacdc8066f999720) passed Manager review with findings. REV-R46-002 is resolved at that revision. The previous Manager checkpoint now identifies ASC-MGR-R46-A03 revision 2. The former A01 pointer predated both decisions.

## Laboratory registration · REV-R46-001

The earlier laboratory branch discovered 783 identities. Integration added six review-example cases. Subtracting only the earlier additions gave an unregistered remainder. Reproducing the rejection on integrated main explained why ordinary CI could pass while the offline profile refused to start the suite.

The runner retains the original remainder and explicitly names each addition. The [discovery regression](../tests/test_lab_inventory.py) independently checks both historical and corrected offline sets. The five A02 tests cover actual discovery, exact membership, schedule and execution coverage, source/runtime agreement and active record consistency.

| Inventory | Discovered | Offline | Separately governed |
|---|---:|---:|---:|
| Laboratory head | 783 | 779 | 4 |
| Integrated identities with six preview cases accounted for | 789 | 785 | 4 |
| A02 reviewed | 794 | 790 | 4 |
| A03 reviewed | 804 | 800 | 4 |
| A04 candidate | 810 | 806 | 4 |

The integrated row is an inventory calculation. Subtracting 32 enrolled additions from 789 leaves 757 against a required 751. The six examples explain this mismatch. That revision refused offline qualification. A schedule is neither an execution receipt nor a boot witness. Review every skip. Never let discovery regenerate its own allowlist. Keep [boot provenance](INDEPENDENT_LAB.md) and [routed-peer preparation](HYPERV_R46.md) separate.

## Continuity · REV-R46-002

Active checkpoint, laboratory findings, S2, the supplementary statistical roadmap and the task queue must agree before resumption. ASC-WP-005A remains the broad foundation lane. The active review is ASC-WP-20261217-R46-A04. The previous R44 records remain historical evidence. The public documentation stays at ASC-DOC-20261214-010. The unpublished 011 summary lost technical content. Edition 012 is a reconstruction for review. Reconcile all changed paths against the actual authorized publication revision before any later publication.

The A02 reading guide listed only 171 of 191 required section links. The [corrected guide](DOCUMENTATION_INDEX.md) restores all 20 and includes three links for the index validator and regression tests. Its 194 ordered mappings and 163 supplementary sources are pinned separately from publication. The [validator](../tools/validate_index.py) checks exact link text, location, order and path safety. A source anywhere else in the guide cannot replace a required section link.

A04 adds six visibility controls. The supported guide has one top-level table immediately after a reviewed introduction. Preserve its heading, position, column separators and empty lines. Wrapping the table in a comment, HTML container or fence hides the links while preserving the literal rows. A change to the introduction requires a fresh rendered review before updating its digest. The independent check uses GitHub-flavored Markdown to compare actual row text and link destinations.

## Statistical identity · REV-R46-003

A missing successful record does not establish a refusal. The [offline classifier](../research/statistical_certificate/explicit_outcomes.py) requires every explicit outcome before classifying any directed comparisons. Its fixed book covers 386 records, 297 eligible and 89 excluded. Eligibility is distinct from a statistical decision. A valid certificate for a projected system cannot authorize substitution of a response vector, law or launch. Historical readers and frozen results remain unchanged.

## Remaining gates

The readiness cause remains unknown and the deadline is 3,000 ms. The prior diagnostic budget is exhausted. R43 rounding sensitivity and R45 short process-clock attribution remain open. Composite identities apply prospectively only within the reviewed laboratory. Preserve earlier ambiguity. All nine holds in the machine record apply. Independent human scientific review is outstanding.
