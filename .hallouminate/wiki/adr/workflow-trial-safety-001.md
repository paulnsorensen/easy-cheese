# Keep the workflow trial grader private

## ADR-001 [status: accepted]

- **Decision:** Give the trusted checker and candidate separate sandboxes. Only the runner exchanges bounded input, output and exit status. Freeze the candidate command before preflight.[^trial]
- **Context:** A read-only checker mount prevents edits, but still lets the program being scored read the tests and answers.
- **Alternatives:** Launching the candidate in the checker sandbox shares secrets. Instructions provide no isolation.
- **Consequences:** Use the same path for the broken starter, reference and final tree. Reject old case formats and stage new cases. A checker crash cannot produce a pass.

See [[architecture/journey-eval-gates]] for the difference between rehearsal and live evidence.

[^trial]: [Workflow trial operator guide](../../../docs/research/workflow-trial.md) and [runner](../../../scripts/run_workflow_trial.py). Owner decision, 2026-12-28.
