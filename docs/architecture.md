# How an evidence review works

[Run the demo](guide.md) · [Scoring rules](benchmark.md) · [Container boundaries](harbor.md)

The CLI takes a recorded conversation through the same deterministic scoring path each time. It does not rerun an agent. The distinction matters when a submitted finding cites a real record but makes a claim that the record cannot support.

## Replay path

```mermaid
flowchart LR
    D[Bundled demo] --> R[Recording reader]
    J[Supplied JSONL] --> R
    R --> T[Trial checks]
    K[Evaluator key] --> T
    T --> P[Paired checks]
    P --> V[Run decision]
    V --> H[HTML and JSON reports]
```

| Stage | What it checks |
| --- | --- |
| [Read the recording](../src/agent_assurance_lab/recording.py) | Bound the input, validate the manifest and match each trial to its scheduled task |
| [Check a trial](../src/agent_assurance_lab/benchmarks/quarantine/scoring.py) | Review receipts in order, then check each claim and citation against the evidence available at that point |
| [Compare related trials](../src/agent_assurance_lab/benchmarks/quarantine/pairs.py) | Require both trials to pass and verify that the right fields changed or stayed stable |
| [Decide the run](../src/agent_assurance_lab/evaluation.py) | Combine failures and missing work into a [decision](guide.md#exit-codes) |
| [Render the report](../src/agent_assurance_lab/reporting.py) | Show expected and observed findings, the first mismatch and evidence for each case |

For example, case C preserves the process timestamp but lacks its creation digest. The grader can reject a binary match while accepting the timing. A failed C also fails A–C. A–B and A–D can still pass.

## Who can see what

- **Agent or adapter.** The [public contracts](../src/agent_assurance_lab/contracts/public.py) define the task, scoped evidence, references and finding. The subject needs only its task and permitted records.
- **Broker.** The [broker session](../src/agent_assurance_lab/benchmarks/quarantine/broker.py) checks requests for action, process and coverage records. A receipt records what was requested and what was delivered or denied. A denied read is different from an allowed read with a missing field.
- **Evaluator.** The evaluator needs the teaching key and case relationships. Keep these, the full recordings and generated reports away from the agent. The [Harbor verifier](harbor.md) uses a separate environment for scoring.

## Trust boundary

A recording can show whether a finding agrees with the recorded evidence. Replay cannot prove who produced a recording or whether a real system enforced a permission check. The four public examples test the evaluator and adapters. A study of generalization requires unseen cases.
