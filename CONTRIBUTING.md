# Contributing

Start with the [walkthrough](docs/guide.md) and [benchmark](docs/benchmark.md). Ask before submitting code while the project’s licensing terms remain undecided.

## Report a problem or suggest a case

Open a [public issue](https://github.com/balint-kocsis/agent-assurance-lab/issues/new/choose) with a minimal synthetic example. For a documentation correction, link to the section and explain which step was unclear. For security concerns, follow the [private reporting guidance](SECURITY.md).

- For a bug, include the revision, operating system, Python and uv versions, exact command, expected outcome and observed exit code.
- For a scenario, change one observation. Explain which finding should change, which fields should remain stable and which record supports each claim.
- Never submit private cases, actual telemetry, credentials, raw recordings or generated reports. Keep teaching answers outside the agent input.

## Verify the checkout

From the repository root with Python 3.12 and uv, run

```sh
uv sync --locked --group dev
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src
uv run --locked pytest -q
uv run --locked python examples/identity.py
uv build
uv run --locked python scripts/check_wheel.py
```

Compare all four printed findings with the [README](README.md#read-the-evidence). The wheel check installs the package and locked runtime dependencies in a fresh environment. It exercises two subject adapters and the installed CLI under a Python socket guard. That guard covers Python socket calls only.

Follow the [replay walkthrough](docs/guide.md#replay-a-failure) for changes to scoring, reports or examples. See the [Linux verifier guide](docs/harbor.md) for Harbor changes. Identify checks you could not run.

## Prepare a pull request

Use a focused branch. Include a regression test for behavior changes and update the affected instructions. Refresh the [source inventory](docs/maintainers.md#refresh-the-source-inventory) after staging the intended files. Summarize the observed results and limitations. Leave generated outputs out of the commit.
