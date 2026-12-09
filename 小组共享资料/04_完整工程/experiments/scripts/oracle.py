"""Independent exhaustive oracle: one itertools.product, exact Decimal sums.

It neither imports nor reproduces the stagewise solver / pruning logic.
All candidates stay in the Cartesian product; only feasible full combinations
within the budget enter the final objective ordering.
"""
from __future__ import annotations

import itertools
from decimal import Decimal, localcontext


def all_combinations(problem):
    """Materialize all full choices, including infeasible/overbudget choices."""
    with localcontext() as ctx:
        ctx.prec = 100
        result = []
        for combination in itertools.product(*(s["candidates"] for s in problem["sites"])):
            result.append({
                "ids": tuple(c["id"] for c in combination),
                "cost": sum((Decimal(c["cost_usd"]) for c in combination), Decimal(0)),
                "carbon": sum((Decimal(c["carbon_kg"]) for c in combination), Decimal(0)),
                "candidate_feasible": all(c.get("feasible", True) for c in combination),
                "choice": combination,
            })
        return result


def best_for_budget(combinations, budget):
    budget = Decimal(str(budget))
    legal = [c for c in combinations if c["candidate_feasible"] and c["cost"] <= budget]
    return min(legal, key=lambda c: (c["carbon"], c["cost"], c["ids"])) if legal else None


def pareto_switches(combinations):
    """Query every distinct full-combination cost; save changes of the optimum."""
    answer = []
    previous = None
    for cost in sorted({c["cost"] for c in combinations if c["candidate_feasible"]}):
        best = best_for_budget(combinations, cost)
        if best["ids"] != previous:
            answer.append({"budget_usd": format(cost, "f"),
                           "total_cost_usd": format(best["cost"], "f"),
                           "total_carbon_kg": format(best["carbon"], "f"),
                           "candidate_ids": list(best["ids"])})
            previous = best["ids"]
    return answer

