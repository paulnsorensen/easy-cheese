# Journey case authoring

A journey case change needs the case and its behavior-table row. Check the case format, table coverage, and holdout capacity offline. Only a live run tests how an agent follows the skill's instructions.

The suite files live in `skills/<skill>/evals/`. Ordinary suites use `journeys.json`, `journeys.md`, and `autoimprove.json`. Chain suites use `chains.json` and `chains.md` with a staged contract. At `1987dfb5`, 14 ordinary suites held 338 cases and five chain suites held 68. For the gate rules and trace formats, read [journey eval gates](./journey-eval-gates.md).

## 1. Write the case

Add one object to the JSON list in `journeys.json`. `tests/python/test_journey_evals.py` reads every `skills/*/evals/journeys.json` and enforces these rules.

- Allowed fields are `id`, `family`, `kind`, `request`, `brief`, `max_turns`, `requirements`, `files`, `expected`, `source`, `regression`. An unknown field fails.[^fields]
- `id` must be unique in the file.[^ids]
- `kind` must be `journey`. `source` must be `skill` or `session`.[^kind]
- `id`, `family`, `request`, and `brief` must be nonblank text. `request` must start with `/<skill>`.[^request]
- `max_turns` is optional and defaults to 8. When present, it must be an integer from 1 to 8.[^turns]
- `requirements` must be a nonempty list of ids from the behavior table (step 2). `expected` must be a nonempty object.[^req]
- `files` is optional at intake. The ordinary suites for Age, Cure, Plate, and Wheypoint require a `files` field on every case. Every Age case must include `restore-repo.sh` (`tests/python/test_journey_gates_core_loop.py`, `test_cases_include_files` and `test_age_replay_catches_a_change_in_every_case`; `tests/python/journey_cases.py:13-18`). Each file needs nonblank text. A path must be relative, with no `..` part and no part that starts with a dot. Its first part must not be `home`, `tmp`, `output`, `capture`, `answer.json`, `response-schema.json`, `AGENTS.md`, or `CLAUDE.md`. No part may be `AGENTS.md`.[^files]
- `expected` may hold only `must`, `must_not`, `questions`, `final_stop`, and `criteria`. It needs `must` or `must_not`.[^expected]
- `criteria` must be nonempty with unique ids. At least one criterion needs `must: true`. No test sets a maximum for `must` criteria.[^criteria]
- A criterion holds only `id`, `text`, `must`, and `from`. The `id` matches `^[A-Za-z0-9_.-]{1,64}$`. `must` is optional. When present it is `true` or `false`. The test compares it with `in (True, False)`, so a JSON `0` or `1` also passes.[^criterion]
- `text` is one EARS statement: an optional `WHEN`, `WHILE`, `IF`, or `WHERE` clause, then `THE <subject> SHALL <response>`. It holds exactly one `SHALL` outside backtick spans.[^ears]
- `from` is optional. A value such as `must:2` or `must_not:0` must point inside that list in `expected`.[^from]
- The suite needs at least 4 distinct `family` values. The runner split must leave at least 6 holdout cases. The test mirrors the skillz intake rule: the smallest family is validation, the smallest set of at least 2 other families with at least 4 cases is train, and the rest is holdout.[^holdout]

Two habits are conventions only. Case ids look like `<skill>-<family>-<number>`, for example `mold-mini-1`. Teaching cases use the family `teaching`. `test_journey_evals.py` checks neither.

## 2. Add the row to the behavior table

`journeys.md` holds a table with the columns `ID`, `Behavior`, and `Cases`. A row starts with an id such as `` `MOLD-1` ``.[^table] `test_journeys_cover_the_behavior_suite` checks the table in both directions. The table needs at least one row and no repeated id. Every declared id must appear in some case's `requirements`. Every id a case cites must be declared.[^cover]

## 3. Leave the outcome to the live run

Do not write fake transcripts. Limit offline behavior tests to the code a skill ships in `scripts/`. Static checks can verify required wording. Only a live run shows whether an agent follows the instructions. A grader unit test checks the grader, not the instructions. See [Live runs test skill instructions](../decisions/live-runs-test-skill-instructions.md).

## 4. Change a gate rule

Edit `scripts/journey_gates/<skill>.py`, or `scripts/journey_gates/common.py` for a shared rule. Then run `python3 scripts/journey_gate_compiler.py` and commit the regenerated `skills/<skill>/evals/autoimprove.json`. Never edit `kinds.journey.argv` by hand. The compiler joins `common.py` and the skill file, drops `gate:strip` blocks, and writes the result as `["python3", "-I", "-c", <source>]`.[^compiler] Pull request #956 is a worked example: it changed the Pasteurize gate source, its contract, `journeys.md`, and its tests together.

Keep the code stdlib only and Python 3.9 syntax. The gate prints one JSON line through `emit`.[^emit] See [journey eval gates](./journey-eval-gates.md) for the rule principles.

## 5. Run the offline checks

- `python3 scripts/journey_gate_compiler.py --check` exits 1 when a contract differs from its sources. It exits 2 on a source error, such as an unpaired strip marker or CRLF line endings.[^check]
- `python3 -m pytest tests/python/test_journey_evals.py` checks case format, criteria, the family split, behavior-table coverage, and contracts.
- `python3 -m pytest tests/python/test_journey_gates.py tests/python/test_journey_gates_core_loop.py` checks the compiled source, size limit, and grader logic. Add `-k <name>` to narrow a run.
- `just check` is the single quality gate in `AGENTS.md`. Its `test` step runs `just wedge-build` itself, then `pytest tests/python`.[^just] Run it before any commit.

These tests read the eval files under `skills/<skill>/evals/` and the gate sources under `scripts/`, not an archive, so they need no archive build.

## 6. Validate and preview the split offline

Build the archives with `just wedge-build`. Set `runner` to a trusted installed Skillz archive. For an ordinary suite, run:

```bash
runner="$HOME/.agents/skills/skillz/scripts/skillz-experiment.pyz"
python3 -I "$runner" validate --target skills/cheese --kind journey --edit prose --seed 20261006
python3 -I "$runner" plan --target skills/cheese --kind journey --edit prose --seed 20261006
```

For a chain suite, [stage the release and its companions](./journey-eval-gates.md#check-the-release-text-budget-for-a-chain-suite) and use the staged skill as the target. Check the exit status as well as the case count. A plan can show assignments even when validation fails. Use only scored train and validation cases for development. Keep holdout cases out of development.

Until Skillz drops its example requirement, these commands can warn with `case-proof-missing` and `plan --multi-pass` refuses the suite. Use plain `plan`. Do not invent transcripts to clear a warning.

Affinage, Hard-cheese, and Melt still have draft contracts.[^draft] Neither offline command approves a contract. See [draft grader rules](../draft-grader-rules.md).

For criteria: skillz `validate` checks criteria only when you pass `--draft`.[^validate] See [journey eval gates](./journey-eval-gates.md) for how to check criteria without a draft.

## 7. Stay under the size limit

`test_compiled_gate_fits_one_argv_string` requires `kinds.journey.argv[3]` to be under 65,536 UTF-8 bytes for every gate skill.[^size] Measured at commit `e2e2ce36` as the UTF-8 byte length of `kinds.journey.argv[3]`, the five largest gates are:

- plate: 65,511 bytes
- affinage: 65,470 bytes
- hard-cheese: 64,883 bytes
- age: 64,766 bytes
- wheypoint: 61,315 bytes

Plate is the largest and can grow by 24 bytes while staying below the limit. At `ea4560f7`, Melt was 65,533 bytes. Pull request #991 shortened its indentation, bringing it to 55,684 bytes without changing the limit or gate logic. The compiler drops `gate:strip` blocks and comment-only lines for every gate. It also shortens leading indentation for Affinage, Hard-cheese, and Melt.[^compiler]

When a gate is near the limit, write notes as comments, not docstrings. A docstring stays in the compiled string, and a comment line does not. Code added to `common.py` costs every gate, because every gate includes all of it. Keep code in `<skill>.py` unless many gates need it. Adding a skill to the shortened-indentation list changes its contract. It needs a compiler change (`scripts/journey_gate_compiler.py:99`) and a matching test change (`tests/python/test_journey_gates.py`, `test_compiler_preserves_gate_program`).

## 8. Add a gate for a new skill

1. Add `skills/<skill>/evals/autoimprove.json` first. The compiler reads it, replaces `kinds.journey.argv`, and writes the whole file back as JSON with a two-space indent. Other fields keep their values but not their formatting.[^compiler]
2. Add `scripts/journey_gates/<skill>.py`. The file stem equals the skill directory name, so `hard-cheese.py`. Use `scripts/journey_gates/mold.py` as a template: imports from `journey_gates.common` go inside a `gate:strip` block, and the file ends with `emit(failures)`.[^template]
3. Add `journeys.json` and `journeys.md`.
4. Add the skill to exactly one tuple in `tests/python/test_journey_gates.py`: `GATE_SKILLS` or `CORE_LOOP_SKILLS`. For the latter, also add the skill to `SKILLS` in `test_journey_gates_core_loop.py`.
5. Run the compiler, then the checks in step 5. `test_compiler_derives_skills_from_the_gate_sources` fails when a gate source is in neither tuple.[^derive]

## What these checks do not prove

A valid case and a compiled grader do not show that the skill works. Only a live run can show how the agent responds to the case.

[^fields]: `tests/python/test_journey_evals.py:31,111-112`
[^ids]: `tests/python/test_journey_evals.py:107-108`
[^kind]: `tests/python/test_journey_evals.py:113-114`
[^request]: `tests/python/test_journey_evals.py:115-117`
[^turns]: `tests/python/test_journey_evals.py:118-121`
[^req]: `tests/python/test_journey_evals.py:122-124,212-219`
[^files]: `tests/python/test_journey_evals.py:30,125-134`
[^expected]: `tests/python/test_journey_evals.py:32,189-191`
[^criteria]: `tests/python/test_journey_evals.py:192-196`
[^criterion]: `tests/python/test_journey_evals.py:33,36,197-200,204`
[^ears]: `tests/python/test_journey_evals.py:38,172-175,201-203`
[^from]: `tests/python/test_journey_evals.py:39,205-208`
[^holdout]: `tests/python/test_journey_evals.py:26-29,137-151,160-169`
[^table]: `tests/python/test_journey_evals.py:35`; example at `skills/mold/evals/journeys.md:9-11`
[^cover]: `tests/python/test_journey_evals.py:212-219`
[^compiler]: `scripts/journey_gate_compiler.py:23-25,33-60,73-114`
[^emit]: `scripts/journey_gates/common.py:1198-1199`.
[^check]: `scripts/journey_gate_compiler.py:117-147`; `test_compiler_check_passes_on_the_repository` in `tests/python/test_journey_gates_core_loop.py`.
[^just]: `justfile:49-53,79,210`; `AGENTS.md`, "Single Quality Gate"
[^draft]: `skills/affinage/evals/autoimprove.json:3`, `skills/hard-cheese/evals/autoimprove.json:3`, `skills/melt/evals/autoimprove.json:3`
[^validate]: skillz `packages/skillz/src/skillz_experiments/_validate.py:210-212` (`if draft is not None:` guards the criteria check)
[^size]: `tests/python/test_journey_gates.py`, `test_compiled_gate_fits_one_argv_string`.
[^template]: `scripts/journey_gates/mold.py:1-40`; `scripts/journey_gate_compiler.py:63-70`
[^derive]: `tests/python/test_journey_gates.py`, `test_compiler_derives_skills_from_the_gate_sources`.

_Source: AGENTS.md, tests/python/test_journey_evals.py, test_journey_gates.py, test_journey_gates_core_loop.py, scripts/journey_gate_compiler.py, Skillz validate and plan at `1987dfb5` · Updated: 2026-12-27 · Supersedes: the example requirement in #1005_
