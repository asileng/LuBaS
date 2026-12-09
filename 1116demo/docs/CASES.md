# 经典案例

> 用于**回归**：改 prompt / 改管线后，拿这些案例核对输出有没有退步。
> 每个案例都保留 `before` / `after` 的完整 JSON，可直接对比节点、边、主结论。

---

## CASE-001 · 主结论选成“程序性主张”（OO1）

- **关联 bug**：`BUG-001`
- **输入**：`docs/transcripts-fix/OO1.txt`（1074 词，反方一辩）
- **任务**：This House would reform the Gaokao system.
- **为什么经典**：图本身“长得像图”（有结论、有前提、有边），但**结论不是辩手要证的东西**。
  这是最容易被漏掉的一类错误——没有报错、没有降级、肉眼看还挺整齐。

### 错误案例（before）

`docs/cases/oo1-before.json` · 11 节点 / 10 边

主结论：

> This debate motion is very unbalanced from the outset because the government side bears a very low burden in choosing which reform…

| 节点 | 类型 | 内容（截断） |
|---|---|---|
| 1 | conclusion | 动议不平衡、政府 burden 低 |
| 3 | premise | 政府不能随意定义改革模型 |
| 6 | premise | 反方要证三个 burden |
| 10 | premise | 改革自上而下、转型成本高 |
| 16 | premise | 学生压力更大 |
| 19 | premise | 试点/全面改革都不公平 |
| 23 | premise | 最大问题是不平等 |
| 28 | premise | 现状足够好 |
| 30 | premise | 收益不抵损害 |
| 31/32 | implicit | 动议不平衡的定义 |

边：

```
3→1  6→1  10→6  16→30  19→23  23→6  28→6  30→6  31→1  32→1
```

**病灶**：6/10 条边都通向“元主张/ burden”，四个实质论点全成了旁支。

### 正确案例（after）

`docs/cases/oo1-after-prompt-rule.json` · 12 节点 / 9 边 · 12/12 步 · 无降级

主结论：

> Even if the reform is beneficial, the benefit is not enough to outweigh the harms, since students will still be more stressed, and therefore stability should be the most important thing for students and stakeholders.

边：

```
3→1  6→1  10→6  16→30  19→23  28→30  31→30  32→30  33→30
```

**结论节点 30** 直接接住 16（压力）、28（现状）、31/32/33（隐性前提）；元主张那条线（1、3、6、10）退成旁支。

**仍未完全干净**：23（不平等）只挂在 19→23，没有接到结论——所以 vNext 还要加一条
“实质论点必须全部连到主结论”。

### 触发条件（什么时候要怀疑）

- 发言开场是“这个动议不平衡 / 我们举证责任更低 / 对方要证什么”，**然后**才讲政策；
- 文本很长（>800 词），但图的边很少（<12 条）；
- conclusion 节点里出现 motion / burden / unbalanced / 公平性 这类词。

### 判定清单（回归时逐条过）

1. `roles.position.text` 是不是**实质政策主张**（政策好不好、该不该采纳）？
2. 每个实质论点（机制/影响）能否沿边走到结论？
3. 结论节点是否唯一，且 `type == "conclusion"`？
4. 有没有“半孤立”节点（只有入边、没有出边，也不接结论）？
5. 边数 / 词数是否合理（本场参考：640–1074 词 → 8–16 条边）？
6. `step11` 失败时，`reachability(reduced) == reachability(edges)` 且 `acyclic(reduced)`？

### 复现命令

```bash
# 在 4agent
cd /opt/1116demo && set -a && . ./.env && set +a
/opt/ielts-coach/.venv/bin/python exp_concl.py     # 带规则的内存实验
/opt/ielts-coach/.venv/bin/python rerun_two.py     # 不带规则重跑 OO1/CO1
```

---

## CASE-002 · 主结论正确、但“传递约简”被校验拦下（OO1 / CO1）

- **关联 bug**：`BUG-002`
- **现象**：`meta.errors.step11 = "step11 改变了图的可达性"`，`degraded=true`
- **正确解读**：这不是图错了，是**保护性回退**。管线先算确定性约简，LLM 版本校验不过就用确定性的。
- **本场实测**：
  - OO1：10 条边，确定性约简后仍 10 条（本来无可约简边）→ 失败零影响；
  - CO1：第一次失败，重跑 12/12 → 偶发。
- **判定**：只要 `reachability(reduced) == reachability(edges)` 且 `acyclic(reduced)`，图就可以用；`degraded` 只是“约简理由不是模型写的”。
- **反面用法**：不要把 `degraded=true` 当成“这个席位的分析废了”。


---

## CASE-003 · “浅而宽”的图 ≠ 浅的发言（OO1）

- **关联 bug**：`BUG-003`
- **输入**：`docs/transcripts-fix/OO1.txt`（1074 词，八个席位里最长）
- **结论**：发言有 4–6 步的推理链；图只有深度 3，是 **step 2 合并过度**造成的

### 发言里实际存在的链（step 1 抽出来了）

| 链 | 组件 | 步数 |
|---|---|---|
| 可行性 | 10 自上而下 → 12 人口/系统复杂 → 13 各环节都要改 → 15 周期长/成本高 → 11 可行性低 | 5–6 |
| 学生压力 | 16 换体系要重学 → 17 现状压力不变 → 18 更糟 → 22 焦虑的学生最怕这个 | 4 |
| 后果分支 | 19 试点不公 / 20 全面改革对下一届不公 / 21 首批像小白鼠 | 3 路并列 |
| 不平等 | 23 富校富人适应快 → 24 有钱请家教 → 25 穷校只认识课本 → 26 被排除 → 27 高考本该最统一 | 5 |

### 图里变成了什么

```
10,11,12,13,14,15 → 节点 10（一个节点）
23,24,25,26,27    → 节点 23（一个节点，而且没有出边）
16,17,18,22       → 节点 16
19,20,21          → 节点 19
```

最终：12 节点 / 9 边 / 深度 3 / 结论入度 5。

### 判定清单（判断“浅而宽”是发言问题还是管线问题）

1. 看 step 1 的组件数 vs step 10 的节点数：**组件/节点 > 2.0** 就要怀疑；
2. 看单次合并的最大组：**> 3** 基本就是把链条并了；
3. 看被并掉的组里是否有 `claim` + 它的 `premise`（有就是错）；
4. 看最大深度：文本有“因为→所以→所以”时，深度应该 ≥ 3；
5. 对照另一席（CG1 只并掉 1 个组件，深度 7）——同一场里的差异说明是合并策略不一致。

### 复现

```bash
# 在 4agent，读取 /b 的 DATA 即可复算
/opt/ielts-coach/.venv/bin/python - <<'PY'
# 见 docs/BUGS.md 的统计口径：components / merges[].ids / nodes / 最长路径
PY
```

---

## CASE-004 · 只加“话语顺序”规则，OO1 的结论和深度一起回来了

- **关联**：`BUG-001` + `BUG-003` + `TASKS.md` N6 / `docs/DISCOURSE-RATIONALE.md`
- **做法**：**不改 canonical 文件**，只在进程内 monkeypatch 两个 prompt：
  - step2：只合并同义复述，禁止链/枚举/claim+premise，单组 ≤ 3；
  - step4：加位置先验（开场程序性话语不作结论；收束段优先）。
- **复跑**：`python -m tools.oo1_discourse_probe --variant {baseline,s1} --out <path>`
- **原始数据**：`docs/cases/oo1-s1-baseline.json`、`docs/cases/oo1-s1-discourse.json`

### 结果（同一段 OO1，同一模型，各跑一次）

| 指标 | 现行 prompt | S1（话语顺序） |
|---|---|---|
| 组件 | 29 | 29 |
| 合并组 / 被并掉 / 最大组 | 9 / 20 / **5** | **0 / 0 / 0** |
| 节点 / 边 | 11 / 9 | 31 / 29 |
| 组件/节点 | **2.64** | **0.94** |
| 深度 / 最长链 | 3 / 3 | **7 / 7** |
| 结论入度 | 4 | 6 |
| position | “This debate motion is very unbalanced…”（第 1 句，meta） | “Students will still be more stressed… therefore stability should be the most important thing”（**96.2% 处**，实质） |
| 12 步 | 12/12 | 12/12 |

### 结构上也对上了

S1 的图里能直接看到他自己报的路线图：

```
roadmap(5) ─┬─ 6 不可行  ← 10 ← 9 / 11 ← 12 ← 13
            ├─ 7 没必要  ← 26 ← 27
            └─ 8 趋势坏  ← 21 ← 22 / 23 / 24 / 25
conclusion(29) ← 16(学生压力) / 20(焦虑) / 5 / 28(权衡句) / 30 / 31
```

27/31 个节点都在通往结论的路径上，只有开场 meta 的 4 个组件（1–4）是孤立的。

### 判定清单（S1 是否真的修好了）

1. position 落在收束段（> 85%）且不含 motion/burden/unbalanced → **96.2%，通过**
2. 组件/节点 ≤ 1.5 → **0.94，通过**
3. 最大合并组 ≤ 3 → **0，通过**
4. 最长链 ≥ 4 → **7，通过**

### 这次没解决的（留给 S2）

1. **roadmap 变成汇合点**：三个 burden 分支都挂在“opposition must prove three burdens”下面，
   再由它一条边连到结论。逻辑上多绕了一层，roadmap 本应是标注而不是枢纽。
2. **开场 meta 成了孤立子图**：1–4 自己连成一小块（1→2、3 攻击 2），没有 `framing` 标记。
3. **31 个节点在手机上不可读**：这是渲染问题（N4 / S2 折叠），不是数据问题；
   不能靠“再合并回去”解决，否则又回到 CASE-003。
4. **结尾连续两句都可能被选**：28（`even if …, not enough to outweigh`）和 29（`therefore stability…`）。
   两句都在收束段、都不是程序性，选 29 可接受；若要更稳，可加“权衡句优先于 therefore 句”。

### 渲染对照（2026-11-25）

- 矩形 + 文字 + CREI 版：`server/static/cases/oo1-s1-rect.html`
  （线上 `https://am.luluya4.xyz:28443/static/cases/oo1-s1-rect.html`）
- 规则：全部矩形、不用颜色/形状区分；`C/R/E/I` + ≤15 字概括；箭头连线；
  结论在顶部；与结论不连通的组件单列「旁支」。
- 标签来源：`docs/cases/oo1-s1-labels.json`（`tools/oo1_labels.py` 生成，可人工改）
- CREI 覆盖（OO1）：`C 12 / R 12 / E 2 / I 5` —— 证据与影响都很少，
  与 CASE-003 的“无 impact”判断一致。
- 生成：`python -m tools.rect_render`

### 原标签（claim/mechanism/impact）的取用口径（2026-11-25）

数据里有两个不同**维度**的标注，不是平级的两套答案：

| 来源 | 什么时候产生 | 取值 | 回答的问题 |
|---|---|---|---|
| `step1_argumentative_components[].role` | 切分时 | `major_claim` / `claim` / `premise` / `other` | 这句**是不是**一个断言 |
| `roles.claims / mechanisms / impacts` | 论证结构定下来之后 | `claim` / `mechanism` / `impact` + `claim_line` | 这个断言**在论证里干什么** |

所以 `step1=premise` + `roles=mechanism/impact` **不是冲突**，是细化：
先判定"它不是结论"，再判定"它是解释机制"或"它是后果"。

OO1（12 节点）里真正的冲突只有 3 个：

| 节点 | step1 | roles | 判断 |
|---|---|---|---|
| `#10 自上而下转型成本高` | premise | claim | 见仁见智：它既是理由，也可拆成独立主张 |
| `#19 试点/全面/渐进均产生不公平` | premise | claim | 同上 |
| `#23 最大问题是不平等` | claim | impact | **roles 错**：这是主张，不是后果 |

**口径（2026-11-25 定）**：`roles` 优先，`roles` 没有值时（隐含前提、结论）才退到 step1。
理由：`roles` 是论证层的语义分类，也是 `claim_line` 的来源，整个系统都以它为准；
渲染层去覆盖它，等于把上游的标注错误藏起来。**错了就改上游**（见 TASKS N9）。

