"""Read original CSV strings and source literals without running MicroGreen."""
from __future__ import annotations

import ast
import argparse
import csv
from decimal import Decimal, localcontext
from pathlib import Path

from common import BASELINE, EXPERIMENT, sha256, timestamp, write_csv, write_json
from oracle import all_combinations, pareto_switches


def literal_constants(path):
    wanted = {"battery_18650_cost", "solar_panel_per_cm2_cost", "per_capacitor_cost", "capacitor_switches_cost", "monetary_cost", "voltage_regulator_cost"}
    values = {}
    for node in ast.parse(path.read_text(encoding="utf-8-sig")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in wanted:
            values[node.targets[0].id] = ast.literal_eval(node.value)
    assert values.keys() == wanted
    return values


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def run(base=BASELINE):
    paths = {
        "constants": base / "MicroGreen/framework/constants.py",
        "simulator": base / "MicroGreen/framework/heterogeneousDeployment.py",
        "plotter": base / "MicroGreen/scripts/case_study_plot.py",
        "simulation_table": base / "results/author_v0_locked/fig14_simulate/tables/results_df.csv",
        "carbon_table": base / "results/author_v0_locked/fig14_plot/tables/filtered_dfs.csv",
    }
    raw = read_csv(paths["simulation_table"])
    carbon = read_csv(paths["carbon_table"])
    const = literal_constants(paths["constants"])
    by_key = {(r["visitor_trace_name"], Decimal(r["solar_panel_size_cm2"])): r for r in carbon}
    site_order = list(dict.fromkeys(r["visitor_trace_name"] for r in carbon))
    audit = []
    sites = []
    with localcontext() as ctx:
        ctx.prec = 100
        board_cost = Decimal(str(const["monetary_cost"]["nxprt1176+TPU"]))
        for site_id in site_order:
            candidates = []
            for r in (row for row in raw if row["visitor_trace_name"] == site_id):
                area = Decimal(r["solar_panel_size_cm2"])
                c = by_key[(site_id, area)]
                has_solar = area > 0
                battery_count = Decimal(r["num_batteries_needed_for_two_weeks"])
                components = {
                    "board": board_cost,
                    "voltage_regulator": Decimal(str(const["voltage_regulator_cost"]["nxprt1176+TPU"])),
                    "panel": area * Decimal(str(const["solar_panel_per_cm2_cost"])),
                    "capacitor": Decimal(2 if has_solar else 0) * Decimal(str(const["per_capacitor_cost"])),
                    "switch": Decimal(1 if has_solar else 0) * Decimal(str(const["capacitor_switches_cost"])),
                    "battery_initial_and_replacement": battery_count * Decimal(2) * Decimal(str(const["battery_18650_cost"])),
                }
                expected_cost = sum(components.values(), Decimal(0))
                carbon_component_sum = sum((Decimal(c[k]) for k in ("solar_panel", "board", "capacitor", "switch", "battery_18650", "battery_grid_operational")), Decimal(0))
                source_carbon = Decimal(c["total_carbon_kgCO2e"])
                carbon_error = carbon_component_sum - source_carbon
                # Original float-exported carbon components differ at last bits.
                assert abs(carbon_error) < Decimal("0.0000000000001")
                assert Decimal(c["deployment_day"]) == 1440
                assert abs(Decimal(c["battery_18650"]) - Decimal(r["battery_18650_carbon_per_2_years"]) * 2) < Decimal("1e-13")
                config_id = ("battery" if area == 0 else "hybrid_s" if area == Decimal("74.58") else "hybrid_m" if area == 304 else "hybrid_l" if area == 611 else "solar_only")
                candidate_id = config_id
                audit.append({
                    "site_id": site_id, "candidate_id": candidate_id,
                    "source_simulation_row": r[""], "source_carbon_row": c[""],
                    "panel_area_cm2": str(area), "battery_count_per_2years": str(battery_count),
                    "battery_lifetime_cohorts": 2,
                    **{f"cost_{k}_usd": format(v, "f") for k, v in components.items()},
                    "expected_cost_usd": format(expected_cost, "f"),
                    "carbon_kg_original_string": c["total_carbon_kgCO2e"],
                    "carbon_component_sum_kg": format(carbon_component_sum, "f"),
                    "carbon_component_roundoff_kg": format(carbon_error, "f"),
                })
                candidates.append({"id": candidate_id, "cost_usd": format(expected_cost, "f"), "carbon_kg": c["total_carbon_kgCO2e"], "feasible": True,
                                   "configuration": {"solar_panel_area_cm2": str(area)}, "provenance": {"source_simulation_row": r[""], "source_carbon_row": c[""]}})
            sites.append({"id": site_id, "name": site_id, "candidates": candidates})
    independent_problem = {"schema_version": 1, "scenario": {"id": "independent_original_table_audit", "note": "Independent audit fixture only; public solver input remains engineering/data/central_park_case.json", "ips": 6, "deployment_months": 48,
        "budget_scope": "已定价组件的建模费用预算：板卡/稳压器/太阳能板/电容/开关/四年两批18650；排除缺少作者单价的LoRa与充电电费；分数电池不取整。"}, "sites": sites}
    combinations = all_combinations(independent_problem)
    assert len(raw) == len(carbon) == 15 and len(combinations) == 125
    write_csv(EXPERIMENT / "results/source_audit.csv", audit)
    write_json(EXPERIMENT / "data/independent_original_case.json", independent_problem)
    write_json(EXPERIMENT / "results/source_audit.json", {
        "status": "pass", "timestamp_utc": timestamp(), "candidate_count": len(raw), "full_combination_count": len(combinations),
        "sources": [{"role": k, "path": str(p.relative_to(base)), "sha256": sha256(p)} for k, p in paths.items()],
        "constants": const, "battery_cohorts_formula": "ceil(48*30/730) = 2", "rounding": "none for costs; carbon kept as original CSV total string",
        "excluded_priced_items": ["LoRa procurement: no author price", "grid charging electricity: no author price", "installation/maintenance/recycling: not included in original priced-component formula"],
        "feasibility_limits": "Original aggregate daily execution-time / assumed supply simulation only; no measured hourly finite-storage task completion guarantee.",
        "carbon_component_roundoff_max_abs_kg": str(max(abs(Decimal(r["carbon_component_roundoff_kg"])) for r in audit)),
        "independent_pareto_switches": pareto_switches(combinations),
    })
    print(f"PASS source audit: {len(audit)} candidates; {len(combinations)} complete combinations")
    for switch in pareto_switches(combinations):
        print(switch)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    run(parser.parse_args().baseline)
