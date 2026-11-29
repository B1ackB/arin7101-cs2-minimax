# ARIN7101 Final Project：职业 CS2 防守方是否在“最优随机化”？

**Do Professional CS2 Defenders Play Minimax? Testing Equal Payoffs, Serial Independence and Exploitability of CT Setups**

更新日期：2026-11-29。状态：研究设计已完成，等待组内确认并冻结分析计划；可行性检查已完成；主分析尚未运行。

## 从这里开始

1. [00 项目总览](项目文档/00_项目总览.md)：题目、研究问题、贡献、设计原则、当前进度（5 分钟读完）
2. [01 分析计划（预注册）](项目文档/01_分析计划_预注册.md)：变量、样本、检验、决策规则。**组内确认后冻结**
3. [02 评估框架](项目文档/02_评估框架.md)：六层评估（测量有效性、检验校准、预测评估、推断质量、稳健性、可复现性）及“合格”检查清单
4. [03 数据审计与处理规则](项目文档/03_数据审计与处理规则.md)：包括新发现的 bomb_site 异常
5. [04 执行计划](项目文档/04_执行计划_两周.md)：P0/P1/P2 优先级、工作包、12 天日程、风险
6. [05 汇报结构与评分对照](项目文档/05_汇报结构与评分对照.md)：幻灯片大纲、核心图、评分自查
7. [06 相关工作与原创性边界](项目文档/06_相关工作与原创性边界.md)：文献、与 TAGNet 的区别、能说什么不能说什么

## 代码

- `analysis/00_feasibility_check.py`：可行性检查。只使用站位边际分布和模拟胜负，**不查看站位与真实胜负的关联**。
- `analysis/00_feasibility_output.json`：上述脚本的输出（种子 7101，1,000 次重复）。

运行方式（需要 pandas、numpy、statsmodels）：

```bash
python3 analysis/00_feasibility_check.py tmp/source-audit-20261129/data/processed/dust2_ct_5snap --reps 1000
```

## 原始材料

- [TAGNet 论文（作者托管版，13 页）](<参考资料/TAGNet-CS2/TAGNet_ToG_final定稿.pdf>)
- [原作者邮件回复](<作者邮件/回复- Inquiry About TAGNet-CS2 Dataset Preparation and Academic Research Use.eml>)
- [课程项目要求](<课程要求/ARIN_7101_Final_Project_Guidance.pdf>)

## 目录

```text
Final Project/
├── README.md
├── 项目文档/          ← 项目文档（00–06）
├── analysis/          ← 代码（目前只有可行性检查）
├── 参考资料/TAGNet-CS2/
├── 作者邮件/
├── 课程要求/
└── tmp/               ← 论文文本、固定版本的源码与数据副本
```
