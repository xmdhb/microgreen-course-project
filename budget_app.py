"""Interactive course demo for the frozen, budget-constrained candidate set."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sys

import altair as alt
import pandas as pd
import streamlit as st


ROOT = Path(__file__).resolve().parent
PACKAGE_ROOT = ROOT if (ROOT / "budgetopt").is_dir() else ROOT.parent / "工程"
sys.path.insert(0, str(PACKAGE_ROOT))
from budgetopt.api import load_problem, solve


PROBLEM_PATH = PACKAGE_ROOT / "budgetopt" / "data" / "central_park_case.json"
METHODS = {
    "exact": "联合精确选型",
    "equal_share": "均分剩余预算",
    "greedy": "按减排收益升级",
    "unconstrained": "不限预算参考",
}
SITE_NAMES = {
    "mid_E_72nd": "E 72nd Street",
    "small_Central_Park_North": "Central Park North",
    "large_Columbus_Circle": "Columbus Circle",
}


def number(value, digits=4):
    if value is None:
        return "—"
    return f"{Decimal(str(value)):,.{digits}f}"


def configuration_label(configuration, fallback):
    mode = configuration.get("power_mode", "")
    if mode in ("battery", "battery_only"):
        return "仅电池"
    name = "太阳能采集" if mode in ("solar", "solar_only") else "混合供电" if mode == "hybrid" else fallback
    area = configuration.get("solar_panel_area_cm2")
    return f"{name}，面板 {number(area, 2)} cm²" if area is not None else name


@st.cache_data(show_spinner=False)
def get_problem(path: str):
    return load_problem(Path(path))


def price_bounds(problem):
    minimum = Decimal(0)
    independent_cost = Decimal(0)
    for site in problem["sites"]:
        candidates = [c for c in site["candidates"] if c.get("feasible", True)]
        if not candidates:
            raise ValueError("某个入口没有可行候选。")
        minimum += min(Decimal(c["cost_usd"]) for c in candidates)
        best = min(candidates, key=lambda c: (Decimal(c["carbon_kg"]), Decimal(c["cost_usd"]), c["id"]))
        independent_cost += Decimal(best["cost_usd"])
    return minimum, independent_cost


st.set_page_config(page_title="MicroGreen 共享预算选型", page_icon="🌱", layout="wide")
st.title("共享预算下的多地点低碳选型")
st.caption("MicroGreen 课程扩展：复用原案例、能耗数据与碳排模型，联合选择满足全网预算的配置。")

problem = get_problem(str(PROBLEM_PATH))
scenario = problem["scenario"]
minimum_cost, independent_cost = price_bounds(problem)
candidate_count = sum(len(site["candidates"]) for site in problem["sites"])
default_budget = Decimal("280")


def use_budget(value):
    st.session_state["budget_text"] = value


if "budget_text" not in st.session_state:
    st.session_state["budget_text"] = format(default_budget, "f")

with st.sidebar:
    st.header("全网配置预算")
    st.button("使用最低可行预算", on_click=use_budget, args=(format(minimum_cost, "f"),), key="use_minimum")
    st.button("使用逐点最低碳方案预算", on_click=use_budget, args=(format(independent_cost, "f"),), key="use_independent")
    budget_text = st.text_input("已定价组件预算（USD）", key="budget_text")
    budget_pruning = st.checkbox("预算不可行剪枝", value=True, key="budget_pruning")
    dominance_pruning = st.checkbox("同阶段支配剪枝", value=False, key="dominance_pruning")
    st.caption("支配检查可单独开关，计算开销随状态数量变化。")
    st.write(f"最低可行费用：${number(minimum_cost)}")
    st.write(f"逐点最低碳方案费用：${number(independent_cost)}")
    st.caption("显示金额保留4位小数，计算使用完整十进制精度。")
    st.caption("预算不含作者未提供单价的电网用电、LoRa等项目，详情见数据范围。")

st.session_state["budget_report"] = None
try:
    budget = Decimal(budget_text.strip())
    if not budget.is_finite() or budget < 0:
        raise InvalidOperation
except (InvalidOperation, ValueError):
    st.error("请输入非负、有限的十进制金额，例如 300.00。")
    st.stop()

st.write(f"**固定输入：** {len(problem['sites'])} 个公园入口，{candidate_count} 个原供电候选，"
         f"{scenario.get('ips', 6)} IPS，{scenario.get('deployment_months', 48)} 个月。")

results = {}
for method in METHODS:
    results[method] = solve(problem, format(budget, "f"), method=method,
                            budget_pruning=budget_pruning, dominance_pruning=dominance_pruning)

exact = results["exact"]
if exact["feasible"]:
    actual_cost = Decimal(exact["total_cost_usd"])
    if actual_cost > budget:
        raise RuntimeError("联合方案费用超过输入预算。")
    a, b, c = st.columns(3)
    a.metric("联合最优模型排放（kg CO₂e）", number(exact["total_carbon_kg"], 4))
    b.metric("实际费用（USD）", number(actual_cost, 4))
    c.metric("预算余额（USD）", number(budget - actual_cost, 4))
    st.success("已为每个地点选择一个配置，费用合计满足预算。")
else:
    st.warning(f"当前预算无法覆盖全部入口。最低可行费用为 ${number(minimum_cost)}。")

comparison = []
for method, name in METHODS.items():
    result = results[method]
    cost = result.get("total_cost_usd")
    carbon = result.get("total_carbon_kg")
    within = cost is not None and Decimal(cost) <= budget
    comparison.append({
        "方法": name,
        "费用（USD）": number(cost),
        "模型排放（kg CO₂e）": number(carbon),
        "预算状态": "满足预算" if within else ("超预算，仅参考" if method == "unconstrained" else "无可行方案"),
        "最优性": "精确解" if method == "exact" and result.get("optimality_proven") else ("无预算下界" if method == "unconstrained" else "启发式"),
    })
st.subheader("同一候选与预算下的方法比较")
st.dataframe(pd.DataFrame(comparison), hide_index=True, width="stretch")

plot_rows = []
for method in ("exact", "equal_share", "greedy"):
    result = results[method]
    if result.get("feasible") and result.get("total_carbon_kg") is not None:
        plot_rows.append({"方法": METHODS[method], "模型碳排（kg CO₂e）": float(result["total_carbon_kg"])})
if plot_rows:
    chart = alt.Chart(pd.DataFrame(plot_rows)).mark_bar(size=48).encode(
        x=alt.X("方法:N", sort=list(METHODS.values())[:3], axis=alt.Axis(labelAngle=0)),
        y=alt.Y("模型碳排（kg CO₂e）:Q", scale=alt.Scale(zero=True)),
        color=alt.Color("方法:N", scale=alt.Scale(domain=list(METHODS.values())[:3], range=["#C00000", "#999999", "#3F6E9B"]), legend=None),
        tooltip=["方法:N", alt.Tooltip("模型碳排（kg CO₂e）:Q", format=".6f")],
    ).properties(height=250).configure_axis(labelFont="Microsoft YaHei", titleFont="Microsoft YaHei", labelFontSize=14, titleFontSize=15)
    st.altair_chart(chart, width="stretch")

if exact.get("feasible"):
    st.subheader("联合方案的地点配置")
    site_lookup = {site["id"]: site for site in problem["sites"]}
    selected = []
    for item in exact["selection"]:
        site = site_lookup[item["site_id"]]
        native = next(c for c in site["candidates"] if c["id"] == item["candidate_id"])
        configuration = native.get("configuration", {})
        selected.append({
            "入口": site.get("name", SITE_NAMES.get(site["id"], site["id"])),
            "配置": configuration.get("label", configuration_label(configuration, native["id"])),
            "费用（USD）": number(item["cost_usd"]),
            "模型排放（kg CO₂e）": number(item["carbon_kg"]),
        })
    st.dataframe(pd.DataFrame(selected), hide_index=True, width="stretch")

with st.expander("剪枝统计与数据范围"):
    st.json(exact.get("stats", {}))
    st.write("**预算边界：**", scenario.get("budget_scope", "见候选来源与费用说明。"))
    st.write("**可行性边界：**", scenario.get("feasibility_scope", "沿用原模型的工作流与日执行时间检查，不表示有限储能下的逐时任务完成率。"))
    st.caption("结果为作者数据库与原模型驱动的软件计算。本组没有重新测量板卡，也没有进行多年现场碳排实测。")

report = {
    "scenario": scenario,
    "problem_sha256": hashlib.sha256(PROBLEM_PATH.read_bytes()).hexdigest(),
    "budget_usd": format(budget, "f"),
    "budget_pruning": budget_pruning,
    "dominance_pruning": dominance_pruning,
    "results": results,
}
st.session_state["budget_report"] = report
st.download_button("下载本次完整比较（JSON）", json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False),
                   file_name="budget_comparison.json", mime="application/json")
