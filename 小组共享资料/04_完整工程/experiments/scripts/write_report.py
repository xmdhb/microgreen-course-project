"""Build the Chinese experimental report from completed actual result files."""
from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from common import DEFAULT_PROBLEM, EXPERIMENT, read_json


def rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main():
    validation = read_json(EXPERIMENT/"results/validation/summary.json")
    scan = read_json(EXPERIMENT/"results/budget_scan/summary.json")
    perf = read_json(EXPERIMENT/"results/performance/summary.json")
    env = read_json(EXPERIMENT/"results/performance/environment.json")
    source = read_json(EXPERIMENT/"results/source_audit.json")
    switches = read_json(EXPERIMENT/"results/budget_scan/pareto_switches.json")
    scan_rows = rows(EXPERIMENT/"results/budget_scan/scan.csv")
    perf_rows = rows(EXPERIMENT/"results/performance/summary.csv")
    check_rows = rows(EXPERIMENT/"results/validation/checks.csv")
    assert all(r["status"] == "pass" for r in (validation, scan, perf, source)), "Report needs passing real results; do not claim completion on failures"
    original_path = Path(validation["problem_path"])
    original = read_json(original_path if original_path.exists() else DEFAULT_PROBLEM)
    independent = read_json(EXPERIMENT/"data/independent_original_case.json")
    labels = {"battery": "电池", "hybrid_s": "混合S", "hybrid_m": "混合M", "hybrid_l": "混合L", "solar_only": "太阳能"}
    lookup = {}
    source_site_ids = {s["public_site_id"]: s["source_site_id"] for s in validation["source_mapping"]}
    for site in original["sites"]:
        source_site = next(s for s in independent["sites"] if s["id"] == source_site_ids[site["id"]])
        for candidate in site["candidates"]:
            pair = (Decimal(candidate["cost_usd"]), Decimal(candidate["carbon_kg"]))
            ref = [c for c in source_site["candidates"] if (Decimal(c["cost_usd"]), Decimal(c["carbon_kg"])) == pair]
            assert len(ref) == 1
            lookup[(site["id"], candidate["id"])] = labels[ref[0]["id"]]
    switch_table = ["| 最低预算 USD | 四年排放 kg CO₂e | 按原地点顺序的选择 |", "| ---: | ---: | --- |"]
    for s in switches:
        choice = " / ".join(lookup[(site["id"], cid)] for site, cid in zip(original["sites"], s["candidate_ids"]))
        switch_table.append(f"| {Decimal(s['budget_usd']):.6f} | {Decimal(s['total_carbon_kg']):.6f} | {choice} |")
    demo_budgets = [switches[2]["budget_usd"], scan["sufficient_budget_usd"], scan["equal_share_sufficient_budget_usd"]]
    demo_table = ["| 预算 USD | 方法 | 实际费用 USD | 碳排 kg CO₂e | 预算合法 |", "| ---: | --- | ---: | ---: | :---: |"]
    names = {"exact": "联合精确", "equal_share": "均分余款", "greedy": "单位收益贪心", "unconstrained": "无预算下界（参考）"}
    for b in demo_budgets:
        for method in ("exact", "equal_share", "greedy", "unconstrained"):
            r = next(r for r in scan_rows if Decimal(r["budget_usd"]) == Decimal(b) and r["method"] == method)
            demo_table.append(f"| {Decimal(b):.6f} | {names[method]} | {Decimal(r['total_cost_usd']):.6f} | {Decimal(r['total_carbon_kg']):.6f} | {'是' if r['within_budget']=='True' else '否'} |")
    selected = ["original_sufficient", "copied_8x5", "strong_6x8", "weak_7x5"]
    flag_names = {(False, False): "无剪枝", (True, False): "仅预算", (False, True): "仅支配", (True, True): "预算＋支配"}
    perf_table = ["| 输入 | 设置 | 生成状态 | 预算剔除 | 严格支配剔除 | 等价去重 | 峰值批次 | 中位 ms |", "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name in selected:
        for bp, dp in flag_names:
            r = next(r for r in perf_rows if r["case"] == name and r["budget_pruning"] == str(bp) and r["dominance_pruning"] == str(dp))
            assert r["status"] == "complete"
            perf_table.append(f"| {name} | {flag_names[(bp,dp)]} | {r['states_generated']} | {r['pruned_budget']} | {r['pruned_dominance']} | {r['pruned_equivalent']} | {r['max_frontier_size']} | {1000*float(r['median_seconds']):.4f} |")
    comparisons = []
    for name in selected:
        plain = next(r for r in perf_rows if r["case"] == name and r["budget_pruning"] == "False" and r["dominance_pruning"] == "False")
        both = next(r for r in perf_rows if r["case"] == name and r["budget_pruning"] == "True" and r["dominance_pruning"] == "True")
        speedup = float(plain["median_seconds"])/float(both["median_seconds"])
        state_factor = int(plain["states_generated"])/int(both["states_generated"])
        comparisons.append(f"- `{name}`：两类剪枝生成状态由 {plain['states_generated']} 降至 {both['states_generated']}（{state_factor:.2f} 倍状态比例）；无剪枝耗时/双剪枝耗时为 {speedup:.2f}。{'本次双剪枝更快。' if speedup>1 else '本次双剪枝更慢。'}")
    worst_eq = scan["gaps"]["equal_share"]
    greedy = scan["gaps"]["greedy"]
    greedy_sentence = (f"贪心在全部 {greedy['feasible_budget_points']} 个可行扫描预算点都达到联合精确最优，最大碳排差为0。" if greedy["strictly_worse_points"] == 0 else f"贪心在 {greedy['matches_exact_points']}/{greedy['feasible_budget_points']} 个可行预算点达到精确最优，最大差为 {greedy['maximum_gap_kg']} kg。")
    exact_checks = sum(r["method"] == "exact" for r in check_rows)
    report = f'''# 共享预算联合选型实验报告

日期：2026-12-09。范围：原MicroGreen Zenodo v0候选和碳模型不变，在最后选型增加全网费用预算与可开关的安全剪枝。费用为**已定价组件的建模费用预算**，不是完整采购报价。结果来自本机实际运行；本组没有新增硬件测量。

## 1. 结果

独立核验通过 **{validation['passed_checks']}/{validation['total_checks']}** 项，其中精确求解四组剪枝共 {exact_checks} 项。原3地点×5候选的全部125个完整组合已直接枚举；在 {validation['original_boundary_budgets']} 个完整费用及稍低边界预算上核对。候选费用与碳排与独立原表核算一致。

{greedy_sentence}均分余款在 {worst_eq['strictly_worse_points']}/{worst_eq['feasible_budget_points']} 个可行扫描点碳排更高；最大差 {Decimal(worst_eq['maximum_gap_kg']):.6f} kg，发生于预算 {Decimal(worst_eq['maximum_gap_budget_usd']):.6f} USD。这里展示的是离散固定扫描点的计数，不代表预算区间的比例。联合方法支持共享预算并提供精确最优保证；本案例的贪心已取得同样碳排结果。

性能共 {perf['cases']} 个输入、{perf['flag_settings']} 组开关设置，完成 {perf['complete']} 组、按状态规模边界预先跳过 {perf['skipped_size_bound']} 组、超时 {perf['timeout']} 组、失败 {perf['failed']} 组。完成的同输入设置最优目标与破同分选择一致。剪枝收益取决于状态能否被安全删除，不能认为所有规模都更快。

## 2. 费用与模型边界

固定3个公园入口、原5种供电候选、6 IPS、原轨迹和48个月×30天=1440天。碳排直接使用原四年绘图表 `total_carbon_kgCO2e` 的字符串；没有重跑九图或修改原碳模型。

逐候选费用为 `79.99 + 0.1×原面积cm² + 1×电容数 + 1.83×开关数 + 1.6×原电池数量×ceil(1440/730) + 0（稳压器）`。有太阳能时电容2个、开关1个；无太阳能时均为0。电池计初装一批和一次更换，共两批，匹配四年碳排的分组。原电池字段名虽写two_weeks，最终源码是7日因子和连续分数数量；实验不取整电池、面积或美元。

LoRa没有作者采购单价；它是各候选共同组件，其碳排保留在原board项，货币费用排除。电网充电有碳因子却没有作者电价，货币费用排除；用电量依候选不同，完整费用排序可能受此缺项影响。运输、人工、维护和回收也未补价。排除不表示其价格为零。

原碳排组件的十进制和与原浮点总额最大差为 {source['carbon_component_roundoff_max_abs_kg']} kg。独立审核记录差异；目标始终使用原总额。工程输入的浮点对账项仅使组件和等于原总额，不是新增碳模型。

原仿真检查的是每日总执行时间及其供能假设。电容未显式限制有限容量，平均能量定面积分支也不能证明逐时可供电。本实验不报告有限储能任务完成率、真实维护次数或实物部署可用性。

## 3. 独立枚举与正确性

oracle直接使用 `itertools.product` 枚举每地点恰选一个的完整笛卡尔积，用100位Decimal上下文加总，再过滤不可行候选和超预算组合；不复用生产算法的逐阶段扩展、支配过滤或回溯。精确目标严格比较 `(总碳排, 总费用, 地点顺序下候选ID元组)`，不使用预算容差或整美元网格。

- 原案例125组合完整保存在 `results/validation/original_all_125_combinations.csv`。{validation['original_distinct_combination_costs']} 个不同完整组合费用和各自低1e-17的边界去重后共 {validation['original_boundary_budgets']} 个预算；四组剪枝分别核验。
- 定向测试 {validation['targeted_budget_cases']} 个预算输入，覆盖刚好/稍低边界、超过默认Decimal精度的费用、零费用、完整与碳排并列、无可行候选和空候选组、严格支配、费用高但碳排低不可删除、不可比部分状态、单地点、均分不再分配余款、贪心扫描其他可负担升级等。
- 固定种子 {validation['random_seed']}，40个2～5地点、每点2～5候选的小问题，共 {validation['random_budget_cases']} 个预算输入，每个直接全枚举。
- 检查每地点恰选一个原可行候选、输入不被修改、逐候选费用/碳排与返回值相同、组件合计、全网预算、精确目标和破同分。主启发式不得低于独立最优，不限预算结果只作下界。

完整逐项结果、反例记录（本轮最终失败数为 {validation['failed_checks']}）、输入和版本哈希保存在 `results/validation/`。未冻结版本首轮预检曾触发未定义统计变量错误；失败与修复后的核验见《接口预检问题.md》和原始日志。

## 4. 原案例预算扫描

同预算主对照为联合精确、均分余款和单位收益贪心。所有方法使用同一15候选、任务和费用；无预算逐点最低碳仅作参考下界，超预算时不计可行主对照。共 {scan['budget_points']} 个预算、{scan['method_runs']} 次调用。

预算规则：最低可行费用到最低碳组合费用之间均匀分40段（41点）；加入全部精确切换费用及低1e-17边界、最低值低0.01美元、充分预算再加区间长度10%，以及由均分规则确定的充分预算和范围内全部候选额度切换边界。该规则对所有方法相同，不按优势大小挑点。详见 `results/budget_scan/summary.json`。

最低可行预算精确为 **{scan['minimum_feasible_budget_usd']} USD**，充分预算为 **{scan['sufficient_budget_usd']} USD**。均分保证可取到各点最低碳的充分预算为 {scan['equal_share_sufficient_budget_usd']} USD。以下表格仅为阅读显示舍入，预算判断与原始CSV/JSON保留全部位数。

原地点顺序为 E 72nd Street / Central Park North / Columbus Circle。五个联合最优切换为：

{chr(10).join(switch_table)}

原案例中E 72nd Street的其他供电候选费用和碳排都更高，因此始终选择电池；预算增加主要分配给另外两点。共享预算下能让更有收益的地点先升级，均分额度可能因离散候选而闲置。费用升高同时碳排降低的候选仍必须保留。

{chr(10).join(demo_table)}

![原案例预算与四年碳排](figures/01_预算与碳排.png)

图中贪心使用空心圆，精确法使用红线；重合表示同一预算达到同一最优。灰色均分曲线保留其实际未用预算，黑色虚线仅作无预算下界。全量配置切换和费用利用率见 `results/budget_scan/scan.csv`。

## 5. 剪枝、规模与耗时

精确法在相同已覆盖地点、相同后续选择的层内比较状态。预算剪枝使用已花费用+未处理地点最低费用的下界；若A的费用和碳排均不高于B且至少一项严格更低，支配剪枝才删除B；完全相等按ID破同分去重。安全性依赖费用/碳排可加及未来候选独立。本轮通过独立穷举验证结果；不增加库存或共享路线等其他约束。

输入包括真实3×5原案例最低/中间/充分预算；按顺序循环复制原地点候选得到6、8、20地点合成输入；强支配6×8和12×8；无支配5×5和7×5。每个合成输入、种子和生成逻辑在 `results/performance/inputs/`，不是新增实测部署。强支配输入每点c0最便宜且最低碳；无支配输入用五进制权重令同层费用+碳排为常数且费用唯一，所有状态互相取舍，是保留前沿指数增长的边界。

每输入/开关在独立子进程预热1次后顺序计时5次，报告完整公共solve调用中位数；不包含解释器启动、模块导入或JSON读取。计时使用 `perf_counter_ns`，保存每次结果及最小/最大值。未运行并行基准；其他桌面进程未冻结，短调用时间受背景负载影响。

`states_generated` 含根和全部提出状态；`states_expanded` 是展开父状态数。预算与严格支配剔除分开计数，等价去重另列；`max_frontier_size` 是通过预算检查、支配删除前的单层最大状态批次，**不等于进程峰值内存或支配后的保留前沿**。

{chr(10).join(perf_table)}

{chr(10).join(comparisons)}

![四组剪枝的状态数和耗时](figures/02_剪枝状态与耗时.png)

只展示4个代表性输入，完整10输入×4设置在 `results/performance/summary.csv`。强支配输入能快速删除大量无用状态；无支配输入全部状态均需保留，支配排序维护可能增加耗时，不能宣称最坏情况为多项式或在所有输入上加速。

资源边界预先设为无支配时完整前缀状态数上界600000；超过该值的无支配开关设置记为 `skipped_size_bound`，没有运行耗时、排放或最优性结果。单个设置预热+5次的子进程批次期限20秒；超过时记timeout并停止。本轮预跳过 {perf['skipped_size_bound']} 组、实际超时 {perf['timeout']} 组，跳过不计为剪枝提速，未完成状态不称最优。完成的大规模结果由精确实现与已验证的剪枝条件提供最优保证；独立笛卡尔积验收没有覆盖这些大规模输入。

## 6. 环境、复跑与交付

环境：{env['platform']}，Python {env['python'].splitlines()[0]}，逻辑CPU数 {env['logical_cpu_count']}；处理器标识 {env['processor']}。物理CPU和内存快照见 `logs/machine.json`。绘图库和中文字体见 `figures/figure_manifest.json`。源码、候选和关键原始来源的SHA256随结果保存，不能跨版本沿用本轮通过数。

从仓库根目录使用新目录入口复跑（不会覆盖已保存结果）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\\run_budget.ps1 -Mode experiments
```

总入口显式传入当前仓库的包、候选与基线路径，拒绝覆盖已有目录。算法只需标准库；绘图使用锁定环境的numpy/matplotlib，不依赖原模型重算。历史日志中的绝对路径记录实际运行位置。

- `scripts/`：独立oracle、来源审查、正确性、扫描、性能、绘图与总入口。
- `results/`：标准JSON、CSV、125组合、逐项检查、固定输入、完整计时和版本哈希。
- `figures/`：2组PNG/SVG及 `chart_data/` 未舍入作图数据，供PPT原生可编辑图表使用。
- `logs/`：实际命令、退出码、标准输出/错误、环境快照与冻结核对。

完成清单见 `实验完成.json`，文件哈希清单见 `results/delivery_inventory.json`。结果和图表供后续统一集成与发布。
'''
    (EXPERIMENT/"实验报告.md").write_text(report, encoding="utf-8")
    print("PASS Chinese experimental report built from actual saved results")


if __name__ == "__main__":
    main()
