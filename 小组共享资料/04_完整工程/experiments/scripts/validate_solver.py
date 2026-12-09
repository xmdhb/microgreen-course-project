"""Independent black-box checks of public budgetopt API against a product oracle.

Invocation: python -B scripts/validate_solver.py --engineering ../工程
The oracle does not import production preprocessing, pruning, or tie logic.
"""
from __future__ import annotations

import argparse
import copy
import itertools
import random
import sys
import traceback
from decimal import Decimal, localcontext
from pathlib import Path

from common import DEFAULT_PROBLEM, ENGINEERING, EXPERIMENT, decimal_sum, read_json, sha256, timestamp, write_csv, write_json
from oracle import all_combinations, best_for_budget, pareto_switches

FLAGS = list(itertools.product((False, True), repeat=2))
REQUIRED_STATS = {"states_generated", "states_expanded", "pruned_budget", "pruned_dominance", "max_frontier_size", "elapsed_seconds"}


def fixture(name, specs):
    return {"schema_version": 1, "scenario": {"id": name, "data_kind": "synthetic_correctness_fixture"}, "sites": [
        {"id": f"s{i}", "name": f"synthetic_{i}", "candidates": [
            {"id": cid, "cost_usd": str(cost), "carbon_kg": str(carbon), "feasible": valid, "configuration": {}}
            for cid, cost, carbon, valid in group]}
        for i, group in enumerate(specs)]}


def targeted_cases():
    cases = []
    def add(name, groups, budgets):
        p = fixture(name, groups)
        for b in budgets:
            cases.append((f"{name}@{b}", p, str(b)))
    add("fractional_exact_boundary", [[("only", ".1", "1.00000000000000001", True)], [("only", ".2", "2.00000000000000002", True)]], [".3", ".299999999999999999", ".300000000000000001"])
    add("original_precision_boundary", [[("only", "79.99000000000000000", "1", True)], [("only", "7.53408165096443608", "2", True)]], ["87.52408165096443608", "87.52408165096443607"])
    add("zero_free_upgrade", [[("z", "0", "8", True), ("a", "0", "1", True), ("x", "1", "0", True)], [("z", "0", "5", True), ("a", "0", "1", True)]], ["0", ".999999", "1"])
    add("complete_tie_id", [[("z", "1", "2", True), ("a", "1", "2", True)], [("y", "1", "3", True), ("b", "1", "3", True)]], ["2", "9"])
    add("carbon_tie_lower_cost", [[("expensive", "2", "3", True), ("cheap", "1", "3", True)], [("only", "1", "2", True)]], ["3"])
    add("cross_site_cost_tie", [[("z", "0", "5", True), ("a", "1", "4", True)], [("z", "0", "5", True), ("a", "1", "4", True)]], ["1", "2"])
    add("no_feasible_candidate", [[("a", "0", "0", False), ("b", "2", "1", False)], [("a", "0", "1", True)]], ["0", "10"])
    add("skip_infeasible_clean", [[("invalid", "0", "0", False), ("valid", "1", "2", True)], [("only", "0", "1", True)]], ["0", "1"])
    add("strict_dominance", [[("dominated", "3", "8", True), ("best", "1", "2", True), ("equal_carbon", "2", "2", True)], [("only", "0", "1", True)]], ["1", "3"])
    add("expensive_lower_carbon_must_survive", [[("cheap", "0", "10", True), ("clean", "2", "0", True)], [("only", "1", "1", True)]], ["1", "3"])
    add("incomparable_partial_states", [[("cheap", "1", "9", True), ("clean", "4", "2", True)], [("cheap", "1", "6", True), ("clean", "4", "1", True)], [("only", "2", "1", True)]], ["4", "7", "10"])
    add("equal_share_no_redistribution", [[("cheap", "0", "10", True), ("clean", "4", "0", True)], [("only", "0", "1", True)]], ["4"])
    add("greedy_affordable_scan", [[("cheap", "0", "10", True), ("too_expensive", "10", "0", True)], [("cheap", "0", "10", True), ("affordable", "2", "9", True)]], ["2"])
    add("greedy_multiple_upgrades", [[("base", "0", "12", True), ("middle", "2", "5", True), ("final", "5", "0", True)], [("base", "0", "10", True), ("upgrade", "2", "4", True)]], ["2", "4", "7"])
    add("greedy_tie_deterministic", [[("base", "0", "2", True), ("upgrade", "1", "1", True)], [("base", "0", "2", True), ("upgrade", "1", "1", True)]], ["1"])
    add("empty_candidate_group", [[], [("only", "0", "1", True)]], ["0", "10"])
    add("single_site_fraction_boundary", [[("cheap", ".01", "3", True), ("clean", ".015", "1", True)]], [".01499999999999999999", ".015"])
    add("more_than_default_decimal_precision", [[("only", ".333333333333333333333333333333333333", "1", True)]]*3, [".999999999999999999999999999999999999", ".999999999999999999999999999999999998"])
    return cases


def random_cases(seed=20261209, n=40):
    rng = random.Random(seed)
    cases = []
    for k in range(n):
        groups = []
        for i in range(rng.randint(2, 5)):
            groups.append([(f"c{j:02d}", format(Decimal(rng.randint(0, 1000))/100, "f"), format(Decimal(rng.randint(0, 1000))/100, "f"), rng.random() > .12) for j in range(rng.randint(2, 5))])
        p = fixture(f"seeded_{k:02d}", groups)
        combinations = all_combinations(p)
        full_legal = [c for c in combinations if c["candidate_feasible"]]
        if full_legal:
            costs = sorted({c["cost"] for c in full_legal})
            minimum, maximum = costs[0], costs[-1]
            budgets = [max(Decimal(0), minimum-Decimal(".00000000000000001")), minimum, (minimum+maximum)/2, maximum, rng.choice(costs)]
        else:
            budgets = [Decimal(100)]
        for j, b in enumerate(budgets):
            cases.append((f"seeded_{k:02d}_budget{j}", p, str(b)))
    return cases


def check_result(problem, budget, method, result, expected=None):
    required = {"method", "status", "budget_usd", "feasible", "optimality_proven", "total_cost_usd", "total_carbon_kg", "selection", "stats"}
    assert required <= result.keys(), f"missing result fields {required-result.keys()}"
    assert REQUIRED_STATS <= result["stats"].keys(), f"missing stats {REQUIRED_STATS-result['stats'].keys()}"
    for key in REQUIRED_STATS-{"elapsed_seconds"}:
        assert isinstance(result["stats"][key], int) and result["stats"][key] >= 0, (key, result["stats"][key])
    assert result["stats"]["elapsed_seconds"] >= 0
    assert result["method"] == method
    assert Decimal(str(result["budget_usd"])) == Decimal(str(budget))
    if result["total_cost_usd"] is None:
        assert not result["feasible"]
        assert result["total_carbon_kg"] is None
        assert not result["selection"]
        if method == "exact":
            assert expected is None, "returned infeasible though oracle found a full combination"
        return
    assert len(result["selection"]) == len(problem["sites"]), "not exactly one selection per site"
    chosen = []
    for site, selected in zip(problem["sites"], result["selection"]):
        assert selected["site_id"] == site["id"], "selection order differs from input site order"
        match = [c for c in site["candidates"] if c["id"] == selected["candidate_id"]]
        assert len(match) == 1 and match[0].get("feasible", True), "invalid/infeasible selected candidate"
        c = match[0]
        assert Decimal(selected["cost_usd"]) == Decimal(c["cost_usd"])
        assert Decimal(selected["carbon_kg"]) == Decimal(c["carbon_kg"])
        chosen.append(c)
    cost = decimal_sum(c["cost_usd"] for c in chosen)
    carbon = decimal_sum(c["carbon_kg"] for c in chosen)
    assert Decimal(result["total_cost_usd"]) == cost, ("cost sum", cost, result["total_cost_usd"])
    assert Decimal(result["total_carbon_kg"]) == carbon, ("carbon sum", carbon, result["total_carbon_kg"])
    if method != "unconstrained":
        assert cost <= Decimal(str(budget)), ("over budget", cost, budget)
        assert result["feasible"] is True
    else:
        assert result["status"] == "unconstrained_reference"
    if method == "exact":
        assert expected is not None
        assert result["optimality_proven"] is True
        observed = (carbon, cost, tuple(c["id"] for c in chosen))
        assert observed == (expected["carbon"], expected["cost"], expected["ids"]), ("oracle mismatch", observed, expected["carbon"], expected["cost"], expected["ids"])


def compare_original_sources(problem):
    independent = read_json(EXPERIMENT / "data/independent_original_case.json")
    assert len(problem["sites"]) == len(independent["sites"]) == 3
    # Match by numeric cost/carbon instead of relying on the adapter's ID names.
    matched_sites = set()
    mapping = []
    for site in problem["sites"]:
        observed = sorted((Decimal(c["cost_usd"]), Decimal(c["carbon_kg"])) for c in site["candidates"])
        assert len(observed) == 5
        matches = [s for s in independent["sites"] if observed == sorted((Decimal(c["cost_usd"]), Decimal(c["carbon_kg"])) for c in s["candidates"])]
        assert len(matches) == 1, f"source/fee mismatch for {site['id']}: {observed}"
        assert matches[0]["id"] not in matched_sites
        matched_sites.add(matches[0]["id"])
        mapping.append({"public_site_id": site["id"], "source_site_id": matches[0]["id"]})
    return mapping


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--engineering", type=Path, default=ENGINEERING)
    parser.add_argument("--problem", type=Path, default=DEFAULT_PROBLEM)
    parser.add_argument("--output", type=Path, default=EXPERIMENT / "results/validation")
    args = parser.parse_args()
    sys.path.insert(0, str(args.engineering.resolve()))
    from budgetopt.api import load_problem, solve
    records, failures = [], []
    source_mapping = None
    try:
        original = load_problem(args.problem)
        source_mapping = compare_original_sources(original)
        records.append({"case": "original_source_cost_carbon_match", "method": "source_audit", "budget": "", "budget_pruning": "", "dominance_pruning": "", "status": "pass"})
    except Exception as exc:
        failures.append({"case": "original_source_cost_carbon_match", "error": repr(exc), "traceback": traceback.format_exc()})
        records.append({"case": "original_source_cost_carbon_match", "method": "source_audit", "budget": "", "budget_pruning": "", "dominance_pruning": "", "status": "fail"})
        original = read_json(args.problem)

    targeted = targeted_cases()
    seeded = random_cases()
    combinations = all_combinations(original)
    assert len(combinations) == 125
    # All 125 full combinations are explicitly saved, not only frontier points.
    write_csv(args.output / "original_all_125_combinations.csv", [{"candidate_ids": "|".join(c["ids"]), "cost_usd": str(c["cost"]), "carbon_kg": str(c["carbon"]), "candidate_feasible": c["candidate_feasible"]} for c in combinations])
    original_budgets = sorted({c["cost"] for c in combinations})
    boundary_step = Decimal(".00000000000000001")
    full_budgets = sorted(set(original_budgets + [max(Decimal(0), c-boundary_step) for c in original_budgets]))
    cases = targeted + seeded + [(f"original_budget_{i:03d}", original, str(b)) for i, b in enumerate(full_budgets)]
    for name, p, budget in cases:
        enum = all_combinations(p)
        expected = best_for_budget(enum, budget)
        for bp, dp in FLAGS:
            row = {"case": name, "method": "exact", "budget": budget, "budget_pruning": bp, "dominance_pruning": dp}
            try:
                before = copy.deepcopy(p)
                result = solve(p, budget, method="exact", budget_pruning=bp, dominance_pruning=dp)
                assert p == before, "solve mutated the caller's problem"
                check_result(p, budget, "exact", result, expected)
                row.update(status="pass", total_cost_usd=result["total_cost_usd"], total_carbon_kg=result["total_carbon_kg"], selection="|".join(c["candidate_id"] for c in result["selection"]))
            except Exception as exc:
                row.update(status="fail", total_cost_usd=None, total_carbon_kg=None, selection="")
                failures.append({**row, "error": repr(exc), "problem": p, "oracle_expected": None if expected is None else {"cost": str(expected["cost"]), "carbon": str(expected["carbon"]), "ids": expected["ids"]}, "traceback": traceback.format_exc()})
            records.append(row)
        # Check all comparisons on the same candidate set, not an altered front.
        for method in ("equal_share", "greedy", "unconstrained"):
            row = {"case": name, "method": method, "budget": budget, "budget_pruning": "", "dominance_pruning": ""}
            try:
                before = copy.deepcopy(p)
                result = solve(p, budget, method=method)
                assert p == before, "solve mutated the caller's problem"
                check_result(p, budget, method, result)
                if result["total_carbon_kg"] is not None and expected is not None and method != "unconstrained":
                    assert Decimal(result["total_carbon_kg"]) >= expected["carbon"], "heuristic beats independent optimum"
                if method == "unconstrained" and result["total_carbon_kg"] is not None:
                    any_budget_best = min((c for c in enum if c["candidate_feasible"]), key=lambda c: (c["carbon"], c["cost"], c["ids"]))
                    observed = (Decimal(result["total_carbon_kg"]), Decimal(result["total_cost_usd"]), tuple(c["candidate_id"] for c in result["selection"]))
                    assert observed == (any_budget_best["carbon"], any_budget_best["cost"], any_budget_best["ids"])
                if method in ("equal_share", "greedy") and expected is not None:
                    assert result["feasible"], "heuristic did not return minimum-cost feasible deployment"
                row.update(status="pass", total_cost_usd=result["total_cost_usd"], total_carbon_kg=result["total_carbon_kg"], selection="|".join(c["candidate_id"] for c in result["selection"]))
            except Exception as exc:
                row.update(status="fail", total_cost_usd=None, total_carbon_kg=None, selection="")
                failures.append({**row, "error": repr(exc), "problem": p, "traceback": traceback.format_exc()})
            records.append(row)
    # Explicit algorithm-behavior checks not implied by budget legality alone.
    behavior_checks = []
    def behavior(name, p, budget, method, predicate):
        try:
            r = solve(p, budget, method=method)
            passed = bool(predicate(r))
            behavior_checks.append((name, passed))
            if not passed:
                failures.append({"case": name, "error": "documented comparison behavior differs", "problem": p, "budget": budget, "result": r})
        except Exception as exc:
            behavior_checks.append((name, False))
            failures.append({"case": name, "error": repr(exc), "problem": p, "budget": budget, "method": method, "traceback": traceback.format_exc()})
    for name, p, budget in targeted:
        if name.startswith("equal_share_no_redistribution"):
            behavior("equal_share_preserves_unspent_share", p, budget, "equal_share", lambda r: Decimal(r["total_carbon_kg"]) == 11)
        if name.startswith("greedy_affordable_scan"):
            behavior("greedy_scans_affordable_upgrades", p, budget, "greedy", lambda r: Decimal(r["total_cost_usd"]) == 2 and Decimal(r["total_carbon_kg"]) == 19)
        if name.startswith("zero_free_upgrade@0"):
            for method in ("equal_share", "greedy"):
                behavior(f"{method}_takes_zero_cost_carbon_reduction", p, budget, method, lambda r: Decimal(r["total_carbon_kg"]) == 2)
    for name, passed in behavior_checks:
        records.append({"case": name, "method": "behavior", "budget": "", "budget_pruning": "", "dominance_pruning": "", "status": "pass" if passed else "fail"})
    fields = ["case", "method", "budget", "budget_pruning", "dominance_pruning", "status", "total_cost_usd", "total_carbon_kg", "selection"]
    write_csv(args.output / "checks.csv", records, fields)
    write_json(args.output / "failures.json", failures)
    write_json(args.output / "fixtures.json", {"targeted": [{"name": n, "budget_usd": b, "problem": p} for n, p, b in targeted], "seed": 20261209, "random_problem_count": 40, "random_budget_cases": len(seeded)})
    write_json(args.output / "original_pareto_switches.json", pareto_switches(combinations))
    code_files = sorted((args.engineering / "budgetopt").rglob("*.py"))
    summary = {"status": "pass" if not failures else "fail", "timestamp_utc": timestamp(), "total_checks": len(records), "passed_checks": sum(r["status"] == "pass" for r in records), "failed_checks": sum(r["status"] == "fail" for r in records), "failure_records": len(failures),
        "targeted_budget_cases": len(targeted), "random_seed": 20261209, "random_problems": 40, "random_budget_cases": len(seeded), "original_full_combinations_enumerated": len(combinations), "original_distinct_combination_costs": len(original_budgets), "original_boundary_budgets": len(full_budgets), "pruning_flag_combinations": [list(f) for f in FLAGS], "source_mapping": source_mapping,
        "problem_path": str(args.problem), "problem_sha256": sha256(args.problem), "solver_sources": [{"path": str(f.relative_to(args.engineering)), "sha256": sha256(f)} for f in code_files]}
    write_json(args.output / "summary.json", summary)
    print(f"{summary['status'].upper()}: {summary['passed_checks']}/{summary['total_checks']} checks; {len(failures)} failure records")
    for f in failures[:8]:
        print(f["case"], f["error"])
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
