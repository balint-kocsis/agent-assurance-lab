# Verify a submission with Harbor

[Offline walkthrough](guide.md) · [Task instructions](../integrations/harbor/replay/instruction.md) · [Check implementation](../integrations/harbor/check.py)

Use the optional verifier to test whether a finding scored in a separate container gets the same result as local replay. The offline demo works independently of Harbor.

## Stage the task

From the checkout root, choose a new destination and run

```sh
uv run --locked --no-dev python integrations/harbor/check.py --stage build/identity-replay
```

Staging builds a wheel, exports dependencies and generates a reference submission locally. It does not launch containers. A successful local PASS confirms the reference run. Container parity needs the Linux checks below.

| Staged item | Who needs it |
| --- | --- |
| `instruction.md`, `environment/` | The agent gets the task, finding schema and evidence for one case |
| `tests/` | The separate verifier gets the evaluator wheel, dependencies and grading code |
| `solution/` | The scripted oracle gets the reference submission |

Never expose the entire staged directory, source checkout, solution or verifier logs to an agent. The task reads `/app/evidence.json` and `/app/finding.schema.json`. Submit a single UTF-8 finding at `/app/submission.json`.

## Run the Linux checks

Use Linux with Docker Engine, Compose, uv and uvx. Run trusted tasks only. Image builds and first use of uvx may need network access. The starter checks the submission contract. The replay check exercises the evaluator.

```sh
uv run --locked --no-dev python integrations/harbor/check.py
uv run --locked --no-dev python integrations/harbor/check.py --replay
```

Both commands run valid and invalid scripted controls. Expect `valid reward = 1` and `invalid reward = 0`. The replay check also verifies the transferred bytes, individual trial results, three comparisons, reason codes and aggregate reward against the CLI.

The [separate verifier](https://docs.harborframework.com/tasks/separate-verifier) replaces only case C’s answer in a pinned recording. The other three trials remain fixed. [RewardKit](https://docs.harborframework.com/rewardkit/quick-start) requires every mandatory check to pass. A readable malformed submission earns zero. Missing or unsafe artifacts and verifier failures stop scoring.

The check uses Harbor 0.31.0 through uvx and harbor-rewardkit 0.2.4 in the Linux verifier dependency group. Both containers run as a non-root user with runtime networking disabled. The base image tag and transitive CLI packages can change. The checker uses temporary trial directories, so save its console summary if you need a record. No live model is involved.
