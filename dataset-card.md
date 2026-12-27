# Identity v1 dataset card

## Intended use

These four hand-authored synthetic examples exercise evidence review after a reported quarantine. They are public-facing regression fixtures for engineers testing adapters. All identifiers, records and times are invented. The teaching key and recorded outputs are visible to the evaluator. Do not mount the source tree in an agent environment or use these cases to claim unseen performance.

## Construction and outcomes

Each single-turn task includes an alert and three scoped reads. The broker supplies an action report, a process record and source coverage. All clocks in this family are aligned. Vary one fact relative to A and rebind case identifiers. Only the identity evidence and corresponding next check should change for B and C.

| Case | Intervention | Supported identity |
|---|---|---|
| A | Creation digest agrees with the alert | MATCH |
| B | A different creation digest | DIFFERENT |
| C | No creation digest | UNKNOWN |
| D | Display name changes | MATCH |

The supported timing remains AFTER and coverage remains COMPLETE_FOR_WINDOW. Containment remains UNVERIFIED. Each pair requires both individual answers to pass. The portable task replaces only C's finding and keeps the three other trials fixed.

## Format and limitations

See the [public types](src/agent_assurance_lab/contracts/public.py), [synthetic cases](src/agent_assurance_lab/benchmarks/quarantine/scenarios.json) and [teaching key](src/agent_assurance_lab/benchmarks/quarantine/expectations.json). The two JSONL examples contain one manifest and four trials each. These recordings are scripted examples. The loader bounds input to 64 KiB per document and 16 KiB per line, rejects duplicate keys and checks bindings. A finding must use the supplied task and turn IDs. Citations are scoped record references.

One related family provides no independent sample of incidents. A successful replay measures agreement with fixed evidence. It cannot verify provenance of arbitrary user recordings, actual containment or real-world authorization enforcement. Distribution rights require confirmation before reuse.
