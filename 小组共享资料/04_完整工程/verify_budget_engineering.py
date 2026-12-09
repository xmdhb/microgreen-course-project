"""Persist actual engineering validation, commands, environment and hashes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter

from budgetopt.generate_case import LOCKED_SOURCES, build_case, find_baseline

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline-root", type=Path)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "verification")
    args = parser.parse_args()
    baseline = args.baseline_root or find_baseline()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "unittest", "discover", "-s", "budgetopt/tests", "-v"]
    started = datetime.now().astimezone().isoformat()
    timer = perf_counter()
    run = subprocess.run(command, cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
                         text=True, encoding="utf-8", capture_output=True, timeout=60)
    elapsed = perf_counter() - timer
    (args.output_dir / "unittest_stdout.txt").write_text(run.stdout, encoding="utf-8")
    (args.output_dir / "unittest_stderr.txt").write_text(run.stderr, encoding="utf-8")
    regenerated = build_case(baseline)
    files = ("central_park_case.json", "cost_audit.json", "source_manifest.json")
    rebuilding = {name: payload == json.loads((ROOT / "budgetopt/data" / name).read_text(encoding="utf-8"))
                  for name, payload in zip(files, regenerated)}
    source_hashes = [{"relative_path": path, "expected_sha256": expected,
                      "actual_sha256": hashlib.sha256((baseline / path).read_bytes()).hexdigest()}
                     for path, expected in LOCKED_SOURCES.values()]
    source_unchanged = all(item["expected_sha256"] == item["actual_sha256"] for item in source_hashes)
    import re
    count = re.search(r"Ran (\d+) tests", run.stderr)
    result = {"status": "passed" if run.returncode == 0 and all(rebuilding.values()) and source_unchanged else "failed",
              "started": started, "finished": datetime.now().astimezone().isoformat(),
              "python": sys.version, "executable": sys.executable, "platform": platform.platform(),
              "validation_command_argv": command, "cwd": str(ROOT), "exit_code": run.returncode,
              "test_count": int(count.group(1)) if count else None, "elapsed_seconds": elapsed,
              "data_rebuild_equal": rebuilding, "protected_sources_unchanged": source_unchanged,
              "source_hashes": source_hashes, "no_dependency_installation": True,
              "no_baseline_rerun": True, "no_git_commit_or_push": True}
    (args.output_dir / "engineering_validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("status", "test_count", "elapsed_seconds", "data_rebuild_equal", "protected_sources_unchanged")}, ensure_ascii=False))
    if result["status"] != "passed":
        print(run.stderr)
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
