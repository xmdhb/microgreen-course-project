"""python -m budgetopt.cli --problem FILE --budget DECIMAL [--output FILE]."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .api import METHODS, ProblemValidationError, load_problem, solve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="原候选上的共享已定价组件建模费用预算选型")
    parser.add_argument("--problem", required=True, type=Path)
    parser.add_argument("--budget", required=True, help="精确十进制 USD 字符串")
    parser.add_argument("--method", choices=METHODS, default="exact")
    parser.add_argument("--budget-pruning", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--dominance-pruning", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = solve(load_problem(args.problem), args.budget, args.method,
                       args.budget_pruning, args.dominance_pruning)
    except (ProblemValidationError, OSError) as error:
        print(json.dumps({"status": "invalid_input", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    serialized = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized, encoding="utf-8")
    else:
        print(serialized, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
