# What changes when the creation digest is missing?

The clean scripted control passed four of four tasks and all three comparisons. The regression control passed three of four tasks and two of three comparisons. No live model or paid service contributed observations.

## Diagnosis

In C the process path is present and the creation digest is missing. Both traces have the same three broker responses. At event 4, the regression answer calls the process a match. Its cited record exists, but the path cannot establish binary identity. The evaluator reports `identity.incorrect`, `identity.unsupported` and `identity.missing_digest`. The A–C comparison fails. Timing remains supported.

Changing the identity decision to UNKNOWN while keeping the other supported fields restores the clean control. The rules adapter and deliberately optimistic script in the wheel smoke check also exercise the same task through a separate input path.

## Limits

These are paired regression controls on a single synthetic family. They test grading consistency. No prompt-effect estimate, model quality comparison, human agreement or production safety claim follows. A new performance study needs unseen families, independent labels, frozen settings and a separately authorized budget.
