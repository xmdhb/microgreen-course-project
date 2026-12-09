"""Original unchanged 3x5 candidates; fixed grid plus every optimum switch."""
from __future__ import annotations

import argparse
import sys
from decimal import Decimal, localcontext
from pathlib import Path

from common import DEFAULT_PROBLEM, ENGINEERING, EXPERIMENT, sha256, timestamp, write_csv, write_json
from oracle import all_combinations, best_for_budget, pareto_switches
from validate_solver import check_result, compare_original_sources


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--engineering", type=Path, default=ENGINEERING)
    parser.add_argument("--problem", type=Path, default=DEFAULT_PROBLEM)
    parser.add_argument("--output", type=Path, default=EXPERIMENT / "results/budget_scan")
    args = parser.parse_args()
    sys.path.insert(0, str(args.engineering.resolve()))
    from budgetopt.api import load_problem, solve
    p = load_problem(args.problem)
    mapping = compare_original_sources(p)
    enum = all_combinations(p)
    switches = pareto_switches(enum)
    minimum = min(c["cost"] for c in enum if c["candidate_feasible"])
    sufficient = min((c for c in enum if c["candidate_feasible"]), key=lambda c: (c["carbon"], c["cost"], c["ids"]))["cost"]
    cheapest = [min((c for c in s["candidates"] if c.get("feasible", True)), key=lambda c: (Decimal(c["cost_usd"]), Decimal(c["carbon_kg"]), c["id"])) for s in p["sites"]]
    cleanest = [min((c for c in s["candidates"] if c.get("feasible", True)), key=lambda c: (Decimal(c["carbon_kg"]), Decimal(c["cost_usd"]), c["id"])) for s in p["sites"]]
    equal_share_sufficient = minimum + len(p["sites"])*max(Decimal(clean["cost_usd"])-Decimal(cheap["cost_usd"]) for clean, cheap in zip(cleanest, cheapest))
    with localcontext() as ctx:
        ctx.prec = 100
        budgets = {minimum - Decimal(".01"), sufficient + (sufficient-minimum)/10, equal_share_sufficient}
        budgets.update(minimum + (sufficient-minimum)*i/40 for i in range(41))
        for s in switches:
            budgets.add(Decimal(s["budget_usd"]))
            budgets.add(Decimal(s["budget_usd"])-Decimal(".00000000000000001"))
        # Equal-share quotas change only at these analytically derived costs.
        # Include all such thresholds in range, rather than drawing an unknown
        # transition across a large gap between the main grid and loose endpoint.
        for site, cheap in zip(p["sites"], cheapest):
            for candidate in site["candidates"]:
                threshold = minimum + len(p["sites"])*(Decimal(candidate["cost_usd"])-Decimal(cheap["cost_usd"]))
                if minimum <= threshold <= equal_share_sufficient:
                    budgets.add(threshold)
                    budgets.add(threshold-Decimal(".00000000000000001"))
        budgets = sorted(budgets)
    rows, details = [], []
    for b in budgets:
        expected = best_for_budget(enum, b)
        for method in ("exact", "equal_share", "greedy", "unconstrained"):
            r = solve(p, str(b), method=method, budget_pruning=True, dominance_pruning=True)
            check_result(p, str(b), method, r, expected)
            cost = None if r["total_cost_usd"] is None else Decimal(r["total_cost_usd"])
            carb = None if r["total_carbon_kg"] is None else Decimal(r["total_carbon_kg"])
            within = cost is not None and cost <= b
            gap = None if expected is None or carb is None else carb-expected["carbon"]
            row = {"budget_usd": str(b), "method": method, "status": r["status"], "solver_feasible": r["feasible"], "within_budget": within,
                   "main_comparison_feasible": within and method != "unconstrained", "optimality_proven": r["optimality_proven"],
                   "total_cost_usd": r["total_cost_usd"], "total_carbon_kg": r["total_carbon_kg"],
                   "unspent_budget_usd": None if cost is None else str(b-cost), "gap_from_exact_kg": None if gap is None else str(gap),
                   "selection_ids": "|".join(c["candidate_id"] for c in r["selection"])}
            for i, s in enumerate(p["sites"]):
                row[f"site_{i}_id"] = s["id"]
                row[f"site_{i}_candidate_id"] = r["selection"][i]["candidate_id"] if r["selection"] else None
            rows.append(row)
            details.append({"budget_usd": str(b), "result": r})
    write_csv(args.output / "scan.csv", rows)
    write_json(args.output / "full_results.json", details)
    write_json(args.output / "pareto_switches.json", switches)
    gaps = {}
    for method in ("equal_share", "greedy"):
        subset = [r for r in rows if r["method"] == method and r["main_comparison_feasible"]]
        maxrow = max(subset, key=lambda r: Decimal(r["gap_from_exact_kg"]))
        gaps[method] = {"feasible_budget_points": len(subset), "matches_exact_points": sum(Decimal(r["gap_from_exact_kg"]) == 0 for r in subset), "strictly_worse_points": sum(Decimal(r["gap_from_exact_kg"]) > 0 for r in subset),
                        "maximum_gap_kg": maxrow["gap_from_exact_kg"], "maximum_gap_budget_usd": maxrow["budget_usd"], "heuristic_carbon_at_maximum_gap_kg": maxrow["total_carbon_kg"]}
    summary = {"status": "pass", "timestamp_utc": timestamp(), "problem_sha256": sha256(args.problem), "candidate_count": 15, "independent_combinations": len(enum), "budget_points": len(budgets), "method_runs": len(rows),
        "grid_rule": "41 equally spaced Decimal points [minimum feasible cost, minimum cost among unconstrained carbon optima], all Pareto switch costs and switch-minus-1e-17, minimum-minus-0.01, sufficient-plus-10%-range, deterministic equal-share sufficient budget minimum+n*max(cleanest_i-cheapest_i), and every equal-share candidate quota threshold within that range plus threshold-minus-1e-17; duplicates removed; fixed for all methods",
        "minimum_feasible_budget_usd": str(minimum), "sufficient_budget_usd": str(sufficient), "equal_share_sufficient_budget_usd": str(equal_share_sufficient), "unconstrained_carbon_lower_bound_kg": switches[-1]["total_carbon_kg"], "pareto_switch_count": len(switches), "source_mapping": mapping, "gaps": gaps,
        "scope": "Original 3 sites x 5 candidates, 6 IPS, 48x30 days. Priced-component lifetime model budget; no hourly finite-storage success guarantee. Unconstrained is only a lower-bound reference, excluded from feasible main comparison even when affordable."}
    write_json(args.output / "summary.json", summary)
    print(f"PASS original budget scan: {len(budgets)} budgets x 4 methods = {len(rows)} runs")
    print(summary["gaps"])


if __name__ == "__main__":
    main()
