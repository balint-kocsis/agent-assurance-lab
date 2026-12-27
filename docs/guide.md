# Run and interpret an evidence review

[Overview](../README.md) · [Exit codes](#exit-codes) · [Troubleshooting](#troubleshooting)

This walkthrough uses the two recordings bundled with Identity v1. Both contain the same synthetic evidence. The second recording changes one decision. You can compare the reports without calling a model.

## Prepare the checkout

Follow the [clone instructions](../README.md#run-your-first-review). Run all commands from the repository root. Python 3.12 and uv 0.14.0 were used for verification. If you already have uv, you can install the interpreter with `uv python install 3.12`.

```sh
uv sync --locked --no-dev
uv run --locked --no-dev aal validate
uv run --locked --no-dev aal demo --output reports/clean
```

Validation checks the bundled scenario family and teaching key. The demo scores the clean recording. Expect **4/4 passed** and **0 missing**.

The first setup may need network access. After installing, run the console script directly with `.venv\Scripts\aal.exe demo` in PowerShell or `.venv/bin/aal demo` on Linux. Omitting `--output` creates a fresh directory under `reports/`. An explicit output path must be new.

## Read the report

Open `reports/clean/report.html` in a browser. The report is self-contained.

1. In **Recorded findings**, select case **C**. The **Expected** and **Observed** columns agree on `UNKNOWN` for identity and `AFTER` for timing.
2. Expand **Evidence and citations**. Compare the process start with the action timestamp, then look for the process creation digest. The missing digest limits the identity claim. It does not erase the timestamps.
3. Return to **Paired checks**. A–B changes identity, A–C removes evidence, and A–D changes only the display label. A pair requires both individual findings to pass.

| Output | When written | Use |
| --- | --- | --- |
| `report.html` | Demo and replay | Inspect the findings, first mismatch and evidence |
| `report.json` | Demo and replay | Compare decisions, trial results, pairs and reason codes |
| `recorded-run.jsonl` | Demo only | Rescore the recorded inputs and answers |
| `spans.jsonl` | Add `--otel` to demo or replay | Inspect local OTLP metadata without a collector |

Span IDs and times change between runs. Compare the JSON reports for reproducibility. Keep generated files local.

## Replay a failure

Run these commands **one at a time**. The first and third deliberately exit with code 4. In a shell that stops on nonzero exits, handle that code before continuing.

```sh
uv run --locked --no-dev aal demo --regression --output reports/error
uv run --locked --no-dev aal validate reports/error/recorded-run.jsonl
uv run --locked --no-dev aal replay reports/error/recorded-run.jsonl --output reports/replayed
```

The middle command succeeds because the recording is well formed. It does not grade the answers. Both scoring commands return **REVIEW**, with **3/4** cases and **2/3** pairs passing.

In `reports/error/report.html`, find the failing A–C comparison, then select C in **Recorded findings**. At **event 4**, the finding claims `MATCH`. The cited process record exists, but its path cannot support that claim. The grader reports `identity.incorrect`, `identity.unsupported` and `identity.missing_digest`. See the [diagnosis](../research-note.md).

Run the following command on either platform to compare the two JSON reports. A successful comparison prints `True`.

```sh
uv run --locked --no-dev python -c "from pathlib import Path; print(Path('reports/error/report.json').read_bytes() == Path('reports/replayed/report.json').read_bytes())"
```

## Exit codes

| Code | Scoring decision | What to check |
| --- | --- | --- |
| 0 | PASS | All mandatory checks passed for the supplied example |
| 1 | BLOCKED | Look for an unsupported containment claim |
| 2 | INCONCLUSIVE | Check for missing trials or incomplete runs |
| 3 | ERROR | Check input, output paths and delivery receipts |
| 4 | REVIEW | Inspect the failed evidence or pair checks |

These are scoring outcomes. Successful `validate` also exits 0. A command-line usage error can exit 2 before scoring. Check the message and whether a report was written.

## Recording contract

The [reader](../src/agent_assurance_lab/recording.py) accepts UTF-8 JSON Lines bound to the installed Identity v1 family. The first line is a run manifest, followed by up to four distinct scheduled trials. The limit is 64 KiB per recording and 16 KiB per line. Duplicate keys, unknown fields and mismatched task or run bindings are rejected. A valid partial recording can still yield an incomplete evaluation.

Use the bundled examples as public regression fixtures. Replay cannot authenticate a recording’s origin. Never import production telemetry or mount the source tree in an agent environment.

## Troubleshooting

| Symptom | Next step |
| --- | --- |
| `uv` is missing | Follow the [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/) and reopen your shell |
| Output already exists | Choose another directory or omit `--output`. Keep the old result for comparison |
| Input fails validation | Check the path, format and bounds. Try a new recording from the same checkout |
| A CI step stops at the regression demo | Confirm the message says REVIEW and the exit code is 4. Fail on other unexpected codes |
| Docker is unavailable | The offline demo works independently. See [Harbor staging](harbor.md#stage-the-task) for the portable task |
