"""Execute a command without hiding failure; keep timings and separate UTF-8 logs."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def run(command, cwd, log_dir, metadata=None):
    log_dir = Path(log_dir).resolve()
    log_dir.mkdir(parents=True, exist_ok=False)
    start = dt.datetime.now(dt.timezone.utc)
    tick = time.perf_counter()
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", MPLBACKEND="Agg")
    with (log_dir / "stdout.txt").open("w", encoding="utf-8") as out, (log_dir / "stderr.txt").open("w", encoding="utf-8") as err:
        result = subprocess.run(command, cwd=cwd, env=env, stdout=out, stderr=err)
    record = {"command": command, "cwd": str(Path(cwd).resolve()), "started_utc": start.isoformat(),
              "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "elapsed_seconds": time.perf_counter()-tick,
              "exit_code": result.returncode, "metadata": metadata or {}}
    (log_dir / "run.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(record, ensure_ascii=False), flush=True)
    return result.returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    parser.add_argument("--log-dir", type=Path, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("command required")
    sys.exit(run(command, args.cwd, args.log_dir))
