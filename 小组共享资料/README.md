# MicroGreen 普适计算小组共享资料

第二次系统展示材料已齐，先看PPT和讲稿；需要演示时进入完整工程运行。

| 用途 | 直接打开 |
| --- | --- |
| 第二次系统展示PPT | [第二次系统展示.pptx](01_汇报材料/第二次系统展示.pptx) |
| 讲稿、时长与演示步骤 | [系统展示指南](01_汇报材料/系统展示指南.md) |
| 第一次技术方案PPT | [第一次技术方案汇报.pptx](01_汇报材料/第一次技术方案汇报.pptx) |
| 英文论文 | [论文原文.pdf](02_论文资料/论文原文.pdf) |
| 中文阅读 | [中文翻译](02_论文资料/论文中文翻译.md) · [逐句对照](02_论文资料/逐句对照.md) |
| 创新与实验结果 | [实验报告](03_实验材料/实验报告.md) · [汇报要点](03_实验材料/汇报要点.md) |
| 图表与完整数据 | [图表](03_实验材料/figures/) · [原始结果](03_实验材料/results/) |
| 可独立运行的全部工程 | [工程与README](04_完整工程/README.md) |

第二次PPT前7页为5分钟核心，后3页供额外3分钟展开。代码实现共享预算下的多地点联合选型，并分别提供预算与支配剪枝开关。

## 在组员电脑运行

用Git取得仓库后进入此目录中的 `04_完整工程`。需要Windows和Python 3.12；安装入口会创建本地虚拟环境。

```powershell
git clone https://github.com/xmdhb/microgreen-course-project.git
cd microgreen-course-project/小组共享资料/04_完整工程
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_budget.ps1 -Mode demo
```

浏览器打开 http://127.0.0.1:18502 ，终端按Ctrl+C停止。只读材料可以直接在GitHub打开或下载；工程请保留完整目录层次。该目录直接保存原格式文件，没有额外压缩包。

需要先检查环境和功能时，在 `04_完整工程` 运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_budget.ps1 -Mode test
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_budget.ps1 -Mode verify-ui
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_budget.ps1 -Mode compare -Budget 280
```

## 来源与版本

工程为已验收提交 `5d709593fc46ee9880b43e139cf5421595a61f4a` 的567个跟踪文件副本，未包含虚拟环境、Git元数据或后续运行缓存。原开发目录与原件继续保留。文件校验值见 [文件清单](文件清单.json)。

论文：Xuesi Chen、Ilan Mandel、Eren Yildiz、Josiah Hester、Udit Gupta，*A Greener Edge: A Framework on Carbon-aware Edge ML System Design*，MobiSys 2026，DOI [10.1145/3745756.3809201](https://doi.org/10.1145/3745756.3809201)。[作者公开版本](https://xuesichen.github.io/assets/pdf/MicroGreen_MobiSys_2026-16.pdf)。论文首页明确采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)；原PDF逐字节保留。中文翻译与逐句对照为本课程阅读整理，保留原作者和许可说明，本次只将本地绝对链接改为目录内的相对链接。译稿中的历史核对记录保留，当前复现与创新状态看实验报告。

作者代码来源 [MicroGreen](https://github.com/S4AI-CornellTech/MicroGreen)，固定Zenodo v0。完整工程内保留作者LICENSE、来源清单及本组修改说明。碳排为作者数据驱动的软件模型，费用仅含作者已定价组件；具体口径见实验报告和工程README。
