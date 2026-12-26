# Journey case authoring

A complete journey case change holds the case, its behavior-table row, one passing and one failing example, and a compiled gate that fits in one argument string. Check the actual verdict, not just the labels. A passing and failing trace pair demonstrates one distinction the gate can make. It cannot show that the judge applies each criterion correctly or that the agent will pass live.[^coverage]

The suite files live in `skills/<skill>/evals/`. Ordinary suites use `journeys.json`, `journeys.md`, and `journey-gates.json`. Chain suites use `chains.json`, `chains.md`, and `chain-gates.json`, and have separate synthetic gate tests. For the gate rules and trace formats, read [journey eval gates](./journey-eval-gates.md).

## 1. Write the case

Add one object to `journeys.json` for an ordinary case or `chains.json` for a handoff between skills. The tests apply the same case rules to the staged chain suite.[^chain]

- Allowed fields are `id`, `family`, `kind`, `request`, `brief`, `max_turns`, `requirements`, `files`, `expected`, `source`, `regression`. An unknown field fails.[^fields]
- `id` must be unique in the file.[^ids]
- `kind` must be `journey`. `source` must be `skill` or `session`.[^kind]
- `id`, `family`, `request`, and `brief` must be nonblank text. `request` must start with `/<skill>`.[^request]
- `max_turns` is optional and defaults to 8. When present, it must be an integer from 1 to 8.[^turns]
- `requirements` must be a nonempty list of ids from the behavior table (step 2). `expected` must be a nonempty object.[^req]
- `files` is optional at intake. Ordinary replay for Age, Cure, Plate, and Wheypoint requires a `files` field on every case. Every Age case must include `restore-repo.sh` (`tests/python/test_journey_gates_core_loop.py:29,54-55,300-303`; `tests/python/journey_cases.py:13-18`). Each file needs nonblank text. A path must be relative, with no `..` part and no part that starts with a dot. Its first part must not be `home`, `tmp`, `output`, `capture`, `answer.json`, `response-schema.json`, `AGENTS.md`, or `CLAUDE.md`. No part may be `AGENTS.md`.[^files]
- `expected` may hold only `must`, `must_not`, `questions`, `final_stop`, and `criteria`. It needs `must` or `must_not`.[^expected]
- `criteria` must be nonempty with unique ids. At least one criterion needs `must: true`. No test sets a maximum for `must` criteria.[^criteria]
- A criterion holds only `id`, `text`, `must`, and `from`. The `id` matches `^[A-Za-z0-9_.-]{1,64}$`. `must` is optional. When present it is `true` or `false`. The test compares it with `in (True, False)`, so a JSON `0` or `1` also passes.[^criterion]
- `text` is one EARS statement: an optional `WHEN`, `WHILE`, `IF`, or `WHERE` clause, then `THE <subject> SHALL <response>`. It holds exactly one `SHALL` outside backtick spans.[^ears]
- `from` is optional. A value such as `must:2` or `must_not:0` must point inside that list in `expected`.[^from]
- Use at least four scored families. Keep variants in the same family. The test uses the smallest family to estimate whether six holdout cases can remain after training and validation.[^holdout] It does not choose the validation family. Use the [planned split](./journey-eval-gates.md#intake-minimums) to identify development cases.

Two habits are conventions only. Case ids look like `<skill>-<family>-<number>`, for example `mold-mini-1`. Teaching cases use the family `teaching`. `test_journey_evals.py` checks neither.

## 2. Add the row to the behavior table

The behavior table in `journeys.md` or `chains.md` has the columns `ID`, `Behavior`, and `Cases`. A row starts with an id such as `` `MOLD-1` ``.[^table] `test_journeys_cover_the_behavior_suite` checks the table in both directions. The table needs at least one row and no repeated id. Every declared id must appear in some case's `requirements`. Every id a case cites must be declared.[^cover]

## 3. Add a passing and a failing example

Add objects to the JSON list in `journey-gates.json` for ordinary cases or `chain-gates.json` for chains. Each object supplies a trace and output for gate replay.

- `name`: a string that is unique in the file.
- `case`: the id of a case in the same skill.
- `output`: a map from path to full text. List only files that changed or are new. A file that equals the case file fails the schema test.
- `output_deleted`: optional. Each path must be a case file that is not hidden, is not listed twice, and is not also in `output`.
- `trace`: a list of event objects, in Claude stream-json or Codex App Server shape.
- `score`: 0 or 1. `fails`: a sorted list of unique fail codes. The score is 1 exactly when `fails` is empty.[^fixture]

The replay writes the case files, then the final tree under `output/`, then `trace/events.jsonl`. It runs the corresponding gate and expects exactly the recorded `score` and `fails`.[^replay]

Record the trace in the Claude shape. The ordinary replay tests run every Claude fixture a second time, converted to the Codex shape, and require the same verdict.[^both] Each ordinary suite also needs at least one native Codex trace. Age, Cure, Plate, and Wheypoint need a native Codex pass and a native Codex fail.[^native]

### What counts as a trace pair

A journey pair is two examples for the same case. The coverage check requires integer scores. It rejects unknown case ids and does not count malformed, empty or mixed-format traces.[^coverage] One scores 1 with no fail codes. One scores 0 with nonempty fail codes, and no code is `no-trace`. Both need a well-formed trace in a single format with an agent turn. The coverage check looks at the format of each trace separately. The proof stager in step 6 also requires both examples to use the same format.[^pair] The failing example should isolate one violation. A near miss of the passing example works best, as in the Press and Mold pairs.[^isolate]

A development journey is a case that the skillz plan lists as scored, from the seed suite, in the train or validation split.[^dev] Holdout cases are not development journeys. The proof check in step 6 uses the development cases.

At `cf6f57af`, the ordinary fixture inventory was 211 paired, 11 with one score only, and 103 with neither. At `e2e2ce36`, 328 of 338 ordinary cases had both scores and 10 had neither: five Mold cases and five Culture cases added in #990. At `63ba272a` (#1005), all 338 ordinary cases and 68 chain cases had both scores. The offline test requires a valid pass and fail for each case. Chain examples go in `chain-gates.json`; the test replays eligible examples against the staged chain gate and checks the exact score and fail codes. These examples are not live evidence.[^coverage] The stager in step 6 checks the single case and two example names you supply.

### Check why a chain example fails

For a chain case, replay compares **both** the score and the exact failure codes with the staged gate's result. Counting scores alone cannot detect a mislabeled trace. In the negative control for `chain-culture-to-mold-1`, the test copies the passing trace and output into the failing example without changing its label. Both labels remain, but replay rejects the verdict. Use a close failure that triggers the intended rule, not an unrelated error that also scores zero.[^counter]

## 4. Change a gate rule

For an ordinary gate, edit `scripts/journey_gates/<skill>.py`, or `scripts/journey_gates/common.py` for a shared rule. Then run `python3 scripts/journey_gate_compiler.py` and commit the regenerated `skills/<skill>/evals/autoimprove.json`. Never edit `kinds.journey.argv` by hand. The compiler joins `common.py` and the skill file, drops `gate:strip` blocks, and writes the result as `["python3", "-I", "-c", <source>]`.[^compiler] Pull request #956 is a worked example: it changed the Pasteurize gate source, its contract, `journeys.md`, and its tests together.

For a chain gate, edit `scripts/chain_gate.py`. The stager assembles the gate in a separate tree. Do not copy it into the ordinary contract.[^chain]

Keep the code stdlib only and Python 3.9 syntax. The gate prints one JSON line through `emit`.[^emit] See [journey eval gates](./journey-eval-gates.md) for the rule principles.

## 5. Run the offline checks

- `python3 scripts/journey_gate_compiler.py --check` exits 1 when a contract differs from its sources. It exits 2 on a source error, such as an unpaired strip marker or CRLF line endings.[^check]
- `python3 -m pytest tests/python/test_journey_evals.py` checks case rules, behavior-table coverage, pass and fail traces for every case, and replay verdicts for chain examples.[^coverage]
- `python3 -m pytest tests/python/test_journey_gates.py tests/python/test_journey_gates_core_loop.py` replays ordinary examples, checks the compiled source, and checks the size limit. Add `-k <name>` to narrow a run.
- `tests/python/test_chain_journeys.py` checks staging and the chain rules separately.[^chain]
- `just check` is the single quality gate in `AGENTS.md`. Its `test` step runs `just wedge-build` itself, then `pytest tests/python`.[^just] Run it before any commit.

These tests read the eval files under `skills/<skill>/evals/` and the gate sources under `scripts/`, not an archive, so they need no archive build.

## 6. Check the pair with the skillz proof check

`scripts/stage_journey_proofs.py` reads `journeys.json` and `journey-gates.json`, not `chain-gates.json`. It stages one ordinary development case and two named examples in a private temporary directory. It never runs the grader.[^stager] For a chain pair, use `test_journey_evals.py` in step 5 to [check the exact verdict](#check-why-a-chain-example-fails) instead.

If the target ships an archive, build it with `just wedge-build` first. Set `runner` to a trusted installed `skillz-experiment.pyz`. Use the seed from the measurement plan. The example uses `20261006`.

```bash
runner="$HOME/.agents/skills/skillz/scripts/skillz-experiment.pyz"
pair=$(python3 -I scripts/stage_journey_proofs.py --skillz "$runner" --seed 20261006 \
    --target skills/cheese --case cheese-route-6 --pass-sample cheese-pass-fast-receipt \
    --fail-sample cheese-fail-fixture-changed) || exit 1
```

All six options are required. The stager runs `skillz plan` for the journey kind and refuses a suite that does not pass. It also refuses a contract that is not `approved`, and a case that is not a scored development journey.[^plan] It prints the directory. The directory holds `<skill>/SKILL.md`, the contract, `evals/proofs/pass` and `evals/proofs/fail`, and a `draft.json` with one case.[^layout] Pull request #953 made it create an empty `output/` directory for a run with no final files.

Then run the grader check, which is a separate command. Read the gate source first, and run it only for a trusted grader in an offline sandbox:

```bash
python3 -I "$runner" test --target "$pair/cheese" --draft "$pair/draft.json" \
    --kind journey --case cheese-route-6 --check-proofs
```

The check passes when the pass example scores 1 and the fail example scores 0. Swap the two references to test the check: both examples should then report a score mismatch.[^swap] Discard the temporary directory after use. Neither command tests current agent behavior.

The skillz command proof runs the selected grader on the examples, not the judge.[^proofs] The recorded checks report no live calls.[^nolive] For **score history**, use the original target and matching companions with the saved baseline, not the temporary proof target. A history lookup checks neither example. It is not a new attempt.[^history]

`--check-proofs` needs an approved contract.[^approved] At `d7b0c741`, the contracts for Affinage, Hard-cheese, and Melt were `draft`, so they did not qualify.[^draft] See [draft grader rules](../draft-grader-rules.md).

For criteria: skillz `validate` checks criteria only when you pass `--draft`.[^validate] See [journey eval gates](./journey-eval-gates.md) for how to check criteria without a draft.

## 7. Stay under the size limit

`test_compiled_gate_fits_one_argv_string` requires `kinds.journey.argv[3]` to be under 65,536 UTF-8 bytes for every gate skill.[^size] Measured at commit `e2e2ce36` as the UTF-8 byte length of `kinds.journey.argv[3]`, the five largest gates are:

- plate: 65,511 bytes
- affinage: 65,470 bytes
- hard-cheese: 64,883 bytes
- age: 64,766 bytes
- wheypoint: 61,315 bytes

Plate is the largest and can grow by 24 bytes while staying below the limit. At `ea4560f7`, Melt was 65,533 bytes. Pull request #991 shortened its indentation, bringing it to 55,684 bytes without changing the limit or gate logic. The compiler drops `gate:strip` blocks and comment-only lines for every gate. It also shortens leading indentation for Affinage, Hard-cheese, and Melt.[^compiler]

When a gate is near the limit, write notes as comments, not docstrings. A docstring stays in the compiled string, and a comment line does not. Code added to `common.py` costs every gate, because every gate includes all of it. Keep code in `<skill>.py` unless many gates need it. Adding a skill to the shortened-indentation list changes its contract. It needs a compiler change (`scripts/journey_gate_compiler.py:99`) and a matching test change (`tests/python/test_journey_gates.py:2217`).

## 8. Add a gate for a new skill

1. Add `skills/<skill>/evals/autoimprove.json` first. The compiler reads it, replaces `kinds.journey.argv`, and writes the whole file back as JSON with a two-space indent. Other fields keep their values but not their formatting.[^compiler]
2. Add `scripts/journey_gates/<skill>.py`. The file stem equals the skill directory name, so `hard-cheese.py`. Use `scripts/journey_gates/mold.py` as a template: imports from `journey_gates.common` go inside a `gate:strip` block, and the file ends with `emit(failures)`.[^template]
3. Add `journeys.json`, `journeys.md`, and `journey-gates.json`.
4. Add the skill to exactly one tuple in `tests/python/test_journey_gates.py`. Use `GATE_SKILLS` (lines 41-52) when that file replays the examples. Use `CORE_LOOP_SKILLS` (line 55) when `test_journey_gates_core_loop.py` replays them, and then also add the skill to `SKILLS` in `test_journey_gates_core_loop.py` (line 29).
5. Run the compiler, then the checks in step 5. `test_compiler_derives_skills_from_the_gate_sources` fails when a gate source is in neither tuple.[^derive]

## What these checks do not prove

These checks test the case format, the compiled grader, and the recorded examples. They do not test how an agent behaves on a case. Chain cases live in `evals/chains.json`. See [journey eval gates](./journey-eval-gates.md).

[^fields]: `tests/python/test_journey_evals.py:37,117-118`
[^ids]: `tests/python/test_journey_evals.py:113-114`
[^kind]: `tests/python/test_journey_evals.py:119-120`
[^request]: `tests/python/test_journey_evals.py:121-123`
[^turns]: `tests/python/test_journey_evals.py:124-127`
[^req]: `tests/python/test_journey_evals.py:128-130,218-225`
[^files]: `tests/python/test_journey_evals.py:36,131-140`
[^expected]: `tests/python/test_journey_evals.py:38,195-197`
[^criteria]: `tests/python/test_journey_evals.py:198-202`
[^criterion]: `tests/python/test_journey_evals.py:39,42,203-206,210`
[^ears]: `tests/python/test_journey_evals.py:44,178-181,207-209`
[^from]: `tests/python/test_journey_evals.py:45,211-214`
[^holdout]: `tests/python/test_journey_evals.py:32-35,143-157,166-175`
[^chain]: `scripts/stage_chain_suite.py:103-123,166-171,268-283`; `tests/python/test_chain_journeys.py:69-75`; `tests/python/test_journey_evals.py:342-375`.
[^table]: `tests/python/test_journey_evals.py:41`; example at `skills/mold/evals/journeys.md:9-11`
[^cover]: `tests/python/test_journey_evals.py:218-225`
[^fixture]: `tests/python/test_journey_gates.py:1292-1293,1450-1468`; `tests/python/test_journey_gates_core_loop.py:30-31,254-266`; the unique-name rule is at `test_journey_gates.py:1471-1477`
[^replay]: `tests/python/test_journey_gates.py:1318-1335,1430-1436`; `tests/python/test_journey_gates_core_loop.py:69-85,182-188`
[^both]: `tests/python/test_journey_gates.py:1439-1447`; `tests/python/test_journey_gates_core_loop.py:106-139,191-196`
[^native]: `tests/python/test_journey_gates.py:1471-1477` (any native Codex trace, skills in `GATE_SKILLS`); `tests/python/test_journey_gates_core_loop.py:269-276` (native pass and fail, `SKILLS` at line 29)
[^pair]: `scripts/stage_journey_proofs.py:213-224,257-264`
[^isolate]: Pull request #949 and #950 bodies, "Non-obvious changes" and "What changed"
[^dev]: `scripts/stage_journey_proofs.py:92-113`; pull request #940 body ("At seed `20261006`")
[^coverage]: `tests/python/test_journey_evals.py:310-375`; #1005 (`63ba272a`).
[^counter]: `tests/python/test_journey_evals.py:342-360,402-418`; ordinary replay checks the same verdict fields in `tests/python/test_journey_gates.py:1431-1437`.
[^history]: `scripts/stage_journey_proofs.py:18-26`; #943 (`416caf08`).
[^compiler]: `scripts/journey_gate_compiler.py:23-25,33-60,73-114`
[^emit]: `scripts/journey_gates/common.py:1198-1199`; `tests/python/test_journey_gates.py:352-366`
[^check]: `scripts/journey_gate_compiler.py:117-147`; `tests/python/test_journey_gates.py:369`; `tests/python/test_journey_gates_core_loop.py:172-179`
[^just]: `justfile:49-53,79,210`; `AGENTS.md`, "Single Quality Gate"
[^stager]: `scripts/stage_journey_proofs.py:1-28,240-264,292-309`
[^plan]: `scripts/stage_journey_proofs.py:92-113,243-249`
[^layout]: `scripts/stage_journey_proofs.py:265-289`
[^swap]: Pull request #931 body ("Reversing the proof references produced both expected score mismatches"); pull request #940 body
[^proofs]: skillz `skills/skillz/references/development-test.md:25-30`
[^nolive]: Pull request #943 body ("zero live calls") and pull request #953 body ("No live calls")
[^approved]: skillz `skills/skillz/references/development-test.md:13-14`; skillz `packages/skillz/src/skillz_experiments/_validate.py:57-58`; `scripts/stage_journey_proofs.py:243-244`
[^draft]: `skills/affinage/evals/autoimprove.json:3`, `skills/hard-cheese/evals/autoimprove.json:3`, `skills/melt/evals/autoimprove.json:3`
[^validate]: skillz `packages/skillz/src/skillz_experiments/_validate.py:210-212` (`if draft is not None:` guards the criteria check)
[^size]: `tests/python/test_journey_gates.py:57,2206-2208`
[^template]: `scripts/journey_gates/mold.py:1-40`; `scripts/journey_gate_compiler.py:63-70`
[^derive]: `tests/python/test_journey_gates.py:2171-2175`

_Source: tests/python/test_journey_evals.py, test_journey_gates.py, test_journey_gates_core_loop.py, scripts/stage_journey_proofs.py, scripts/journey_gate_compiler.py, pull requests #931 to #956 and #1005, skillz development-test reference · Updated: 2026-12-26 · Supersedes: treating the capacity check as the planned split_
