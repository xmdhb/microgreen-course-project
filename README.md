# MicroGreen 普适计算课程项目

复用作者 MicroGreen 开源框架，固定论文归档版本，在 Windows 完成软件复现。这个仓库当前保存已验证的原方法基线、运行环境、结果和第一次汇报 PPT，供小组后续合入微创新和第二次系统展示材料。

公开仓库：[xmdhb/microgreen-course-project](https://github.com/xmdhb/microgreen-course-project)。已验收的原方法基线固定在标签 `baseline-v0-reproduction`。

## 来源与本组工作

- 论文：*A Greener Edge: A Framework on Carbon-aware Edge ML System Design*，MobiSys 2026，DOI [10.1145/3745756.3809201](https://doi.org/10.1145/3745756.3809201)。
- 作者代码：[S4AI-CornellTech/MicroGreen](https://github.com/S4AI-CornellTech/MicroGreen)。
- 固定基线：[Zenodo 19501837 v0](https://doi.org/10.5281/zenodo.19501837)，归档 SHA256 `3938afeec6e2c934b85d910fee4f79d0e68d8af2c25873018adce0eb40e87299`。
- 框架、脚本、数据库和轨迹与固定 GitHub 提交 `90193d7d0e59f7231260aebe9e058a67ed798b00` 相同。来源、逐文件哈希、唯一兼容修改见 `来源文件/` 与 `compatibility.patch`。
- 作者核心代码、数据库和轨迹保留在 `MicroGreen/`；本组新增的是隔离环境/启动入口、数据导出与验证、结果核查、JSON 调用适配器，以及两行 UI 绘图兼容修复。未从零重写碳模型。

仓库收录完整的软件框架计算子集，包含所有目标脚本、两份原始 CSV、六条原始轨迹；硬件 profiling/SDK、完整归档 ZIP、虚拟环境和重复的轨迹 CSV 没有收录。需要完整硬件工件时按 DOI 下载。作者原始 LICENSE 与 README 保留，归档许可信息和本组修改范围见 [来源与许可](THIRD_PARTY_NOTICES.md)。

## 运行

已验证：Windows x64、Python 3.12.16。请准备 Python 3.12，克隆或下载后在仓库根目录执行：

```powershell
git clone https://github.com/xmdhb/microgreen-course-project.git
cd microgreen-course-project
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 -Mode minimal
```

自动定位不到 Python 时用 `setup.ps1 -Python 'C:\Python312\python.exe'` 指定真实解释器路径。`run.ps1` 在没有环境时也会自动调用安装入口，可通过 `-Python` 传入路径。安装只创建本地 `.venv`，采用完整锁文件；不安装 macOS pyobjc 或嵌入式 SDK，不打开浏览器、不创建计划任务。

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

## 课程材料与后续合入

- [第一次技术方案汇报 PPT](presentations/第一次技术方案汇报.pptx) 已收录并核对原件哈希。
- 当前候选尚未收录微创新代码和第二次系统展示 PPT，后续在这个小组仓库合入；原方法基线保留为对照。
- 最终提交需覆盖课件要求的代码、详细 README、依赖、一键脚本及两次 PPT，后续材料统一在本仓库合入。
