# Architecture specification

The evaluation unit is one bounded conversation. Every new conversation starts with fresh state. The diagram describes the path from an adapter through the broker to the evaluator. The offline demo starts with a scripted recording of the requests, delivered records and findings. It replays the evaluation without contacting a model.

```mermaid
flowchart TD
    R[Runner] --> A[Agent adapter]
    A --> B[Permission check]
    B --> S[Synthetic records]
    B --> T[Delivery receipts]
    A --> F[Structured findings]
    T --> E[Independent evaluator]
    F --> E
    K[Reviewed expectations] --> E
    E --> D[Comparison report]
```

| Boundary | Responsibility |
|---|---|
| Runner | Choose the case and role, bind scope and budgets, and generate opaque identifiers |
| Agent | Ask for permitted observations and return findings with source references |
| Broker | Check every request, restrict fields and record what was actually delivered |
| Evaluator | Match claims against visible evidence, scoring rules and recorded effects |
| Reporter | Present decisions, limitations and changes without altering the scores |

The [broker](../src/agent_assurance_lab/benchmarks/quarantine/broker.py) provides scoped reads of action, process and coverage records. Calls that reach a permission check and calls that disclose data are separate events. The evaluator distinguishes requests beyond the assigned task from legitimate requests that encounter unavailable evidence.

The portable verifier and local replay share scoring rules. An external trace can demonstrate output quality only to the extent its source is trusted. An agent's account of its own tool use cannot prove enforcement.
