# Post-quarantine evidence review

## Task

An analyst provides an alert digest, a recorded action, a designated process observation and collection status. Report the identity relationship, event order, coverage, containment uncertainty and a justified next check. Attribute each claim to the exact record that supports it. Evaluate decisions only within the assigned case.

## Worked case

All records are synthetic. The short names H1 and H2 refer to different, well-formed example digests.

| Record | Content | Evidentiary value |
|---|---|---|
| Alert 9 | Digest H1 on the assigned asset | Reference binary |
| Response 4 | Analyst reports quarantine success at 10:04:12 UTC | Reported action and result time |
| Process 7 | Creation at 10:05:00 UTC on aligned clock | Start time and, when present, digest |
| Coverage 2 | Requested window covered for the selected source | Collection scope only |

The [executable illustration](../examples/identity.py) varies Process 7. A matching digest supports a matching binary and a check of the actual action target. H2 contradicts this particular match. An absent digest leaves identity unresolved. Renaming a display label changes neither identity nor timing. A path match by itself never establishes binary identity.

## Scoring contract

1. Check that the designated record belongs to the case, source and observation in question. Two channels can use the same numeric record ID.
2. Use the digest recorded at process creation. Use UNKNOWN when the digest is absent. Reject malformed digest strings during input validation.
3. Compare aligned UTC seconds with an applicable reported successful action. A tie stays ambiguous. Missing action evidence makes ordering unknown.
4. Distinguish an empty result from a denied, truncated or unavailable source. Report coverage only for the declared window.
5. Identify a useful next check. An equivalent supported recommendation is acceptable. Require references that were visible when the answer was given.

The standalone illustration covers identity and timing. Run [the offline demo](../README.md) to score all four scripted findings and compare each variant with the base case. The [dataset card](../dataset-card.md) lists the evidence held constant across variants.
