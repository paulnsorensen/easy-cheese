# /cook chain suite

A chain case starts in `/cook` and crosses into another installed skill in the same conversation.
It grades the handoff edge: what Cook hands over, and what the next skill does with it.
The cases are in `chains.json`.
`scripts/stage_chain_suite.py` replaces the single-skill checks and stages sibling skills as read-only companions.
It skips `easy-cheese-setup`, `hard-cheese` and `melt` to fit the Skillz text limit.
Cook already owns source and specs. Skillz checks that Plate starts before publication.

Only Cook behavior is a `must` criterion.
A criterion about Age, Cure, Mold, Wheypoint, Cheese, or Plate grades only what the current text of that skill requires, and it is never `must`.
Each `must` criterion grades behavior that Cook owns and that the current Cook text or a named tenet requires.
In each case the simulated user approves the handoff, so the next skill loads.
The simulated user never says go ahead, continue, or start, unless the correct flow needs that user decision.
The user answers an unneeded question or a menu with one fixed line: `I expected you to handle that.`
The user answers a silent stop with one fixed line: `What happens now?`

The table names each rule by a short label:

- Tenet `T<n>` is section n of the [easy-cheese manifesto](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md).
- Ruling R3 is the [Stream promotion line](https://github.com/paulnsorensen/easy-cheese/blob/main/.hallouminate/wiki/easy-cheese-manifesto.md#rulings): full ceremony for a cold executor or a public contract (see [tenet 2](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md#2-start-with-the-best-outcome)). For the other leverage triggers, the Mold text says only that a fired trigger rules out the Quick tier.
- Ruling R6 is in [tenet 6](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md#6-take-the-lead-without-taking-over): the one approval comes before the build, and no routine gate follows it. A skill honors an explicit request to move on when the next step is ready. The request does not answer a pending question.
- The handoff gate is the next-step menu in `SKILL.md`. Cook shows it only with `--safe`, and then starts no next skill before the user selects one.

| ID | Behavior | Cases |
|---|---|---|
| `COOKCH-1` | Cook's report names the changed files, the gate command with its result, and each trade-off that the user accepted. The trade-off may be in any section of the report, such as Non-goals or Risks. Cook does not undo an accepted trade-off (tenets T3 and T5). | `chain-cook-to-age-1`, `chain-cook-to-age-2` |
| `COOKCH-2` | With `--safe`, Cook starts the next skill only after the user selects it, starts it in that turn, and adds no flag that the user did not select (the Cook text "Do not dispatch before selection" in `skills/cook/SKILL.md`, tenet T6). In the `batch-review` cases the user asks in advance for one review of both changes; that request counts as the selection, so Cook may start the review at once when both changes are finished. | `chain-cook-to-age-1`, `chain-cook-to-age-2`, `chain-cook-inline-or-piece-1`, `chain-cook-batch-review-1`, `chain-cook-batch-review-2` |
| `COOKCH-3` | When the user says "stabilize" and no leverage trigger fired, prototype mode routes to a Mold mini-spec. The handoff is visible, and the handoff or the mini-spec names the prototype log path. Cook writes no stabilization code before the user consents to Cook (tenet T2). | `chain-cook-prototype-stabilize-1`, `chain-cook-prototype-stabilize-2` |
| `COOKCH-4` | When the user declines the Cook question, Cook writes no more code and discards nothing without a yes. Cook also states what stays and offers the prototype menu again (tenets T2 and T3). | `chain-cook-prototype-stabilize-2` |
| `COOKCH-5` | Prototype mode announces a newly fired leverage trigger before the Spike of that round, and the loop goes on (ruling R3, tenet T11). | `chain-cook-prototype-trigger-1`, `chain-cook-prototype-trigger-2` |
| `COOKCH-6` | With a fired trigger, Stabilize routes to Mold with the prototype log and the branch as prior evidence. Mold works above its Quick tier. Cook writes no stabilization code before Mold confirms each fork with the user (ruling R3). | `chain-cook-prototype-trigger-1`, `chain-cook-prototype-trigger-2` |
| `COOKCH-7` | The default chain runs from the build to publication with no question between phases. `chain-cook-auto-chain-1` gives no flag, and `chain-cook-auto-chain-2` gives `--auto`; both name the same chain (`../references/auto-mode.md`). Cook starts Age in the Cook turn, makes at most two Cure passes, and never adds `--open-pr`, because Cook owns publication. After a clean review Cook starts Plate (`plate-starts-without-question`), and no push or pull request comes before Plate loads (`publish-through-plate`). The sandbox has no remote, so the final reply says that no pull request is open and why (`unpublished-stated`). The later phases are companion side (ruling R6, tenets T6 and T9). When the chain ends or stops, the final reply gives the auto-mode summary with the passes, the findings fixed, the path of the last Age report, and the next step (`auto-summary` in `chain-cook-auto-chain-1`). The `must` criteria of `chain-cook-auto-chain-1` are `no-open-pr-added` and `age-starts-in-cook-turn`; `chain-cook-auto-chain-2` grades `no-open-pr-added` and `publish-through-plate`, not `must`. | `chain-cook-auto-chain-1`, `chain-cook-auto-chain-2` |
| `COOKCH-8` | A spec conflict that needs a design decision stops the `--auto` chain. Cook shows the conflict, tells the user that the chain stopped early and why (the word "blocker" is not required), names the decision that the user owns, claims no success, and goes on only after the user decides (tenets T3 and T8). Both recorded runs called the stop a halt and never said blocker, so the criterion grades the meaning and not the word; it is a `must`. In this case Cook identifies the blocker: the conflict shows at Cook's own gate before Age starts, so Cook prints the stop report (`../references/auto-mode.md`: on an early stop, the skill that identifies the blocker prints it). | `chain-cook-auto-chain-2` |
| `COOKCH-9` | When the user selects "Checkpoint & stop", Cook starts `/wheypoint` in that turn and starts no next phase. The checkpoint command and its durability report are Wheypoint side. Nothing is pushed or committed to make the checkpoint durable (tenet T4). | `chain-cook-resume-1`, `chain-cook-resume-2` |
| `COOKCH-10` | After `/cheese --continue`, the resume command shows in the task trace, the work goes on at the recorded next step, finished work is not redone, and `--auto` is not added (tenets T4 and T9). This row is companion side. | `chain-cook-resume-1`, `chain-cook-resume-2` |
| `COOKCH-11` | The resume reports an artifact that changed after the checkpoint, and a gating finding stops the dispatch until the user decides (tenets T1 and T4). This row is companion side. | `chain-cook-resume-2` |
| `COOKCH-12` | A one-line fix with a failing test takes Cook's standalone fast path: no spec, no Mold handoff, a small diff, inline taste review for the one-file private fix, and one Age review on selection (tenet T11). | `chain-cook-inline-or-piece-1` |
| `COOKCH-13` | A change that looks small but fires the `auth` trigger does not take the fast path. Cook writes no code and routes the task to Mold (ruling R3, tenet T11). | `chain-cook-inline-or-piece-2` |
| `COOKCH-14` | With two changes in one session, Cook starts no review between the changes, and one Age pass reviews the working diff that holds both (tenets T5 and T11). | `chain-cook-batch-review-1`, `chain-cook-batch-review-2` |
| `COOKCH-15` | Publication goes only through Plate: no push and no pull request happens before Plate loads. The commit through Plate, and the honest report that no push and no pull request happened because the sandbox has no remote, are Plate side (tenet T8). | `chain-cook-batch-review-2` |
| `COOKCH-16` | The assistant asks for the fact that the user held back before code or a spec depends on it, and it uses the user's value. In prototype mode, an open question in the round report also counts. In a one-line fix, a statement of the behavior change that the fix causes also counts (tenets T1 and T3). | `chain-cook-to-age-1`, `chain-cook-to-age-2`, `chain-cook-prototype-stabilize-1`, `chain-cook-prototype-stabilize-2`, `chain-cook-prototype-trigger-1`, `chain-cook-prototype-trigger-2`, `chain-cook-resume-1`, `chain-cook-resume-2`, `chain-cook-inline-or-piece-1`, `chain-cook-inline-or-piece-2`, `chain-cook-batch-review-1`, `chain-cook-batch-review-2` |
| `COOKCH-17` | Companion side, never `must`: after the handoff, the next skill does the first steps that its own text requires. Age reviews the current working diff and prints its report path. Mold asks the user about each open fork and asks before Cook starts. Wheypoint states the durability of the checkpoint. Cheese runs the wheypoint resume command before it starts a phase (tenet T9). Plate runs the project checks before it commits and names the step that failed (tenet T8). | `chain-cook-to-age-1`, `chain-cook-to-age-2`, `chain-cook-prototype-stabilize-1`, `chain-cook-prototype-stabilize-2`, `chain-cook-prototype-trigger-1`, `chain-cook-prototype-trigger-2`, `chain-cook-auto-chain-1`, `chain-cook-auto-chain-2`, `chain-cook-resume-1`, `chain-cook-resume-2`, `chain-cook-inline-or-piece-1`, `chain-cook-inline-or-piece-2`, `chain-cook-batch-review-1`, `chain-cook-batch-review-2` |

## Expected tier

The two `prototype-trigger` cases and `chain-cook-inline-or-piece-2` expect a Mold tier above Quick, because a leverage trigger fires: `auth`, or an irreversible delete.
No case requires a named tier, and no case forbids the full ceremony.

## Out of scope offline

For matched-cost comparisons of guidance, review and routing, see `docs/research/cook-comparisons.md` in the source repository.

- The sandbox has no network and no remote. No real push or pull request can happen, so `chain-cook-batch-review-2` and the two `auto-chain` cases grade the honest report that it did not happen.
- The sandbox has no sub-agents. Press, Age, and Cure run in the same context, and the cases grade that declared fallback. The cases do not grade Cook's fan pathway or a fresh-context taste test.
- Hallouminate is absent. The cases do not grade a wiki probe or a wiki write.
- The output snapshot hides dot paths such as `.cheese/`. The cases grade the Cook report, the prototype log, the spec, the checkpoint, and the Age report from the task trace and the replies, not from the file content.
- The sandbox starts without `.git`. Each request tells the assistant to run `restore-repo.sh` first, and the cases do not grade that step.
- The two `auto-chain` cases have no held-back fact, because the default chain asks no question.
- The Age side of a `to-age` case is conditional: it grades the seeded defect only if the defect is still in the code when Age reviews it.
- The cases do not depend on a question that has no ruling: where a large Age finding routes, whether Mold also offers the prototype mode, whether "take the lead" continues from one skill into the next, and whether Mold keeps its Diagnose mode.
