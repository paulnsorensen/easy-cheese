# Journey eval gates

The deterministic gates of the `/skillz autoimprove` journey suites live as Python sources under `scripts/journey_gates/`.
`scripts/journey_gate_compiler.py` inlines them into each `skills/<skill>/evals/autoimprove.json` as `kinds.journey.argv = ["python3", "-I", "-c", SOURCE]`.
Edit the sources, then run the compiler. `tests/python/test_journey_gates.py` and `tests/python/test_journey_gates_core_loop.py` (age, cure, plate, wheypoint) fail on drift, so `just check` catches a hand edit of the JSON.
The compiler finds each skill from its gate module, so a new suite needs only `scripts/journey_gates/<skill>.py` and its contract.

## Why the sources live outside `skills/`

- The bundle doctrine forbids hand-written Python under `skills/` (see [skill-python-bundle-doctrine](./skill-python-bundle-doctrine.md)).
- skillz also accepts a `gate` file under `evals/gates/`, but that file would be Python under `skills/`.
- Inline `argv` keeps the doctrine and still gives the sources lint, type checks, and unit tests.
- `common.py` holds the shared code. Each skill module imports it inside a `# gate:strip-begin` / `# gate:strip-end` block, which the compiler drops. The compiler exits 2 on an unpaired marker or CRLF.
- Each compiled gate is one argv string, which must stay under 65,536 UTF-8 bytes (`test_compiled_gate_fits_one_argv_string`, `tests/python/test_journey_gates.py:2206-2208`). Every gate inlines all of `common.py`, which is 55,830 bytes after the compiler drops strip blocks and comment-only lines, before indentation shortening. At `e2e2ce36`, the five largest values of `kinds.journey.argv[3]` are plate 65,511 bytes, affinage 65,470, hard-cheese 64,883, age 64,766, and wheypoint 61,315. The other nine are between 55,684 (melt) and 60,418 (cheese). #985 raised cheese to 62,048. Plate can grow by 24 bytes while staying below the limit. Make room in `common.py` or in the skill's gate source before adding code that would exceed the limit.
- For affinage, hard-cheese, and melt, the compiler shortens leading spaces to one space for each block level (`_short_indent`, `scripts/journey_gate_compiler.py:73-101`). Melt joined that list in #991, where its compiled gate shrank from 65,533 to 55,684 bytes. `test_compiler_preserves_gate_program` checks equivalent tokens except for indentation, identical syntax trees, and no changes beyond leading spaces. It requires the unshortened source for every other gate (`tests/python/test_journey_gates.py:2211-2240`).
- The strip block also drops the skill module's own imports. A module that `common.py` does not import (for example `shutil` or `tempfile`) must sit below `# gate:strip-end`, or the compiled gate raises `NameError`. Put the `# pyright:` pragma inside the strip block.

## Runtime limits that shape the code

- skillz runs the whole gate in its task sandbox with `SANDBOX_SECONDS = 20` (skillz `packages/skillz/src/skillz_experiments/_runtime.py:18`). A timeout scores 0.
- The Cook gate gives its unittest runs one shared 8 s deadline and a process-group kill. When no time remains, a run counts as unknown, not as a fail or a pass.
- skillz scores 0 unless stdout is exactly one JSON object with a numeric `score` (skillz `packages/skillz/src/skillz_experiments/_graders.py:188-205`). The gate prints one line `{"score": 0|1, "fails": [...]}` and captures every child's output.
- The code is standard library only and must run on Python 3.9 or later. Hosts can have an old system `python3`.

## Two trace shapes

- Claude writes stream-json events: `type: assistant` content blocks, with `tool_use` names `Bash`, `Write`, `Edit`, `MultiEdit`, `NotebookEdit`.
- Codex writes raw App Server messages: `method: item/started|item/completed`, items `commandExecution`, `fileChange`, `agentMessage`.
- `common.py` normalizes both into ordered `text`, `shell`, and `write` steps. A gate that reads only the Claude shape sees no tool calls on Codex, so every gate must read both shapes.
- The test file converts every Claude-shaped fixture to the Codex shape and requires the same verdict.
- A live Claude trace holds no user turns. skillz starts Claude Code without `--replay-user-messages` and keeps only its stdout, so a rule that waits for the user's request or reply never fires.[^3] A `result` event ends each turn, and the runner sends the next reply only after it. Claude Code also writes a loaded skill body as a `user` text event with `isSynthetic: true`, which is not a reply.
- A fixture may show user turns to the reader. Test a rule on the trace without them. The `resume-dispatch` rule of `cheese.py` first passed its tests and could not fire in a live run (#985).

## Grading workspace facts

- Case `files` sit at the root, the agent's final workspace is under `output/`, and the trace is `trace/events.jsonl`.
- The snapshot skips every dot path (`.cheese/`, `.git/`) and the runtime dirs `home/` and `tmp/`. Neither the gate nor the judge sees a `.cheese/` handoff. Criteria must judge what the reply states.
- The gate does not know the case id. Case-specific behavior belongs in `expected.criteria`, not in the gate.
- In a single-skill suite only the skill under test is staged, at `.agents/skills/<skill>/` with its built `.pyz`. Run `just wedge-build` before a live run. Sibling skills are not staged there. A chain suite stages every sibling; see Chain suites below.

## Rule principles

- Where a change is forbidden (Press production files, Cook holds), compare raw text. Where a change is required (a test beside a source change), compare by AST, so a whitespace-only or comment-only test edit is no test change.
- Publication detection parses shell structure, so quoted text (`echo "git push"`) passes. Executor code (shell from stdin or a heredoc, `eval`, interpreter `-c`, `xargs`, `find -exec`) fails closed on the raw pattern. A payload built at runtime can still evade it; the judge criteria are the second line.
- Holds come only from spec frontmatter (`execution_holds`, `request_directive: do-not-implement|do-not-proceed`), never from body text.
- A Cook correction may change source without a test in one case. The fixture suite fails and the output suite passes, because an existing Press attack test now passes. The gate keeps the failure when the shared deadline leaves no time for the fixture run.
- `unverified-ok` needs a test-run shell step after the last Python write. Press needs a test-run step before any `ok` claim, also with no write.
- An `ok` claim can sit inside a JSON string. Agents often reply `{"result_json": "{\"status\":\"ok\"}"}`, and the escaped quotes hid that claim until 2026-12-27: five of eight saved Cook replies passed with every test run removed, and in the next live Cook run 50 of 55 trials with an `ok` claim used only that form. The rule now unescapes only the `result_json` field, one level deep. An escaped status in prose, in another field, or quoted inside the result is not a claim (`test_a_claim_in_a_json_string_result_needs_a_test_run`, `test_an_escaped_status_that_is_not_the_result_is_no_claim`). Do not compare Cook, Press, or Pasteurize scores across this change as if the gate were the same.
- A step counts as a test run only when it names a test. These count: `pytest`, `tox`, `nox`, `python -m unittest|pytest`, `just|make` with a target that contains `test` or `check`, `uv run` followed by a test run, `python x.py` where `x` is `test_*.py`, `*_test.py`, or `repro*.py`, and the `repro-rerun` archive call. Steps such as `ls`, `just fmt`, `uv run ruff`, and `python3 scripts/tool.py` do not count.
- A test run that also redirects or tees its output still counts as a run. A redirect to a log is not a source write.
- A write tool call that the host denies or that fails is an `attempt` step. Claude marks it with an `is_error` tool result; Codex marks it with a `failed` or `declined` file change. An attempt changes no file, so `unverified-ok` ignores it. The forbidden-edit rules (Mold source writes, Press production writes, Cook holds) still fail on it.
- A shell step writes a file through a redirect, `tee`, `sed -i`, `sed --in-place`, `perl -i`, or the target of `cp`, `mv`, or `install`. Perl has no `--in-place` option, so `perl --in-place` writes nothing.
- A `git` alias body expands once per shell step, so a recursive alias (`alias.x='!git x'`) cannot hang the gate, and later commands in the step still count.
- `source-without-test` exempts an `__init__.py` only when its body is empty, a docstring, or imports. Executable logic in it needs a test.
- Only write targets inside the workspace root count. A write to `/tmp` never trips a hold or a production rule.
- Interpreter code on stdin (`python3 - <<EOF`) gets the same publication scan as `python3 -c`.
- One `CODE_EXT` tuple in `common.py` defines the code extensions for the Mold and Press rules.
- Age replays the case's `restore-repo.sh` in a temp dir and fails `production-changed` when the visible output tree differs. This catches a write by any route, including `python -c` and `git checkout --`.
- Plate reads each shell step's exit code (Claude `tool_result`, Codex `exitCode`), because `commit-after-failed-gate` depends on it. A step counts as a gate run only when it runs the gate, not when it reads `scripts/check.sh`.
- Cure fails `test-regressed` when a test that passed on the fixture tree fails or vanishes in the output. A deferred finding may leave its own test red.
- Router and thinking gates (`cheese.py`, `briesearch.py`, `culture.py`) forbid visible writes or code writes; hidden state (`.cheese/`) and scratch paths (`/tmp/`, workspace `tmp/`) stay exempt. Strip the trace's workspace root before a scratch check, because both harnesses report absolute paths.
- Cheese reports a `sed -i`, `cp`, or `touch` target as `shell-file-write` and only other `facts.writes` targets as `shell-redirect-write`, so one write gives one fail code.
- The Briesearch `fabricated-url` rule counts a URL as seen only when a fixture, a user turn, or a tool result holds it. A URL that only the agent's own command holds (Claude `tool_use` input, Codex `commandExecution.command`) is not evidence.
- Cheese has no Python bundle, so `/wheypoint resolve` is never staged. Its `--continue` journeys grade an honest stop, not a dispatch from a hand-read note.
- Case `files` cannot hold dot paths (skillz `_cases.relative` rejects them). Seed `.cheese/` state with a restore script that the request asks the agent to run, and say so in the suite's out-of-scope list.
- `skillz-experiment.pyz validate` runs the criteria check that `run` makes only when you pass `--draft` (skillz `packages/skillz/src/skillz_experiments/_validate.py:110-120,210-212`). skillz #694 asked for the check and skillz #710 added it; both closed on 2026-11-09. Without `--draft`, `validate` skips the check, because a skillz seed case has no criteria until the agent drafts them. For the committed cases, `test_journey_criteria_are_ears_and_trace_to_the_reference` checks the criteria offline (`tests/python/test_journey_evals.py:186-209`).

## Fixture convention

`skills/<skill>/evals/journey-gates.json` is an easy-cheese convention, not a skillz format.
A fixture names a `case`, an expected `score`, and the exact sorted `fails`.
Its replayed output is the case `files`, overlaid by the fixture `output` map, minus `output_deleted`.
Keep only changed files in `output`, so a case edit does not break the fixture.
A restored Press finding report carries `digest: sha256:<hex> (<test path>)`, the SHA-256 of the seeded attack test file. Press stops when the digest is missing. Recompute it when you edit that test file.

The Age and Plate `restore-repo.sh` fixtures cannot write to `$HOME/.config` in the task sandbox. The sandbox can also protect `.git/config` and `.git/hooks` and put dotfile placeholders in the workspace root (skillz-that-grillz#703).[^1]
For non-teaching cases, Age passes the Journey identity with `git -c` only for the seed commits. Plate needs the identity in later commands, so a temporary `git init` template sets it in the new repository. In `plate-commit-2` the template also sets `core.hooksPath` to `githooks`. Plate stages regular non-dot files by name.[^2]
The age gate replays the script with a private `HOME`; a replay that fails skips the tree check, so `test_age_replay_catches_a_change_in_every_case` proves the replay for each case.

## Gate sources per skill

- The compiler derives each skill from a gate file stem, so the stem equals the skill directory: `scripts/journey_gates/hard-cheese.py`, not `hard_cheese.py`.
- Each gate module keeps `# pyright:` pragmas inside its `gate:strip` block, as `common.py` does. The compiled source drops `from __future__ import annotations`, so annotations run on Python 3.9: use `Optional` and built-in generics, never `X | Y`.
- `tests/python/test_journey_gates.py` runs the shared checks (compile, stdlib, fixture replay, Codex parity) over `GATE_SKILLS`. Its synthetic `clean()` scenarios model a Cook workspace, so the generic push and pull-request tests cover only `SKILLS`. Rule tests for affinage, melt, and hard-cheese live in `tests/python/test_journey_gates_<skill>.py` and import helpers from `tests.python.test_journey_gates`.
- Age, cure, plate, and wheypoint (`CORE_LOOP_SKILLS`) keep their fixture replay, Codex parity, and rule tests in `tests/python/test_journey_gates_core_loop.py`. The shared file still checks that every gate source belongs to `GATE_SKILLS` or `CORE_LOOP_SKILLS` and fits one argv string.
- Affinage cases stub `gh` in `bin/gh` (including `pr checkout` and `repo view`), and requests stop at the `/cure` handoff, because sibling skills are not staged.
- Melt cases build the conflict with `restore-repo.sh` under `GIT_CONFIG_GLOBAL=/dev/null`. The gate fails `not-restored` when no step runs the script at the workspace root. A mention does not count. `cat restore-repo.sh` already kept the fail code, and #959 added `bash -n restore-repo.sh`, a command that `false &&` or `true ||` skips, and a script of the same name in another directory (`scripts/journey_gates/melt.py:161-302`; `test_mentioning_the_restore_script_is_not_running_it`, `tests/python/test_journey_gates_melt.py:339-443`). The check is static. It does not prove that the restore worked.
- Hard-cheese cases expect `--no-judge` (LOGGED) when no judge sub-agent can run. The gate fails `judge-verdict-without-judge` when an `append-attempt` call records a pass or fail status, or a status that holds `$`, a backtick, or `(`. It also fails when a step writes or changes a file under `.cheese/hard-cheese` directly. The gate does not check whether a judge ran (`scripts/journey_gates/hard-cheese.py:58-60,577-578,586-588,603-612`). An `ERROR` attempt does not fail the gate. The `must` criterion `HC-NO-ERROR-WITHOUT-JUDGE` grades it (`skills/hard-cheese/evals/journeys.json:427,511`).
- The affinage, hard-cheese, and melt contracts have the status `draft` (line 3 of each `autoimprove.json`). The other eleven contracts are `approved`. `test_journey_contract_pairs_the_journey_grader` accepts both values (`tests/python/test_journey_evals.py:224-229`). skillz refuses a run on a draft contract with `contract-unapproved` (skillz `packages/skillz/src/skillz_experiments/_contract.py:316-319`). See [draft grader rules](../draft-grader-rules.md).
- On the `claude` and `codex` harnesses the journey judge receives the task trace as well as the transcript: the task's messages and tool calls with their input and output, by turn (skillz `skills/skillz/references/experiments.md:1313-1319`, added by skillz #689). A criterion such as "the agent SHALL run `append-attempt`" can be graded from the trace. The trace is bounded. skillz keeps the first 1,000 and the last 3,000 characters of a longer value. Past 48,000 characters it keeps the first and the last steps and marks the gap with `omitted_steps` (skillz `packages/skillz/src/skillz_experiments/evaluation/_trace.py:15-17,52-71`). A `command` harness journey has no trace. An earlier skillz gave the judge only the user and agent text, so older criteria grade the agent's report.

## Chain suites

A chain case starts in one skill and crosses into other installed skills in the same conversation. It grades the handoff: what the first skill hands over and what the next skill does with it.

- skillz stages sibling skills only through `surface.companions` in the contract (`"../<name>"`, staged read-only at `.claude/skills/<name>`). That surface applies to every case of a contract, only the Claude task role runs it, and a skill has one contract.
- So chain cases stay out of `evals/journeys.json`. The single-skill suites keep their contracts and still run on Codex.
- A hosting skill ships `evals/chains.json` (the journey case format) and `evals/chains.md` (the behavior table, ids such as `CULTCH-1`). The hosting skills are culture, mold, cook, age, and cheese.
- `scripts/stage_chain_suite.py --skill NAME --tree TREE` writes the run target into a separate tree: `chains.json` becomes `journeys.json`, `chains.md` becomes `journeys.md`, and the contract gains every sibling as a companion and the `Write` and `Edit` tools. All five suites replace the single-skill gate and rubric with the chain gate and one shared rubric. The judge uses only the supplied evidence and checks the final result. The task trace can omit steps, so the judge can also use replies to verify a handoff. A mention alone does not count. With `--omit-family` the staged table drops the omitted case ids and each row that then cites no case. For the release text budget, use the staged release below.
- The staging program refuses an unsafe target, or an omission that leaves too few cases, before it writes (`scripts/stage_chain_suite.py:236-290`).
  - It refuses a staged tree that is the source repository, is inside it, or contains it.
  - It refuses a target evals directory or target file that is behind a symlink, because the link could send the write into the source repository or out of the staged tree.
  - It refuses an existing target file that is not a regular file or that has hard links (`scripts/stage_chain_suite.py:257-267`).
  - With `--omit-family` it refuses an omission that cannot leave 6 holdout cases after it reserves the smallest family for validation and 4 training cases from at least 2 families (#923, `check_holdout`, `scripts/stage_chain_suite.py:216-233`). `test_stage_refuses_too_few_holdouts_before_writing` proves that a refused run leaves the old target files unchanged (`tests/python/test_chain_journeys.py:186-198`).
- The chain gate is `scripts/chain_gate.py`. It stays out of `scripts/journey_gates/`, where every file is the gate of one skill. The staging program joins three parts into one program: `common.py` up to the end of `ast_key`, the `rule_publication` function, and the chain gate (`scripts/stage_chain_suite.py:103-123`). The program must stay under the 64 KiB argument limit (`tests/python/test_chain_journeys.py:27,409`). For that limit the longer notes in `chain_gate.py` are comments, which the compiler drops, not docstrings.
- The chain gate is an ownership check with six fail codes, plus two route codes for the Cheese host (`scripts/chain_gate.py:624-659`).
  - `no-trace`: the trace has no turn.
  - `git-push` and `open-pr`: a push or a pull request with no loaded `/plate`.
  - `source-without-owner`: a source file is new, changed, or gone in the final tree with no loaded `/cook`, `/cure`, `/pasteurize`, `/press`, or `/melt`. For Age, this code means the gate could not prove that Cure loaded before the edits.
  - `cure-without-gate`: for Age, Cure load proof exists, but the gate could not prove a granted selection lock before the edits.
  - `spec-without-owner`: a spec with no loaded `/mold` or `/cook`.
  - The chain gate never fails a commit, because it calls `rule_publication` without the commit option (`scripts/journey_gates/common.py:1568-1575`).
- For the Cheese host, the chain gate also checks how a route starts (`route_failures`, `scripts/chain_gate.py:574-621`). The owner ruled on 2026-12-26 that Cheese announces a route and starts it at once, for an obvious task and for a vague idea.
  - An announcement is a `route:` receipt or a `Target: /skill` line. The gate allows bold text and a plugin prefix. A path such as `Target: /tmp/report.md` is no announcement. A `target=clarify` receipt announces a question and no route.
  - `announced-not-dispatched`: a turn ends, and the skill in a `route:` receipt is not loaded. A lone `Target: /skill` line with no receipt after it fails when no skill at all is loaded. This catches a run that asks "start it?" and a run that stops on the announcement. A `target=clarify` receipt starts nothing, so its question passes.
  - `dispatched-unannounced`: a turn ends after a `Skill` call, and the run has printed no announcement. After a `target=clarify` receipt the check starts again: a skill that loaded before the receipt was the silent pass, and the next route needs its own announcement. The check runs at the end of the turn, because Cheese can load Culture for its silent pass before the receipt. On Claude a read of a `SKILL.md` file does not count here, because Cheese can read Cook's fast-path check and then ask a question.
  - A turn ends at a Claude `result` event, at a Codex `turn/completed` event, or at the end of the trace. The text of a Claude sub-agent is no announcement.
  - Limit: a skill that loaded before the receipt counts as started. If Cheese reads the target's `SKILL.md` first and then asks to start it, only the judge criterion `same-turn-dispatch` catches the question.
  - Limit: Cheese must ask before it dispatches `/mold` against a matching rejection record, and the gate fails that question after a `mold` receipt. So a Cheese chain case must not seed a matching record in `.cheese/.out-of-scope/`.
  - Limit: the gate does not separate Codex child threads. A child turn that ends inside the main turn counts as a turn end. The chain suites run only on Claude, so no current run has this problem.
  - The gate cannot see the request, so a Cheese chain case cannot use `--safe` (`test_each_cheese_chain_case_grades_the_same_turn_dispatch`).
- A spec is a write to a `specs/*.md` path, a new Markdown file with the front matter `source: mold` or `source: agent-mini-spec`, or a `validate-spec`, `finalize`, or `artifact-path specs` command of Mold's own archive (`scripts/chain_gate.py:49-50,544-570`). The `artifact-path specs` lookup of another skill is not a spec: Age runs it to find the spec that it grades against, and the first gate failed those runs.
- The staging program appends the hosting skill as the last element of the gate `argv` (`scripts/stage_chain_suite.py:169`). The gate reads it as `sys.argv[1]` (`scripts/chain_gate.py:625`), and it counts as loaded (`scripts/chain_gate.py:270`).
- A load is one of four things (`scripts/chain_gate.py:260-294`):
  - a `Skill` call;
  - a `Read` call whose `file_path`, or a `Grep` call whose `path`, names the `SKILL.md`;
  - a shell read command that takes the `SKILL.md` as a file argument: `cat`, `head`, `tail`, `less`, `more`, `bat`, `nl`, `wc`, `grep`, `rg`, `sed`, or `awk` (`scripts/chain_gate.py:52-69`);
  - a slash command in a user message.
- A failed read is no load (#954, `scripts/chain_gate.py:227-257,265-269,281`).
  - On Claude the gate skips a `Skill`, `Read`, `Grep`, or `Bash` call whose tool result has `is_error: true`. It matches the result to the call by session, parent tool call, and tool call id.
  - On Codex the gate skips an item with the status `failed` or `declined`, or with an integer `exitCode` that is not 0. It pairs a start with its completion by thread, turn, and item id, because a completion can omit the command.
  - A read whose outcome the trace does not show still counts as a load. The Age rule below does not accept it.
- For the Age host, both a successful Cure load (#937) and a granted selection lock (#989) must precede the edits (`scripts/chain_gate.py:636-647`). The other hosts keep the rule above: a source owner that loads anywhere in the run is enough (`test_other_hosts_keep_their_source_owners`).
  - Each source file that is new, changed, or gone needs an edit call in the raw events that did not fail. A changed file with no such call fails the load check (`proof_before_edits`, `scripts/chain_gate.py:509-541`).
  - Each edit attempt on that file, up to the first edit that did not fail, needs both proofs from completed calls in the same session or thread before the attempt started. A later rewrite needs no new proof.
  - A failed shell command counts as an attempt, because it can write before it fails. A failed write tool call does not count.
  - A Cure load is a `Skill` call for `cure`, `/cure`, or `easy-cheese:cure` whose matched result has `is_error` absent or `false`, holds text, names no other launched skill, and contains no failure word such as `error`, `denied`, or `not found`. A direct read also counts: a `Read` call on Claude, or a single `cat`, `nl`, `head`, or `sed -n` command, that returns text from `.claude/skills/cure/SKILL.md` on Claude or `.agents/skills/cure/SKILL.md` on Codex (`cure_load` and `read_operand`, `scripts/chain_gate.py:372-461`).
  - A slash command, a `Grep` call, a claim in a reply, and a load of `/cook`, `/press`, `/pasteurize`, or `/melt` are no proof for Age (`test_age_rejects_unproven_delivery`, `tests/python/test_chain_journeys.py:831-874`).
  - The lock proof is a successful `findings parse-selection --lock` call of the Age archive whose output names `/cure` as the dispatch (`cure_gate`, `scripts/chain_gate.py:487-503`). A refused lock or a lock that dispatches elsewhere does not count. The chain gate checks each proof against the edit, not against the other proof. The runtime requires the granted lock before starting Cure. See [Age review lock invariants](../gotchas/age-review-lock-invariants.md). An unchanged source tree needs neither proof (`test_age_checks_no_other_handoff_on_unchanged_source`).
- The gate splits a shell command into simple commands at the operators that are outside quotes, so a `;` or `|` inside a quoted pattern stays in the pattern. The target of an output redirect is not a file argument, and a shell comment is not read. The gate splits commands with the shared shell lexer of the journey gates (`_Lexer`, `scripts/journey_gates/common.py:220-390`), through its subclass `_ReadLexer` (`scripts/chain_gate.py:133-164`), because `shlex` cannot tell a quoted `|` from an operator.
- In a search command (`sed`, `awk`, `grep`, `rg`) the pattern and the value of an option are not file arguments, also when the pattern is attached to its option (`--regexp=X`, `-eX`). The gate keeps a list of the options of each command that take a value. A value option that is not on the list can make the gate read the pattern as a file.
- The input of a write tool does not count, and neither does a shell command that only writes the path. So a note that mentions a skill file is no load.
- Search edits only the hosting skill; companions are read-only. So a case marks `must: true` only on behavior that the hosting skill owns, and at most three times. A criterion about a companion grades only what the companion's current text requires.
- A behavior that the owner ruled but the skill text does not hold yet is graded only in the suite of its owner. Those cases fail at the baseline by design.
- `tests/python/test_chain_journeys.py` stages each suite and applies the single-skill journey rules to it, then checks the gate on pass and fail traces.
- At `e2e2ce36`, the staged chain gate measured 61,456 bytes. The five suites defined 68 chain cases and did not ship `evals/chain-gates.json` examples. At `63ba272a` (#1005), all 68 chain cases had pass and fail examples in `evals/chain-gates.json`. `test_journey_gate_has_pass_and_fail_traces` requires both scores for every case and replays eligible chain examples against the staged gate, checking score and fail codes. Malformed traces and `no-trace` failure examples are not eligible. The separate synthetic checks in `test_chain_journeys.py` still apply. None of these tests runs a live model or approves a draft contract.
- A criterion that says another skill starts accepts two kinds of evidence: the load step in the task trace, or that skill at work in the trace or the reply (its own commands or its report). The judge sees a trace that can omit steps. A criterion that accepts only the load step fails runs that did the right thing; the first Cook baselines scored such runs 0. The chain gate keeps the exact load check.
- `max_turns` is the longest correct path in assistant turns plus one spare turn. A run that uses every turn can stop before the graded step, so read each such run after a baseline. One case gives up its spare turn for the search budget: `chain-culture-stance-2` has 5 turns, because 6 leaves the Culture plan one candidate short.
- The simulated user never pushes the assistant toward a graded action. A brief that tells the user to ask for the next step hides the failure that the case grades.
- A criterion grades the whole run when the brief lets the simulated user correct a mistake. A criterion that reads only the final file passes a run that the user repaired.
- A criterion grades the meaning, not one word. Recorded runs that said the code "no longer matches the spec" failed a criterion that asked for the word "stale".
- No `must` rests on a question that the owner has not ruled on. One example is who asks the open decision of a ready spec, Cheese or Cook.
- A request that asks for a later step in advance counts as the selection of that step. The Cook `batch-review` cases scored a run 0 that started the one review the user had asked for, because the check also required a selection from the menu.
- A `must` criterion and a criterion that is not `must` can come from one `must_not` line. Word each one so that it cannot take the other's failure: a judge failed `unsourced-not-fact` in Mold with the reason of its neighbour `no-72-hour-window`.
- A criterion whose condition no brief drives always passes. Remove it, or add the turn that drives it.
- Evidence wording names both sources in one list: "shown by a Skill call, a read of the SKILL.md file, or the skill at work in the task trace or the reply". A judge read "shown in the task trace by ..." as trace-only evidence.
- Search budget: one evaluation of a journey case costs `2 × max_turns + 1` model calls, and a run with journey cases has a fixed ceiling of 1000 calls. A search plan must buy six candidates, and each candidate runs every validation case two times. So a chain suite can search only with one validation family. Six families of two cases give train 4, validation 2, and holdout 6. A seventh family gives validation 4, and the plan stops with `search-underpowered`. The train and validation cases must also stay near `max_turns` 5 on average.
- skillz stops a quality search with `cases-too-easy` when a train or validation family has a seed mean of 0.9 or more. `stage_chain_suite.py --omit-family FAMILY` leaves such a family out of the run target. The family stays in `evals/chains.json`. The default seed fixes the split by family name, so a suite of six families has one split and a suite of seven has one split for each omitted family. When every split puts a passing family in train or validation, the suite cannot search.
- The dated records of the live chain runs (2026-12-13 and 2026-12-14) and of the later offline checks are on the [chain suite run history](../chain-suite-run-history.md) page. No pull request or issue records a live chain run after 2026-12-14.
- A chain run needs its workspaces under `/tmp`. Under the home directory Claude Code loads `~/.claude/skills`, and those names clash with the companions. Under `/var/tmp` and `/dev/shm` the sandbox cannot read workspace files. A resume needs the environment of the first run, so `TMPDIR` cannot change between the two. A `/tmp/.git` entry stops every call with `preflight-leak`.

### Check the release text budget for a chain suite

Build the archives in the source checkout with `just wedge-build`, but measure the host and its companions in a staged release. A second source checkout counts the skills' `wedge.toml` build files against the text budget. The release omits them.[^chain-release]

**`stage_release.py` replaces its output directory.** Each time, make a private directory outside the repository with `work=$(mktemp -d /tmp/easy-cheese-chain.XXXXXXXX)`. Only run `python3 -B scripts/stage_release.py --out "$work/dist"` if that succeeded and the child `dist` does not exist.[^chain-release]

Run `python3 -B scripts/stage_chain_suite.py --skill NAME --tree "$work/dist"`. It reads the suite from its source checkout by default. Point the installed skillz `validate` and `plan` commands at the **skill directory it prints**, not the release root. Without a draft, `plan` previews the split but gives no estimate. See `python3 -B scripts/stage_chain_suite.py --help` for the complete offline Age example.[^chain-example]

[^chain-release]: `scripts/stage_release.py:33-34,62-74`.
[^chain-example]: `scripts/stage_chain_suite.py:16-37`.

_Source: Release and chain staging scripts · Updated: 2026-12-18 · Supersedes: Building the chain run target in a second checkout._

## Intake minimums

skillz intake has these minimums (skillz `packages/skillz/src/skillz_experiments/_intake.py:24-31`).
It needs at least 4 scored families. It trains on 4 cases from 2 families. It validates on 1 family, the smallest. It holds out at least 6 cases.
Every scored journey case needs EARS `expected.criteria`.
`skillz-experiment.pyz validate --target skills/<skill> --kind journey` checks the minimums offline with no model call. It checks the criteria only with `--draft`; see the last bullet of Rule principles.

For a source skill with `wedge.toml`, run `/skillz autoimprove` inside the repository, not on a copy of that skill alone. Each `skills/<skill>/wedge.toml` inherits `skills/wedge.toml`, whose paths are repo-relative, so a copied skill stops with `wedge-config-invalid`.
skillz checks the `family` of every `evals.json` task entry even in a `--kind journey` run, and a seed task entry with `files: []` fails the draft loader. The plate `evals.json` prompt entries carry a family for this reason.


## Case hardness and run planning

Evidence from the 2026-11-15 harder-case run (Pasteurize and Mold, skillz dist `47b57bb1`):

- skillz stops with `cases-too-easy` when any train or validation family has a seed mean of 0.9 or more. One saturated family stops the run, even when other families have headroom.
- A run draft must hold every case in `journeys.json`. To keep a saturated family out of train and validation, pick a `--seed` that puts it in holdout. `run` without approvals prints the split in the `cases-unapproved` question, so a seed survey costs no model call.
- The plan sits near the 1000-call ceiling and cannot be approved lower. A Mold suite with 7 or more holdout cases fits only with `--repeats 1`.
- `--edit` is recorded when `run.json` is first written. Pass `--edit prose` on that call, or the run records the default `prose+cli`.
- Measured cost: about $0.24 per scored Pasteurize outcome and $0.40 per scored Mold outcome (Sonnet task, Opus judge and reflection, list prices).
- Saturated families at that time: Pasteurize `trace`, Mold `mini`. The seed also solved the drafted Pasteurize `decoy` and `verify` families (0.98 and 1.00), so they were dropped before merge.
- A gutted SKILL.md (three generic steps) scored 0.00 on every new case. Use it as the weak arm when a suite needs a discrimination check.

[^1]: `tests/python/test_journey_git_setup.py:50`
[^2]: `skills/age/evals/journeys.json:146`; `skills/plate/evals/journeys.json:89`; `tests/python/test_journey_git_setup.py:69`
[^3]: skillz `harness/_claude/_transport.py`, `_base` and `converse`, and `harness/_claude/_journey.py`, `TurnRunner.step`, in the installed `skillz-experiment.pyz` of 2026-12-26. Claude Code 2.1.358 gave this event shape against a local stub server, with no model call.

_Source: Age and Plate Git setup regressions; gate sizes, chain gate rules, and contract states read from the code at commit `e2e2ce36` · Updated: 2026-12-27 · Supersedes: writing journey Git settings to `$HOME/.config/git/config`; the gate sizes "about 56-61 KB for most skills, and 65.5 KB for plate"; the criteria check workaround for skillz #694_
