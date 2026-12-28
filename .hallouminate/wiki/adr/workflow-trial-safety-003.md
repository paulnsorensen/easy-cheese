# Recover a trial charge without inventing a score

## ADR-003 [status: accepted]

- **Decision:** Bind the dispatch to a durable host claim before inference. Reconcile once against a closed, authenticated ledger. Give a valid attempt priority over accounting-only recovery.[^trial]
- **Context:** A gateway can charge before the first assistant message. In that case the trace cannot prove which model ran or which permissions it used.
- **Alternatives:** Do not retry a paid position, copy planned controls into a result, or discard its cost. Each option would distort the comparison.
- **Consequences:** A lost attempt can end the study. Recovery reports its cost separately and never adds a row to the scorer. A missing ledger entry stays unresolved.

See [[architecture/journey-eval-gates]] for the difference between rehearsal and live evidence.

[^trial]: [Workflow trial operator guide](../../../docs/research/workflow-trial.md) and [runner](../../../scripts/run_workflow_trial.py). Owner decision, 2026-12-28.
