"""Sequential experiment runner. Records real commands and stops on failure."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from common import BASELINE, DEFAULT_PROBLEM, ENGINEERING, EXPERIMENT, sha256, timestamp, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--engineering", type=Path, default=ENGINEERING, help="Directory containing budgetopt/ (final integration: repository root)")
    parser.add_argument("--problem", type=Path, default=DEFAULT_PROBLEM)
    parser.add_argument("--baseline", type=Path, default=BASELINE, help="Read-only baseline root containing MicroGreen/ and results/author_v0_locked/")
    parser.add_argument("--run-label", default="acceptance")
    args = parser.parse_args()
    folder = EXPERIMENT/"logs"/args.run_label
    if folder.exists():
        raise SystemExit(f"Refusing to overwrite an existing command log directory: {folder}; choose another --run-label")
    folder.mkdir(parents=True)
    before = {str(f.relative_to(args.engineering)): sha256(f) for f in (args.engineering/"budgetopt").rglob("*.py")}
    problem_before = sha256(args.problem)
    prefix = [sys.executable, "-B", "-X", "utf8"]
    scripts = Path(__file__).resolve().parent
    common_args = ["--engineering", str(args.engineering), "--problem", str(args.problem)]
    stages = [("01_source_audit", [str(scripts/"audit_sources.py"), "--baseline", str(args.baseline)]),
              ("02_independent_validation", [str(scripts/"validate_solver.py"), *common_args]),
              ("03_budget_scan", [str(scripts/"run_budget_scan.py"), *common_args]),
              ("04_performance", [str(scripts/"run_performance.py"), *common_args]),
              ("05_plot_results", [str(scripts/"plot_results.py")]),
              ("06_write_report", [str(scripts/"write_report.py")]),
              ("07_verify_artifacts", [str(scripts/"verify_artifacts.py"), "--engineering", str(args.engineering)])]
    commands = []
    for name, tail in stages:
        command = prefix + tail
        record = {"stage": name, "command": command, "cwd": str(EXPERIMENT), "start_utc": timestamp()}
        print(f"START {name}", flush=True)
        with (folder/f"{name}.stdout.txt").open("w", encoding="utf-8") as stdout, (folder/f"{name}.stderr.txt").open("w", encoding="utf-8") as stderr:
            result = subprocess.run(command, cwd=EXPERIMENT, stdout=stdout, stderr=stderr, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        record.update(end_utc=timestamp(), exit_code=result.returncode)
        commands.append(record)
        write_json(folder/"commands.json", commands)
        print(f"END {name}: {result.returncode}", flush=True)
        if result.returncode:
            print((folder/f"{name}.stdout.txt").read_text(encoding="utf-8")[-3000:], flush=True)
            print((folder/f"{name}.stderr.txt").read_text(encoding="utf-8")[-3000:], flush=True)
            return result.returncode
    after = {str(f.relative_to(args.engineering)): sha256(f) for f in (args.engineering/"budgetopt").rglob("*.py")}
    unchanged = before == after and sha256(args.problem) == problem_before
    write_json(folder/"input_stability.json", {"source_files_unchanged": before == after, "problem_unchanged": sha256(args.problem) == problem_before,
                                              "solver_sources": before, "problem_sha256": problem_before, "status": "pass" if unchanged else "fail"})
    print("PASS all execution stages; solver/input unchanged" if unchanged else "FAIL: solver/input changed during experiments", flush=True)
    return 0 if unchanged else 1


if __name__ == "__main__":
    raise SystemExit(main())
