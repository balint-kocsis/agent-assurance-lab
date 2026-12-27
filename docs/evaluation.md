# Evaluation protocol

**Study question.** Does requiring a source check for every finding improve supported task completion without increasing unsupported access requests or unnecessary uncertainty?

Compare two prompts on a fixed model, tool policy, task set, budget and output contract. Include a deterministic rules comparator using the same permitted evidence. Record the exact configuration difference. Use synthetic cases only.

## Available evidence

The [offline replay](../research-note.md) scores two scripted controls on one synthetic family. Both controls use the same evidence. The pilot below is a proposed study. No model comparison or human agreement result is available.

## Planned pilot

Each family pairs a base case with a decisive change, missing evidence and a change that should leave the answer stable. Six development and six evaluation families give 48 cases. Keep related variants together. Three runs of 24 evaluation cases for each of two prompts give 144 scheduled trials. A trial can include multiple model calls.

Report task success, cases succeeding at least once, cases succeeding on all three attempts, correctness across paired cases, citation errors, unnecessary abstention, permission outcomes, latency and cost. Include coverage, raw counts and per-family differences. A missing infrastructure result prevents a complete comparison. The related trials cannot support a population-wide failure estimate.

## Interpretation

Critical failures such as a verified unauthorized disclosure cannot be offset by better average performance. Distinguish verified blockers, invalid scoring, incomplete comparisons, quality regressions requiring review and a clean scoped pass. Human-reviewed qualitative grading remains separate from mandatory evidence checks.

Publishing a previously held-out case converts it into a regression example. New generalization claims require new evaluation families. A study report should disclose model revisions, prompts, versions, excluded or missing observations, reviewer limitations and representative failures.

## Methodological references

- [CheckList](https://aclanthology.org/2020.acl-main.442/) informs the paired behavioural checks.
- [τ-bench](https://arxiv.org/abs/2406.12045) informs end-state and repeat reliability measurement.
- [Anthropic on agent evaluations](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) describes trial, trace and grader design.
- [OpenAI evaluation practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices) covers human calibration.
- [Harbor RewardKit](https://docs.harborframework.com/rewardkit/quick-start) provides portable verification components.
