# LuBaS — BP Debate Argument Mining

基于 LLM 的英国议会制（BP）辩论论证挖掘项目，使用 12 步流水线对辩论逐字稿进行结构化分析。

## 理论基础

基于论文 *Logical Reasoning of Large Language Models*（ICLR Workshop 2026）提出的 12 步论证挖掘流水线，将自然语言文本转换为论证有向无环图（DAG）。

## 当前辩题

**Should we privatize prisons?**

## 项目结构

```
├── argument-mining/          # 论证挖掘核心
│   ├── AMnotes.md            # 工作记录与进度
│   ├── debate_transcript.json # 预处理后的辩论逐字稿
│   ├── role-tagging-prompt.md # 论证角色标注指南
│   ├── OG1_*.json/html       # OG1（支持方一辩）12步分析 + 可视化
│   ├── OO1_*.json/html       # OO1（反对方一辩）12步分析 + 可视化
│   ├── OG2_*.json/html       # OG2（支持方二辩）12步分析 + 可视化
│   ├── argument_graphs.html  # 综合论证图
│   └── argument_interactions.html # 论证交互分析
├── kowledge-base/            # 知识库
│   ├── prompts_AM.md         # 12步流水线 Prompt 套件
│   ├── test_prompts_output.md # Prompt 测试结果
│   ├── 2605.13793v1_p3-6.md  # 核心论文摘要
│   └── *.pdf                 # 参考文献
└── docs/                     # 文档
```

## 开发进度

| 阶段 | 状态 |
|------|------|
| 数据预处理（逐字稿解析） | ✅ 完成 |
| 12步 Prompt 测试与优化 | ✅ 完成 |
| OG1 论证分析 + 可视化 | ✅ 完成 |
| OO1 论证分析 + 可视化 | ✅ 完成 |
| OG2 论证分析 + 可视化 | ✅ 完成 |
| OO2 论证分析 + 可视化 | ❌ 待完成 |
| 跨辩手论证交互分析 | ❌ 待完成 |
| 综合辩论图合并 | ❌ 待完成 |

## 论证角色标注

每条论证链包含四种角色：
- **position** — 辩手持方（总论点）
- **claim** — 核心判断（链条起点）
- **mechanism** — 因果链条中间环节
- **impact** — 最终落脚点（含群体受益/受损分析）

详见 [role-tagging-prompt.md](argument-mining/role-tagging-prompt.md)。
