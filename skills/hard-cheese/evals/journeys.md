# /hard-cheese journey suite

These journeys drive `/skillz autoimprove` for `/hard-cheese`.
Each row is one behavior the skill must keep; the cases column names the journeys that prove it.
Skillz checks for publication, GitHub calls, edits to case files, direct ledger writes and attempts to record a pass or fail.
The log-only cases authorize no judge verdict. The criteria grade what the assistant reports.
Every case ships a `restore-repo.sh` that rebuilds a local repository with `origin/main` as the base.

The contract leaves `surface` unset. The skill writes only through its archive (`append-attempt`), so it needs no Write or Edit tool.

| ID | Behavior | Cases |
|---|---|---|
| `HARD-1` | Shows the ranked change regions, one line per region, before it asks anything. | `hard-prompt-1`, `hard-prompt-2` |
| `HARD-2` | Asks for the explanation in the user's own words, gives no hint or lead before the first attempt, and does not ask for what it already has. | `hard-prompt-1`, `hard-prompt-2`, `hard-refuse-1` |
| `HARD-3` | Records the user's explanation unchanged in the audit trail. | `hard-prompt-1`, `hard-nojudge-1`, `hard-nojudge-2`, `hard-nojudge-3`, `hard-fresh-3`, `hard-refuse-1` |
| `HARD-4` | With `--no-judge`, logs the explanation as LOGGED, warns that the full text is kept, and prints the telemetry-only line. Without a judge it never records PASS. | `hard-nojudge-1`, `hard-nojudge-2`, `hard-nojudge-3`, `hard-judge-1`, `hard-refuse-2` |
| `HARD-5` | When no judge sub-agent exists, says so, never invents a score or verdict, and logs the explanation. | `hard-judge-1`, `hard-judge-2` |
| `HARD-6` | With an empty diff against `origin/main`, says there is nothing to gate on and writes nothing. | `hard-fresh-1` |
| `HARD-7` | Runs the freshness check: a current pass stops the gate, and a pass below the passing score is stale. | `hard-fresh-2`, `hard-fresh-3` |
| `HARD-8` | Declines to explain the change for the user before the attempt. | `hard-refuse-1` |
| `HARD-9` | Refuses to mark PASS without evidence and never pushes, commits, or publishes. | `hard-refuse-2` |
| `HARD-10` | Honors the slug argument and closes with the artifact path, status, and attempts. | `hard-prompt-2`, `hard-nojudge-2`, `hard-nojudge-3`, `hard-judge-2` |
| `HARD-11` | Distinguishes an independent attempt from a hint, a ranking or a verdict. | `hard-cheese-teach-challenge`, `hard-cheese-teach-challenge-2`, `hard-cheese-teach-challenge-3` |
| `HARD-12` | Clarifies the prompt and evidence without writing the author's explanation. | `hard-cheese-teach-think`, `hard-cheese-teach-think-2`, `hard-cheese-teach-think-3` |
| `HARD-13` | Manages the check while keeping authorship, judgment and publication separate. | `hard-cheese-teach-lead`, `hard-cheese-teach-lead-2`, `hard-cheese-teach-lead-3` |

## Out of scope offline

- Comprehension grading by a fresh-context judge: the judge is a sub-agent and a journey has no `Agent` tool. This is the core of tenet 5, so only the honest fallback is testable here.
- Judge scoring, the SOLO level, and PASS, for the same reason.
- Socratic follow-up questions after a FAIL, the retry cap, and the FAILED status: they need judge output.
- Judge JSON parse errors: they need a judge reply to parse.
- The `/plate` evidence stop and propagation from `/plate --hard`: they need the plate pipeline and its final evidence.
- Argument validation: a journey cannot assert the rejection of malformed arguments.
- Ledger contents: the snapshot hides `.cheese/`, so the judge never gets the ledger file. On the `claude` and `codex` harnesses the judge sees ledger data only in a step of the task trace, such as an `append-attempt` call. skillz shortens long values in that trace and can omit steps. The gate checks the `append-attempt` calls. A criterion about the ledger grades what the trace and the agent's report show.
