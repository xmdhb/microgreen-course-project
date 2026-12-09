# 共享预算下的公园多地点联合选型

本模块读取作者图 14 已复现的 3 个公园入口、每入口 5 个候选，从每个地点选一个配置，在共享总预算内使原模型总碳排最低。原数据库、日轨迹、碳排公式和候选均不变；新增的是费用适配与联合决策。求解采用经典逐地点精确状态扩展及可开关剪枝，不主张新优化算法。

输入固定为 Zenodo 19501837 v0、6 IPS、48 个月、每月 30 日（1440 日）。全部碳排直接读取已复现 `fig14_plot/tables/filtered_dfs.csv` 的原十进制导出字符串。数据生成不重跑原模拟。

## 运行与公共接口

本包只依赖 Python 标准库，已实测 Windows / Python 3.12.16。`budgetopt` 已集成在仓库根目录，以下命令均从仓库根目录执行；网页额外使用锁文件中的 Streamlit、pandas 与 Altair。

```python
from budgetopt.api import load_problem, solve

problem = load_problem("budgetopt/data/central_park_case.json")
result = solve(problem, "280", method="exact",
               budget_pruning=True, dominance_pruning=False)
```

预算参数只接受十进制字符串或 `Decimal`。候选的 `cost_usd` 与 `carbon_kg` 同样使用字符串或 `Decimal`；不接受 float/int 来隐式解释钱数。负值、未知方法、非法结构、重复 ID/JSON 键、非有限数字、缺失数值都报 `ProblemValidationError`。`feasible=false` 的候选仍检查数值合法性，再从决策集合中排除；空候选组属于合法的无解问题。

`load_problem` 返回经验证的普通字典。`solve` 每次重新验证，保留地点输入顺序，不改输入。额外字段可用于配置和来源说明，本 schema 没有表达跨地点依赖的字段；求解器只处理费用/碳排可加、后续候选独立的情况。

```powershell
python -m budgetopt.cli --problem budgetopt/data/central_park_case.json --budget 280 --method exact --budget-pruning --no-dominance-pruning --output results/example.json
python -m budgetopt.cli --problem budgetopt/data/central_park_case.json --budget 280 --method exact --no-budget-pruning --dominance-pruning
python -m budgetopt.cli --problem budgetopt/data/central_park_case.json --budget 280 --method greedy
```

两个剪枝开关分别使用 `--[no-]budget-pruning`、`--[no-]dominance-pruning`；默认开预算剪枝、关支配剪枝，仅影响精确法。CLI 成功返回 0（包括明确无解）；非法输入向 stderr 输出 JSON 并返回 2。可选 `--output` 保存标准 UTF-8 JSON。

返回字段包括方法、状态、可行性、最优性证明、预算、费用/碳排合计、余款、最低可能费用、逐地点选择及计数。精确有解为 `optimal`，启发式有解为 `feasible`，无解为 `infeasible`，总费用/碳排为 null、选择为空，不以零排放代替无解。不限预算法始终标记 `unconstrained_reference`；其 `feasible` 仍由给定预算判断，超预算不能作为主对照。`optimality_proven` 仅对精确法为真；不限预算法另有 `unconstrained_optimality_proven`，只说明下界本身经过求解。

## 费用边界与可重建数据

预算名称是**已定价组件的建模费用预算**，单位 USD，不是完整采购报价。原案例 CSV 没有货币总额，本组根据作者 `constants.py` 的单价及实际输出数量补算：

| 组件 | 作者单价 | 数量与时间 |
| --- | --- | --- |
| Coral `nxprt1176+TPU` 板卡 | 79.99 USD/板 | 每地点初装 1 板 |
| 太阳能板 | 0.1 USD/cm² | 使用原导出有限面积，初装一次 |
| 电容 | 1 USD/个 | 有面板时初装 2 个，无面板为 0 |
| 电容开关 | 1.83 USD/个 | 有面板时初装 1 个，无面板为 0 |
| 18650 电池 | 1.6 USD/块 | 原连续数量 q，初装 q，第 730 日更换 q |
| 稳压器 | 该板为 0 USD | 作者该板对应常量为 0 |

每候选费用为 `79.99 + 0.1*A + 1*Ncap + 1.83*Nswitch + 1.6*q*ceil(1440/730) + 0`。电池数量使用模拟表的 `num_batteries_needed_for_two_weeks` 原字符串：最终代码实际以 7 日能量缺口计算，之前的 `ceil` 结果被覆盖，不能按字段名自行改为十四日或整电池。电池组数量 `ceil(1440/730)=2` 与作者四年碳排的寿命分组一致，表示初装一组及一次更换，不是两次更换。第 730 日是本适配按寿命分组采用的费用记账解释，原绘图仅乘分组数量，没有生成实际逐日维护事件。其他组件只计初装，与原案例碳排一致。

LoRa 只有碳排常数，没有作者货币单价，费用排除；每候选都含相同 LoRa，其碳排已在原 board 项中。电网充电有碳因子、没有作者电价，费用排除但原运行碳保留；用电量依候选不同，因此完整费用的真实排序可能改变。原案例也没有可另计的传感器、附件、运输、人工、维护、回收单价，不补造。排除项不代表价格为零。

原 `solar_average_sized` 分支输入无限面积作标记，模拟表单独 `solar_panel_carbon` 为 `inf`，但已输出有限面积与有限总碳。生成器用该有限面积计算价格，用原绘图表的有限组件与总碳，不把无限值交给求解器，也不重写作者碳模型。

`data/central_park_case.json` 保存全部 15 候选，未预先删除对任何算法不利的项。`cost_components` 是可直接相加的费用字符串；`cost_component_details` 保存数量、单价和乘式。`carbon_components` 保留六个原组件；`author_float_reconciliation` 是原浮点导出总额与组件十进制和之间的微小对账差（正负均可能），不是新排放。加入该项后十进制和严格等于原总额。

每候选 `provenance` 保存原模拟/绘图表行号、原行字符串、公式和来源标识。`data/cost_audit.json` 保存单价 AST 源码位置、全表组件账目及范围审查；`data/source_manifest.json` 保存相对基线的来源路径、SHA256、字节数及 Zenodo/作者版本锚点。五个关键来源固定哈希，版本不符时生成器拒绝继续。补充运行日志也记录实际哈希。

```powershell
python -m budgetopt.generate_case --baseline-root .
# 可重建到其他目录而不覆盖已保存数据：
python -m budgetopt.generate_case --baseline-root . --output results/my_rebuilt/central_park_case.json
```

不指定基线路径时从本文件祖先目录寻找包含固定表的基线。生成器只读来源，输出仅为问题、费用审查和来源清单三个 JSON。全部价格从作者文本 AST 的字面量读取，不导入或执行作者模型，也不改变基线依赖。

## 精确解、剪枝及对照

精确法逐地点扩展部分组合，关闭剪枝时枚举整个笛卡尔积；目标按 `(总碳排, 总费用, 地点输入顺序下的候选ID元组)` 排序。费用、碳排、预算均用原字符串构造 `Decimal`，按输入数值跨度与地点数设置足够算术精度，并把 `Inexact` 设为异常，不量化为整美元，不使用预算容差。均分余款的资格判断使用 `增量费用*地点数 <= 总余款`，不计算可能为循环小数的额度；贪心的收益比通过交叉相乘比较，避免除法舍入。

预算剪枝预计算未处理地点最低可行费用之和，只有 `当前费用+后续最低费用 > 预算` 才删除，等于预算继续。关闭时仍在完整组合末端检查真实预算。

支配剪枝仅在同一地点前缀形成的层内进行。按费用、碳排、ID 排序；若已有状态费用和碳排均不高且至少一项严格更好，则删除被支配状态。成本较高但碳排较低的权衡状态必须保留。完全相同费用/碳排按最小 ID 元组保留，单独计为等价去重。由于同层状态拥有相同后续候选，任何被删状态的后缀都能接在保留状态上，不会变差；该论证依赖费用/碳排可加和无跨地点后续依赖。改变库存、路线共享等约束后需重新证明。

`equal_share` 先选各点最低费用（并列按碳排、ID），把剩余预算均分，各点在自身最低费用加均分余款内按碳排、费用、ID 选；剩余款不转给其他地点。`greedy` 从同一最低费用组合出发，遍历全部可负担的减排升级，免费或释放费用的升级优先，其次按减排/增量费用；同类依次按减排量更大、增量费用更小、地点顺序、候选 ID 破同分。每步严格减排，不会循环；排首位但负担不起的升级不阻止其他升级。`unconstrained` 各点按碳排、费用、ID 独立选择，仅作下界。启发式都不承诺最优。

没有无测量依据的自动阈值。支配集合需要排序和维护，小规模可能更慢；逐层精确状态仍可能指数增长，本实现不宣称最坏多项式复杂度或所有规模加速。

## 统计与验证

所有算法使用同一计数含义：`states_generated` 是根状态加每次考察的候选赋值/替换提案数（即使随后被拒绝）；`states_expanded` 是对父赋值状态执行一次后继考察的次数；`max_frontier_size` 是单次/单层在资格检查后、支配去重或选取前保留的最大候选批大小，根至少为 1。精确法资格检查是可选预算下界，均分法是独立额度，贪心法是可负担且能减排；最低费用链与不限预算链没有该类资格过滤。它不是进程峰值内存，也不包含同时驻留的前一层。精确法父状态为前缀组合，启发式父状态可以是当前完整配置，故这些是实际操作计数，不能把不同算法的状态数解释成相同大小的搜索树。

`pruned_budget` 只计精确法被预算下界删除的状态（含根）；`pruned_dominance` 只计严格支配删除；`pruned_equivalent` 单列等价去重。启发式预算拒绝另计 `rejected_heuristic_budget`，不伪装成精确剪枝。`complete_states_evaluated` 计实际评价的完整配置；`elapsed_seconds` 为调用开始至序列化普通字典前的墙钟耗时，包含输入验证、预计算和选择结果构造，不含 JSON 文件读写。重复扫描和数据生成的时间应另行统计。

关闭精确法两个开关时，3×5 候选应生成 `1+5+25+125=156` 状态、扩展 `1+5+25=31` 父状态。测试采用与实现不同的 `Fraction`+笛卡尔积参考解，核对精确解各开关的完整目标及选择；覆盖十进制边界、同分、零费用、强弱支配、无解、无效输入、启发式预算与原表逐行账目。仓库根目录执行：

```powershell
python -m unittest discover -s budgetopt/tests -v
```

本模块沿用原软件模型的可行性标签。原脚本每日总执行时间未超过一天，但这不能证明有限储能下逐时任务完成率；平均能量定面积分支的电容循环计数原为 NaN，原比较未提供有效寿命验证。所有候选属于作者数据驱动的建模方案，不是本组新增硬件实测或完整采购方案。
