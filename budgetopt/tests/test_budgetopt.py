"""Independent exact reference uses rational arithmetic and Cartesian products."""

from __future__ import annotations

import copy
import csv
import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

from budgetopt.api import ProblemValidationError, load_problem, solve
from budgetopt.generate_case import build_case, find_baseline

PACKAGE = Path(__file__).resolve().parents[1]
ENGINEERING = PACKAGE.parent
CASE_PATH = PACKAGE / "data" / "central_park_case.json"


def make_problem(groups):
    return {"schema_version": 1, "scenario": {"id": "independent_test"},
            "sites": [{"id": f"s{site_index}", "name": f"Site {site_index}",
                       "candidates": [{"id": candidate_id, "cost_usd": cost, "carbon_kg": carbon,
                                       "feasible": feasible} for candidate_id, cost, carbon, feasible in group]}
                      for site_index, group in enumerate(groups)]}


def brute_reference(problem, budget):
    groups = [[item for item in site["candidates"] if item["feasible"]] for site in problem["sites"]]
    best = None
    for selection in itertools.product(*groups):
        total_cost = sum((Fraction(item["cost_usd"]) for item in selection), Fraction(0))
        if total_cost > Fraction(budget):
            continue
        total_carbon = sum((Fraction(item["carbon_kg"]) for item in selection), Fraction(0))
        objective = total_carbon, total_cost, tuple(item["id"] for item in selection)
        if best is None or objective < best:
            best = objective
    return best


class ReferenceAssertions:
    def assert_matches_reference(self, problem, budget):
        expected = brute_reference(problem, budget)
        for budget_pruning, dominance in itertools.product((False, True), repeat=2):
            with self.subTest(budget=budget, budget_pruning=budget_pruning, dominance=dominance):
                actual = solve(problem, budget, "exact", budget_pruning, dominance)
                self.assertTrue(actual["optimality_proven"])
                if expected is None:
                    self.assertFalse(actual["feasible"])
                    self.assertEqual(actual["status"], "infeasible")
                    self.assertIsNone(actual["total_carbon_kg"])
                    self.assertIsNone(actual["total_cost_usd"])
                    self.assertEqual(actual["selection"], [])
                else:
                    self.assertTrue(actual["feasible"])
                    self.assertEqual((Fraction(actual["total_carbon_kg"]), Fraction(actual["total_cost_usd"]),
                                      tuple(row["candidate_id"] for row in actual["selection"])), expected)
                    self.assert_legal(problem, budget, actual)

    def assert_legal(self, problem, budget, result):
        if not result["feasible"]:
            return
        self.assertEqual([row["site_id"] for row in result["selection"]], [site["id"] for site in problem["sites"]])
        cost = Fraction(0)
        carbon = Fraction(0)
        for site, row in zip(problem["sites"], result["selection"]):
            selected = next(candidate for candidate in site["candidates"] if candidate["id"] == row["candidate_id"])
            self.assertTrue(selected["feasible"])
            self.assertEqual(Fraction(row["cost_usd"]), Fraction(selected["cost_usd"]))
            self.assertEqual(Fraction(row["carbon_kg"]), Fraction(selected["carbon_kg"]))
            cost += Fraction(selected["cost_usd"])
            carbon += Fraction(selected["carbon_kg"])
        self.assertEqual(cost, Fraction(result["total_cost_usd"]))
        self.assertEqual(carbon, Fraction(result["total_carbon_kg"]))
        self.assertLessEqual(cost, Fraction(budget))


class SolverTests(ReferenceAssertions, unittest.TestCase):
    def test_fractional_feasibility_boundary(self):
        problem = make_problem([[("a", "0.1", "3", True)], [("b", "0.2", "4", True)]])
        for budget in ("0.3", "0.2999999999999999999999999999999999999999"):
            self.assert_matches_reference(problem, budget)

    def test_precision_exceeds_default_context(self):
        problem = make_problem([[("a", "1.0000000000000000000000000000000000000001", "0.0000000000000000000000000000000000000002", True)],
                                [("b", "0.0000000000000000000000000000000000000002", "1.0000000000000000000000000000000000000001", True)]])
        with localcontext() as context:
            context.prec = 3
            self.assert_matches_reference(problem, "1.0000000000000000000000000000000000000003")
            self.assert_matches_reference(problem, "1.0000000000000000000000000000000000000002")

    def test_expensive_low_carbon_tradeoff_is_retained(self):
        problem = make_problem([[("cheap", "1", "100", True), ("green", "4", "2", True)],
                                [("cheap", "1", "100", True), ("green", "4", "1", True)]])
        self.assert_matches_reference(problem, "5")
        result = solve(problem, "5", dominance_pruning=True)
        self.assertEqual([row["candidate_id"] for row in result["selection"]], ["cheap", "green"])

    def test_equal_carbon_prefers_lower_cost(self):
        problem = make_problem([[("a", "2", "1", True), ("z", "1", "1", True)]])
        self.assert_matches_reference(problem, "2")
        self.assertEqual(solve(problem, "2")["selection"][0]["candidate_id"], "z")

    def test_equal_objective_prefers_ids_in_site_order(self):
        problem = make_problem([[("z", "1", "1", True), ("a", "1", "1", True)],
                                [("y", "1", "1", True), ("b", "1", "1", True)]])
        self.assert_matches_reference(problem, "2")
        result = solve(problem, "2", dominance_pruning=True)
        self.assertEqual([row["candidate_id"] for row in result["selection"]], ["a", "b"])
        self.assertEqual(result["stats"]["pruned_dominance"], 0)
        self.assertGreater(result["stats"]["pruned_equivalent"], 0)

    def test_zero_cost_and_zero_budget(self):
        problem = make_problem([[("bad", "0", "5", True), ("good", "0", "0", True)]])
        self.assert_matches_reference(problem, "0")
        for method in ("equal_share", "greedy", "unconstrained"):
            self.assertEqual(solve(problem, "0", method)["total_carbon_kg"], "0")

    def test_no_feasible_candidate_is_explicit(self):
        for groups in ([[("blocked", "0", "0", False)]], [[]]):
            problem = make_problem(groups)
            self.assert_matches_reference(problem, "100")
            for method in ("equal_share", "greedy", "unconstrained"):
                result = solve(problem, "100", method)
                self.assertFalse(result["feasible"])
                self.assertIsNone(result["total_carbon_kg"])
                self.assertEqual(result["reason"], "no_feasible_candidate")

    def test_infeasible_option_is_not_selected(self):
        problem = make_problem([[("fake", "0", "0", False), ("real", "2", "3", True)]])
        self.assert_matches_reference(problem, "2")

    def test_budget_lower_bound_root_pruning_and_full_counts(self):
        problem = make_problem([[('a', '1', '1', True), ('b', '2', '0', True)]] * 3)
        result = solve(problem, "2.99")
        self.assertEqual(result["stats"]["pruned_budget"], 1)
        self.assertEqual(result["stats"]["states_generated"], 1)
        self.assertEqual(result["stats"]["states_expanded"], 0)
        full = solve(problem, "2.99", budget_pruning=False)
        self.assertEqual(full["stats"]["states_generated"], 15)
        self.assertEqual(full["stats"]["states_expanded"], 7)
        self.assertFalse(full["feasible"])

    def test_strict_dominance_and_equivalence_are_distinct(self):
        problem = make_problem([[("a", "1", "1", True), ("b", "2", "1", True),
                                 ("c", "1", "2", True), ("d", "1", "1", True)]])
        self.assert_matches_reference(problem, "5")
        result = solve(problem, "5", dominance_pruning=True)
        self.assertEqual(result["stats"]["pruned_dominance"], 2)
        self.assertEqual(result["stats"]["pruned_equivalent"], 1)

    def test_equal_share_exact_repeating_quota(self):
        group = [("base", "0", "10", True), ("upgrade", "0.1", "0", True)]
        problem = make_problem([group] * 3)
        self.assertEqual(solve(problem, "0.3", "equal_share")["total_carbon_kg"], "0")
        result = solve(problem, "0.29999999999999999999999999999999999", "equal_share")
        self.assertEqual(result["total_carbon_kg"], "30")
        self.assert_legal(problem, "0.29999999999999999999999999999999999", result)

    def test_equal_share_does_not_redistribute_unused_funds(self):
        problem = make_problem([[("base", "0", "10", True), ("upgrade", "6", "0", True)], [("only", "0", "1", True)]])
        result = solve(problem, "10", "equal_share")
        self.assertEqual(result["total_carbon_kg"], "11")
        self.assertEqual(solve(problem, "10")["total_carbon_kg"], "1")

    def test_greedy_skips_unaffordable_high_ratio(self):
        problem = make_problem([[("base", "0", "100", True), ("big", "11", "0", True)],
                                [("base", "0", "100", True), ("small", "4", "90", True)]])
        result = solve(problem, "4", "greedy")
        self.assertEqual(result["total_carbon_kg"], "190")
        self.assert_legal(problem, "4", result)

    def test_greedy_is_allowed_to_be_suboptimal(self):
        problem = make_problem([[("base", "0", "10", True), ("ratio", "6", "1", True)],
                                [("base", "0", "10", True), ("optimal", "10", "0", True)]])
        self.assertEqual(solve(problem, "10", "greedy")["total_carbon_kg"], "11")
        self.assertEqual(solve(problem, "10")["total_carbon_kg"], "10")
        self.assertFalse(solve(problem, "10", "greedy")["optimality_proven"])

    def test_greedy_ratio_tie_is_deterministic(self):
        problem = make_problem([[("base", "0", "10", True), ("a", "2", "8", True)],
                                [("base", "0", "10", True), ("b", "4", "6", True)]])
        result = solve(problem, "4", "greedy")
        self.assertEqual([row["candidate_id"] for row in result["selection"]], ["base", "b"])

    def test_unconstrained_over_budget_is_reference(self):
        problem = make_problem([[("base", "1", "10", True), ("low", "100", "0", True)]])
        result = solve(problem, "1", "unconstrained")
        self.assertEqual(result["status"], "unconstrained_reference")
        self.assertFalse(result["feasible"])
        self.assertFalse(result["optimality_proven"])
        self.assertTrue(result["unconstrained_optimality_proven"])
        self.assertEqual(result["total_cost_usd"], "100")
        self.assertEqual(result["remaining_budget_usd"], "-99")

    def test_input_is_not_mutated(self):
        problem = make_problem([[("a", "1", "1", True), ("b", "2", "0", True)]])
        original = copy.deepcopy(problem)
        for method in ("exact", "equal_share", "greedy", "unconstrained"):
            solve(problem, "2", method, True, True)
        self.assertEqual(problem, original)

    def test_seeded_small_instances_against_independent_rationals(self):
        rng = random.Random(20261209)
        for instance in range(30):
            groups = []
            for site in range(rng.randint(1, 4)):
                group = [(f"c{item}", str(Decimal(rng.randint(0, 50)) / 1000),
                          str(Decimal(rng.randint(0, 90)) / 1000), rng.random() > 0.12)
                         for item in range(rng.randint(1, 5))]
                groups.append(group)
            problem = make_problem(groups)
            for budget in ("0", "0.05", "0.1", "0.2"):
                with self.subTest(instance=instance):
                    self.assert_matches_reference(problem, budget)
                    for method in ("equal_share", "greedy"):
                        result = solve(problem, budget, method)
                        self.assert_legal(problem, budget, result)
                        self.assertEqual(result["feasible"], brute_reference(problem, budget) is not None)


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.problem = make_problem([[("a", "1", "2", True)]])

    def test_invalid_budgets_and_methods(self):
        for value in (1, 1.0, None, True, "NaN", "Infinity", "-1", "1_000", " 1", Decimal("NaN"), Decimal("Infinity")):
            with self.subTest(value=value), self.assertRaises(ProblemValidationError):
                solve(self.problem, value)
        with self.assertRaises(ProblemValidationError):
            solve(self.problem, "1", "mystery")
        with self.assertRaises(ProblemValidationError):
            solve(self.problem, "1", budget_pruning="false")

    def test_invalid_values_even_in_excluded_candidates(self):
        for field, value in (("cost_usd", "NaN"), ("carbon_kg", "Infinity"), ("cost_usd", 1.0),
                             ("carbon_kg", None), ("cost_usd", "-0.1"), ("feasible", 1)):
            problem = copy.deepcopy(self.problem)
            candidate = problem["sites"][0]["candidates"][0]
            candidate["feasible"] = False
            candidate[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ProblemValidationError):
                solve(problem, "10")

    def test_missing_and_duplicate_fields(self):
        invalid = []
        item = copy.deepcopy(self.problem)
        item["sites"].append(copy.deepcopy(item["sites"][0]))
        invalid.append(item)
        item = copy.deepcopy(self.problem)
        item["sites"][0]["candidates"] *= 2
        invalid.append(item)
        for key in ("schema_version", "scenario", "sites"):
            item = copy.deepcopy(self.problem)
            del item[key]
            invalid.append(item)
        item = copy.deepcopy(self.problem)
        item["sites"] = []
        invalid.append(item)
        for item in invalid:
            with self.assertRaises(ProblemValidationError):
                solve(item, "10")

    def test_nonfinite_extra_json_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory(prefix="budgetopt 输入 ") as directory:
            path = Path(directory) / "问题.json"
            for content in ('{"schema_version":1,"schema_version":1}',
                            json.dumps({**self.problem, "bad": float("nan")}),
                            json.dumps({**self.problem, "bad": float("inf")})):
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(ProblemValidationError):
                    load_problem(path)

    def test_decimal_arguments_and_scientific_notation(self):
        self.problem["sites"][0]["candidates"][0]["cost_usd"] = Decimal("1e-2")
        result = solve(self.problem, Decimal("0.01"))
        self.assertTrue(result["feasible"])
        self.assertEqual(result["total_cost_usd"], "0.01")


class OriginalCaseTests(ReferenceAssertions, unittest.TestCase):
    def test_original_case_exact_across_budget_boundaries(self):
        problem = load_problem(CASE_PATH)
        budgets = ("0", "261.47874986403244511", "261.47874986403244512", "265", "270", "275", "280", "285", "290", "295", "296.81193693858472944", "300", "400")
        for budget in budgets:
            self.assert_matches_reference(problem, budget)
            for method in ("equal_share", "greedy"):
                self.assert_legal(problem, budget, solve(problem, budget, method))

    def test_original_case_full_search_statistics(self):
        result = solve(load_problem(CASE_PATH), "300", budget_pruning=False, dominance_pruning=False)
        self.assertEqual(result["stats"]["states_generated"], 156)
        self.assertEqual(result["stats"]["states_expanded"], 31)
        self.assertEqual(result["stats"]["max_frontier_size"], 125)
        self.assertEqual(result["stats"]["pruned_budget"], 0)
        self.assertEqual(result["stats"]["pruned_dominance"], 0)

    def test_raw_rows_and_components_independent_cost_formula(self):
        problem = load_problem(CASE_PATH)
        root = find_baseline()
        with (root / "results/author_v0_locked/fig14_simulate/tables/results_df.csv").open(encoding="utf-8-sig", newline="") as handle:
            source_sim = list(csv.DictReader(handle))
        with (root / "results/author_v0_locked/fig14_plot/tables/filtered_dfs.csv").open(encoding="utf-8-sig", newline="") as handle:
            source_carbon = list(csv.DictReader(handle))
        self.assertEqual(len(problem["sites"]), 3)
        self.assertEqual(sum(len(site["candidates"]) for site in problem["sites"]), 15)
        for site in problem["sites"]:
            self.assertEqual(len(site["candidates"]), 5)
            for item in site["candidates"]:
                provenance = item["provenance"]
                sim = source_sim[provenance["simulation_row_index"]]
                carbon = source_carbon[provenance["carbon_row_index"]]
                area = Fraction(sim["solar_panel_size_cm2"])
                q = Fraction(sim["num_batteries_needed_for_two_weeks"])
                # Independent literal price arithmetic, not the generator's component map.
                expected = Fraction("79.99") + area / 10 + q * Fraction(16, 5)
                if area:
                    expected += Fraction("3.83")
                self.assertEqual(Fraction(item["cost_usd"]), expected)
                self.assertEqual(sum(map(Fraction, item["cost_components"].values())), expected)
                self.assertEqual(item["carbon_kg"], carbon["total_carbon_kgCO2e"])
                self.assertEqual(sum(map(Fraction, item["carbon_components"].values())), Fraction(item["carbon_kg"]))
                self.assertEqual(Fraction(item["configuration"]["solar_panel_area_cm2"]), area)

    def test_rebuild_matches_all_saved_data(self):
        problem, audit, manifest = build_case(find_baseline())
        for name, regenerated in (("central_park_case.json", problem), ("cost_audit.json", audit), ("source_manifest.json", manifest)):
            saved = json.loads((PACKAGE / "data" / name).read_text(encoding="utf-8"))
            self.assertEqual(saved, regenerated)

    def test_cli_from_unicode_path_and_invalid_input(self):
        environment = {**os.environ, "PYTHONPATH": str(ENGINEERING), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        with tempfile.TemporaryDirectory(prefix="budgetopt 中文 path ") as directory:
            output = Path(directory) / "结果.json"
            for method in ("exact", "equal_share", "greedy", "unconstrained"):
                command = [sys.executable, "-m", "budgetopt.cli", "--problem", str(CASE_PATH), "--budget", "280", "--method", method,
                           "--no-budget-pruning", "--dominance-pruning", "--output", str(output)]
                result = subprocess.run(command, cwd=directory, env=environment, text=True, encoding="utf-8", capture_output=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["method"], method)
            result = subprocess.run([sys.executable, "-m", "budgetopt.cli", "--problem", str(CASE_PATH), "--budget", "NaN"],
                                    cwd=directory, env=environment, text=True, encoding="utf-8", capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stderr)["status"], "invalid_input")


if __name__ == "__main__":
    unittest.main()
