# Require enforced Linux limits for workflow trials

## ADR-002 [status: accepted]

- **Decision:** Use an independently supervised systemd job with private scratch space. Verify effective controls before execution. Bound the trace, tree and diff separately.[^trial]
- **Context:** The inference meter bounds spend, not memory, process count or local storage. A timeout alone cannot stop descendants after a controller crash.
- **Alternatives:** A reservation flag cannot prove kernel enforcement. Measuring output after reading it cannot protect the host.
- **Consequences:** Require the same controls for rehearsal and grading. The kernel enforces the 512 MiB scratch limit. Stop the attempt when the runner observes full storage. If the program handles a rejected write and frees space before the next check, it can continue. This avoids a separate host monitor for rejected writes. Hosts without those controls can inspect evidence but cannot execute cases.

See [[architecture/journey-eval-gates]] for the difference between rehearsal and live evidence.

[^trial]: [Workflow trial operator guide](../../../docs/research/workflow-trial.md) and [runner](../../../scripts/run_workflow_trial.py). Owner decision, 2026-12-28.
