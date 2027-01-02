# Easy-cheese manifesto

Read [the manifesto](../../MANIFESTO.md) for what easy-cheese promises you, including exceptions.
This decision record explains why those choices were made, what changed, and what remains open.[^brief][^rulings]

## Rulings

The last column links each decision to the principle it shaped; `T<n>` is section n of the manifesto. A link from a deferred row is context, not a commitment.
The approval row summarizes the [full December decision](./decisions/one-gate-before-build.md), including the limits missing from the original table.

| Topic | Decision at the time | Record | Current principle |
| --- | --- | --- | --- |
| A, design-target harness | Generic agents; the harness must not matter; thin generated overlays per harness and model | [codex-omp-portability-002](./adr/codex-omp-portability-002.md) | [T8](../../MANIFESTO.md#8-work-with-the-tools-you-have) |
| B, fan-out default | No default; size heuristics in code decide cook's shape | [deterministic-fanout-sizing-005](./adr/deterministic-fanout-sizing-005.md) | [T7](../../MANIFESTO.md#7-split-work-only-when-it-helps) |
| C, record ontology | Separate Spec, Plan, and Review artifact schemas, linked from the record with digest pins | [workflow-contract-milknado-seam-007](./adr/workflow-contract-milknado-seam-007.md) | [T4](../../MANIFESTO.md#4-keep-the-why-with-the-work) |
| I, reviewability | Hard-cheese stays the quiz; a review artifact carries understanding | [hard-cheese-retained-002](./adr/hard-cheese-retained-002.md) | [T5](../../MANIFESTO.md#5-make-the-change-easy-to-review) |
| J, milknado | Optional plugin, pointer coupling at the artifact boundary | [workflow-contract-milknado-seam-008](./adr/workflow-contract-milknado-seam-008.md) | [T7](../../MANIFESTO.md#7-split-work-only-when-it-helps), [T8](../../MANIFESTO.md#8-work-with-the-tools-you-have) |
| Stream promotion line | Full ceremony for a cold executor or a public contract | [deterministic-fanout-sizing-005](./adr/deterministic-fanout-sizing-005.md) | [T2](../../MANIFESTO.md#2-start-with-the-best-outcome) |
| Stream in-flight edit | Finish and queue; a change in direction cancels and resends | [deterministic-fanout-sizing-005](./adr/deterministic-fanout-sizing-005.md) | [T2](../../MANIFESTO.md#2-start-with-the-best-outcome) |
| Stream canvas role | Feedback only, for now | Owner ruling[^rulings] | [T12](../../MANIFESTO.md#12-show-the-decision-where-it-helps) |
| Mold entry | Mold starts only when enough is known. Otherwise it names what is missing and returns the session to Culture with the notes kept. Mold's Explore mode goes away. Skill text: `skills/mold/references/modes.md` § Not enough known | Owner, 2026-12-13; graded by the Mold chain suite | [T2](../../MANIFESTO.md#2-start-with-the-best-outcome) |
| Culture exits | Culture routes to Mold to write a spec, or to Cook's prototype mode for a prototype. Skill text: `skills/culture/SKILL.md` § Handoff | Owner, 2026-12-13; graded by the Culture chain suite | [T2](../../MANIFESTO.md#2-start-with-the-best-outcome) |
| Cheese dispatch | Cheese announces a route and starts that skill in the same turn, for an obvious task and for a vague idea. Skill text: `skills/cheese/SKILL.md` § Flow | Owner, 2026-12-26; graded by the Cheese chain suite | [T6](../../MANIFESTO.md#6-take-the-lead-without-taking-over) |
| Quizzes | Hard-cheese is opt-in. Teaching may offer a quiz and never requires one | Owner, 2026-12-20; tenets 5 and 13 | [T5](../../MANIFESTO.md#5-make-the-change-easy-to-review), [T13](../../MANIFESTO.md#13-teach-through-decisions) |
| Gate vocabulary | Artifact schema, receipt, gate; no gate between phases | Owner ruling[^rulings] | [T6](../../MANIFESTO.md#6-take-the-lead-without-taking-over) |
| One approval | One approval covers routine work through an open pull request. Explicit limits, blockers, and decisions reserved for the user still stop the run. | [one-gate-before-build](./decisions/one-gate-before-build.md) | [T6](../../MANIFESTO.md#6-take-the-lead-without-taking-over) |
| Human altitude | A goal about human ownership, not a claim about model limits | Owner ruling[^rulings] | [T3](../../MANIFESTO.md#3-finish-the-job-we-agreed-to) |
| Sequencing | Make the ruled changes first, measure after, and correct course if a change proves wrong | [Working boundary](#working-boundary) | [T10](../../MANIFESTO.md#10-make-every-step-earn-its-place) |
| G, further record cuts | Closed as done by #776; later cuts wait for the fork C links | Issue #843 | [T4](../../MANIFESTO.md#4-keep-the-why-with-the-work) |
| E, skill cuts | Later; the six-versus-fifteen workflow map stays open until then | Deferred | [T11](../../MANIFESTO.md#11-cut-ceremony-before-coverage) |
| F, grader and first live journey run | After the tilth benchmark work | Deferred | [T10](../../MANIFESTO.md#10-make-every-step-earn-its-place) |
| H, one archive or thirteen | Owner's call; thirteen archives at the time of the ruling | Deferred | [T8](../../MANIFESTO.md#8-work-with-the-tools-you-have) |

## Working boundary

The manifesto's tenets do not approve a particular storage engine, schema count, or wholesale rewrite.
The owner accepted the risk of making the agreed changes before measuring a baseline.
The [minimal-core discussion](./ideas/minimal-easy-cheese.md) keeps proposals and unresolved choices separate.
The evidence bundle behind the rulings lives in [the October research directory](../../docs/research/manifesto-2026-10/README.md).

## Why the manifesto moved

The working copy opened with its history and named skills where a new reader needed a decision.
The format of [gstack's Builder Ethos][ethos] suggested a different structure: lead with a promise, illustrate it with a mistake, and explain which rule wins when two apply.
The owner chose a project voice over a founder introduction. A person deciding whether to delegate work needs to know who can act and when the work stops.[^move]

Three choices shaped the rewrite:

- **Ambition and authority.** An old estimate can rule out a better result before anyone checks the cost. Quoting someone else's speedups would replace one assumption with another. Recommending more and committing to more are separate decisions.
- **Related failures.** A broken export can reveal a faulty assumption in another exporter. Ignoring the clue leaves a known risk. Changing both without asking takes a scope decision away from the user.
- **Process and evidence.** Testing every instruction separately would add more process. Testing expensive or repeated steps catches local waste. A periodic comparison with a stripped-down workflow can expose costs that only appear in combination.

The [chain guides](../../skills/cook/evals/chains.md) use tenet numbers as references. The original headings below preserve their subjects and old links. Each points to the current wording.

## 1. Research and grounding based on current data

[Check what's true today](../../MANIFESTO.md#1-check-whats-true-today). Code, a wiki, and a research report can disagree. The date on a page does not establish what still runs.

## 2. Culture, Mold, Pasteurize, and Prototype

[Start with the best outcome](../../MANIFESTO.md#2-start-with-the-best-outcome). An experiment can answer a question before a full specification exists. That was the reason to let one piece advance while the rest was still being shaped. The start rule now requires a piece to be ready and authorized; [ADR-005](./adr/deterministic-fanout-sizing-005.md) holds the earlier wording.

## 3. Cook, Age, and Cure

[Finish the job we agreed to](../../MANIFESTO.md#3-finish-the-job-we-agreed-to). The owner wanted an opinionated implementation process without giving the agent ownership of intent, trade-offs, or acceptance. `/pasteurize` (Phase 6) and `/cook` (the hand-off step) search for other instances of a confirmed cause. They report them, recommend a repair for each, and do not repair them. The rule text is in `skills/pasteurize/references/same-cause.md` and `skills/cook/references/package-report.md`, because each skill body had fewer than 10 bytes of its [size budget](./skill-size-budget.md) left when the rule was added (2026-12-28). After the moves of 2026-12-31, the Cook body has 515 bytes free and the Pasteurize body has 445 bytes free.

## 4. A network of Wheypoints and LLM wikis

[Keep the why with the work](../../MANIFESTO.md#4-keep-the-why-with-the-work). A handoff can point to a newer draft than the one an implementer saw. The [record design](./adr/workflow-contract-milknado-seam-007.md) pins each version by digest.

## 5. Reviewability and comprehension debt

[Make the change easy to review](../../MANIFESTO.md#5-make-the-change-easy-to-review). Generating code faster can leave the reader doing more work. The review artifact and the optional quiz serve different purposes.

## 6. Predictable behavior

[Take the lead without taking over](../../MANIFESTO.md#6-take-the-lead-without-taking-over). The old shorthand about an uninterrupted run described routine transitions. The [one-approval decision](./decisions/one-gate-before-build.md) also names stops, publication limits, and separate rules for standalone reviews.

## 7. Useful parallelism

[Split work only when it helps](../../MANIFESTO.md#7-split-work-only-when-it-helps). Ultracook showed that independent work could proceed in parallel. It did not settle how often the cost of coordination was worth paying.

## 8. Pluggability and portable installation

[Work with the tools you have](../../MANIFESTO.md#8-work-with-the-tools-you-have). The design separated shared guidance from harness and model choices so a new installation would not inherit another tool's assumptions.

## 9. Deterministic mechanics

[Let code do the bookkeeping](../../MANIFESTO.md#9-let-code-do-the-bookkeeping). The original trade-off was between spending context on bookkeeping and maintaining machinery for a one-off task.

## 10. Powered by skillz-that-grillz

[Make every step earn its place](../../MANIFESTO.md#10-make-every-step-earn-its-place). The owner extracted reusable libraries into `paulnsorensen/skillz-that-grillz`. Journey evaluations were meant to show what that foundation buys users, not reward a workflow for following its own instructions.

## 11. Scale the process to the work

[Cut ceremony before coverage](../../MANIFESTO.md#11-cut-ceremony-before-coverage). A request for a detailed specification and a small bug report were the contrasting cases. Both need credible evidence, but not the same amount of process.

## 12. UI-native when it helps

[Show the decision where it helps](../../MANIFESTO.md#12-show-the-decision-where-it-helps). The feedback-only canvas kept a single writer for the specification and left a conversation-only path open.

## 13. Teach through decisions

[Teach through decisions](../../MANIFESTO.md#13-teach-through-decisions). The December teaching decision treated a real choice as an opportunity to explain the trade-off. The later quiz ruling kept that help optional.[^teaching]

[ethos]: https://github.com/garrytan/gstack/blob/1192686f0989d6ea2a55bdc7b47c7329ceb26116/ETHOS.md

[^move]: Owner's decisions on the manifesto, 2026-12-26, recorded in the `easy-cheese-manifesto` spec, F-1 through F-6. The comparison informed the format, not claims about performance.
[^brief]: Owner's request, T3 thread `b8d02190-bff6-4f67-a1b1-25faf8f2ebc7`, 2026-10-18; checkpoint work ID `easy-cheese-rewrite-manifesto`.
[^rulings]: Forks A, B, C, I, and J: owner rulings of 2026-10-18, recorded in Wheypoint `tenet-sweep-follow-ups@rev-607d0446c9b8` and #832. Other rows: owner rulings of 2026-10-19 to 2026-10-22, recorded in Wheypoint `tenet-reconciliation-rulings@rev-6ab03e394c3f`.
[^teaching]: Owner's 2026-12-12 request to make learning from agent decisions a tenet of easy-cheese.

_Source: owner's 2026-10-18 brief, 2026-10-18 to 2026-10-22 rulings, 2026-12-12 teaching tenet, 2026-12-20 quiz ruling, and 2026-12-22 one-approval ruling · Decision record reorganized: 2026-12-26._
