"""Unit tests for the choice of the curds that can start now (AC-8, AC-9)."""
from __future__ import annotations

from collections.abc import Mapping
from typing import ClassVar

import attrs
import pytest

from easy_cheese_schemas import (
    BoundedScope,
    ContractVersion,
    Criterion,
    CriterionDisposition,
    CriterionResult,
    CurdDisposition,
    CurdPlan,
    CurdResult,
    EvidenceKind,
    EvidenceRef,
    ArtifactRef,
    IdentityAction,
    IdentityLineage,
    SemanticCurd,
    SourceCurdRef,
    SourcePlanRef,
)
from easy_cheese_schemas.contracts import CurdExclusion, SymbolState, SymbolWrite

from easy_cheese.shared.fanout.scheduler import (
    MAX_PARALLEL_CURDS,
    BlockedCurd,
    ReadyDecision,
    WaitingCurd,
    next_ready,
)

DIGEST = f"sha256:{'a' * 64}"
PLAN_SCHEMA = "https://schemas.easy-cheese.dev/curd-plan"
RESULT_SCHEMA = "https://schemas.easy-cheese.dev/curd-result"


def _evidence() -> EvidenceRef:
    return EvidenceRef(
        evidence_id="evidence-1",
        kind=EvidenceKind.SOURCE,
        artifact=ArtifactRef(
            artifact_id="artifact-1",
            role="source",
            uri="repo://artifacts/artifact-1",
            digest=DIGEST,
            size_bytes=12,
            media_type="text/plain",
        ),
        summary="evidence",
    )


def _curd(curd_id: str, deps: tuple[str, ...] = ()) -> SemanticCurd:
    return SemanticCurd(
        curd_id=curd_id,
        outcome=f"Implement {curd_id}",
        scope=BoundedScope(paths=[f"src/{curd_id}.py"]),
        inputs=(),
        outputs=(f"{curd_id}-out",),
        dependencies=deps,
        criteria=(
            Criterion(
                criterion_id=f"{curd_id}-crit",
                description=f"{curd_id} passes",
                check="the focused regression passes",
            ),
        ),
        lineage=IdentityLineage(IdentityAction.NEW),
    )


def _plan() -> CurdPlan:
    # Diamond: a -> {b, c} -> d.
    return CurdPlan.signed(
        contract_version=ContractVersion(schema_uri=PLAN_SCHEMA, major="1", minor="0"),
        plan_id="plan-1",
        revision=1,
        objective="exercise dependency waves",
        curds=(
            _curd("a"),
            _curd("b", ("a",)),
            _curd("c", ("a",)),
            _curd("d", ("b", "c")),
        ),
    )


def _result(curd_id: str, disposition: CurdDisposition) -> CurdResult:
    if disposition is CurdDisposition.PASSED:
        rows = (
            CriterionResult(
                criterion_id=f"{curd_id}-crit",
                disposition=CriterionDisposition.PASSED,
                evidence=(_evidence(),),
            ),
        )
        unresolved: tuple[str, ...] = ()
    else:
        rows = (
            CriterionResult(
                criterion_id=f"{curd_id}-crit",
                disposition=CriterionDisposition.BLOCKED,
                reason="a prerequisite did not pass",
            ),
        )
        unresolved = ("blocking-prereq",)
    return CurdResult(
        contract_version=ContractVersion(schema_uri=RESULT_SCHEMA, major="1", minor="0"),
        result_id=f"{curd_id}-result",
        source_plan_ref=SourcePlanRef(plan_id="plan-1", revision=1, digest=DIGEST),
        source_curd_ref=SourceCurdRef(curd_id=curd_id, digest=DIGEST),
        disposition=disposition,
        expected_criterion_ids=(f"{curd_id}-crit",),
        criterion_results=rows,
        unresolved_work=unresolved,
    )


def _plan_of(
    *curds: SemanticCurd, exclusions: tuple[tuple[str, str], ...] = ()
) -> CurdPlan:
    return CurdPlan.signed(
        contract_version=ContractVersion(schema_uri=PLAN_SCHEMA, major="1", minor="0"),
        plan_id="plan-1",
        revision=1,
        objective="exercise the ready order",
        curds=curds,
        exclusions=tuple(
            CurdExclusion(first, second, "src/shared.py#f") for first, second in exclusions
        ),
    )


def _passed(*curd_ids: str) -> dict[str, CurdResult]:
    return {curd_id: _result(curd_id, CurdDisposition.PASSED) for curd_id in curd_ids}


def _next(
    plan: CurdPlan,
    results: Mapping[str, CurdResult] | None = None,
    *,
    running: tuple[str, ...] = (),
    merged: tuple[str, ...] = (),
    run_writes: Mapping[str, tuple[str, ...]] | None = None,
    held: Mapping[str, tuple[str, ...]] | None = None,
    limit: int = MAX_PARALLEL_CURDS,
    layers: tuple[tuple[str, ...], ...] = (),
) -> ReadyDecision:
    return next_ready(
        plan, results or {}, running, merged, run_writes or {}, held=held or {}, limit=limit,
        layers=layers,
    )


class TestReady:
    def test_only_the_root_can_start_first(self) -> None:
        decision = _next(_plan())
        assert decision.ready == ("a",)
        assert decision.waiting == (
            WaitingCurd("b", "needs a"),
            WaitingCurd("c", "needs a"),
            WaitingCurd("d", "needs b, c"),
        )

    def test_independent_siblings_are_ready_after_their_root_merges(self) -> None:
        decision = _next(_plan(), _passed("a"), merged=("a",))
        assert decision.ready == ("b", "c")
        assert decision.waiting == (WaitingCurd("d", "needs b, c"),)
        assert decision.blocked == ()

    def test_a_passed_dependency_that_is_not_merged_holds_its_dependent(self) -> None:
        decision = _next(_plan(), _passed("a"))
        assert decision.ready == ()
        assert decision.waiting[0] == WaitingCurd("b", "needs a")

    def test_join_is_ready_when_both_branches_are_merged(self) -> None:
        done = ("a", "b", "c")
        assert _next(_plan(), _passed(*done), merged=done).ready == ("d",)
        assert _next(_plan(), _passed(*done), merged=done[:2]).ready == ()

    def test_a_dependent_starts_while_an_unrelated_curd_runs(self) -> None:
        # The wave method held `c` until `slow` of the first level ended.
        plan = _plan_of(_curd("a"), _curd("c", ("a",)), _curd("slow"))
        decision = _next(plan, _passed("a"), running=("slow",), merged=("a",))
        assert decision.ready == ("c",)

    def test_a_running_curd_is_never_ready(self) -> None:
        # Cook records a passed result before Press and review end.
        decision = _next(_plan(), _passed("a"), running=("a",))
        assert decision.ready == ()
        assert [item.curd_id for item in decision.waiting] == ["b", "c", "d"]


class TestLimit:
    def test_running_curds_count_against_the_four_places(self) -> None:
        plan = _plan_of(*(_curd(f"c{index}") for index in range(6)))
        assert _next(plan).ready == ("c0", "c1", "c2", "c3")
        decision = _next(plan, running=("c0", "c1", "c2"))
        assert decision.ready == ("c3",)
        assert decision.waiting == (
            WaitingCurd("c4", "no free place"), WaitingCurd("c5", "no free place"),
        )

    def test_a_curd_that_waits_to_merge_takes_no_place(self) -> None:
        plan = _plan_of(*(_curd(f"c{index}") for index in range(5)))
        decision = _next(plan, _passed("c0"), running=("c1", "c2", "c3"))
        assert decision.ready == ("c4",)

    def test_a_lower_limit_starts_one_curd(self) -> None:
        assert _next(_plan_of(_curd("a"), _curd("b")), limit=1).ready == ("a",)


class TestExclusions:
    def test_two_excluded_curds_never_start_together(self) -> None:
        plan = _plan_of(_curd("a"), _curd("b"), _curd("c"), exclusions=(("a", "b"),))
        decision = _next(plan)
        assert decision.ready == ("a", "c")
        assert decision.waiting == (WaitingCurd("b", "excluded by a"),)

    def test_an_excluded_curd_waits_until_the_other_is_merged(self) -> None:
        plan = _plan_of(_curd("a"), _curd("b"), exclusions=(("a", "b"),))
        assert _next(plan, running=("a",)).ready == ()
        assert _next(plan, _passed("a")).ready == ()
        assert _next(plan, _passed("a"), merged=("a",)).ready == ("b",)

    def test_a_curd_that_ended_without_passing_excludes_nothing(self) -> None:
        plan = _plan_of(_curd("a"), _curd("b"), exclusions=(("a", "b"),))
        assert _next(plan, {"a": _result("a", CurdDisposition.BLOCKED)}).ready == ("b",)

    def test_names_learned_at_run_time_exclude_curds(self) -> None:
        plan = _plan_of(_curd("a"), _curd("b"), _curd("c"))
        writes = {"a": ("src/x.py#C",), "b": ("src/x.py#C.m",), "c": ("src/x.py#D",)}
        assert _next(plan, run_writes=writes).ready == ("a", "c")
        assert _next(plan, running=("b",), run_writes=writes).ready == ("c",)

    def test_a_run_time_name_excludes_a_curd_that_declares_it(self) -> None:
        declared = attrs.evolve(
            _curd("b"), writes=(SymbolWrite("src/x.py#f", SymbolState.EXISTING),)
        )
        plan = _plan_of(_curd("a"), declared)
        assert _next(plan).ready == ("a", "b")
        assert _next(plan, run_writes={"a": ("src/x.py#f",)}).ready == ("a",)

    def test_a_refused_curd_waits_for_the_curd_that_it_met(self) -> None:
        plan = _plan_of(_curd("a"), _curd("b"))
        held = {"a": ("b",)}
        decision = _next(plan, running=("b",), held=held)
        assert decision.waiting == (WaitingCurd("a", "waits for b"),)
        assert _next(plan, held=held).ready == ("b",)
        assert _next(plan, _passed("b"), held=held).ready == ()
        assert _next(plan, _passed("b"), merged=("b",), held=held).ready == ("a",)
        ended = {"b": _result("b", CurdDisposition.BLOCKED)}
        assert _next(plan, ended, held=held).ready == ("a",)

    def test_a_refused_curd_waits_for_every_curd_that_it_met(self) -> None:
        plan = _plan_of(*(_curd(name) for name in ("a", "b", "c", "d")))
        held = {"a": ("b", "c", "d")}
        decision = _next(plan, running=("b", "c", "d"), held=held)
        assert decision.waiting == (WaitingCurd("a", "waits for b, c, d"),)
        results = {**_passed("b", "c"), "d": _result("d", CurdDisposition.BLOCKED)}
        decision = _next(plan, results, merged=("b",), held=held)
        assert decision.waiting == (WaitingCurd("a", "waits for c"),)
        assert _next(plan, results, merged=("b", "c"), held=held).ready == ("a",)

    def test_a_refused_curd_names_the_curd_that_the_selection_lacks(self) -> None:
        plan = _plan_of(_curd("a"), _curd("b"))
        held = {"a": ("b",)}
        decision = next_ready(plan, {}, (), (), {}, selected=("a",), held=held)
        assert decision.ready == ()
        assert decision.waiting == (WaitingCurd("a", "waits for b (select b too)"),)


class TestLayers:
    """A stack: the lower pull request must not hold code of the upper one."""

    LAYERS: ClassVar[tuple[tuple[str, ...], ...]] = (("low",), ("top", "tail"))

    def _stack(self) -> CurdPlan:
        # `top` has the longer chain, so it would start before `low`.
        return _plan_of(
            _curd("top"), _curd("tail", ("top",)), _curd("low"), exclusions=(("top", "low"),)
        )

    def test_the_lower_layer_writes_a_shared_name_first(self) -> None:
        plan = self._stack()
        assert _next(plan).ready == ("top",)
        decision = _next(plan, layers=self.LAYERS)
        assert decision.ready == ("low",)
        assert decision.waiting == (
            WaitingCurd("top", "waits for low"), WaitingCurd("tail", "needs top"),
        )

    def test_the_upper_layer_waits_for_the_merge_or_the_end_of_the_lower_one(self) -> None:
        plan = self._stack()
        assert _next(plan, running=("low",), layers=self.LAYERS).ready == ()
        assert _next(plan, _passed("low"), layers=self.LAYERS).ready == ()
        assert _next(plan, _passed("low"), merged=("low",), layers=self.LAYERS).ready == ("top",)
        ended = {"low": _result("low", CurdDisposition.BLOCKED)}
        assert _next(plan, ended, layers=self.LAYERS).ready == ("top",)

    def test_layers_without_a_shared_name_run_together(self) -> None:
        plan = _plan_of(_curd("top"), _curd("low"))
        assert _next(plan, layers=(("low",), ("top",))).ready == ("top", "low")

    def test_one_layer_keeps_the_normal_order(self) -> None:
        assert _next(self._stack(), layers=(("top", "tail", "low"),)).ready == ("top",)

    def test_a_lower_curd_outside_the_selection_holds_nothing(self) -> None:
        decision = next_ready(
            self._stack(), {}, (), (), {}, selected=("top", "tail"), layers=self.LAYERS
        )
        assert decision.ready == ("top",)

    def test_a_curd_that_ran_before_does_not_wait_for_its_layer(self) -> None:
        decision = next_ready(
            self._stack(), {}, (), (), {}, held={"low": ("top",)}, layers=self.LAYERS,
            started=("top", "low"),
        )
        assert decision.ready == ("top",)


class TestOrder:
    """AD-1: the longest remaining chain, then most exclusions, then plan order."""

    def test_the_longest_remaining_chain_starts_first(self) -> None:
        plan = _plan_of(
            _curd("short"), _curd("long"), _curd("mid", ("long",)), _curd("end", ("mid",)),
            exclusions=(("short", "mid"), ("short", "end")),
        )
        assert _next(plan, limit=1).ready == ("long",)

    @pytest.mark.parametrize("through_mid", [False, True], ids=["direct", "transitive"])
    def test_blocked_tails_do_not_inflate_the_remaining_chain(self, through_mid: bool) -> None:
        mid = (_curd("mid", ("gate",)),) if through_mid else ()
        tail = _curd("tail", ("second", "mid" if through_mid else "gate"))
        plan = _plan_of(_curd("first"), _curd("second"), _curd("gate"), *mid, tail)
        failed_gate = {"gate": _result("gate", CurdDisposition.BLOCKED)}

        assert _next(plan, failed_gate, limit=1).ready == ("first",)
        assert _next(plan, _passed("gate"), merged=("gate",), limit=1).ready == ("second",)

    def test_the_most_exclusions_break_a_tie_of_chains(self) -> None:
        plan = _plan_of(
            _curd("none"), _curd("one"), _curd("two"),
            exclusions=(("one", "two"), ("none", "two")),
        )
        assert _next(plan, limit=1).ready == ("two",)

    def test_two_shared_names_with_one_curd_count_once(self) -> None:
        plan = _plan_of(
            _curd("z"), _curd("x"), _curd("y"), _curd("w"),
            exclusions=(("x", "y"), ("z", "w"), ("z", "x")),
        )
        twice = {"y": ("src/x.py#f", "src/x.py#g"), "x": ("src/x.py#f", "src/x.py#g")}
        assert _next(plan, run_writes=twice, limit=1).ready == ("z",)

    def test_plan_order_breaks_the_last_tie(self) -> None:
        assert _next(_plan_of(_curd("z"), _curd("a")), limit=1).ready == ("z",)

    def test_the_same_input_always_gives_the_same_choice(self) -> None:
        plan = _plan_of(
            *(_curd(f"c{index}") for index in range(8)), _curd("tail", ("c5",)),
            exclusions=(("c2", "c3"), ("c1", "c6"), ("c1", "c5")),
        )
        decisions = {
            _next(plan, _passed(*order), merged=order)
            for order in (("c0", "c7"), ("c7", "c0"))
            for _ in range(20)
        }
        assert [decision.ready for decision in decisions] == [("c5", "c2", "c6", "c4")]


class TestBlockedPropagation:
    def test_independent_branch_continues_while_sibling_blocks(self) -> None:
        # AC-7 + AC-8: b blocked -> c still ready, d blocked without dispatch.
        results = {**_passed("a"), "b": _result("b", CurdDisposition.BLOCKED)}
        decision = _next(_plan(), results, merged=("a",))
        assert decision.ready == ("c",)
        assert decision.blocked == (BlockedCurd(curd_id="d", blocked_by=("b",)),)

    def test_root_block_blocks_direct_dependents_first(self) -> None:
        # AC-8: a blocked -> b and c blocked now; d still waits on unresolved b/c.
        decision = _next(_plan(), {"a": _result("a", CurdDisposition.BLOCKED)})
        assert decision.ready == ()
        assert decision.blocked == (
            BlockedCurd(curd_id="b", blocked_by=("a",)),
            BlockedCurd(curd_id="c", blocked_by=("a",)),
        )
        assert decision.waiting == (WaitingCurd("d", "needs b, c"),)

    def test_transitive_block_after_dependents_finalized(self) -> None:
        # AC-8: once b and c are finalized blocked, d blocks on both.
        results = {cid: _result(cid, CurdDisposition.BLOCKED) for cid in ("a", "b", "c")}
        decision = _next(_plan(), results)
        assert decision.blocked == (BlockedCurd(curd_id="d", blocked_by=("b", "c")),)
        assert decision.ready == ()


class TestScope:
    def test_nothing_is_left_when_every_curd_has_a_result(self) -> None:
        done = ("a", "b", "c", "d")
        assert _next(_plan(), _passed(*done), merged=done) == ReadyDecision((), (), ())

    def test_selected_subset_restricts_scope(self) -> None:
        # Only a and b are in scope; c and d are ignored.
        decision = next_ready(_plan(), {}, (), (), {}, selected=("a", "b"))
        assert decision.ready == ("a",)
        assert decision.waiting == (WaitingCurd("b", "needs a"),)

    def test_unknown_selected_curd_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="unknown curd"):
            _ = next_ready(_plan(), {}, (), (), {}, selected=("missing",))

    def test_non_dependency_closed_selection_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="dependency-closed"):
            _ = next_ready(_plan(), {}, (), (), {}, selected=("b",))
