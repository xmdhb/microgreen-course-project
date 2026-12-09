# 来源、许可与修改范围

`MicroGreen/` 的作者代码来自 S4AI (Sustainable, Specialized, Scalable Systems for AI) Lab 的 MicroGreen。作者 MIT LICENSE 原文保留在根目录和 `MicroGreen/LICENSE`，不得去掉版权与许可声明。

固定归档为 https://doi.org/10.5281/zenodo.19501837 ，版本 v0。Zenodo 元数据将归档标记为 CC-BY-4.0，完整元数据保留在 `来源文件/zenodo_record_19501837.json`；其中数据/轨迹及作者归属按原来源保留，不能把本组复跑写成重新采集的硬件测量。CC-BY-4.0 文本：https://creativecommons.org/licenses/by/4.0/legalcode 。作者包括 Xuesi Chen、Ilan Mandel、Eren Yildiz、Josiah Hester、Udit Gupta。

本仓库复用软件计算子集；`来源文件/软件子集清单.json` 列出当前哈希、归档原哈希及兼容修改标记。只对 `MicroGreen/framework/hybrid.py` 作两行绘图兼容修改，原版该文件另外保留以便核验。新增运行/导出/核对工具及报告属于本组复现工作，不冒充作者原生代码。

引用论文请使用：Chen et al. 2026. A Greener Edge: A Framework on Carbon-aware Edge ML System Design. MobiSys '26. DOI: 10.1145/3745756.3809201。

本组新增运行代码同样按根目录 MIT 许可证开放；实验报告和汇报材料保留各自的作者及原始来源说明。

2026-12-09 新增 `budgetopt/`、独立实验、预算系统演示与第二次PPT。费用适配引用作者原组件单价和原配置数量，候选碳排直接引用固定复现表。联合选择和安全剪枝是本组课程功能扩展，使用经典精确搜索与多重选择结构。原数据并未变成本组硬件实测，经典求解方法也不作算法首创声明。
