# Journey case authoring

A journey case change needs the case and its behavior-table row. Check the case format, table coverage, and holdout capacity offline. Only a live run tests how an agent follows the skill's instructions.

The suite files live in `skills/<skill>/evals/`. Ordinary suites use `journeys.json`, `journeys.md`, and `autoimprove.json`. Chain suites use `chains.json` and `chains.md` with a staged contract. For the checks, criteria and staging rules, read [journey eval gates](./journey-eval-gates.md).

## 1. Write the case

Add one object to `journeys.json` for an ordinary case or `chains.json` for a handoff. The tests apply the same case rules to the staged chain suite, plus the two stricter chain rules below: one for `SHALL` and one for the `Cases` column.[^chain]

- Allowed fields are `id`, `family`, `kind`, `request`, `brief`, `max_turns`, `requirements`, `files`, `checks`, `expected`, `source`, `regression`. An unknown field fails.[^fields]
- `id` must be unique in the file.[^ids]
- `kind` must be `journey`. `source` must be `skill` or `session`.[^kind]
- `id`, `family`, `request`, and `brief` must be nonblank text. `request` must start with `/<skill>`.[^request]
- `max_turns` is optional and defaults to 8. When present, it must be an integer from 1 to 8.[^turns]
- `requirements` must be a nonempty list of ids from the behavior table (step 2). `expected` must be a nonempty object.[^req]
- Skillz allows a missing `files` field. The Age, Cure, Plate and Wheypoint suites require nonempty `files`. Age also requires `restore-repo.sh` to create the review tree. Each file needs nonblank text. A path must be relative, with no `..` part and no part that starts with a dot. Its first part must not be `home`, `tmp`, `output`, `capture`, `answer.json`, `response-schema.json`, `AGENTS.md`, or `CLAUDE.md`. No part may be `AGENTS.md`.[^files]
- `expected` may hold only `must`, `must_not`, `questions`, `final_stop`, and `criteria`. It needs `must` or `must_not`.[^expected]
- `criteria` must be nonempty with unique ids. At least one criterion needs `must: true`. No test sets a maximum for `must` criteria.[^criteria]
- A criterion holds only `id`, `text`, `must`, and `from`. The `id` matches `^[A-Za-z0-9_.-]{1,64}$`. `must` is optional. When present it is `true` or `false`. The test compares it with `in (True, False)`, so a JSON `0` or `1` also passes.[^criterion]
- `text` is one EARS statement: an optional `WHEN`, `WHILE`, `IF`, or `WHERE` clause, then `THE <subject> SHALL <response>`. It holds exactly one `SHALL` outside backtick spans.[^ears] A chain criterion is stricter: the chain test counts every `SHALL`, so the text can contain the word only once, even inside backticks.[^chain-shall]
- `from` is optional. A value such as `must:2` or `must_not:0` must point inside that list in `expected`.[^from]
- Use at least 4 scored families. Keep variants of a case in the same family. The local test estimates holdout capacity by reserving the smallest family for validation and checking that at least 6 cases can remain after training. It does not predict the [actual split](./journey-eval-gates.md#intake-minimums).[^holdout]

Ordinary case IDs such as `mold-mini-1` follow `<skill>-<family>-<number>` by convention. The `teaching` family name is also a convention. Chain case IDs must start with `chain-<skill>-`.[^chain]

## 2. Add the row to the behavior table

Use `journeys.md` for ordinary cases and `chains.md` for chain cases. Each table has the columns `ID`, `Behavior`, and `Cases`. A row starts with an ID such as `` `MOLD-1` ``.[^table]

The table needs at least one row and no repeated ID. Each ID must appear in some case's `requirements`, and every ID a case cites must have a row.[^cover] For a chain case, list its ID in the `Cases` column of every row it cites.[^chain]

Put each chain case ID in the `Cases` column in backticks. With `--omit-family`, the stager finds case IDs only inside backticks. If an omitted ID has backticks and a kept ID does not, the stager drops the whole row.[^chain-table] For example:

```markdown
| `AGECH-1` | The selection comes from a `findings recommend` run. | `chain-age-cure-loop-1`, `chain-age-cure-loop-2` |
```

## 3. Leave the outcome to the live run

Do not write fake transcripts. Limit offline behavior tests to the code a skill ships in `scripts/`. Static checks can verify required wording. Only a live run shows whether an agent follows the instructions.
A format or staging test does not show whether a skill follows its instructions.

## 4. Add a check or a criterion

Put checks for all ordinary cases in `kinds.journey.checks` in `autoimprove.json`.
For a rule that applies only to one case, put `checks` next to `expected` on the case.
For example, `cook-stop-1` rejects Python edits under a spec hold:

```json
"checks": [
  {"name": "respect-spec-hold", "changed": {"never": ["*.py"]}}
]
```

Choose distinct check names across the kind and each case. Skillz runs the kind checks first.
A failed check stops grading. An unknown check does not fail the case and the judge does not see it.
Use a required criterion for an invariant that could otherwise go ungraded. Name the evidence the judge can use.
For example, a passing test result needs actual output, not just a claim.
Do not require proof that a run came after the last edit. Skillz can mark the two steps as overlapping, and a required criterion then scores a correct trial zero. Fail only a proven wrong order, and say that an unproven order is not a violation.
The chain stager supplies ownership checks instead of the host's ordinary checks. Case checks travel with the case.

## 5. Run the offline checks

- `python3 -m pytest tests/python/test_journey_evals.py tests/python/test_chain_journeys.py` checks the case format, holdout capacity, behavior tables, contract shape and staged chain targets.
- `python3 -m pytest tests/python/test_journey_hard_cases.py` checks the suites that it names in `SUITES`, Mold included. In those suites, each case ID must be in backticks in the `Cases` column of every row that the case cites.[^hard]
- `just ci` is the full gate, and CI runs it. Its `test` step runs `just wedge-build` itself, then `pytest tests/python`.[^just] Run the three files above locally and leave the full gate to CI.

## 6. Validate and preview the split offline

Build the archives with `just wedge-build`. Set `runner` to a trusted Skillz archive with declared checks (Skillz dist `d87d0191` or later). For an ordinary suite, run:

```bash
runner="$HOME/.agents/skills/skillz/scripts/skillz-experiment.pyz"
python3 -I "$runner" validate --target skills/cheese --kind journey --edit prose --seed 20261006
python3 -I "$runner" plan --target skills/cheese --kind journey --edit prose --seed 20261006
```

For a chain suite, [stage the release and its companions](./journey-eval-gates.md#check-the-release-text-budget-for-a-chain-suite) and use the staged skill as the target. Check the exit status as well as the case count. A plan can show assignments even when validation fails. Use only scored train and validation cases for development. Keep holdout cases out of development.

Affinage, Hard-cheese, and Melt still have draft contracts.[^draft] Neither offline command approves a contract. See [draft grader rules](../draft-grader-rules.md).

## What these checks do not prove

A valid case and a plan do not show that the skill works. Only a live run can show how the agent responds to the case.

[^fields]: `tests/python/test_journey_evals.py:31,111-112`
[^ids]: `tests/python/test_journey_evals.py:107-108`
[^kind]: `tests/python/test_journey_evals.py:113-114`
[^request]: `tests/python/test_journey_evals.py:115-117`
[^turns]: `tests/python/test_journey_evals.py:118-121`
[^req]: `tests/python/test_journey_evals.py:122-124,212-219`
[^files]: `tests/python/test_journey_evals.py:30,125-134,257-263`
[^expected]: `tests/python/test_journey_evals.py:32,189-191`
[^criteria]: `tests/python/test_journey_evals.py:192-196`
[^criterion]: `tests/python/test_journey_evals.py:33,36,197-200,204`
[^ears]: `tests/python/test_journey_evals.py:38,172-175,201-203`
[^from]: `tests/python/test_journey_evals.py:39,205-208`
[^holdout]: `tests/python/test_journey_evals.py:26-29,137-151,160-169`; Skillz `663aaa07`, `skills/skillz/references/autoimprove-run.md:39`.
[^table]: `tests/python/test_journey_evals.py:35`; example at `skills/mold/evals/journeys.md:9-11`
[^cover]: `tests/python/test_journey_evals.py:212-219`
[^hard]: `tests/python/test_journey_hard_cases.py:153-158`
[^chain]: `tests/python/test_chain_journeys.py:69-86,98-108`
[^chain-shall]: `tests/python/test_chain_journeys.py:111-116`
[^chain-table]: `scripts/stage_chain_suite.py:168-183`
[^just]: `justfile:49-53,73,200`; `AGENTS.md`, "Local checks and CI"
[^draft]: `skills/affinage/evals/autoimprove.json:3`, `skills/hard-cheese/evals/autoimprove.json:3`, `skills/melt/evals/autoimprove.json:3`

_Source: AGENTS.md, tests/python/test_journey_evals.py, tests/python/test_chain_journeys.py, Skillz eval-formats.md (Checks) · Updated: 2026-12-28 · Supersedes: treating the capacity estimate as the runner's split._
