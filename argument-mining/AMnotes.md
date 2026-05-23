# Argument Mining Pipeline — 工作记录

## 项目概述

基于 *Logical Reasoning of Large Language Models* (ICLR Workshop 2026) 的12步论证挖掘流水线，对BP辩论赛逐字稿进行结构化分析。

- **辩题**: Should we privatize prisons
- **来源**: `辩论逐字稿.md`（obsidian-vaults/LuBP）→ 解析为 `debate_transcript.json`
- **流水线定义**: `prompts_AM.md`（kowledge-base/）

## 已完成工作

### 数据预处理

- 从原始逐字稿提取4位发言者：OG1、OO1、OG2、OO2
- 去除时间戳、[Applause]/[Music]标记、不连贯碎片
- 输出：`debate_transcript.json`

### 已完成12步分析的辩手

| 辩手 | 立场 | JSON | 可视化 | 状态 |
|------|------|------|--------|------|
| OG1 | 支持私有化 | `OG1_argument_mining.json` | `OG1_argument_graph.html` | ✅ 完成 |
| OO1 | 反对私有化 | `OO1_argument_mining.json` | `OO1_argument_graph.html` | ✅ 完成 |
| OG2 | 支持私有化 | `OG2_argument_mining.json` | `OG2_argument_graph.html` | ✅ 完成 |
| OO2 | 反对私有化 | — | — | ❌ 未完成 |

### 各辩手论证结构摘要

**OG1（支持，开场一辩）**
- 主张：监狱应私有化，带来更好囚犯结果
- 核心论证线：合同模型(政府合同+标准+福利检查) → 竞争机制(短期合同) → 效率(企业管理) → 更好服务
- 辅助线：政府节省→预防投入、专科监狱(女性/儿童)、更多监狱→家庭联系→康复
- 隐性假设4个：政府能有效执行合同、市场竞争驱动质量、康复成果可合同化、企业不串通

**OO1（反对，开场一辩）**
- 主张：不应私有化，利润动机必然降低问责和康复质量
- 核心论证线：利润→偷工减料(无形服务) → 问责瓦解 → 康复下降 → 社区危险
- 辅助线：政府对个人和社区的双重责任、竞争=降成本非提质量、按人头付费→鼓励累犯
- 隐性假设4个：企业优先利润而非合同、民主问责优于市场问责、康复=不可量化因素、公众关注→政治压力非市场压力

**OG2（支持，开场二辩）**
- 主张：私有化带来更好服务、竞争问责、更好的劳动力再整合
- 核心论证线：30年私有化成功记录、政府责任≠政府管控、利润→竞争性投标、官僚体系无问责、企业管理优势、雇主连接→就业
- 辅助线：救护车私有化成功案例、美国私人监狱就业数据
- 隐性假设4个：市场竞争充分、救护车≈监狱可类比、合同可有效执行、美国数据=因果关系

## 待办事项

- [ ] 完成 OO2 的12步分析和可视化
- [ ] 跨辩手的论证交互分析（support/attack关系）
- [ ] 合并四人论证图为综合辩论图
- [ ] Step 9 (Rebuttal/Undercut) 的跨方分析

## 文件结构

```
argument-mining/
├── AMnotes.md                      ← 本文件
├── debate_transcript.json          ← 预处理后的逐字稿
├── OG1_argument_mining.json        ← OG1 12步分析
├── OG1_argument_graph.html         ← OG1 可视化
├── OO1_argument_mining.json        ← OO1 12步分析
├── OO1_argument_graph.html         ← OO1 可视化
├── OG2_argument_mining.json        ← OG2 12步分析
└── OG2_argument_graph.html         ← OG2 可视化
```
