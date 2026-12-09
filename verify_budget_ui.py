"""Exercise actual Streamlit widgets and compare the UI result to enumeration."""
import argparse
from decimal import Decimal, localcontext
import hashlib
import itertools
import json
from pathlib import Path
import sys
from time import perf_counter

from streamlit.testing.v1 import AppTest

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output', type=Path)
args = parser.parse_args()
ROOT = Path(__file__).resolve().parent
PACKAGE_ROOT = ROOT if (ROOT / "budgetopt").is_dir() else ROOT.parent / "工程"
sys.path.insert(0, str(PACKAGE_ROOT))
from budgetopt.api import load_problem

problem_path = PACKAGE_ROOT / "budgetopt/data/central_park_case.json"
problem = load_problem(problem_path)
groups = [[c for c in s["candidates"] if c["feasible"]] for s in problem["sites"]]
minimum = sum((min(Decimal(c["cost_usd"]) for c in g) for g in groups), Decimal(0))
tests = []
start = perf_counter()
app = AppTest.from_file(str(ROOT / "budget_app.py"), default_timeout=35).run()


def oracle(budget):
    choices = []
    with localcontext() as context:
        context.prec = 100
        for combo in itertools.product(*groups):
            cost = sum((Decimal(c["cost_usd"]) for c in combo), Decimal(0))
            carbon = sum((Decimal(c["carbon_kg"]) for c in combo), Decimal(0))
            if cost <= budget:
                choices.append((carbon, cost, tuple(c["id"] for c in combo)))
    return min(choices) if choices else None


def check_result(name):
    assert not app.exception, [str(e.value) for e in app.exception]
    report = app.session_state["budget_report"]
    assert report is not None
    budget = Decimal(report["budget_usd"])
    expected = oracle(budget)
    exact = report["results"]["exact"]
    assert exact["feasible"] == (expected is not None)
    if expected is not None:
        actual = (Decimal(exact["total_carbon_kg"]), Decimal(exact["total_cost_usd"]),
                  tuple(x["candidate_id"] for x in exact["selection"]))
        assert actual == expected, (actual, expected)
        assert actual[1] <= budget
        assert len(exact["selection"]) == len(problem["sites"])
    tests.append({"name": name, "passed": True, "budget_usd": str(budget),
                  "carbon_kg": exact["total_carbon_kg"], "cost_usd": exact["total_cost_usd"],
                  "feasible": exact["feasible"], "dominance_pruning": report["dominance_pruning"],
                  "budget_pruning": report["budget_pruning"]})


check_result("default_comparison")
app.button(key="use_minimum").click().run()
check_result("minimum_budget_button")
app.button(key="use_independent").click().run()
check_result("independent_budget_button")
app.text_input(key="budget_text").set_value(format(minimum, "f")).run()
check_result("exact_minimum_budget")
app.text_input(key="budget_text").set_value(format(minimum - Decimal("0.00000000000000001"), "f")).run()
check_result("just_below_minimum")
app.text_input(key="budget_text").set_value("1000").run()
check_result("loose_budget")
app.checkbox(key="dominance_pruning").check().run()
check_result("enable_dominance")
app.checkbox(key="budget_pruning").uncheck().run()
check_result("disable_budget_check")
for invalid in ("NaN", "not_a_number", "-1"):
    app.text_input(key="budget_text").set_value(invalid).run()
    assert not app.exception
    assert len(app.error) > 0
    assert app.session_state["budget_report"] is None
    tests.append({"name": "reject_" + invalid, "passed": True})
app.text_input(key="budget_text").set_value("280").run()
check_result("recover_after_invalid_input")
result = {"passed": True, "method": "Streamlit AppTest with real widget reruns and independent Cartesian-product oracle",
          "tests": tests, "elapsed_seconds": perf_counter() - start,
          "problem_sha256": hashlib.sha256(problem_path.read_bytes()).hexdigest(),
          "python": sys.version, "visual_browser_inspection": False}
out = args.output or ROOT / 'verification/budget_ui.json'
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
print(json.dumps(result, ensure_ascii=False, indent=2))
