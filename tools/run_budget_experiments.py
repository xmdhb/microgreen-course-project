"""Run independent experiments in a new directory; keep fixed evidence intact."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT):
        parser.error('Output must be inside this repository.')
    if output.exists():
        parser.error('Output already exists; choose a new directory.')
    output.mkdir(parents=True)
    shutil.copytree(ROOT / 'experiments/scripts', output / 'scripts',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for name in ('实验设计.md', '接口预检问题.md'):
        source = ROOT / 'experiments' / name
        if source.is_file():
            shutil.copy2(source, output / name)
    command = [sys.executable, '-B', '-X', 'utf8', str(output / 'scripts/run_all.py'),
               '--engineering', str(ROOT), '--problem', str(ROOT / 'budgetopt/data/central_park_case.json'),
               '--baseline', str(ROOT), '--run-label', 'execution']
    print('Results directory: ' + str(output), flush=True)
    return subprocess.run(command, cwd=ROOT,
                          env={**os.environ, 'PYTHONUTF8': '1', 'MPLBACKEND': 'Agg'}).returncode


if __name__ == '__main__':
    raise SystemExit(main())
