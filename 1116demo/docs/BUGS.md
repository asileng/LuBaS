# BUG 记录

> 只记录**实测复现**过的问题；每条都带证据文件与判定方法。
> 状态：`open`（下一版修）/ `fixed` / `wontfix`

---

## BUG-001 · B 线把“程序性/元主张”当成主结论（OO1）

- **状态**：`open` · 计划版本：**vNext**（改 canonical prompt）
- **发现**：2026-11-25，Gaokao 场 8 席分析后人工复核
- **影响面**：单席论证图整体变形；`/b` 的结论、`roles.claims`、判分参考全部偏
- **严重度**：高（图“看起来正常”，但结论不是辩手真正要证的东西）

### 现象

OO1（反方一辩，1074 词）的主结论被识别成：

> “This debate motion is very unbalanced from the outset because the government side bears a very low burden in choosing which reform…”

这是对**动议/举证责任**的程序性评价，不是实质政策主张。结果 10 条边里有 6 条指向它或它下面的“三个 burden”节点：

```
3  → 1     政府不能随意定义改革      → 元结论
6  → 1     反方要证三个 burden        → 元结论
10 → 6     改革自上而下              → burden
23 → 6     不平等                    → burden
28 → 6     现状足够好                → burden
30 → 6     收益不抵损害              → burden
31, 32 → 1
```

四个实质论点（转型成本、不平等、现状、收益不抵损害）全被挂成“burden”的支撑，图的“结论”不是他要证的东西。

### 根因

辩手开场第一段就是 “this is a very unbalanced motion…”，step 4 把**最先出现的框架句**当成了 thesis。
其余 7 席没有这个问题（position 都是实质主张），所以不是普遍性缺陷，而是“发言带程序性开场”时的选择偏好问题。

### 触发条件（2026-11-25 补充）

- 开场是**程序性/元框架**（“this motion is unbalanced / 我们举证责任更低”），
- 而**实质结论被放在结尾**，通常是一句权衡：`even if … it's not enough to outweigh the harms`。
- OO1 就是典型：开头第 1 句是元框架，最后 3 句才是真正的结论。开头并没有缺失。

### 证据

| 文件 | 内容 |
|---|---|
| `docs/cases/oo1-before.json` | 线上现状：11 节点 / 10 边，position=元主张，degraded（step11 失败） |
| `docs/cases/oo1-after-prompt-rule.json` | 加规则后的对照：12 节点 / 9 边，position=实质主张，12/12 步 |

### 线上处置（2026-11-25）

- 线上 OO1 已替换为**强人工监督版**（`docs/cases/oo1-after-prompt-rule.json`）：
  12 节点 / 9 边、12/12 步、`degraded=false`、`analysis_stale=false`。
- 出处写在 `analysis_meta` 里：`supervised=true` + `supervision_note`（说明是人工复核后采用，canonical prompt 仍待 vNext 修）。
- 其余 7 席未动。
- `/am12/2.html` 现在可直接看到这一版。

### 临时绕过（已验证）

在**内存里**给 step 4 / step 10 的 prompt 追加一条规则（不改文件）：

```text
额外要求（覆盖上面的默认倾向）：如果发言里同时存在“对动议/赛制/举证责任/公平性的程序性评价”
和“实质政策主张（政策好不好、该不该采纳）”，main_conclusion 必须选实质政策主张。
程序性评价不能作为主结论，只能作为旁支或攻击。
```

效果（OO1 重跑 48.5s）：

- position → “Even if the reform is beneficial, the benefit is not enough to outweigh the harms… stability should be the most important thing…”
- 12/12 步，无 degraded
- 16 / 28 / 31 / 32 / 33 → 30（结论）；元主张那条线（1、3、6、10）退成旁支

### 修复计划（vNext）

1. 改 **canonical prompt**：`/opt/1116demo/argument-mining-pipeline/argument_mining.py`
   （step4_identify_conclusion / step10_build_graph 的规则里加入上面那段）
2. 规则再补一条：**实质论点必须全部连到主结论**（当前对照版里“不平等 23”仍挂在 19→23，没接到结论）
3. 8 席全部重跑，逐席核对 position 是否为实质主张；更新 `PROMPT_VERSION`
4. 回归用例见 `docs/CASES.md` 的判定清单

### 不想改 prompt 时的兜底

保留“主结论是程序性主张”的检测（关键词：motion / burden / unbalanced / 举证责任），
在 `/review` 标黄提示“主结论可能是元主张，建议重跑”。

---

## BUG-002 · step 11（传递约简）偶发被安全校验拦下

- **状态**：`open`（低优先级）· 计划版本：vNext 顺带
- **现象**：`meta.errors.step11 = "step11 改变了图的可达性"`，`degraded=true`
- **不是崩**：管线已内置确定性回退（`_transitive_reduction`），失败时用图算法结果，可达性不变、无环
- **实测**：OO1 的图 10 条边、确定性约简后仍 10 条（本来无可约简边）→ 失败零影响；CO1 第一次失败、重跑 12/12 → 偶发
- **建议**：既然传递约简是纯图算法，vNext 可直接用确定性结果，LLM 只负责写删除理由（可选），失败点消失、省一次调用
- **判定**：`reachability(reduced) == reachability(edges)` 且 `acyclic(reduced)`，见 `docs/CASES.md`

---

## BUG-003 · step 2 合并过度，把论证链压成单节点（图“浅而宽”）

- **状态**：`open` · 计划版本：**vNext**（改 step2 合并规则）
- **发现**：2026-11-25，OO1 复核（“1074 词却只有 12 节点 / 9 边 / 深度 3”）
- **影响面**：所有席位的图深度；发言越长、链条越多，被压得越狠
- **严重度**：中高（图不算错，但**看不出发言里的推理链**）

### 现象

OO1 的 step 1 抽出 **31 个组件**，step 2 并成 **9 个节点**，最终 12 节点、深度 3。
其中 6 个组件被并成一条：

```
[10,11,12,13,14,15] →
  Reform is top-down → 中国人口/系统复杂 → 所有环节都要改 → 周期很长 →
  时间/钱/人力成本高 → 可行性低
```

另外：[23,24,25,26,27]（不平等链，5 → 1）、[16,17,18,22]（压力链，4 → 1）、
[19,20,21]（试点/全面/首批三个后果，3 → 1）。

并完之后，图里**已经没有中间节点**，只能“很多前提 → 一个结论”。

### 全席对比（同一场）

| 席位 | 组件 | 节点 | 被并掉 | 最大合并 | 深度 | 组件/节点 |
|---|---|---|---|---|---|---|
| OG1 | 28 | 18 | 10 | 4 | 4 | 1.56 |
| **OO1** | **31** | **12** | **19** | **6** | **3** | **2.58** |
| OG2 | 21 | 10 | 11 | 4 | 2 | 2.10 |
| OO2 | 15 | 9 | 6 | 4 | 2 | 1.67 |
| CG1 | 18 | 17 | 1 | 2 | **7** | 1.06 |
| CO1 | 12 | 5 | 7 | 7 | 2 | 2.40 |
| CG2 | 15 | 10 | 5 | 5 | 4 | 1.50 |
| CO2 | 19 | 11 | 8 | 3 | 2 | 1.73 |

CG1 只并掉 1 个组件，深度就到 7；OO1 并掉 19 个，深度只能到 3。**“浅”是合并造成的，不是发言本身。**

### 根因（三层）

**第 1 层：prompt 明确要求合并“推理链”。** `argument_mining.py::step2_merge_components`：

```text
Identify groups of components that should be MERGED because they:
1. Paraphrase one another
2. Elaborate on the same point within the same line of reasoning
3. Form a coherent reasoning chain (e.g., a conditional statement and its implication)
```

第 3 条就是“把条件句和它的推论合成一个”。OO1 的可行性链正好符合，模型当然并。

**第 2 层：模型的 justification 直接承认。** OO1 的 9 组合并里有 8 组是 claim+premise：

- `[10,11,12,13,14,15]`：“These form a single feasibility argument: the top-down premise (10) leads to the sub-claim (11)…”
- `[23,24,25,26,27]`：“Components 24–27 are the supporting premises elaborating the central inequality sub-claim in 23”
- `[16,17,18,22]`：“All four elaborate the same harm-of-student-stress point”
- `[19,20,21]`：“parallel conditional consequences … form a coherent enumerated reasoning chain”

只有 `[1,2]` 接近真正的同义复述。

**第 3 层：代码无条件执行，没有护栏。** `runner.py` step2：

```python
keep = ids[0]                        # 组里最小 id 当代表
by_id[keep]["text"] = merged_text    # 文本换成整段合并结果
for drop in ids[1:]:
    alias[drop] = keep               # 其余 id 变别名
    active_ids.remove(drop)          # 从图上消失
```

- 没有大小上限（6 个也能并）；
- 没有角色校验（claim 和 premise 可以并）；
- 没有“合并后深度”检查；
- `keep = ids[0]` 用的是**最小 id**，不是“最长的/最像结论的”——潜在问题：如果 claim 的 id 比 premise 大，代表节点的 role 会变成 premise（本场没触发，但 code path 存在）。

### 修复方向（vNext）

1. step 2 只合并**同义复述**；有因果/递进关系的组件必须保留为独立节点；
2. 禁止把 `claim` 和它的 `premise` 并到一起（角色不同就不能合并）；
3. 合并组上限（建议 ≤ 2，最多 3）；
4. 质量闸门：`深度 ≥ 3`、`组件/节点 ≤ 2.0`、`最大合并 ≤ 3`，不达标就重跑 step2。

### 已验证的影响

- OO1 的“可行性”链（6 步）、“不平等”链（5 步）在图上都只剩一个节点；
- 结论的入度 5，但没有任何中间层 —— 这就是用户看到的“浅而宽”。
