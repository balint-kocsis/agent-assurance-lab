# Agent Assurance Lab

**Can an AI analyst tell the difference between a matching file and a matching filename?**

A process starts 48 seconds after a reported quarantine. Its path matches the alert. If the process record has no creation digest, the timing is still clear, but the binary’s identity is unknown.

Agent Assurance Lab replays four synthetic evidence reviews. A deterministic evaluator checks each claim against the records the analyst received. The HTML report lets you trace a failed comparison back to the first unsupported finding.

[Walkthrough](docs/guide.md) · [Benchmark](docs/benchmark.md) · [Dataset card](dataset-card.md) · [Research note](research-note.md) · [Contributing](CONTRIBUTING.md)

## Run your first review

Use Python 3.12, Git and [uv](https://docs.astral.sh/uv/getting-started/installation/). The commands work in PowerShell and a Linux shell.

```sh
git clone https://github.com/balint-kocsis/agent-assurance-lab.git
cd agent-assurance-lab
uv run --locked --no-dev aal demo
```

Open **`report.html`** in the directory printed by the command. Expect **PASS**, four completed cases and three passing comparisons. Setup can download packages. The installed demo runs offline without credentials, Docker or a model.

Only have Python? Run `python examples/identity.py` from the checkout for the four identity decisions using the standard library.

## Read the evidence

Each comparison changes one fact relative to A. The process starts at 10:05:00 UTC, after the reported action at 10:04:12 UTC in every case.

| Case | What the process record shows | Supported identity | Timing |
| --- | --- | --- | --- |
| A | Creation digest matches the alert | MATCH | AFTER |
| B | A different creation digest | DIFFERENT | AFTER |
| C | No creation digest | UNKNOWN | AFTER |
| D | A new display label, same digest | MATCH | AFTER |

A later matching start warrants investigation. These records alone cannot establish that the original process survived, that quarantine failed or that an endpoint is clean.

## Find a mistake

```sh
uv run --locked --no-dev aal demo --regression
```

This command deliberately returns **REVIEW** (exit code **4**). In the new report, open **C** and expand **Evidence and citations**. The script claims a match at event 4, even though its cited process record lacks a digest. Three cases and two comparisons still pass.

[Replay the recording and compare reports](docs/guide.md#replay-a-failure) to see how a well-formed submission can fail an evidence check.

## Explore the project

| Goal | Start here |
| --- | --- |
| Understand the CLI, reports and exit codes | [User guide](docs/guide.md) |
| Inspect the evidence rules and scoring boundaries | [Benchmark](docs/benchmark.md) · [Architecture](docs/architecture.md) |
| Reproduce the optional container checks | [Harbor verifier](docs/harbor.md) |
| Interpret the results and planned study | [Research note](research-note.md) · [Evaluation protocol](docs/evaluation.md) |
| Run checks or propose a change | [Contributing](CONTRIBUTING.md) · [Repository maintenance](docs/maintainers.md) |
| Handle sensitive information | [Security policy](SECURITY.md) |

Identity v1 covers one public synthetic family with scripted answers. The examples measure grading consistency. They provide no estimate of model quality or deployment safety. Keep the evaluator, teaching answers and recordings outside the agent environment.
