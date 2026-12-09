"""Validated Decimal API. No author model or candidate is modified here."""

from __future__ import annotations

import copy
import json
import math
import re
from dataclasses import dataclass
from decimal import Decimal, Inexact, MAX_EMAX, MIN_EMIN, localcontext
from functools import cmp_to_key
from pathlib import Path
from time import perf_counter
from typing import Any

METHODS = ("exact", "equal_share", "greedy", "unconstrained")
_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z", re.ASCII)


class ProblemValidationError(ValueError):
    """An input violates the additive schema or decimal numeric contract."""


def _decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, str) and _NUMBER.fullmatch(value):
        number = Decimal(value)
    else:
        raise ProblemValidationError(f"{field}: use a decimal string or Decimal, not a float/int/null")
    if not number.is_finite() or number < 0:
        raise ProblemValidationError(f"{field}: must be finite and nonnegative")
    return number


def decimal_string(number: Decimal) -> str:
    """Serialize exactly, without quantization or scientific notation."""
    return "0" if number.is_zero() else format(number, "f")


def _identifier(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ProblemValidationError(f"{field}: expected a nonempty string")
    return value


def _finite_tree(value: Any, field: str = "problem") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ProblemValidationError(f"{field}: object keys must be strings")
            _finite_tree(item, f"{field}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _finite_tree(item, f"{field}[{index}]")
    elif isinstance(value, float) and not math.isfinite(value):
        raise ProblemValidationError(f"{field}: NaN/Infinity is not allowed")
    elif isinstance(value, Decimal) and not value.is_finite():
        raise ProblemValidationError(f"{field}: NaN/Infinity is not allowed")
    elif value is not None and not isinstance(value, (str, int, float, bool, Decimal)):
        raise ProblemValidationError(f"{field}: unsupported value type")


@dataclass(frozen=True)
class _Candidate:
    id: str
    cost: Decimal
    carbon: Decimal
    raw: dict


@dataclass(frozen=True)
class _State:
    cost: Decimal
    carbon: Decimal
    choices: tuple[_Candidate, ...]

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(candidate.id for candidate in self.choices)

    @property
    def objective(self) -> tuple:
        return self.carbon, self.cost, self.ids


def _validate(problem: Any) -> tuple[list[dict], list[list[_Candidate]]]:
    if not isinstance(problem, dict):
        raise ProblemValidationError("problem: expected an object")
    _finite_tree(problem)
    if type(problem.get("schema_version")) is not int or problem["schema_version"] != 1:
        raise ProblemValidationError("schema_version: only integer 1 is supported")
    if not isinstance(problem.get("scenario"), dict):
        raise ProblemValidationError("scenario: expected an object")
    _identifier(problem["scenario"].get("id"), "scenario.id")
    sites = problem.get("sites")
    if not isinstance(sites, list) or not sites:
        raise ProblemValidationError("sites: expected a nonempty list")
    site_ids: set[str] = set()
    groups: list[list[_Candidate]] = []
    for index, site in enumerate(sites):
        field = f"sites[{index}]"
        if not isinstance(site, dict):
            raise ProblemValidationError(f"{field}: expected an object")
        site_id = _identifier(site.get("id"), f"{field}.id")
        if site_id in site_ids:
            raise ProblemValidationError(f"{field}.id: duplicate site id {site_id}")
        site_ids.add(site_id)
        if "name" in site:
            _identifier(site["name"], f"{field}.name")
        raw_candidates = site.get("candidates")
        if not isinstance(raw_candidates, list):
            raise ProblemValidationError(f"{field}.candidates: expected a list")
        group: list[_Candidate] = []
        candidate_ids: set[str] = set()
        for candidate_index, raw in enumerate(raw_candidates):
            location = f"{field}.candidates[{candidate_index}]"
            if not isinstance(raw, dict):
                raise ProblemValidationError(f"{location}: expected an object")
            candidate_id = _identifier(raw.get("id"), f"{location}.id")
            if candidate_id in candidate_ids:
                raise ProblemValidationError(f"{location}.id: duplicate id {candidate_id} within site")
            candidate_ids.add(candidate_id)
            cost = _decimal(raw.get("cost_usd"), f"{location}.cost_usd")
            carbon = _decimal(raw.get("carbon_kg"), f"{location}.carbon_kg")
            if type(raw.get("feasible")) is not bool:
                raise ProblemValidationError(f"{location}.feasible: expected a boolean")
            for name in ("configuration", "cost_components", "carbon_components", "provenance"):
                if name in raw and not isinstance(raw[name], dict):
                    raise ProblemValidationError(f"{location}.{name}: expected an object")
            if raw["feasible"]:
                group.append(_Candidate(candidate_id, cost, carbon, raw))
        groups.append(sorted(group, key=lambda item: item.id))
    return sites, groups


def _reject_constant(value: str) -> None:
    raise ProblemValidationError(f"JSON: nonstandard constant {value} is forbidden")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ProblemValidationError(f"JSON: duplicate key {key!r}")
        result[key] = value
    return result


def load_problem(path: str | Path) -> dict:
    """Read UTF-8 JSON (optional BOM), reject bad schema/non-finite numbers."""
    try:
        problem = json.loads(Path(path).read_text(encoding="utf-8-sig"),
                             parse_constant=_reject_constant, object_pairs_hook=_unique_object)
    except json.JSONDecodeError as error:
        raise ProblemValidationError(f"JSON: {error.msg} at line {error.lineno}") from error
    _validate(problem)
    return problem


def _precision(numbers: list[Decimal], site_count: int) -> int:
    # Enough exact digits for sums, differences and ratio cross-products.
    # Inexact is trapped below, so silent rounding cannot change feasibility.
    low = min(number.as_tuple().exponent for number in numbers)
    high = max(number.adjusted() for number in numbers)
    width = max(1, high - low + 1)
    return max(28, 2 * (width + len(str(site_count + 1))) + 8)


def _stats() -> dict:
    return {"states_generated": 1, "states_expanded": 0, "pruned_budget": 0,
            "pruned_dominance": 0, "pruned_equivalent": 0, "max_frontier_size": 1,
            "complete_states_evaluated": 0, "rejected_heuristic_budget": 0}


def _pareto(states: list[_State], stats: dict) -> list[_State]:
    # All states cover exactly the same prefix, with identical future options.
    ordered = sorted(states, key=lambda state: (state.cost, state.carbon, state.ids))
    kept: list[_State] = []
    best: _State | None = None
    for state in ordered:
        if best is not None and best.carbon <= state.carbon:
            if best.cost == state.cost and best.carbon == state.carbon:
                stats["pruned_equivalent"] += 1
            else:
                stats["pruned_dominance"] += 1
            continue
        kept.append(state)
        best = state
    return kept


def _exact(groups: list[list[_Candidate]], budget: Decimal, stats: dict,
           budget_pruning: bool, dominance_pruning: bool) -> _State | None:
    suffix = [Decimal(0)] * (len(groups) + 1)
    for index in range(len(groups) - 1, -1, -1):
        suffix[index] = suffix[index + 1] + min(item.cost for item in groups[index])
    if budget_pruning and suffix[0] > budget:
        stats["pruned_budget"] += 1
        return None
    frontier = [_State(Decimal(0), Decimal(0), ())]
    for index, group in enumerate(groups):
        next_frontier: list[_State] = []
        for state in frontier:
            stats["states_expanded"] += 1
            for candidate in group:
                stats["states_generated"] += 1
                child = _State(state.cost + candidate.cost, state.carbon + candidate.carbon,
                               state.choices + (candidate,))
                if budget_pruning and child.cost + suffix[index + 1] > budget:
                    stats["pruned_budget"] += 1
                    continue
                next_frontier.append(child)
        stats["max_frontier_size"] = max(stats["max_frontier_size"], len(next_frontier))
        frontier = _pareto(next_frontier, stats) if dominance_pruning else next_frontier
        if not frontier:
            return None
    stats["complete_states_evaluated"] = len(frontier)
    affordable = (state for state in frontier if state.cost <= budget)
    return min(affordable, key=lambda state: state.objective, default=None)


def _chain(groups: list[list[_Candidate]], key, stats: dict) -> _State:
    state = _State(Decimal(0), Decimal(0), ())
    for group in groups:
        stats["states_expanded"] += 1
        stats["states_generated"] += len(group)
        stats["max_frontier_size"] = max(stats["max_frontier_size"], len(group))
        candidate = min(group, key=key)
        state = _State(state.cost + candidate.cost, state.carbon + candidate.carbon,
                       state.choices + (candidate,))
    return state


def _replace(state: _State, index: int, candidate: _Candidate) -> _State:
    previous = state.choices[index]
    choices = state.choices[:index] + (candidate,) + state.choices[index + 1:]
    return _State(state.cost - previous.cost + candidate.cost,
                  state.carbon - previous.carbon + candidate.carbon, choices)


def _equal_share(groups: list[list[_Candidate]], budget: Decimal, stats: dict) -> _State | None:
    base = _chain(groups, lambda item: (item.cost, item.carbon, item.id), stats)
    if base.cost > budget:
        return None
    remaining = budget - base.cost
    state = base
    for index, group in enumerate(groups):
        stats["states_expanded"] += 1
        stats["states_generated"] += len(group)
        # Multiply rather than divide: a repeating 1/n cannot round eligibility.
        allowed = [item for item in group
                   if (item.cost - base.choices[index].cost) * len(groups) <= remaining]
        stats["rejected_heuristic_budget"] += len(group) - len(allowed)
        stats["max_frontier_size"] = max(stats["max_frontier_size"], len(allowed))
        chosen = min(allowed, key=lambda item: (item.carbon, item.cost, item.id))
        state = _replace(state, index, chosen)
    stats["complete_states_evaluated"] += 1
    return state


def _upgrade_compare(left: tuple, right: tuple) -> int:
    # Tuple: site index, target, delta cost, carbon reduction.
    lhs = left[3] * right[2]
    rhs = right[3] * left[2]
    if lhs != rhs:
        return -1 if lhs > rhs else 1
    left_tie = (-left[3], left[2], left[0], left[1].id)
    right_tie = (-right[3], right[2], right[0], right[1].id)
    return (left_tie > right_tie) - (left_tie < right_tie)


def _greedy(groups: list[list[_Candidate]], budget: Decimal, stats: dict) -> _State | None:
    state = _chain(groups, lambda item: (item.cost, item.carbon, item.id), stats)
    if state.cost > budget:
        return None
    while True:
        stats["states_expanded"] += 1
        upgrades = []
        for index, group in enumerate(groups):
            current = state.choices[index]
            for candidate in group:
                if candidate.id == current.id:
                    continue
                stats["states_generated"] += 1
                reduction = current.carbon - candidate.carbon
                if reduction <= 0:
                    continue
                delta = candidate.cost - current.cost
                if state.cost + delta > budget:
                    stats["rejected_heuristic_budget"] += 1
                    continue
                upgrades.append((index, candidate, delta, reduction))
        stats["max_frontier_size"] = max(stats["max_frontier_size"], len(upgrades))
        stats["complete_states_evaluated"] += 1
        if not upgrades:
            return state
        free = [upgrade for upgrade in upgrades if upgrade[2] <= 0]
        if free:
            chosen = min(free, key=lambda item: (-item[3], item[2], item[0], item[1].id))
        else:
            chosen = min(upgrades, key=cmp_to_key(_upgrade_compare))
        state = _replace(state, chosen[0], chosen[1])
        # Every move strictly reduces a site's carbon, so no state can recur.


def solve(problem: dict, budget: str | Decimal, method: str = "exact",
          budget_pruning: bool = True, dominance_pruning: bool = False) -> dict:
    """Choose exactly one feasible candidate per site under a shared budget.

    The only supported problem is additive and independent across sites.
    Pruning switches affect exact search only; heuristics report this explicitly.
    """
    started = perf_counter()
    if method not in METHODS:
        raise ProblemValidationError(f"method: expected one of {METHODS}")
    if type(budget_pruning) is not bool or type(dominance_pruning) is not bool:
        raise ProblemValidationError("pruning switches: expected booleans")
    bound = _decimal(budget, "budget")
    sites, groups = _validate(problem)
    stats = _stats()
    missing = [site["id"] for site, group in zip(sites, groups) if not group]
    numbers = [bound, Decimal(0)] + [number for group in groups for item in group
                                      for number in (item.cost, item.carbon)]
    with localcontext() as context:
        context.prec = _precision(numbers, len(groups))
        context.Emax, context.Emin = MAX_EMAX, MIN_EMIN
        context.traps[Inexact] = True
        minimum = None if missing else sum((min(item.cost for item in group) for group in groups), Decimal(0))
        state = None
        if not missing:
            if method == "exact":
                state = _exact(groups, bound, stats, budget_pruning, dominance_pruning)
            elif method == "equal_share":
                state = _equal_share(groups, bound, stats)
            elif method == "greedy":
                state = _greedy(groups, bound, stats)
            else:
                state = _chain(groups, lambda item: (item.carbon, item.cost, item.id), stats)
                stats["complete_states_evaluated"] += 1
        feasible = state is not None and state.cost <= bound
        if state is not None:
            # Recompute from original candidate Decimals before serializing.
            assert state.cost == sum((item.cost for item in state.choices), Decimal(0))
            assert state.carbon == sum((item.carbon for item in state.choices), Decimal(0))
            if method != "unconstrained":
                assert feasible
        result = {
            "method": method,
            "status": "unconstrained_reference" if state and method == "unconstrained" else ("optimal" if state and method == "exact" else "feasible" if state else "infeasible"),
            "budget_usd": decimal_string(bound),
            "feasible": feasible,
            "optimality_proven": method == "exact",
            "total_cost_usd": decimal_string(state.cost) if state else None,
            "total_carbon_kg": decimal_string(state.carbon) if state else None,
            "remaining_budget_usd": decimal_string(bound - state.cost) if state else None,
            "minimum_possible_cost_usd": decimal_string(minimum) if minimum is not None else None,
            "selection": [],
            "stats": stats,
            "pruning": {"applicable": method == "exact", "budget_pruning": budget_pruning if method == "exact" else False,
                        "dominance_pruning": dominance_pruning if method == "exact" else False},
            "reason": "no_feasible_candidate" if missing else ("budget_below_minimum" if state is None else None),
            "sites_without_feasible_candidates": missing,
        }
        if method == "unconstrained":
            result["unconstrained_optimality_proven"] = state is not None
        if state:
            for site, item in zip(sites, state.choices):
                result["selection"].append({"site_id": site["id"], "candidate_id": item.id,
                                            "cost_usd": decimal_string(item.cost), "carbon_kg": decimal_string(item.carbon),
                                            **{field: copy.deepcopy(item.raw[field]) for field in ("configuration", "cost_components", "carbon_components") if field in item.raw}})
    stats["elapsed_seconds"] = perf_counter() - started
    return result
