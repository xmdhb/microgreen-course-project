"""Rebuild the 3 x 5 real case from locked, read-only author outputs.

Only Python's standard library is required; no author script is executed.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import io
import json
import re
from decimal import Decimal, localcontext
from pathlib import Path

from .api import decimal_string, solve

LOCKED_SOURCES = {
    "constants": ("MicroGreen/framework/constants.py", "f97bb5f927e39bd1f47d0db60c8c03a5f61f64b275b17b2b87df864361706659"),
    "simulation_code": ("MicroGreen/framework/heterogeneousDeployment.py", "7e43ca0897bf6e9ce46593890baffa9d79047d9cab3e5de1e2433d2fe2974fc1"),
    "plot_code": ("MicroGreen/scripts/case_study_plot.py", "b997953606d40abc3303b3d4fe2f60bc58f84378def767921c267415a6bce6a2"),
    "simulation_table": ("results/author_v0_locked/fig14_simulate/tables/results_df.csv", "f54a91c5ac52c9d3b3b06e7b54c2c4b2a5d05e16c04e1a8580d8f4dcbf483906"),
    "carbon_table": ("results/author_v0_locked/fig14_plot/tables/filtered_dfs.csv", "eb84c2c45c3c4c34163b8232a65c24d540cd5520041d7d322c05fad1c25c18d3"),
}
EXTRA_SOURCES = {
    "simulation_stdout": "results/author_v0_locked/logs/fig14_simulate/stdout.txt",
    "simulation_run": "results/author_v0_locked/logs/fig14_simulate/run.json",
    "plot_run": "results/author_v0_locked/logs/fig14_plot/run.json",
}
SITES = (
    ("mid_E_72nd", "E 72nd St", "solar_5000"),
    ("small_Central_Park_North", "Central Park North", "solar_10000"),
    ("large_Columbus_Circle", "Columbus Circle", "solar_50000"),
)
STRATEGY_IDS = ("battery_only", "panel_74_58", "panel_304", "panel_611", "solar_average_sized")
EXCLUSIONS = [
    {"item": "LoRa 模块", "reason": "仅有 RYLR998_carbon，无作者货币单价", "common_across_candidates": True,
     "carbon_treatment": "原 board 碳排已包含 LoRa；原值保留"},
    {"item": "电网充电费用", "reason": "仅有 us_grid_carbon，无作者电价", "common_across_candidates": False,
     "carbon_treatment": "原 battery_grid_operational 碳排保留；漏计电费会影响真实完整费用的相对排序"},
    {"item": "单列传感器、附件、人工、运输、维护与回收费用", "reason": "原案例没有可用于这些项目的独立作者单价；不在板卡单价之外自行追加", "common_across_candidates": None,
     "carbon_treatment": "沿用作者原总碳边界，不补造测量或费用"},
]


def find_baseline() -> Path:
    for parent in Path(__file__).resolve().parents:
        for candidate in (parent, parent / "原框架复现_20261209"):
            if (candidate / LOCKED_SOURCES["simulation_table"][0]).is_file():
                return candidate
    raise FileNotFoundError("请用 --baseline-root 指定包含 MicroGreen/ 与 results/author_v0_locked/ 的固定基线")


def _literal(node: ast.AST, source: str):
    if isinstance(node, ast.Dict):
        return {_literal(key, source): _literal(value, source) for key, value in zip(node.keys, node.values)}
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return Decimal(ast.get_source_segment(source, node))
    raise ValueError("所需作者单价必须是可直接追溯的数值字面量")


def _prices(text: str) -> tuple[dict, dict]:
    names = {"monetary_cost", "voltage_regulator_cost", "solar_panel_per_cm2_cost",
             "battery_18650_cost", "per_capacitor_cost", "capacitor_switches_cost"}
    prices, references = {}, {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in names:
                prices[name] = _literal(node.value, text)
                references[name] = {"source_id": "constants", "line_start": node.lineno,
                                    "line_end": node.end_lineno, "expression": ast.get_source_segment(text, node.value)}
    if set(prices) != names:
        raise ValueError("固定常量文件缺少所需单价")
    return prices, references


def _number(token: str, field: str) -> Decimal:
    number = Decimal(token)
    if not number.is_finite() or number < 0:
        raise ValueError(f"原表非有限或负数不能作为候选数字：{field}")
    return number


def _rows(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def _json_value(value):
    if isinstance(value, Decimal):
        return decimal_string(value)
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    return value


def build_case(baseline_root: str | Path) -> tuple[dict, dict, dict]:
    root = Path(baseline_root).resolve()
    sources, texts = [], {}
    for source_id, (relative, expected) in LOCKED_SOURCES.items():
        raw = (root / relative).read_bytes()
        actual = hashlib.sha256(raw).hexdigest()
        if actual != expected:
            raise ValueError(f"来源哈希不符，拒绝混用版本：{relative}; expected={expected}; actual={actual}")
        sources.append({"id": source_id, "path_relative_to_baseline": relative, "sha256": actual,
                        "size_bytes": len(raw), "locked": True})
        texts[source_id] = raw.decode("utf-8-sig")
    for source_id, relative in EXTRA_SOURCES.items():
        raw = (root / relative).read_bytes()
        sources.append({"id": source_id, "path_relative_to_baseline": relative,
                        "sha256": hashlib.sha256(raw).hexdigest(), "size_bytes": len(raw), "locked": False})
        texts[source_id] = raw.decode("utf-8-sig")
    for run in ("simulation_run", "plot_run"):
        if json.loads(texts[run])["exit_code"] != 0:
            raise ValueError(f"来源运行未成功：{run}")
    prices, price_references = _prices(texts["constants"])
    simulation = _rows(texts["simulation_table"])
    carbon = _rows(texts["carbon_table"])
    if len(simulation) != 15 or len(carbon) != 15:
        raise ValueError("固定原案例必须恰为 15 行")
    times = re.findall(r"total execution time \(ms\): ([^\s]+)", texts["simulation_stdout"])
    if len(times) != 15 or any(_number(value, "execution_time") > Decimal(86400000) for value in times):
        raise ValueError("原运行的每日总执行时间检查不符")
    # Match using exact exported decimal values, never float proximity.
    carbon_rows = {(row["visitor_trace_name"], Decimal(row["solar_panel_size_cm2"])): (index, row)
                   for index, row in enumerate(carbon)}
    if len(carbon_rows) != 15:
        raise ValueError("原碳排表存在重复地点/面积")
    sites = [{"id": site, "name": name, "candidates": []} for site, name, _ in SITES]
    site_map = {site["id"]: site for site in sites}
    horizon = 48 * 30
    battery_groups = (horizon + 729) // 730
    details = []
    with localcontext() as context:
        context.prec = 100
        for index, row in enumerate(simulation):
            site_id = row["visitor_trace_name"]
            if site_id != SITES[index % 3][0] or row["solar_trace_max_irradiance"] != SITES[index % 3][2]:
                raise ValueError("固定模拟行顺序或轨迹映射变化")
            strategy = STRATEGY_IDS[index // 3]
            area = _number(row["solar_panel_size_cm2"], "solar_panel_size_cm2")
            battery = _number(row["num_batteries_needed_for_two_weeks"], "num_batteries_needed_for_two_weeks")
            carbon_index, original_carbon = carbon_rows[(site_id, area)]
            if _number(original_carbon["deployment_day"], "deployment_day") != horizon:
                raise ValueError("碳排表不是固定 48 个月结果")
            capacitors, switches = (Decimal(2), Decimal(1)) if area > 0 else (Decimal(0), Decimal(0))
            quantities = {"board": Decimal(1), "solar_panel": area, "capacitor": capacitors,
                          "switch": switches, "battery_initial": battery,
                          "battery_replacement": battery * (battery_groups - 1), "voltage_regulator": Decimal(1)}
            component_prices = {"board": prices["monetary_cost"]["nxprt1176+TPU"],
                                "solar_panel": prices["solar_panel_per_cm2_cost"], "capacitor": prices["per_capacitor_cost"],
                                "switch": prices["capacitor_switches_cost"], "battery_initial": prices["battery_18650_cost"],
                                "battery_replacement": prices["battery_18650_cost"],
                                "voltage_regulator": prices["voltage_regulator_cost"]["nxprt1176+TPU"]}
            components = {name: quantity * component_prices[name] for name, quantity in quantities.items()}
            total_cost = sum(components.values(), Decimal(0))
            carbon_components = {name: _number(original_carbon[name], name) for name in
                                 ("solar_panel", "board", "capacitor", "switch", "battery_18650", "battery_grid_operational")}
            total_carbon = _number(original_carbon["total_carbon_kgCO2e"], "total_carbon_kgCO2e")
            residual = total_carbon - sum(carbon_components.values(), Decimal(0))
            if abs(residual) > Decimal("0.000000000001"):
                raise ValueError("原表组件和与总碳差异超出浮点导出误差")
            carbon_components["author_float_reconciliation"] = residual
            candidate_id = f"{site_id}__{strategy}"
            component_details = {
                name: {"quantity": quantities[name], "unit_cost_usd": component_prices[name], "amount_usd": amount,
                       "formula": "quantity * unit_cost_usd"} for name, amount in components.items()
            }
            candidate = {
                "id": candidate_id, "cost_usd": total_cost, "carbon_kg": original_carbon["total_carbon_kgCO2e"], "feasible": True,
                "configuration": {"board": "nxprt1176+TPU", "candidate_strategy": strategy,
                                  "power_mode": "battery" if area == 0 else "solar" if battery == 0 else "hybrid",
                                  "solar_panel_area_cm2": area, "capacitor_count": capacitors, "switch_count": switches,
                                  "battery_18650_initial_quantity": battery, "battery_18650_replacement_quantity": battery * (battery_groups - 1),
                                  "battery_18650_lifetime_quantity": battery * battery_groups,
                                  "battery_quantity_is_continuous_author_model": True,
                                  "battery_provisioning_formula_days": 7, "battery_group_lifetime_days": 730,
                                  "battery_replacement_days": [730] if battery > 0 else [],
                                  "visitor_trace_name": site_id, "solar_trace_name": row["solar_trace_max_irradiance"],
                                  "ips": 6, "deployment_days": horizon, "native_daily_execution_time_ms": times[index]},
                "cost_components": components, "cost_component_details": component_details,
                "carbon_components": carbon_components,
                "provenance": {"simulation_source_id": "simulation_table", "simulation_row_index": index,
                               "simulation_csv_line": index + 2, "carbon_source_id": "carbon_table", "carbon_row_index": carbon_index,
                               "carbon_csv_line": carbon_index + 2, "raw_simulation_row": {key: value for key, value in row.items() if key and key != "solar_panel_carbon"},
                               "raw_carbon_row": {key: value for key, value in original_carbon.items() if key},
                               "nonfinite_source_field_excluded": ["solar_panel_carbon"] if strategy == "solar_average_sized" else [],
                               "panel_carbon_source": "carbon_table.solar_panel（原有限面积绘图结果），不读取模拟表的无限分支标记",
                               "cost_formula": "board + area*0.1 + capacitor_count*1 + switch_count*1.83 + battery_quantity*1.6*ceil(1440/730) + regulator",
                               "cost_price_source_id": "constants", "cost_time_source": "plot_code:60-62",
                               "carbon_reconciliation_explanation": "原总碳与各浮点导出组件之十进制和的差；仅对账，非新增物理排放",
                               "feasibility_evidence": "原脚本退出0且每日总执行时间不超过86400000 ms；不证明逐时供能、有限储能或无限面积分支的电容寿命"},
            }
            site_map[site_id]["candidates"].append(candidate)
            details.append({"candidate_id": candidate_id, "cost_components": components,
                            "cost_component_details": component_details, "total_cost_usd": total_cost,
                            "total_carbon_kg": total_carbon, "author_float_reconciliation_kg": residual,
                            "simulation_row_index": index, "carbon_row_index": carbon_index})
    manifest = {"baseline": "Zenodo 19501837 v0", "doi": "https://doi.org/10.5281/zenodo.19501837",
                "archive_sha256": "3938afeec6e2c934b85d910fee4f79d0e68d8af2c25873018adce0eb40e87299",
                "matching_author_code_commit": "90193d7d0e59f7231260aebe9e058a67ed798b00",
                "source_path_base": "--baseline-root；所有 path_relative_to_baseline 均相对该目录", "sources": sources}
    problem = {"schema_version": 1,
               "scenario": {"id": "central_park_v0_48months", "workload_description": "作者图14公园原工作流：图像采集+PPD+按访客触发YOLOv8+每小时LoRa",
                            "ips": 6, "deployment_months": 48, "days_per_month": 30, "deployment_days": horizon,
                            "budget_name": "已定价组件的建模费用预算", "currency": "USD",
                            "budget_scope": "1440日已定价组件：板卡、有限太阳能板面积、初装两电容/一开关（有面板时）、连续18650初装及第730日更换一组；作者该板稳压器单价为0。排除未定价项目，非完整采购报价。",
                            "feasibility_scope": "沿用原案例接受的15候选与每日总执行时间检查；不证明有限储能逐时任务完成率。平均能量定面积分支原电容循环检查为NaN，不能视为通过有效电容寿命验证。",
                            "model_assumptions": {"cost_and_carbon_additive": True, "future_candidates_independent_of_prior_choices": True,
                                                  "physical_energy_storage_feasibility_verified": False},
                            "cost_exclusions": EXCLUSIONS, "battery_lifetime_group_count": battery_groups,
                            "source_manifest": "source_manifest.json", "sources": sources}, "sites": sites}
    problem = _json_value(problem)
    audit = {"status": "audited", "budget_name": problem["scenario"]["budget_name"], "source_row_count": 15,
             "site_count": 3, "candidates_per_site": 5, "prices_from_author": _json_value(prices),
             "price_references": price_references, "exclusions": EXCLUSIONS,
             "lifetime_convention": {"deployment_days": horizon, "battery_groups": battery_groups,
                                     "initial_installation_day": 0, "battery_replacement_days": [730],
                                     "schedule_interpretation": "费用适配按原730日寿命分组解释为初装与一次更换；原绘图仅乘ceil，不生成实际逐日维护事件",
                                     "other_components": "与原碳排一致只计初装，不自行添加更换", "battery_quantities": "连续小数，不取整；原字段名two_weeks但最终公式用7日"},
             "source_model_limitations": ["原模拟的先前ceil电池数被最终连续公式覆盖", "平均能量定面积不是有限储能逐时可靠性证明",
                                          "无限分支电容循环次数为NaN，不具有有效阈值验证", "费用补充属于本组适配，原CSV未提供完整货币总额"],
             "component_formulae": {"board": "monetary_cost['nxprt1176+TPU']", "solar_panel": "exported_finite_area_cm2 * solar_panel_per_cm2_cost",
                                    "capacitor": "(2 if area>0 else 0) * per_capacitor_cost", "switch": "(1 if area>0 else 0) * capacitor_switches_cost",
                                    "battery_initial": "exported_continuous_battery_quantity * battery_18650_cost",
                                    "battery_replacement": "exported_continuous_battery_quantity * (ceil(1440/730)-1) * battery_18650_cost",
                                    "voltage_regulator": "voltage_regulator_cost['nxprt1176+TPU'] = 0"},
             "quantity_source_references": {"capacitor_and_switch": "simulation_code:161-181；有面板时2电容1开关",
                                            "continuous_battery_formula": "simulation_code:187；最终7日能量缺口覆盖之前ceil值",
                                            "battery_lifetime_groups": "plot_code:60-62；ceil(deployment_days/730)",
                                            "board_and_LoRa_carbon": "simulation_code:167；板卡与LoRa碳合并，LoRa费用不另造"},
             "candidates": _json_value(details)}
    # The same validation used by callers must accept every generated candidate.
    minimum = solve(problem, "0", "exact")["minimum_possible_cost_usd"]
    reference = solve(problem, "0", "unconstrained")
    audit["minimum_possible_cost_usd"] = minimum
    audit["unconstrained_reference_cost_usd"] = reference["total_cost_usd"]
    audit["unconstrained_reference_carbon_kg"] = reference["total_carbon_kg"]
    return problem, audit, manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-root", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "data" / "central_park_case.json")
    parser.add_argument("--audit-output", type=Path)
    parser.add_argument("--manifest-output", type=Path)
    args = parser.parse_args(argv)
    problem, audit, manifest = build_case(args.baseline_root or find_baseline())
    targets = ((args.output, problem), (args.audit_output or args.output.with_name("cost_audit.json"), audit),
               (args.manifest_output or args.output.with_name("source_manifest.json"), manifest))
    for path, payload in targets:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": "generated", "problem": str(args.output), "sites": 3, "candidates": 15,
                      "minimum_possible_cost_usd": audit["minimum_possible_cost_usd"],
                      "unconstrained_reference_cost_usd": audit["unconstrained_reference_cost_usd"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
