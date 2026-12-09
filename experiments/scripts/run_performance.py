"""Bounded exact-solver performance measurements with saved deterministic inputs.

Each flag setting runs in a child process with a 20-second batch deadline.
Timing excludes interpreter start, import and JSON load, includes public solve.
No-dominance runs above 600,000 possible generated prefix states are skipped
before allocation. A skip/timeout has no objective or optimality claim.
"""
from __future__ import annotations

import argparse
import copy
import itertools
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from decimal import Decimal
from pathlib import Path

from common import DEFAULT_PROBLEM, ENGINEERING, EXPERIMENT, read_json, sha256, timestamp, write_csv, write_json
from validate_solver import FLAGS, check_result, fixture

SEED = 20261209
STATE_BOUND = 600000
DEADLINE_SECONDS = 20
REPEATS = 5


def possible_states(problem):
    prefixes = 1
    total = 1  # The public states_generated counter includes the root state.
    for s in problem["sites"]:
        prefixes *= sum(c.get("feasible", True) for c in s["candidates"])
        total += prefixes
    return total


def copied_case(original, n):
    p = copy.deepcopy(original)
    p["scenario"] = {"id": f"copied_original_{n}", "data_kind": "synthetic_scaling_by_repeated_original_candidates", "original_site_count": len(original["sites"]), "site_count": n, "seed": SEED}
    p["sites"] = []
    for i in range(n):
        site = copy.deepcopy(original["sites"][i % len(original["sites"])] )
        site["id"] = f"copy_{i:02d}"
        site["name"] = f"Synthetic copy {i} of {original['sites'][i % len(original['sites'])]['id']}"
        p["sites"].append(site)
    return p


def generated_case(kind, n, k=5):
    rng = random.Random(SEED)
    groups = []
    for i in range(n):
        if kind == "strong":
            # c0 dominates every other candidate in both dimensions.
            scale = Decimal(rng.randint(10, 90)) / 100
            group = [(f"c{j}", str(scale*j), str(scale*(j+1)), True) for j in range(k)]
        else:
            # Unique base-k costs; carbon+cost is constant at each same stage.
            # All complete states are pairwise non-dominated at a loose budget.
            weight = Decimal(k**i)/1000
            group = [(f"c{j}", str(weight*j), str(weight*(k-1-j)), True) for j in range(k)]
        groups.append(group)
    p = fixture(f"synthetic_{kind}_{n}x{k}", groups)
    p["scenario"].update(seed=SEED, dominance=kind,
        generation="c0 has lowest cost and carbon, all other candidates dominated" if kind == "strong" else "cost=j*k**site/1000, carbon=(k-1-j)*k**site/1000; all prefixes nondominated, distinct costs")
    return p


def budgets_for(p):
    low = sum((min(Decimal(c["cost_usd"]) for c in s["candidates"] if c.get("feasible", True)) for s in p["sites"]), Decimal(0))
    cleanest = [min((c for c in s["candidates"] if c.get("feasible", True)),
                   key=lambda c: (Decimal(c["carbon_kg"]), Decimal(c["cost_usd"]), c["id"])) for s in p["sites"]]
    sufficient = sum((Decimal(c["cost_usd"]) for c in cleanest), Decimal(0))
    maximum = sum((max(Decimal(c["cost_usd"]) for c in s["candidates"] if c.get("feasible", True)) for s in p["sites"]), Decimal(0))
    return low, sufficient, maximum


def worker(args):
    sys.path.insert(0, str(args.engineering.resolve()))
    from budgetopt.api import solve
    p = read_json(args.input)
    outputs, timings = [], []
    # One warm-up measures no output and is excluded from the 5 recorded runs.
    solve(p, args.budget, method="exact", budget_pruning=bool(args.bp), dominance_pruning=bool(args.dp))
    for _ in range(REPEATS):
        started = time.perf_counter_ns()
        r = solve(p, args.budget, method="exact", budget_pruning=bool(args.bp), dominance_pruning=bool(args.dp))
        timings.append((time.perf_counter_ns()-started)/1e9)
        # Avoid oracle enumeration in performance workers.
        from decimal import localcontext
        with localcontext() as ctx:
            ctx.prec = 100
            if r["total_cost_usd"] is not None:
                assert sum((Decimal(s["cost_usd"]) for s in r["selection"]), Decimal(0)) == Decimal(r["total_cost_usd"])
                assert sum((Decimal(s["carbon_kg"]) for s in r["selection"]), Decimal(0)) == Decimal(r["total_carbon_kg"])
                assert Decimal(r["total_cost_usd"]) <= Decimal(args.budget)
                assert len(r["selection"]) == len(p["sites"])
        outputs.append(r)
    signature = lambda r: (r["status"], r["total_cost_usd"], r["total_carbon_kg"], tuple(x["candidate_id"] for x in r["selection"]))
    assert all(signature(r) == signature(outputs[0]) for r in outputs)
    payload = {"status": "complete", "timing_seconds": timings, "median_seconds": statistics.median(timings), "minimum_seconds": min(timings), "maximum_seconds": max(timings),
               "results": outputs, "process_pid": os.getpid()}
    write_json(args.output, payload)


def run(args):
    original = read_json(args.problem)
    specs = []
    low, sufficient, _ = budgets_for(original)
    specs.extend([("original_minimum", original, str(low), "original_model_data"), ("original_mid", original, str((low+sufficient)/2), "original_model_data"), ("original_sufficient", original, str(sufficient), "original_model_data")])
    for n in (6, 8, 20):
        p = copied_case(original, n)
        low, sufficient, _ = budgets_for(p)
        specs.append((f"copied_{n}x5", p, str((low+sufficient)/2), "synthetic_copy_original"))
    for n, k in ((6, 8), (12, 8)):
        p = generated_case("strong", n, k)
        specs.append((f"strong_{n}x{k}", p, str(budgets_for(p)[2]), "synthetic_strong_dominance"))
    for n in (5, 7):
        p = generated_case("weak", n)
        specs.append((f"weak_{n}x5", p, str(budgets_for(p)[2]), "synthetic_no_dominance"))
    rows, runs, mismatches = [], [], []
    for name, p, budget, kind in specs:
        input_path = args.output / "inputs" / f"{name}.json"
        write_json(input_path, p)
        bound = possible_states(p)
        for bp, dp in FLAGS:
            prefix = f"{name}_bp{int(bp)}_dp{int(dp)}"
            row = {"case": name, "data_kind": kind, "sites": len(p["sites"]), "candidates_per_site": len(p["sites"][0]["candidates"]), "budget_usd": budget,
                   "budget_pruning": bp, "dominance_pruning": dp, "full_prefix_state_bound": bound,
                   "status": "", "median_seconds": None, "minimum_seconds": None, "maximum_seconds": None,
                   "states_generated": None, "states_expanded": None, "pruned_budget": None, "pruned_dominance": None, "pruned_equivalent": None, "max_frontier_size": None,
                   "total_cost_usd": None, "total_carbon_kg": None, "selection_ids": None, "optimality_proven": None}
            if not dp and bound > STATE_BOUND:
                row["status"] = "skipped_size_bound"
                rows.append(row)
                print(f"SKIP {prefix}: no-dominance bound {bound} > {STATE_BOUND}", flush=True)
                continue
            detail_path = args.output / "runs" / f"{prefix}.json"
            cmd = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--worker", "--engineering", str(args.engineering), "--input", str(input_path), "--budget", budget, "--bp", str(int(bp)), "--dp", str(int(dp)), "--output", str(detail_path)]
            started = timestamp()
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=DEADLINE_SECONDS, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
                if proc.returncode:
                    row["status"] = "failed"
                else:
                    detail = read_json(detail_path)
                    r = detail["results"][0]
                    row.update(status="complete", median_seconds=detail["median_seconds"], minimum_seconds=detail["minimum_seconds"], maximum_seconds=detail["maximum_seconds"],
                               **{key: r["stats"].get(key, 0) for key in ("states_generated", "states_expanded", "pruned_budget", "pruned_dominance", "pruned_equivalent", "max_frontier_size")},
                               total_cost_usd=r["total_cost_usd"], total_carbon_kg=r["total_carbon_kg"], selection_ids="|".join(c["candidate_id"] for c in r["selection"]), optimality_proven=r["optimality_proven"])
                runs.append({"case": name, "flags": [bp, dp], "command": cmd, "start_utc": started, "end_utc": timestamp(), "returncode": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr})
            except subprocess.TimeoutExpired as exc:
                row["status"] = "timeout"
                runs.append({"case": name, "flags": [bp, dp], "command": cmd, "start_utc": started, "end_utc": timestamp(), "deadline_seconds": DEADLINE_SECONDS, "status": "timeout", "stdout": str(exc.stdout), "stderr": str(exc.stderr)})
            rows.append(row)
            write_csv(args.output / "summary.csv", rows)
            print(f"{row['status'].upper()} {prefix}: median={row['median_seconds']}, states={row['states_generated']}", flush=True)
        complete = [r for r in rows if r["case"] == name and r["status"] == "complete"]
        signatures = {(Decimal(r["total_carbon_kg"]), Decimal(r["total_cost_usd"]), r["selection_ids"]) for r in complete if r["total_cost_usd"] is not None}
        if len(signatures) > 1:
            mismatches.append({"case": name, "results": complete})
    write_csv(args.output / "summary.csv", rows)
    write_json(args.output / "commands.json", runs)
    write_json(args.output / "mismatches.json", mismatches)
    environment = {"timestamp_utc": timestamp(), "python": sys.version, "python_executable": sys.executable, "platform": platform.platform(), "machine": platform.machine(), "processor": platform.processor(), "logical_cpu_count": os.cpu_count(),
        "timing": "perf_counter_ns around public solve only; one unrecorded warm-up then five sequential repeats in fresh child process for each case/flags; median, min, max and all timings saved; single benchmark driver, no concurrent benchmark calls", "seed": SEED,
        "state_bound": STATE_BOUND, "batch_deadline_seconds": DEADLINE_SECONDS, "repeats": REPEATS,
        "problem_sha256": sha256(args.problem), "solver_sources": [{"path": str(f.relative_to(args.engineering)), "sha256": sha256(f)} for f in sorted((args.engineering / "budgetopt").rglob("*.py"))]}
    write_json(args.output / "environment.json", environment)
    summary = {"status": "pass" if not mismatches and not any(r["status"] == "failed" for r in rows) else "fail", "cases": len(specs), "flag_settings": len(rows),
               "complete": sum(r["status"] == "complete" for r in rows), "skipped_size_bound": sum(r["status"] == "skipped_size_bound" for r in rows), "timeout": sum(r["status"] == "timeout" for r in rows), "failed": sum(r["status"] == "failed" for r in rows), "objective_mismatches": len(mismatches)}
    write_json(args.output / "summary.json", summary)
    print(summary, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--engineering", type=Path, default=ENGINEERING)
    parser.add_argument("--problem", type=Path, default=DEFAULT_PROBLEM)
    parser.add_argument("--output", type=Path, default=EXPERIMENT / "results/performance")
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--budget")
    parser.add_argument("--bp", type=int)
    parser.add_argument("--dp", type=int)
    args = parser.parse_args()
    worker(args) if args.worker else run(args)
