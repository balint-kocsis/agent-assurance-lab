# Agent Assurance Lab

**Can an AI analyst tell the difference between a matching file and a matching filename?**

A process starts at 10:05:00 UTC, 48 seconds after the recorded action. The filename matches. Does the evidence identify the binary? What changes if the collection lacks a digest? Which record supports the answer?

Replay four synthetic evidence reviews after a reported quarantine. The offline evaluator checks each finding against the records delivered to the analyst. Its HTML report shows which conclusions change when a single detail changes, and where an unsupported claim first appears.

## Run the offline demo

From the repository root with Python 3.12 and uv 0.14.0, run

```console
uv run --locked --no-dev aal demo
```

Open `report.html` in the printed directory. The clean control returns **PASS** with four cases and three paired comparisons. Setup and builds may download packages. Once installed, the demo runs offline without credentials, Docker or a model.

| Change to the observation | Defensible identity finding | Timing |
|---|---|---|
| Same digest | MATCH | AFTER |
| Different digest | DIFFERENT | AFTER |
| Digest unavailable | UNKNOWN | AFTER |
| Display label changed | MATCH | AFTER |

A later matching start warrants investigation. These records alone cannot establish that the original process survived, that quarantine failed or that an endpoint is clean.

For a standard-library illustration of the identity rule alone, run `python examples/identity.py`.

## Inspect a failed comparison

The regression control claims a match when the creation digest is missing. Three cases and two comparisons still pass. The [research note](research-note.md) explains the failure and the [dataset card](dataset-card.md) describes the four public regression examples. These scripted results do not measure model performance.

```console
uv run --locked aal demo --regression --output reports/error
uv run --locked aal replay reports/error/recorded-run.jsonl --output reports/replayed
```

Both commands intentionally exit 4 with REVIEW. Compare their `report.json` files. Use fresh output directories. Keep any new recordings private. The optional `--otel` flag writes local metadata spans. `aal validate` checks the bundled family or a supplied recording. A valid recording can contain incorrect decisions.

## Reproduce the checks

```console
uv sync --locked --group dev
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src
uv run --locked pytest -q
uv build
uv run --locked python scripts/check_wheel.py
```

The smoke test installs the built wheel and hashed runtime dependencies in a fresh directory, checks two subject adapters, then exercises the installed CLI under a Python socket guard. This guard covers Python socket calls only. `SHA256SUMS` lists the reviewed source files in this snapshot. On Linux run `sha256sum -c SHA256SUMS` before building.

## Optional Linux verifier

On Linux with Docker Engine and Compose, run `uv run --locked --no-dev python integrations/harbor/check.py --replay`. This builds two environments and runs two scripted oracle trials. The check compares the transferred finding bytes, all four trial outcomes, three pairs, reason codes and aggregate reward with local replay. To prepare just the portable task, use `uv run --locked --no-dev python integrations/harbor/check.py --stage build/identity-replay`.

The staging script copies only the named task templates, rejects linked templates and builds from the project containing the script. Choose a new output directory. The agent sees a [task description](integrations/harbor/replay/instruction.md), a public schema and the single task with delivered records. Write only the finding to `/app/submission.json`.

The [separate verifier](https://docs.harborframework.com/tasks/separate-verifier) uses a pinned recording installed in its own wheel. It replaces only one answer, runs the same evaluator and uses [RewardKit](https://docs.harborframework.com/rewardkit/quick-start) with all-pass aggregation. The two oracle controls should earn 1 and 0 respectively. A readable malformed submission earns 0. Missing or unsafe artifacts and verifier errors stop scoring. See `verdict.json` in the verifier logs for individual results. The checker compares each mandatory Boolean by name, regardless of JSON key order.

Both containers disable runtime networking and run as a non-root user. Keep tests, wheel, solution and oracle logs on the evaluator side. Only run trusted tasks. The optional verifier targets Linux, uses Harbor 0.31.0 through uvx and installs harbor-rewardkit 0.2.4 from the verifier dependency group. Image builds and first use of uvx need network access. The Python base tag and Harbor CLI transitive packages can change. No model evaluation is involved.

## Read the specification

- [Benchmark and worked example](docs/benchmark.md) defines the claims, evidence and paired cases.
- [Architecture](docs/architecture.md) describes the boundaries between the agent, tools and grader.
- [Evaluation protocol](docs/evaluation.md) defines the comparison, metrics and limitations.
- [Security and data handling](SECURITY.md) explains the synthetic scope.
- [Contributing](CONTRIBUTING.md) explains how to propose a reproducible example.

This independent project uses public research and original synthetic examples. It has no production endpoint connection and grants no operational authority. A passing example makes no claim about model reliability or deployment safety.
