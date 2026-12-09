"""Run all strategies against exactly the same frozen input and budget."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from budgetopt.api import load_problem, solve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--budget', required=True)
    parser.add_argument('--problem', type=Path, default=ROOT / 'budgetopt/data/central_park_case.json')
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--budget-pruning', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--dominance-pruning', action=argparse.BooleanOptionalAction, default=False)
    args = parser.parse_args()
    problem = load_problem(args.problem)
    results = {method: solve(problem, args.budget, method=method,
                            budget_pruning=args.budget_pruning,
                            dominance_pruning=args.dominance_pruning)
               for method in ('exact', 'equal_share', 'greedy', 'unconstrained')}
    payload = {'problem_sha256': hashlib.sha256(args.problem.read_bytes()).hexdigest(),
               'scenario': problem['scenario'], 'budget_usd': args.budget, 'results': results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({method: {key: result[key] for key in
                             ('status', 'feasible', 'total_cost_usd', 'total_carbon_kg')}
                      for method, result in results.items()}, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
