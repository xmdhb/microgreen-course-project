"""Final independent accounting, hashes, standard JSON and plot-file checks."""
from __future__ import annotations

import json
import argparse
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path

from PIL import Image

from common import ENGINEERING, EXPERIMENT, decimal_sum, read_json, sha256, timestamp, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--engineering", type=Path, default=ENGINEERING)
    args = parser.parse_args()
    records = []
    def check(name, condition, **details):
        records.append({"check": name, "status": "pass" if condition else "fail", **details})
    validation = read_json(EXPERIMENT/"results/validation/summary.json")
    problem = read_json(validation["problem_path"])
    for site in problem["sites"]:
        for c in site["candidates"]:
            cost = decimal_sum(c["cost_components"].values())
            carbon = decimal_sum(c["carbon_components"].values())
            check(f"cost_component_sum:{site['id']}:{c['id']}", cost == Decimal(c["cost_usd"]), computed=str(cost), original=c["cost_usd"])
            check(f"carbon_component_sum:{site['id']}:{c['id']}", carbon == Decimal(c["carbon_kg"]), computed=str(carbon), original=c["carbon_kg"])
    source_hash = sha256(validation["problem_path"])
    check("problem_hash_matches_validation", source_hash == validation["problem_sha256"])
    scan = read_json(EXPERIMENT/"results/budget_scan/summary.json")
    environment = read_json(EXPERIMENT/"results/performance/environment.json")
    check("problem_hash_matches_scan_and_performance", source_hash == scan["problem_sha256"] == environment["problem_sha256"])
    for source in validation["solver_sources"]:
        check(f"solver_source_stable:{source['path']}", sha256(args.engineering/source["path"]) == source["sha256"])
    check("independent_validation_passed", validation["status"] == "pass" and validation["failed_checks"] == 0)
    perf = read_json(EXPERIMENT/"results/performance/summary.json")
    check("performance_no_failed_or_mismatched_completed_runs", perf["status"] == "pass" and perf["failed"] == 0 and perf["objective_mismatches"] == 0)
    nonstandard = []
    json_files = sorted((EXPERIMENT/"results").rglob("*.json"))
    def invalid_constant(v):
        raise ValueError(f"Non-standard JSON constant: {v}")
    for f in json_files:
        try:
            json.loads(f.read_text(encoding="utf-8-sig"), parse_constant=invalid_constant)
        except Exception as exc:
            nonstandard.append({"file": str(f.relative_to(EXPERIMENT)), "error": repr(exc)})
    check("all_result_json_standard", not nonstandard, files_checked=len(json_files), failures=nonstandard)
    for stem in ("01_预算与碳排", "02_剪枝状态与耗时"):
        png = EXPERIMENT/"figures"/f"{stem}.png"
        svg = EXPERIMENT/"figures"/f"{stem}.svg"
        with Image.open(png) as im:
            im.verify()
        with Image.open(png) as im:
            size = im.size
        check(f"png_readable:{stem}", size[0] >= 1000 and size[1] >= 700, size_pixels=list(size))
        root = ET.parse(svg).getroot()
        text_nodes = list(root.iter("{http://www.w3.org/2000/svg}text"))
        check(f"svg_parse_and_text:{stem}", len(text_nodes) > 10, text_nodes=len(text_nodes))
    check("report_present", (EXPERIMENT/"实验报告.md").is_file())
    result = {"status": "pass" if all(r["status"] == "pass" for r in records) else "fail", "timestamp_utc": timestamp(), "total_checks": len(records), "passed_checks": sum(r["status"] == "pass" for r in records), "failed_checks": sum(r["status"] == "fail" for r in records), "records": records}
    write_json(EXPERIMENT/"results/artifact_verification.json", result)
    print(f"{result['status'].upper()}: {result['passed_checks']}/{result['total_checks']} artifact/accounting checks")
    for r in records:
        if r["status"] != "pass":
            print(r)
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
