"""Publication-style static charts from actual recorded JSON/CSV only."""
from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager

from common import EXPERIMENT, read_json, write_csv, write_json

RED = "#C73945"
BLUE = "#3C6F9E"
GRAY = "#7E858D"
INK = "#20252B"


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def setup():
    available = {f.name for f in font_manager.fontManager.ttflist}
    candidates = ["Microsoft YaHei", "Noto Sans CJK SC", "SimHei", "Arial Unicode MS"]
    font = next((f for f in candidates if f in available), "DejaVu Sans")
    plt.rcParams.update({"font.family": font, "font.size": 12, "axes.titlesize": 16, "axes.labelsize": 13,
        "axes.spines.top": False, "axes.spines.right": False, "axes.labelcolor": INK, "text.color": INK,
        "xtick.color": INK, "ytick.color": INK, "axes.unicode_minus": False,
        "svg.fonttype": "none", "savefig.facecolor": "white", "figure.facecolor": "white"})
    return font


def save(fig, name):
    folder = EXPERIMENT / "figures"
    folder.mkdir(parents=True, exist_ok=True)
    fig.savefig(folder/f"{name}.png", dpi=200, bbox_inches="tight", pad_inches=.15)
    fig.savefig(folder/f"{name}.svg", bbox_inches="tight", pad_inches=.15)
    plt.close(fig)


def budget_curve():
    rows = read_csv(EXPERIMENT/"results/budget_scan/scan.csv")
    summary = read_json(EXPERIMENT/"results/budget_scan/summary.json")
    switches = read_json(EXPERIMENT/"results/budget_scan/pareto_switches.json")
    fig, ax = plt.subplots(figsize=(12.2, 6.1))
    methods = [("equal_share", "均分余款", GRAY, "--"), ("exact", "联合精确", RED, "-"), ("greedy", "单位收益贪心", BLUE, "none")]
    for method, label, color, ls in methods:
        data = sorted([r for r in rows if r["method"] == method and r["total_carbon_kg"]], key=lambda r: Decimal(r["budget_usd"]))
        x = [float(r["budget_usd"]) for r in data]
        y = [float(r["total_carbon_kg"]) for r in data]
        if method == "greedy":
            # Hollow markers reveal overlap instead of hiding the exact curve.
            ax.plot(x, y, linestyle="none", marker="o", markersize=5, markerfacecolor="none", markeredgewidth=1, color=color, label=label, zorder=4)
        else:
            ax.step(x, y, where="post", color=color, linestyle=ls, linewidth=2.4, label=label, zorder=3 if method == "exact" else 2)
    lower = float(summary["unconstrained_carbon_lower_bound_kg"])
    ax.axhline(lower, color=INK, linestyle=":", linewidth=1.1, label="无预算下界（参考）", zorder=1)
    minimum = float(summary["minimum_feasible_budget_usd"])
    sufficient = float(summary["sufficient_budget_usd"])
    xmax = max(float(r["budget_usd"]) for r in rows)
    ax.axvspan(minimum-2, minimum, color="#FBE9EA", linewidth=0, zorder=0)
    ax.axvline(minimum, color=RED, alpha=.45, linewidth=1)
    ax.axvline(sufficient, color=RED, alpha=.35, linestyle="--", linewidth=1)
    ax.annotate(f"最低可行 ${minimum:.2f}", (minimum, 50), xytext=(minimum+2, 52), color=RED, fontsize=11)
    ax.annotate(f"原最低碳组合\n${sufficient:.2f} / {lower:.2f} kg", (sufficient, lower), xytext=(sufficient+6, lower+7),
                arrowprops={"arrowstyle": "->", "color": RED, "linewidth": 1.1}, color=RED, fontsize=11)
    ax.set_xlim(minimum-2, xmax+2)
    ax.set_ylim(lower-1.7, 54.5)
    ax.set_xlabel("已定价组件的建模费用预算（USD）")
    ax.set_ylabel("四年总碳排（kg CO$_2$e）")
    ax.set_title("原案例：共享预算改变三个地点的联合选型", loc="left", pad=17)
    ax.grid(axis="y", color="#E4E7EB", linewidth=.7, zorder=0)
    ax.legend(loc="upper right", frameon=False, fontsize=11)
    fig.subplots_adjust(bottom=.20)
    fig.text(.125, .02, "作者原候选 3×5；6 IPS；48个月×30天。圆圈与红线重合表示贪心在该预算达到精确最优。\n预算仅含作者已定价组件及四年电池更换；无预算下界不作为超预算的可行主对照。", fontsize=10, color="#50565E")
    save(fig, "01_预算与碳排")
    fields = ["budget_usd", "method", "total_cost_usd", "total_carbon_kg", "within_budget", "main_comparison_feasible", "selection_ids"]
    write_csv(EXPERIMENT/"figures/chart_data/01_budget_curve.csv", [{k: r[k] for k in fields} for r in rows])


def pruning_comparison():
    rows = read_csv(EXPERIMENT/"results/performance/summary.csv")
    selected = [("original_sufficient", "原案例\n3地点×5候选"), ("copied_8x5", "复制原候选\n8地点×5候选"), ("strong_6x8", "强支配合成\n6地点×8候选"), ("weak_7x5", "无支配合成\n7地点×5候选")]
    flags = [(False, False, "无剪枝", "#999FA7"), (True, False, "仅预算", BLUE), (False, True, "仅支配", "#7AA6B8"), (True, True, "预算＋支配", RED)]
    figure_rows = []
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 6.4))
    x = np.arange(len(selected))
    width = .18
    for i, (bp, dp, label, color) in enumerate(flags):
        subset = []
        for name, _ in selected:
            found = [r for r in rows if r["case"] == name and r["budget_pruning"] == str(bp) and r["dominance_pruning"] == str(dp)]
            assert len(found) == 1 and found[0]["status"] == "complete", f"Cannot plot incomplete run {name}/{bp}/{dp}"
            subset.append(found[0])
            figure_rows.append(found[0])
        axes[0].bar(x+(i-1.5)*width, [int(r["states_generated"]) for r in subset], width, color=color, label=label)
        axes[1].bar(x+(i-1.5)*width, [1000*float(r["median_seconds"]) for r in subset], width, color=color, label=label)
    for ax in axes:
        ax.set_yscale("log")
        ax.set_xticks(x, [label for _, label in selected], fontsize=11)
        ax.grid(axis="y", color="#E4E7EB", linewidth=.6)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("生成的候选状态数（对数轴）")
    axes[1].set_ylabel("公共 solve 调用中位耗时（ms，对数轴）")
    axes[0].set_title("搜索量：安全剪枝是否减少状态", loc="left", fontsize=15, pad=14)
    axes[1].set_title("实际耗时：维护前沿也有开销", loc="left", fontsize=15, pad=14)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, ncol=4, loc="upper center", bbox_to_anchor=(.5, .98), frameon=False, fontsize=12)
    fig.subplots_adjust(top=.80, bottom=.23, wspace=.26)
    fig.text(.07, .035, "每设置独立子进程，预热1次后计时5次并取中位数；单线程基准，不计解释器启动/JSON读取。\n复制/合成输入仅测试求解规模；无支配输入令费用与碳排完全相互取舍，不能安全删除前沿状态。完整40项设置与跳过边界见CSV。", fontsize=10, color="#50565E")
    save(fig, "02_剪枝状态与耗时")
    write_csv(EXPERIMENT/"figures/chart_data/02_pruning_comparison.csv", figure_rows)


if __name__ == "__main__":
    font = setup()
    budget_curve()
    pruning_comparison()
    write_json(EXPERIMENT/"figures/figure_manifest.json", {"font": font, "matplotlib_version": matplotlib.__version__, "figures": ["01_预算与碳排.png", "01_预算与碳排.svg", "02_剪枝状态与耗时.png", "02_剪枝状态与耗时.svg"], "note": "Only saved real experiment rows plotted; floating conversion for plotting only, full source precision retained in chart_data and results."})
    print("PASS figures: 2 PNG + 2 SVG, complete chart data saved")
