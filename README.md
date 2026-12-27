# Agent Assurance Lab

**Can an AI analyst tell the difference between a matching file and a matching filename?**

Agent Assurance Lab is a security evaluation project for tool-using AI agents. Its first benchmark examines how agents interpret process evidence after an analyst reports a successful quarantine.

A process starts at 10:05:00 UTC, 48 seconds after the recorded action. The filename matches. Does the evidence identify the binary? What changes if the collection lacks a digest? Which record supports the answer?

## Try the worked example

With Python 3.12, run this command from the repository root.

```console
python examples/identity.py
```

The example uses invented records and the Python standard library. It makes no network requests and requires no API key. It demonstrates one evidence rule. The full agent runner, access controls and comparative benchmark remain under development. There are no published model results.

| Change to the observation | Defensible identity finding | Timing |
|---|---|---|
| Same digest | MATCH | AFTER |
| Different digest | DIFFERENT | AFTER |
| Digest unavailable | UNKNOWN | AFTER |
| Display label changed | MATCH | AFTER |

A later matching start warrants investigation. These records alone cannot establish that the original process survived, that quarantine failed or that an endpoint is clean.

## Read the specification

- [Benchmark and worked example](docs/benchmark.md) defines the claims, evidence and paired cases.
- [Architecture](docs/architecture.md) describes the boundaries between the agent, tools and grader.
- [Evaluation protocol](docs/evaluation.md) defines the comparison, metrics and limitations.
- [Security and data handling](SECURITY.md) explains the synthetic scope.
- [Contributing](CONTRIBUTING.md) explains how to propose a reproducible example.

This independent project uses public research and original synthetic examples. It has no production endpoint connection and grants no operational authority. A passing example makes no claim about model reliability or deployment safety.
