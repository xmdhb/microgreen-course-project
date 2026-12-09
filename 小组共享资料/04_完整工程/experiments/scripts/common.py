"""Experiment paths and I/O. No solver implementation is imported here."""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from pathlib import Path

EXPERIMENT = Path(__file__).resolve().parents[1]
PHASE = EXPERIMENT.parent
TASK = PHASE.parent
BASELINE = TASK / "原框架复现_20261209"
ENGINEERING = PHASE / "工程"
if (EXPERIMENT.parent / 'budgetopt').is_dir():
    # Integrated repository: fixed inputs and package share the repository root.
    BASELINE = ENGINEERING = EXPERIMENT.parent
DEFAULT_PROBLEM = ENGINEERING / "budgetopt/data/central_park_case.json"


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path, rows, fields=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(rows)
    if fields is None:
        fields = list(rows[0]) if rows else []
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def decimal_sum(values):
    with localcontext() as ctx:
        ctx.prec = 100
        return sum((Decimal(str(x)) for x in values), Decimal(0))


def decimal_string(value):
    return format(Decimal(str(value)), "f")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

