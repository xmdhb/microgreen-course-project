# 预算联合选型：独立实验

本目录保存独立黑盒核验、实验脚本和2026-12-09冻结结果，不包含生产求解器。公共API和真实候选位于仓库根目录 `budgetopt/`。阅读结论使用 `实验报告.md`，设计与资源边界见 `实验设计.md`。`实验完成.json` 及原始清单是冻结阶段的历史证据，其绝对路径记录当时运行位置。

## 运行

在**仓库根目录**安装锁定依赖后运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_budget.ps1 -Mode experiments
# 或显式选择新的输出目录：
.\.venv\Scripts\python.exe tools/run_budget_experiments.py --output experiments/rerun_my_check
```

该入口将脚本复制到新的 `experiments/rerun_时间戳/`，顺序执行来源审核、独立验证、预算扫描、性能实验、绘图、报告和组件/文件核对。保存命令、退出码、stdout/stderr，任何阶段失败返回非零。输出目录存在时拒绝覆盖；已保存的 `experiments/results/` 和 `figures/` 保持原样。最终报告由本次实际结果生成，不预填数值。

需要直接运行单个脚本时，从仓库根目录显式提供输入位置，例如：

```powershell
python -B -X utf8 experiments/scripts/validate_solver.py `
  --engineering . --problem budgetopt/data/central_park_case.json
```

算法核验使用标准库；绘图使用基线已安装的numpy、matplotlib，图件文件核对使用Pillow。无需重新运行作者九图、安装嵌入式SDK、改变基线依赖或联网。

## 入口与输出

| 入口 | 主要输出 |
| --- | --- |
| `scripts/audit_sources.py --baseline 路径` | `results/source_audit.json`、逐组件CSV、独立原表输入 |
| `scripts/validate_solver.py --engineering 路径 --problem 文件` | `results/validation/` 下逐项检查、全部125组合、失败反例、输入、版本哈希 |
| `scripts/run_budget_scan.py` | `results/budget_scan/` 下全量结果、固定预算规则、逐点配置、最优切换表 |
| `scripts/run_performance.py` | `results/performance/` 下完整输入、各设置/各次计时、状态数、运行命令、环境和完成/跳过/超时状态 |
| `scripts/plot_results.py` | `figures/` 下2组PNG/SVG、未舍入作图CSV |
| `scripts/write_report.py` | `实验报告.md` |
| `scripts/verify_artifacts.py --engineering 路径` | `results/artifact_verification.json`：组件和、版本哈希、JSON、图件和报告文件 |

单独运行脚本会更新其所在实验目录的输出，请优先使用上述新目录入口。验证、扫描、性能可通过 `--engineering` 和 `--problem` 指定；集成默认值已指向仓库根目录。独立oracle在 `scripts/oracle.py`，直接枚举完整笛卡尔积，不导入生产支配逻辑。

## 口径

- 原案例固定3地点×5候选、6 IPS、48个月×30天。全部方法使用同一候选和费用。
- 费用是作者已定价组件的四年建模费用，电池按原连续数量计两批，保留原精度；LoRa采购、电网电价等缺项未补造。碳排保留原四年CSV字符串。
- 只证明加法候选问题的预算与最优性，不声称新增硬件实测、完整采购报价或有限储能逐时任务成功率。
- 性能设置1次预热+5次计时、600000无支配前缀状态规模边界和20秒子进程批次期限。跳过/超时保留真实状态，不填造结果。合成/复制输入均明确标注，不作为新部署数据。
- 固定证据的预算和计时均保留原值；集成时只适配默认路径与新增的安全复跑入口，未改oracle、输入生成、扫描规则或性能计数。历史目录清单描述冻结阶段，不当作集成后全仓库哈希清单。

