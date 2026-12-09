# MicroGreen 普适计算课程项目

本项目复现 MicroGreen 原框架，并增加**共享总预算下的多地点联合选型**：每个地点选一个原配置，在总费用不超过预算时，使全网模型碳排最低。提供精确解、独立剪枝开关、两种简单对照、交互演示、实验数据和两次课程汇报材料。

小组成员从 [小组共享资料](小组共享资料/README.md) 统一获取PPT、讲稿、论文原文与译稿、实验材料和可独立运行的工程副本。

公开仓库：[xmdhb/microgreen-course-project](https://github.com/xmdhb/microgreen-course-project)。已验收的原方法基线固定在标签 `baseline-v0-reproduction`。

## 来源与本组工作

- 论文：*A Greener Edge: A Framework on Carbon-aware Edge ML System Design*，MobiSys 2026，DOI [10.1145/3745756.3809201](https://doi.org/10.1145/3745756.3809201)。
- 作者代码：[S4AI-CornellTech/MicroGreen](https://github.com/S4AI-CornellTech/MicroGreen)。
- 固定基线：[Zenodo 19501837 v0](https://doi.org/10.5281/zenodo.19501837)，归档 SHA256 `3938afeec6e2c934b85d910fee4f79d0e68d8af2c25873018adce0eb40e87299`。
- 框架、脚本、数据库和轨迹与固定 GitHub 提交 `90193d7d0e59f7231260aebe9e058a67ed798b00` 相同。来源、逐文件哈希、唯一兼容修改见 `来源文件/` 与 `compatibility.patch`。
- 作者核心代码、数据库和轨迹保留在 `MicroGreen/`。原模型基线新增隔离环境、启动/导出/验证入口和两行 UI 绘图兼容修复；本轮新增 `budgetopt/` 的费用适配与联合决策、独立实验和系统演示。碳排公式、能耗数据库和原案例候选保持不变。

仓库收录完整的软件框架计算子集，包含所有目标脚本、两份原始 CSV、六条原始轨迹；硬件 profiling/SDK、完整归档 ZIP、虚拟环境和重复的轨迹 CSV 没有收录。需要完整硬件工件时按 DOI 下载。作者原始 LICENSE 与 README 保留，归档许可信息和本组修改范围见 [来源与许可](THIRD_PARTY_NOTICES.md)。

## 运行

已验证：Windows x64、Python 3.12.16。请准备 Python 3.12，克隆或下载后在仓库根目录执行：

```powershell
git clone https://github.com/xmdhb/microgreen-course-project.git
cd microgreen-course-project
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_budget.ps1 -Mode demo
```

自动定位不到 Python 时用 `setup.ps1 -Python 'C:\Python312\python.exe'` 指定真实解释器路径。`run.ps1` 在没有环境时也会自动调用安装入口，可通过 `-Python` 传入路径。安装只创建本地 `.venv`，采用完整锁文件；不安装 macOS pyobjc 或嵌入式 SDK，不打开浏览器、不创建计划任务。

`run_budget.ps1` 同样可自动安装环境。启动后浏览器打开 **http://127.0.0.1:18502**；终端按 Ctrl+C 停止。默认输入预算为 280 USD，界面可改为不足、刚可行或宽松预算，并导出本次完整比较 JSON。

| 新功能命令 | 作用 |
| --- | --- |
| `.\run_budget.ps1 -Mode demo` | 启动共享预算选型界面 |
| `.\run_budget.ps1 -Mode compare -Budget 280` | 相同候选、任务和预算下运行全部四种方法 |
| `.\run_budget.ps1 -Mode solve -Budget 280 -Dominance` | 精确选型，同时启用预算及支配剪枝 |
| `.\run_budget.ps1 -Mode solve -Budget 280 -NoBudgetPruning` | 关闭预算剪枝；完整组合仍检查预算 |
| `.\run_budget.ps1 -Mode test` | 28 项模块测试、固定来源哈希及候选重建 |
| `.\run_budget.ps1 -Mode verify-ui` | 12 项真实 Streamlit 控件重跑与独立枚举比较 |
| `.\run_budget.ps1 -Mode experiments` | 独立来源审核、正确性、预算扫描和有界规模实验 |

每次新比较写入 `results/budget_run_时间戳/`，验证写入 `verification/`，不会覆盖保存的论文复现或创新实验。核心 `budgetopt` 仅用 Python 标准库，也可以直接运行：

```powershell
python -m budgetopt.cli --problem budgetopt/data/central_park_case.json --budget 280 --method exact --budget-pruning --no-dominance-pruning
```

新增系统的接口、数据来源、费用公式、剪枝条件与计数定义见 [模块说明](budgetopt/README.md)，实验入口和固定结果见 [独立实验](experiments/README.md)，课堂操作见 [系统展示指南](docs/系统展示指南.md)。以下保留原框架入口：

| 命令 | 作用 |
| --- | --- |
| `.\run.ps1 -Mode minimal` | 实际运行图 8，并输出室外候选方案 JSON |
| `.\run.ps1 -Mode all` | 运行图 3、5、6、7、8、9、10、11、14 的全部 10 次脚本调用 |
| `.\run.ps1 -Mode ui` | 启动作者 Streamlit 界面，打开 http://127.0.0.1:18501，Ctrl+C 停止 |
| `.\run.ps1 -Mode verify-ui` | 自动设置真实控件并核对绘图输出 |

本机最小流程约 6–9 秒、完整实验约 4–5 分钟；首次安装约 1–2 分钟，受网络和磁盘影响。每次新结果写入 `results/run_时间戳/`，退出码和 stdout/stderr 完整保留；任何脚本失败会使最终入口返回非零。未把其他操作系统入口称为已验证。

实际待提交文件已从 Git 索引导出，在新目录、新环境完成安装、最小实验和 UI 验证，见 [仓库复跑核查](docs/仓库复跑核查.md)。

## 输入、输出与基线接口

输入包括 `MicroGreen/database/board_carbon.csv`、`profiling_results.csv` 和 `MicroGreen/framework/synthetic_traces/`。这是作者原有建模/硬件测量数据，本组没有重新测量板卡或训练模型。

```powershell
.\.venv\Scripts\python.exe baseline.py --config configs/fig08_outdoor.json --output results/my_baseline.json
```

场景 JSON 支持 `workload`、`ips`、`lifetime_years`、`irradiance_uW_cm2`、`solar_panel_area_cap_cm2`、`modes`。`baseline.evaluate(config)` 直接调用作者原分析函数，返回候选设备/供电方式、原时延可行性、总排放 kg CO₂e、成本 USD 和全部原生组件碳字段，可作为后续微创新的独立对照。

board/panel/regulator/switch 是制造项，capacitor 和 battery lifetime 字段包括原模型储能配置与更换预算；原模型未单独拆分初装储能与纯更换，也没有对 AA 模型额外增加充电电网碳。案例另有 grid operational 字段。时延×IPS≤1 秒的可行性不等于有限储能下的逐时任务成功率。

## 已验证结果与限制

9 个目标图对应的 10 次作者脚本均成功。图 8 室内 TPU 为 3.2042 kg CO₂e，室外 RP2350 为 0.5857、TPU 为 1.3130 kg，与论文舍入值一致。图 14 按原默认 **6 IPS、48 个月×30 天、同构为最差地点×3** 得到 **47.7218%** 减排。显式改为 12 个月时是 36.1745%，不是同一个结果。

图 3 的两款 Pico 构成比例、图 9 的正文可行集/节电池比例、图 10 的实际 1/6 IPS 设置、图 11 的原生累计公式等差异均在 [逐图复现结果](docs/复现结果汇总.md) 中说明。原模型、常数、数据库和轨迹没有为对齐图形而调整。唯一原代码修改是 hybrid.py 两处未参与计算的绘图 duty_cycle 读取；三种场景的完整返回表已逐值对比一致。

`results/author_v0_locked/` 和 `results/comparison/` 保存 2026-12-09 的完整计算证据与对照表；日志里的绝对路径记录原运行位置，新计算从当前仓库根目录定位文件。`results/final_checks.json` 是原本地完整工件的审查记录；本提交子集的来源范围以 `来源文件/软件子集清单.json` 为准。

主要图件另按论文编号整理在 `成果/图件/`，包括 PNG、原生 PDF、完整边界 PDF 和实际绘图 JSON。图 9 原生小数刻度被整数格式显示的缺陷保留，精确值查 CSV。NaN 在导出 JSON 中写为 null，无限面积分支标记写为字符串 Infinity；原生 CSV 未改。

## 共享预算扩展

主实验固定作者公园案例的 **3 地点 × 5 候选、6 IPS、48 个月 × 30 日**。每地点恰选一个原候选，不混用原型的 1 IPS 或另造现场数据。不限预算最低碳组合费用为 **296.81193693858472944 USD**、模型排放 **26.3563795008953673 kg CO₂e**，只作下界。最低可行费用为 **261.47874986403244512 USD**。

预算 280 USD 时，精确联合选型费用 **279.20625854202391576 USD**、排放 **29.3851304003362513 kg CO₂e**；均分剩余预算费用 **267.29388499916752544 USD**、排放 **39.453659126138004 kg CO₂e**；按单位增量费用减排收益升级的贪心与精确解相同。所有方法使用同一候选、任务和预算。不限预算参考超支，不算可行主对照。

新增功能采用经典逐层精确状态扩展，属于课程系统扩展，不宣称算法首创。预算剪枝使用后续最低费用下界；支配剪枝只在同一地点前缀、相同未来候选下比较费用与碳排。两个开关独立，默认开启预算剪枝、关闭支配剪枝，不设置未经测量的自动阈值。费用和碳排以原字符串构造 Decimal，不按整美元离散化。

预算只含**作者已定价组件的建模费用**：板卡、面板、电容、开关、电池初装及一次寿命更换等。LoRa 与电网用电缺少作者单价，排除费用但保留原碳排；电费随候选变化，完整采购/运营费用的排序可能不同。原模型连续电池数量未取整。原日总执行时间及平均能量检查不证明有限储能逐时完成率，平均能量定面积分支的电容循环检查原为 NaN。详细边界和逐候选来源保存在 `budgetopt/data/`。

本组运行的是作者数据驱动的软件碳排模型，没有新增硬件能耗或多年现场碳排测量。规模实验为明确标注的合成输入。完整预算曲线、启发式差距、剪枝计数和计时以 [实验报告](experiments/实验报告.md) 及原始 CSV/JSON 为准。

## 课程材料

- [第一次技术方案汇报 PPT](presentations/第一次技术方案汇报.pptx) 已收录并核对原件哈希。
- [第二次系统展示 PPT](presentations/第二次系统展示.pptx)：5 分钟核心内容及 3 分钟可选展开，包含功能、创新、性能测试和学习体会。
- [系统展示指南与讲稿](docs/系统展示指南.md) 包含运行、演示顺序、口径说明和故障时的文件展示入口。
- [原框架复跑核查](docs/仓库复跑核查.md) 保留基线证据；新增系统的集成复跑记录见 [系统交付核查](docs/系统交付核查.md)。

本仓库是课程开源交付。智慧课堂中的选题/时间登记或最终提交需要对应课程入口；这里不把 GitHub 发布写成课程平台已提交。
