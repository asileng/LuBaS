# AM 质量计划：让 argument mining 稳定产出 OO1-S1 级结果

> 角色：顾问 / 质量设计。本文只做分析与设计，不改代码、不跑模型、不碰服务器。
> 日期：2026-11-25 · 目标读者：负责落地与验收的主 agent
> 唯一事实源：`docs/cases/*.json` 的 `result.structure` 与 `result.meta` 字段。文中每个数字都可按 §1.4 的脚本复算。
> 输出目标：OO1 这类 1000 词级立论 → **30 节点上下 / 深度 6–8 / 组件÷显式节点 ≤1.2 / 12 步无降级**；且**可重复**，不是一次抽奖。

---

## 0. 一页结论

**三个瓶颈，按可修性与收益排序：**

1. **step2 的合并判据（最大瓶颈，已 A/B 验证）**
   现行三条判据里第 2、3 条直接授权"把主张和它的前提合成一个节点"。OO1 的 29–31 个组件被并成 9 组，单组最大 5–6；`docs/cases/oo1-s1-baseline.json` 的 `step2_merge_components` 里，9 组中 **6 组的成员平均 Jaccard 只有 0.12–0.27**（纯链/枚举），另外 3 组词汇相似（0.50–0.72）但性质各不相同：`[1,2]` 是子串重复、`[26,27]` 是两条并列理由、`[28,29]` 是两个结论候选。
   后果不是"图难看"，而是**图被切成两块**：`oo1-s1-baseline` 的最大弱连通分量只有 6/11 节点（54.5%），真正的结论句 28 有 3 条入边、0 条出边，整个 `{14,17,22,26,28}` 分支的 4 条边都服务于它，却没有一条通向结论；step4 于是只能在"元主张 1"和"死胡同 28"之间选，选了 1。
   把 step2 换成"只并同义复述"后（`oo1-s1-discourse`）：0 组合并、31 节点、29 边、最长链 7、87.1% 节点在同一连通块。

2. **step4 缺少"程序性话语不是结论"的判据（已 A/B 验证，但只解决"根是谁"，不解决"根下面有没有树"）**
   `oo1-s1-baseline` 的 `step4_conclusion_identification.main_conclusion_id=1`，对应文本位置 0.2%（第 1 句）；`oo1-s1-discourse` 是 29，位置 96.2%。
   但只改 step4（`oo1-after-prompt-rule`）时：结论对了，图仍是 12 节点 / 最长链 **2** / 33.3% 显式节点能到结论。**step4 决定"谁当根"，step2 决定"根下面有没有树"，两者不可互相替代。**

3. **step6 是事实上的建图器，却是最没有护栏的一步（推断，需实验）**
   边来源统计：step5 只贡献 7%–24% 的边，**step6 贡献 56%–71%**（OO1-S1：20/29 条边来自一次 step6 调用），step8 的隐式前提贡献剩下的 7%–33%。
   step6 的 prompt 明写 "If attaching would create a cycle, **merge** the components involved"，而 `runner.py` 执行 step6 merge 时同样无角色校验、无上限、`keep=ids[0]`——等于在 step2 之后又开了一条不受约束的合并通道。本次 5 个文件里 step6 `merges=0`，但这是运气，不是设计。

**Batch 1 只做三件已验证的事**：step2 换成 S1 判据 + 四道合并闸门；step4 换成 S1 判据 + 程序性关键词闸门；step11 改为确定性传递约简。然后用 3×OO1 + 1×CO1 验收。**不动 step1/5/6/8**，否则无法归因。

**验收不是"节点数到 30"**，而是六道闸门同时过（§3.1）。这套闸门在现有 5 次运行上完全区分好坏：

| 运行 | 组件÷显式节点 | 最长链 | 最大连通块 | 悬空 | 到结论 | 结论性质 |
|---|---|---|---|---|---|---|
| oo1-before | 3.44 ✗ | 4 ✗ | 100% ✓ | 0% ✓ | 100% ✓ | 程序性 ✗ |
| oo1-s1-baseline | 3.22 ✗ | 3 ✗ | 54.5% ✗ | 9.1% ✓ | 44.4% ✗ | 程序性 ✗ |
| **oo1-s1-discourse** | **1.00 ✓** | **7 ✓** | **87.1% ✓** | **3.2% ✓** | **86.2% ✓** | **实质 ✓** |
| oo1-after-prompt-rule | 3.44 ✗ | 2 ✗ | 50.0% ✗ | 16.7% ✗ | 33.3% ✗ | 实质 ✓ |
| co1-step2-fix | 1.00 ✓ | 3 ✓ | 100% ✓ | 0% ✓ | 100% ✓ | 实质 ✓ |

---

## 1. 口径与数据对账

### 1.1 指标定义（本计划统一口径）

| 指标 | 公式 | 为什么用它 |
|---|---|---|
| `components` | `len(step1_argumentative_components)` | 上游粒度 |
| `explicit_nodes` | `step10.nodes` 中 `explicit=true`（或 `type != "implicit_premise"`） | 排除隐式前提的干扰 |
| `ratio` | `components / explicit_nodes` | 合并强度；比"组件÷总节点"更难被"多加隐式前提"稀释 |
| `longest_chain` | 从 `conclusion` 沿 `to←from` 反向走到叶子的最长边数 + 1 | 论证深度；比 Kahn 最大层级更贴近"结论下面有几层理由" |
| `weak_share` | 最大弱连通分量节点数 ÷ 总节点数 | 图是否被合并切碎 |
| `dangling` | `in_degree>0 ∧ out_degree=0 ∧ id≠conclusion` 的节点占比 | 方向错误 / 死胡同 |
| `reach` | 能（沿边正向）走到 conclusion 的显式节点 ÷ 显式节点 | 论点是否真的接在结论上 |
| `implicit_share` | 结论入边中来自 `implicit_premise` 的比例 | 结论是否靠"编出来的前提"撑住 |

> 注意：`docs/BUGS.md` 的 8 席表里"被并掉"= 组件数 − 总节点数，会把 implicit 节点算进去。
> 正确口径是 `Σlen(merge_ids) − len(merges)`。例：`oo1-after-prompt-rule` 是 31−9=22 个组件被并掉，不是 19。
> 本文所有合计数均用正确口径：`oo1-before` 31−9=22、`oo1-s1-baseline` 29−9=20。

### 1.2 五次运行实测（全部来自 `docs/cases/*.json` 的 `result.structure`）

| 字段 | oo1-before | oo1-s1-baseline | oo1-s1-discourse | oo1-after-prompt-rule | co1-step2-fix |
|---|---|---|---|---|---|
| `step1` 组件数 | 31 | 29 | 29 | 31 | 12 |
| `step2` 组数 / 单组最大 / 实际并掉 | 9 / 6 / **22** | 9 / 5 / **20** | **0 / 0 / 0** | 9 / 6 / **22** | **0 / 0 / 0** |
| `explicit_nodes` | 9 | 9 | 29 | 9 | 12 |
| `step10` 节点 / 边 | 11 / 10 | 11 / 9 | **31 / 29** | 12 / 9 | 15 / 14 |
| `longest_chain` | 4 | 3 | **7** | 2 | 3 |
| `ratio` | 3.44 | 3.22 | **1.00** | 3.44 | 1.00 |
| `weak_share` | 100% | 54.5% | **87.1%** | 50.0% | 100% |
| `dangling` | 0% | 9.1% | **3.2%** | 16.7% | 0% |
| `reach` | 88.9% | 44.4% | **86.2%** | 33.3% | 100% |
| `implicit_share` | 2/4 | 2/4 | 2/6 (33%) | 3/5 (60%) | 3/6 (50%) |
| 结论 id / 词位置 | 1 / 0.2% | 1 / 0.2% | **29 / 96.2%** | 30 / 收束段 | 1 / 0.0% |
| `steps_ok` / `degraded` | 11 / **true** | 12 / false | 12 / false | 12 / false | 12 / false |
| `llm_calls` / 耗时 | 16 / 56.5s | 16 / 57.7s | **32 / 81.9s** | 16 / 48.5s | 15 / 31.3s |

**词位置**用 `docs/transcripts-fix/OO1.txt` 与 `tools/oo1_discourse_probe.py::locate()` 的同一算法（前 12 个归一化词匹配）。`oo1-after-prompt-rule` 的结论是改写文本，原文定位失败，按 `explanation` 判为收束段。

### 1.3 文档对账：不要把不同运行的数字混着引

- `docs/BUGS.md` 说 OO1 "31 组件 → 9 节点 → 12 节点 / 深度 3"，这是 **`oo1-after-prompt-rule`**（31 组件、12 节点、ratio 2.58）的数，不是 canonical 基线。canonical 基线是 `oo1-s1-baseline`：**29 组件 / 11 节点 / 最长链 3**。
- `oo1-before` 的 Kahn 最大层级是 4（路径 `19→23→6→1`），文档里"深度 3"指的是 `oo1-s1-baseline`。本文统一用 `longest_chain`：before=4、s1-baseline=3、s1-discourse=7、after=2、CO1=3。
- 同一段 OO1、同一 `prompt_version=46db922c`、`temperature=0.0`（`runner.py:392`），step1 两次跑出 29 和 31 个组件，且 29 个里有 **23 个文本不同**。**不要指望 temperature=0 带来确定性**；要用闸门兜住方差。
- `docs/BUGS.md` 的 8 席表是第三次运行（OO1 行 = 31 组件 / 12 节点 / 最大组 6 / 深度 3 / ratio 2.58），与上面 4 个 OO1 文件都不同源。引用时标明出处。

### 1.4 复算脚本（只读 JSON，不调用模型）

```bash
cd /home/lulu444/LuBP/1116demo
python3 - docs/cases/oo1-before.json docs/cases/oo1-s1-baseline.json \
  docs/cases/oo1-s1-discourse.json docs/cases/oo1-after-prompt-rule.json \
  docs/cases/co1-step2-fix.json <<'PY'
import json, sys
from collections import defaultdict
from pathlib import Path

def metrics(path):
    res = json.loads(Path(path).read_text())["result"]
    st = res["structure"]
    comps = st["step1_argumentative_components"]
    merges = st["step2_merge_components"]
    g = st["step10_argumentative_graph"]
    nodes, edges = g["nodes"], g["edges"]
    ids = [n["id"] for n in nodes]
    explicit = [n["id"] for n in nodes if n.get("type") != "implicit_premise"]
    outd, ind = defaultdict(set), defaultdict(set)
    for e in edges:
        outd[e["from"]].add(e["to"]); ind[e["to"]].add(e["from"])
    cid = next(n["id"] for n in nodes if n.get("type") == "conclusion")
    # longest chain backwards from conclusion
    best, stack = 0, [(cid, 1)]
    while stack:
        u, d = stack.pop(); best = max(best, d)
        for p in ind[u]: stack.append((p, d + 1))
    # weak components
    par = {i: i for i in ids}
    def find(x):
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    for e in edges: par[find(e["from"])] = find(e["to"])
    sizes = defaultdict(int)
    for i in ids: sizes[find(i)] += 1
    # reach conclusion
    reach, stack = {cid}, [cid]
    while stack:
        u = stack.pop()
        for p in ind[u]:
            if p not in reach: reach.add(p); stack.append(p)
    dang = [i for i in ids if ind[i] and not outd[i] and i != cid]
    return {
        "components": len(comps),
        "merge_groups": len(merges),
        "merge_max": max([len(m.get("merge_ids", [])) for m in merges] or [0]),
        "explicit_nodes": len(explicit),
        "nodes": len(nodes), "edges": len(edges),
        "ratio": round(len(comps) / max(1, len(explicit)), 2),
        "longest_chain": best,
        "weak_share": round(100 * max(sizes.values()) / max(1, len(nodes)), 1),
        "dangling_pct": round(100 * len(dang) / max(1, len(nodes)), 1),
        "reach_pct": round(100 * len(reach & set(explicit)) / max(1, len(explicit)), 1),
        "conclusion": cid,
        "steps_ok": len(res["meta"].get("steps_ok") or []),
        "degraded": res.get("degraded"),
        "llm_calls": res["meta"].get("llm_calls"),
    }

for p in sys.argv[1:]:
    print(p, json.dumps(metrics(p), ensure_ascii=False))
PY
```

实测输出应逐字等于 §1.2 的表（`merge_max` 对 `oo1-s1-baseline` 是 5、`oo1-before`/`after` 是 6）。

---

## 2. 逐步诊断（step1–step12）

### 2.0 总表

| 步骤 | 在 OO1-S1 上贡献了什么 | 在别的席 / 别的运行里破坏了什么 | 判定 |
|---|---|---|---|
| 1 抽组件 | 29 个单元，保住 `9→10→11→12→13` 五步可行链、`21→22..25` 不平等链、`5→6/7/8` 路线图三支 | 两次同输入跑出 29/31 且 23 个文本不同；开场程序句永远被标 `major_claim`（4/4 次）；`1`/`2`、`9`/`11` 互为子串 | ⚠️ 待验证（Batch 2） |
| 2 合并 | **0 组合并**，29 个显式节点全保留 | 3 次有合并的运行共 27 组，单组最大 5–6；其中 6 组平均 Jaccard 0.12–0.27，是纯链/枚举；`oo1-s1-baseline` 把 14/17/22/26 全挂在死胡同 28 下面（4 条边） | ✅ 已验证（Batch 1） |
| 3 改写 | 29/29 组件改写为自包含文本 | 把合并后的 5–6 句拼成一个流畅长句，**掩盖** step2 的信息损失（`oo1-before` 节点 9） | ⛔ 不动（无独立偏差） |
| 4 主结论 | 选中 29，位置 96.2%，6 条入边 | `oo1-s1-baseline`/`oo1-before` 选中 1（位置 0.2%，meta）；`co1` 选 1 但位置 0% 且正确 → 位置不能单独当判据 | ✅ 已验证（Batch 1） |
| 5 BFS 前提 | 7 条边（24%），把 `14/15/17/18/19` 挂到 16 | 只跑 8 个 target 就停；`oo1-s1-baseline`/`co1` 各只产出 1 条边；"每个组件只能用一次"禁止共享前提 | ⚠️ 待验证（Batch 2） |
| 6 未访问挂接 | **20/29 条边（69%）**，一次调用建出 6 层链 | prompt 自带 merge 逃生口；把 `1→2` 方向接反，造出唯一的 sink；无"每个 id 必须落地"的校验 | ⚠️ 待验证（Batch 2，高杠杆） |
| 7 linked/convergent | 13 次调用 / 22 行 | 全仓无消费者；S1 里占 41% 调用量却对图零影响 | ⛔ 不动（Batch 3 只做非阻断） |
| 8 隐式前提 | 2 个，补上"压力→稳定"的 warrant | 只挂主结论，抬高结论入度；`oo1-after` 结论入边 60% 是隐式；S1 的 #30 本应挂在 16→29 这条边上 | ⚠️ 待验证（Batch 3） |
| 9 攻击分类 | 1 条 attack（`3→2`，rebuttal） | 合并会把被攻击节点吃掉：`oo1-s1-baseline` 的 attack 消失（0 条） | ⛔ 不动（本次无独立偏差） |
| 10 建图 | 只做类型归一 + 环检查 | **5/5 运行 raw 边集 == 最终边集，从未加过一条边**；不能指望它加深度；模型可把别的节点也标成 conclusion | ✅ 不改边（Batch 3 只加唯一性闸门） |
| 11 传递约简 | 5/5 确定性删除 0 条边 | `oo1-before` 模型删 1 条边 → 可达性改变 → step11 失败 / degraded | ✅ 已验证（Batch 1） |
| 12 图描述 | 节点/边全量覆盖，供渲染 | 覆盖率用 `len()` 而非 id 集合，重复 id 可蒙混过关 | ⚠️ 待验证（Batch 3） |
| roles（第 13 调用） | 产出 position/claims 等 | S1 上 `impacts=0 / mechanisms=23`，粒度变细后角色退化成"什么都算机制"；失败记 13，`steps_failed` 里看不到 | ⚠️ 观察项 |

### 2.1 step1：粒度对了，但“角色”和“边界”不可信

**贡献。** `oo1-s1-discourse` 的 29 个组件把发言里真实存在的链完整保留下来：`9→10→11→12→13`（可行性 5 步）、`21→22/23/24/25`（不平等）、`26→27`（现状）、`5→6/7/8`（路线图三支）。没有这 29 个单元，step2 再严格也变不出 31 个节点。

**破坏。**

- **开场句永远是 `major_claim`。** `oo1-before`、`oo1-s1-baseline`、`oo1-s1-discourse`、`oo1-after-prompt-rule` 四次运行里，组件 1 的 `role` 都是 `major_claim`。这就是 step4 位置先验的"引力源"：列表里第一个、又被标成唯一 major_claim。
- **子串重复。** `oo1-s1-baseline` 的 `[1,2]` Jaccard 0.70（#2 是 #1 的 because 从句）；`[26,27]` Jaccard 0.72（#27 是 #26 的"因为"展开）。step2 若合并它们是"看起来合理"的错——`[26,27]` 是两条并列支撑，合并会丢一条独立理由。
- **不稳定。** 同输入两次：29 vs 31 个组件，23/29 个文本不同。所以任何"按 id 顺序判断段落"的规则都必须容忍 ±2 个 id 的漂移。
- **角色不可当闸门。** 路线图三项在 `oo1-before` 是 `claim`，在 `oo1-s1-baseline` 是 `other`。同一段话，角色漂移。

**判定：⚠️** 值得改（一条句子只出一个组件、子串去重、程序句不许标 major_claim），但必须单席复跑，因为 step1 的方差是当前唯一无法用闸门完全消除的。

### 2.2 step2：唯一被两次独立实验证明的因果瓶颈

**贡献（改成 S1 后）。** 0 组合并 → 29 个显式节点、31 个总节点、最长链 7、最大连通块 87.1%。

**破坏（现行判据）。**

- 29–31 个组件并成 9 组，**单组 5–6**；`oo1-s1-baseline` 的 `step2_merge_components[*].merge_ids` 为 `[1,2] [3,4] [5,6,7,8] [9,10,11,12,13] [14,15,16,20] [17,18,19,21] [22,23,24,25] [26,27] [28,29]`。
- **词汇证据**：只有 `[1,2]`（0.70）是严格意义上的子串重复；`[10..15]` 平均 Jaccard 0.12、最大 0.34，是纯链；`[5..8]` 0.27 是路线图+条目；`[23..27]` 0.25 是 claim+4 premises；`[26,27]`（0.72）是两条并列理由，`[28,29]`（0.50）是两个结论候选。
- **结构性后果**：`oo1-s1-baseline` 最终图是两个弱连通块 `{1,3,5,9,29,30}` 和 `{14,17,22,26,28}`（6/11=54.5%）。真正的结论句 28 有 3 条入边（14/17/26）、**0 条出边**，22 又挂在 17 下面——4 条边全在这个死胡同分支里。这不是"结论选错"的附带现象，而是 step2 先把结论降级成了支线终点，step4 才"顺理成章"地选了元主张。
- **跨席证据**：同一场 8 席里，CG1 只并 1 个组件（最大组 2），表列深度 7；OO1/CO1 最大组 6/7，表列深度 3/2。**两个独立席位（CG1 的 Kahn 层级、OO1-S1 的 longest_chain）都是 7**，这就是自然对照。
- **CO1 单点实验**：只 monkeypatch step2（`tools/seat_step2_probe.py::STEP2_FIX`），CO1 从 5 节点/深度 1 到 15 节点/深度 3、14 条边、12/12。注意：**本次 `docs/cases/` 只有改后的 `co1-step2-fix.json`，没有 CO1 基线 JSON**，5 节点/深度 1 这个数只能引 `TASKS.md` N9，不能引文件字段。落地时若要写进报告，先补一份基线快照。

**判定：✅ 已验证，直接进 canonical。** 但 prompt 只改一部分不够，`runner.py` 的执行逻辑必须同时加闸门（§4.1）。

### 2.3 step3：没有独立偏差，但它是 step2 损伤的“抛光机”

`oo1-s1-discourse` 29/29 全部改写；`oo1-s1-baseline` 9/9 改写。图指标不依赖改写文本，所以 step3 本身没有可指认的失败。

它的问题是**放大**：`oo1-before` 节点 9 的 `step3_component_rewriting` 把 5 个组件（自上而下、人口复杂、各环节要改、周期长、成本高）的拼接文本改写成一句流畅的"可行性低"，读者再也看不出这里少了 4 步推理。**判断依据是 `step3_component_rewriting[*].original` 的长度**：原文本越长，说明上游合并越狠。

**判定：⛔ 不要动。** 不要试图用 step3 去"恢复"信息，改写只能压缩不能展开。

### 2.4 step4：决定“谁当根”，但不决定“根下面有没有树”

- `oo1-s1-baseline` / `oo1-before`：`main_conclusion_id=1`，文本位置 0.2%，`roles.position.text` 含 "motion / burden / unbalanced"。
- `oo1-s1-discourse`：`main_conclusion_id=29`，96.2%，文本是 "students will still be more stressed … therefore stability should be the most important thing"。
- `oo1-after-prompt-rule`：`main_conclusion_id=30`，实质主张，但图仍是 12 节点 / 最长链 2 / reach 33.3%。**这条对照最重要**：step4 修好后，结论对了，但四个实质论点里只有 16、28 接到 30，19→23 仍是死胡同，1/3/6/10 是另一个连通块。
- `co1-step2-fix`：`main_conclusion_id=1`，位置 0.0%，但结论正确（"examinations remain the most equal way"）。**所以"结论必须在 85% 之后"是错的判据**；正确判据是"程序性话语不能当结论 + 它是被支撑的实质主张"。

**判定：✅ 已验证，直接进 canonical。**

### 2.5 step5：名义上的 BFS，实际只够到第二层

`llm_calls` 与 `step5_premise_relations` 的长度：`oo1-s1-baseline` 2 次调用 / 1 条边；`oo1-s1-discourse` 8 次 / 7 条边；`co1` 2 次 / 1 条边；`after` 2 次 / 1 条边。

S1 的 8 次调用只展开了 `29,16,20,14,15,17,18,19`——**整条不平等链（21–25）、现状链（26–27）、可行性链（9–13）都不是 step5 建的**，是 step6 一次挂上去的。原因在 prompt 和 runner 两处：

- prompt：`Only UNVISITED components may be assigned as premises` + `Each component is expanded AT MOST ONCE`；
- runner：`runner.py:648` 还有 `if candidate in visited: continue`。

两者叠加，任何"一个前提支撑两个结论"的钻石结构都会被砍成树。实测 5 个文件的**出度最大值都是 1**，也就是说现在的"论证图"其实是森林。这不是 OO1 独有，是架构性的。

**判定：⚠️ 待验证（Batch 2）。** 不要和 step2 同一批改，否则无法归因。

### 2.6 step6：真正建图的一步，也是最没有护栏的一步

**贡献。** 边来源（`step6_unvisited_premises.attachments` 与最终边集求交）：

| 运行 | 总边 | step5 | step6 | step8 隐式 |
|---|---|---|---|---|
| oo1-s1-discourse | 29 | 7 (24%) | **20 (69%)** | 2 (7%) |
| oo1-s1-baseline | 9 | 1 (11%) | **6 (67%)** | 2 (22%) |
| co1-step2-fix | 14 | 1 (7%) | **10 (71%)** | 3 (21%) |
| oo1-after-prompt-rule | 9 | 1 (11%) | **5 (56%)** | 3 (33%) |
| oo1-before | 10 | 1 (10%) | **7 (70%)** | 2 (20%) |

S1 的 6 层链 `13→12→11→10→6→5→29` 全部由那一次 step6 调用决定。

**破坏。**

1. **prompt 邀请合并**："If attaching would create a cycle, merge the components involved." 而 `runner.py:695-731` 的 merge 分支：`keep=ids[0]`、无角色校验、无单组上限，且 `ids` 过滤只要求 `in active_ids`——**可以把一个已经进图的节点并进一个未访问节点**，删掉别的边指向的节点。本次 5/5 次 `merges=0`，属于没触发，不是安全。
2. **方向接反**：S1 的 `attachments` 第一条是 `{component_id:1, target_id:2}`（"动议不平衡因为政府负担低" → "政府负担低"）。正确方向应是 `2→1`。结果节点 2 出度 0、入度 2，成为全图唯一的 sink（`dangling=1`），1–4 四个开场组件成了不接结论的小岛（`weak_share=87.1%` 就是这么来的）。
3. **没有"每个未访问 id 必须落地"的约束**：S1 `unvisited_ids` 21 个，attachments 20 条，缺的那条正是被当成 target 的 2。

**判定：⚠️ 待验证（Batch 2，最高杠杆）。** 改法见 §4.6；Batch 1 先用闸门把它的坏结果标出来，不动它。

### 2.7 step7：占 41% 调用量，对图零影响

- S1：`llm_calls=32`。固定 19 次（step1/2/3/4、step5×8、step6、step8、step9×1、step10、step11、step12、roles）+ step7 13 次 = 32；而 S1 边的 distinct target 正好 13 个。
- `oo1-s1-baseline`：16 = 12 + 4（distinct target 4）；CO1：15 = 12 + 3；after：16 = 12 + 4。
- 全仓 grep：`step7_linked_convergent` 只出现在 `runner.py`（写入）、`schema.py`（空结构）、`docs/AM12.md`（示例）。**没有任何渲染/评分/报告消费者。**

**判定：⛔ 不要用它修图，也不要为了"少一步"删掉它**（12 步契约在）。Batch 3 只做一件事：step7 失败不计入 `degraded`。顺带说明：如果 8 席都要跑，S1 级结果单席 32 次调用里有 13 次是空的，这是实打实的成本。

### 2.8 step8：隐式前提挂错了层级

`oo1-s1-discourse` 的 2 个隐式前提都直接挂 29。其中 #30 "If students will be more stressed …, then stability should be …" 实际上是 **16→29 这条边的 warrant**，不是 29 的独立前提。挂在 29 上会让"16 + warrant"这对 linked 前提看起来像两个 convergent 前提——而 step7 正是负责区分 linked/convergent 的（且没人消费）。

`oo1-after-prompt-rule` 的比例更值得警惕：结论 30 的 5 条入边里 3 条是隐式（60%）。**结论主要靠"编出来的前提"支撑**，是质量风险。

**判定：⚠️ 待验证（Batch 3）。** 加 `bridges_from / bridges_to`，并把隐式占比 ≤50% 作为闸门。

### 2.9 step9：没有独立偏差，但它是合并的“金丝雀”

S1 有 1 条 attack（3→2，rebuttal）；`oo1-s1-baseline`、`after`、`co1`、`before` 都是 0。差异不是 step9 造成的：S1 里被攻击的节点 2 在 baseline 被并进了 1，attack 自然消失。

**判定：⛔ 不动。** 但建议把"原文有明显反驳标记（but / however / they claim…）而 `step9_rebuttal_undercut` 为空"记为软告警——它是 step2 过度合并的早期信号（本次只有 n=1 的轶事证据，别当硬闸门）。

### 2.10 step10：5/5 从没加过一条边，不要指望它加深度

逐条对比 `raw_steps["step10"]` 的边集与最终 `step10_argumentative_graph.edges`：5 个文件完全相同（S1 29 条、baseline 9 条、co1 14 条、after 9 条、before 10 条），节点数也相同。runner 会把已知边补回来，所以模型即使想删也删不掉；它也从没加过。

它真正做的只有：节点类型归一、环检查。风险是类型归一：`runner.py:944` 接受模型给的任意 `type`，所以模型可以把第二个节点也标成 `conclusion`（本次 5/5 都只有 1 个，但无闸门）。

**判定：✅ 边不要动（直接透传已知边更好）；Batch 3 加"结论唯一且 == main_id"闸门。**

### 2.11 step11：5/5 零收益，1/5 制造降级

- 确定性 `_transitive_reduction` 在 5 个文件里删除数都是 **0**（图本身是森林，没有可约简的直边）。
- `oo1-before`：模型 `reduced_edges` 9 条（删了 1 条），`removed_edges` 1 条，可达性校验失败 → `steps_failed=[11]`、`degraded=true`；最终回退到 10 条。
- 这是唯一一个"收益为零、风险非零"的步骤。

**判定：✅ 已验证，Batch 1 直接改成确定性主路径**（N2）。不要再放松可达性校验去"让它过"——那次校验抓到的是一次真的错误约简。

### 2.12 step12：结构上无害，覆盖率校验写错了

5/5 节点与边全覆盖（S1 31/29、baseline 11/9、co1 15/14、after 12/9、before 11/10）。它只产出 label/color，不改变图。

但 `runner.py:1090` 的判据是 `len(normalized_nodes) < len(reduced_graph["nodes"])`——**按数量比，不按 id 集合比**。模型输出 `[1,1,2]` 也能"覆盖" 3 个节点。低危，但属于"硬闸门写软了"。

**判定：⚠️ Batch 3 改成集合相等 + 颜色由类型决定。**

### 2.13 roles（第 13 次调用）：粒度变细的代价在这里显形

| 运行 | claims | mechanisms | impacts |
|---|---|---|---|
| oo1-s1-baseline | 2 | 3 | 5 |
| oo1-s1-discourse | 6 | **23** | **0** |
| co1-step2-fix | 3 | 6 | 2 |

S1 把 29 个节点里的 23 个标成 mechanism、0 个 impact。图结构变好，但下游"论点/机制/影响"的角色统计退化了。这说明**节点级角色标注不适合 30 节点粒度**，应改到"分支/泳道"级（N4 的泳道已经是这个方向）。

另外：`runner.py:1194` 用 `run.fail(13, "roles", exc)`，而 `result()` 只保留 1–12 的失败号（`runner.py:403-408`）→ **roles 失败时会出现 `steps_failed=[]` 但 `degraded=true`**。验收必须同时看两个字段，不能只看 `steps_ok==12`。

**判定：⚠️ 观察项，不进 Batch 1。**

---

## 3. 什么叫「OO1-S1 级」

### 3.1 六道闸门（全部可由 §1.4 脚本算出）

| 闸门 | 阈值 | OO1-S1 | 反例（为什么需要它） |
|---|---|---|---|
| Q1 合并强度 | `components / explicit_nodes ≤ 1.2` | 1.00 | baseline 3.22、after 3.44 |
| Q2 深度 | `longest_chain ≥ 5`（≥800 词）；否则 ≥3 | 7 | after 只有 2，比 baseline 还浅 |
| Q3 连通 | `weak_share ≥ 85%` | 87.1% | baseline 54.5%、after 50% |
| Q4 悬空 | `dangling ≤ 10%` | 3.2% | after 16.7%（1 和 23 都是 sink） |
| Q5 接结论 | `reach ≥ 85%` | 86.2% | baseline 44.4%、after 33.3% |
| Q6 结论性质 | 非程序性 且 入度 ≥2 | 实质、入度 6 | before 100% 连通但结论是 meta |

六道闸门在 5 次运行上的判定：S1 与 CO1 全过；before/s1-baseline/after 各挂 3 道以上。

**为什么不是"节点数 ≈30"。** CO1 只有 239 词、12 个组件，`co1-step2-fix` 15 节点/深度 3 已经是合格结果；硬凑 30 会把它过度切碎。节点数是结果，不是目标。**唯一可以用节点数的地方是"同一席三次运行的波动 ≤15%"**。

### 3.2 2×2 归因：step2 与 step4 各管一半

|  | step4 旧（无位置先验） | step4 新（S1 判据） |
|---|---|---|
| **step2 旧** | `oo1-before` / `oo1-s1-baseline`：根错 + 浅（ratio 3.2–3.44，链 3–4） | `oo1-after-prompt-rule`：**根对 + 仍浅**（ratio 3.44，链 2，reach 33%） |
| **step2 新** | **缺这一格（建议补实验 E1）** | `oo1-s1-discourse`：根对 + 深（ratio 1.0，链 7，reach 86%） |

结论：**step4 是"根对不对"的开关，step2 是"有没有树"的开关**。缺的那一格只能用一次 OO1（约 80s）补上；它决定"只改 step2 能否连根一起修好"，也决定 Batch 1 要不要保留 step4 的改动（我判断要保留：S1 里节点 1 仍被 step1 标成 major_claim，旧 step4 很可能还会选它）。

### 3.3 两个反例校准了阈值

- **CO1 的结论在 0.0% 位置且正确** → 不能把"结论必须在 85% 之后"写成硬规则；位置只能作为"程序性候选"的否决条件。
- **CG1 的 ratio 1.56 但深度 7**（`docs/BUGS.md` 8 席表）→ Q1 单用会误杀好图。所以 Q1 的正确用法是：`ratio > 1.2` 只告警；只有 `ratio > 1.2` **且**（`longest_chain < 4` 或 `weak_share < 85%`）才丢弃全部合并、重跑 5–12。CG1 两条都不满足 → 不重跑。

---

## 4. 逐步改造

> 标注规则：**✅ 已验证** = 有 A/B 数据，可直接进 canonical；**⚠️ 待验证** = 有方向性证据但需单席复跑；**⛔ 不要动** = 本次未发现偏差，或改动风险大于收益。
> Prompt 里的 JSON 示例花括号按 f-string 规则写成 `{{ }}`，与现行 `argument_mining.py` 一致；`{components_json}` 等是唯一占位符。

### 4.1 step2（✅ 已验证，Batch 1）

**现问题。** 三条判据中第 2 条（"elaborate on the same point"）和第 3 条（"form a coherent reasoning chain"）把"链"和"同一论点"直接定义成可合并对象。

**改法。** 用下面这段**整段替换** `step2_merge_components` 的返回文本。它与 `tools/oo1_discourse_probe.py::STEP2_S1` 逐字一致（OO1 已验证：0 组合并、31 节点、链 7），可以直接搬。

```text
You are an argument mining expert. Merge components ONLY when two components state the SAME proposition twice.

MERGE only if BOTH hold:
1. They are paraphrases of one another at the same level of granularity (same claim restated in different words), AND
2. Merging them removes no inferential step: following the merged text, a reader could not have drawn any additional conclusion that the separate components would not have supported.

DO NOT merge because components:
- elaborate, support, or explain one another;
- form a chain (A because B, B because C);
- are adjacent in the speech;
- belong to one "argument" or one "line of reasoning".

NEVER merge:
- a claim / major_claim with a premise that supports or elaborates it;
- components from different discourse segments. Judge segments by id order plus cues such as
  "first / second / third", "there are N burdens", "let me explain", "now", "in conclusion", "finally";
- components that enumerate the structure of the speech ("there are three burdens ...") with the items they enumerate;
- more than 3 components in one group.

A chain left unmerged is NOT a loss: the graph step will connect the components with edges. A chain merged into one node is irreversible information loss.

For each merge group, output:
- The IDs of components to merge
- The merged text (concise, preserving all logical content)
- A brief justification naming the restated proposition

If no true paraphrase exists, output an empty list.

Components:
"""
{components_json}
"""

Output format (JSON array):
[
  {{"merge_ids": [1, 3], "merged_text": "...", "justification": "..."}},
  ...
]
```

**⚠️ Batch 2 才试的追加项**（现在不要加，加了就无法归因）：
- 输出 `same_proposition`（要求模型写出两条组件共同陈述的那一个命题，便于人工复核）；
- "When in doubt, do not merge."（低风险，但会改变输出分布）。

**硬闸门（`runner.py` step2 merge 循环，落在 496–527 行）。** 全部**只做拒绝**，不做授权；拒绝时"保持不合并"，**不要 `run.fail(2)`**（未合并不是失败，记 `meta.gates.step2_rejected`）。

| 闸门 | 规则 | 数据依据 |
|---|---|---|
| G1 单组上限 | `len(ids) > 3` → 整组拒绝 | OO1 5–6、CO1 7 → 全部拒绝 |
| G2 角色闸门 | 组内同时出现 `claim`/`major_claim` 与 `premise` → 整组拒绝（**无例外**） | `[10..15]`、`[16..18,22]`、`[23..27]` 都是 claim+premise |
| G3 复述证据 | 2 元组 `max Jaccard < 0.45`；3 元组 `max Jaccard < 0.60` → 整组拒绝 | 2 元组好的 0.50–0.72；3 元组坏的 `[3,4,5]`=0.46、`[19,20,21]`=0.54 |
| G4 代表节点 | 代表 = 组内 role 为 claim/major_claim 的那一个；否则取最长文本。**禁止 `ids[0]`** | `[17,18,19,21]` 的 `ids[0]=17` 是 premise，21 才是 claim；`[10..15]` 的 claim 是 11 |

> G3 为什么按组大小分档：3 元组若真是"同一命题说三遍"极罕见，`[3,4,5]`（0.46）和 `[19,20,21]`（0.54）都是链/并列，只是词汇沾边；2 元组门槛低一些，才不会误拒真复述。

> **不要**给 G2 开"Jaccard ≥0.6 就允许跨角色合并"的口子。`[26,27]` 的 Jaccard 是 0.72，但它是两条并列理由（#27 不是 #26 的同义改写，而是另一条"最不坏"的支撑），合并会丢一条独立理由。词汇相似度不能证明"同一命题"。

**闸门回放（用真实模型输出、零 LLM 调用）。** 把上面 4 条规则套到三个文件已产出的 9 个合并组上：

| 文件 | 接受 | 拒绝 | 若按此执行后的显式节点 |
|---|---|---|---|
| `oo1-before` | 0 | 9（G1×4、G2×6、G3×2，有重叠） | **31**（原 9） |
| `oo1-s1-baseline` | 2（`[26,27]` 0.72、`[28,29]` 0.50） | 7 | **27**（原 9） |
| `oo1-after-prompt-rule` | 0 | 9 | **31**（原 9） |

也就是说：**即使模型仍然提出和现在一样的坏合并组，这四道闸门也能把节点数从 9 拉回 27–31**，不依赖模型"听话"。
但闸门只保证"节点不被并掉"；这些节点能不能连成 29 条边、能不能到深度 7，仍取决于 step5/step6（尤其 step6 要一次挂 31 个节点）。**Batch 1 的验收必须同时看 Q2/Q3/Q5，不能只看节点数。**

> **残留（已知、可接受）**：`[26,27]`（同角色、0.72）会被接受，代价是两条并列理由并成一条；它不影响 Q1/Q2。想更严可以把 2 元组门槛提到 0.75，但会开始误拒真复述（`[28,29]`=0.50）。这是 Batch 2 的调参项，不要在 Batch 1 动。

> G2 会拒掉 `[1,2]`（step1 把 #1 标成 `major_claim`），这在 Batch 1 是**刻意保留的代价**：多一个重复节点，好过丢掉一步推理；反向边 `1→2` 造成的 1 个 dangling 仍在 Q4 的 10% 以内，等 Batch 2 的 step1 子串去重 + step6 方向闸门一起消掉。

**重跑策略（控成本）。** 默认拒绝即不合并，不重跑。只有检测到"≥2 对 Jaccard ≥0.8 的组件却没被合并"时才重跑一次 step2；仍不合并就放行（宁可多节点，不可丢链）。

**验收。**
- 局部：`merge_groups=0` 或每组 ≤3、跨角色组 0、代表节点正确；
- 端到端：OO1 三次运行 `nodes ∈ [26,34]`、`ratio ≤1.2`、`longest_chain ≥6`。

### 4.2 step4（✅ 已验证，Batch 1）

**现问题。** 只问"哪个是被最终支持的中央主张"，没有任何"程序性/元话语"的排除项；而 step1 把开场句标成唯一 `major_claim`，位置和角色两个先验都指向错误答案。

**改法。** 整段替换为 `tools/oo1_discourse_probe.py::STEP4_S1`（逐字）：

```text
You are an argument mining expert. Identify the MAIN CONCLUSION of the argument — the central claim that other components ultimately support or attack.

Consider DISCOURSE POSITION, not only propositional content:
- Debaters often open with framing: "this motion is unbalanced", "our burden is lower", "let me define the motion".
  These are procedural/meta remarks. They are NOT the main conclusion unless the whole speech argues about procedure.
- A substantive conclusion is typically stated near the END, often as a weighing:
  "even if X is beneficial, it is not enough to outweigh Y", "therefore we are proud to propose/oppose", "so stability matters most".
- A component that merely announces the structure of the speech ("there are three burdens ...") is a roadmap, not a conclusion.
- When a candidate sits at the start AND is procedural, and another candidate sits at the end AND weighs harms against benefits,
  choose the END one.

Then still check:
- Which component represents the ultimate point the arguer is trying to establish?
- Which components serve as reasons FOR or AGAINST another component?

Components:
"""
{components_json}
"""

Output format (JSON):
{{
  "main_conclusion_id": 5,
  "explanation": "..."
}}
```

**硬闸门（`runner.py` 585–603 行，模型返回之后）。** 不信任模型自报，**由 runner 从选中的文本算**：

1. `procedural_re = motion|burden|unbalanced|framing|fiat.*defin|举证`；
2. 位置 `pos = 该组件 id 在 step1 列表中的序号 / N`；
3. 若 `selected` 命中 procedural **且** `pos < 0.15` **且** 存在另一个候选（`id > 0.75N`、未命中 procedural）→ 拒绝，带"候选集合"重跑一次 step4；
4. 仍失败 → 确定性回退，按顺序取：
   a. 唯一一个非程序性的 `major_claim`；
   b. 否则文本含 `therefore|thus|outweigh|not enough|stability` 的最后一个非程序性 claim；
   c. 否则最后一个非程序性 claim。
   这条回退在 OO1 上会选中 29/30（"therefore stability…"），在 CO1 上会选中 1（major_claim 非程序性）——两个案例都对，且不调用模型。
5. 回退时必须 `fallback=true`，但**不要**把它当 `degraded`（结论可用 ≠ 管线坏了）；写 `meta.gates.conclusion_fallback`。

**验收。**
- OO1：`roles.position.text` 不含程序性词，且词位置 ≥85%；
- CO1：位置可以是 0%，但必须是实质主张（回归保护，防止闸门把 CO1 判错）；
- 8 席：逐席人工看 `roles.position.text`（N1 的验收条件）。

### 4.3 step11（✅ 已验证，Batch 1）

**现问题。** 纯图算法交给模型自由发挥；5/5 零删除，1/5 失败并制造 `degraded`。

**改法（N2）。**

1. 先算 `_transitive_reduction(nodes, edges)`，**它的结果就是最终 `reduced_edges`**；
2. LLM 调用改为可选：只让它为 `removed_edges` 写 `reason`，**输出里不接受任何边集**；
3. 若保留 LLM 调用，校验仍是 `is_acyclic` + 可达性签名相等；失败只影响 `reason` 字段，不影响图、不置 `degraded`。

**验收。** 8 席 `steps_failed` 为空；`reachability(reduced) == reachability(edges)`；`removed_edges` 与确定性结果逐条一致。

### 4.4 step1（⚠️ 待验证，Batch 2）

**现问题。** 一句话被拆成"父句 + 从句"（`[1,2]`、`[9,11]`、`[26,27]`）；开场程序句被标 `major_claim`；id 顺序不稳定。

**改法。** 在 `Guidelines:` 之后追加（不要动已有条目）：

```text
Granularity and order (mandatory):
- Keep components in the order they are spoken. ID 1 must be the first argumentative thing said; never reorder by importance.
- One component = one proposition. If component B's text is contained in component A's text, do not output B.
- Each inferential step gets its own component. If the speaker says "A because B, so C", output A, B and C as three components.
- Do not output discourse markers, list headers, or bare labels ("first", "second", "there are three burdens",
  "why reform is not feasible") as components; fold them into the sentence that carries the content.
- Do not label procedural or framing remarks ("this motion is unbalanced", "our burden is lower",
  "let me define the motion") as "major_claim". Use "other" for them.
- "major_claim" is reserved for the substantive policy claim the speaker wants the audience to accept.
  If the speech only frames the debate procedurally, output no major_claim.
```

**硬闸门（step1 之后，确定性）。** 归一化后若 B 是 A 的连续子串且 `len(B) ≥ 8` tokens → 丢弃 B、保留 A（保留更长文本，信息不丢）。只在 `A.role != "claim"` 或 `B.role != "claim"` 时执行，避免误删两条并列 claim。

**验收。** OO1 三次运行：组件数 27–31；子串对 0；程序句 `major_claim` 0 个；`co1` 组件数不下降（12→≥12）。

### 4.5 step5（⚠️ 待验证，Batch 2）

**现问题。** "每个组件只能当一次前提" + runner 的 visited 过滤 → 森林；S1 只产出 7 条边、8 个 target 就停。

**改法。** 替换 rules 段：

```text
Rules:
- A component gives a DIRECT reason if one inference step connects it to the target. If you would need an
  unstated intermediate claim, it is not direct.
- Direction test: the listed component must be a reason FOR the target. If the target is the reason for the
  component, do not list it.
- List ALL direct reasons, not just the strongest. Constructive speeches typically have 2-6 direct premises per claim.
- A component may be a direct premise of more than one target. Do not omit it because it was used elsewhere;
  only never list the target itself.
- Do not list a component that merely restates the target.
```

并把 runner 的 `if candidate in visited: continue` 改成"每个 target 只展开一次"（`expanded: set[int]`），允许同一前提进入多个 target。

**硬闸门。** 每个 target 的 supports+attacks ≤8（防爆炸）；加边仍走 `_add_edge_safe`（环保护不变）；记录新增的出度 ≥2 的节点，若 >20% 则告警（说明图从森林变 DAG，需人工看）。

**验收。** OO1：`step5` 边数从 7 升到 ≥12，`longest_chain` 不下降；CO1：节点数不变、`reach=100%`；无环；运行时间增幅 ≤15%。

### 4.6 step6（⚠️ 待验证，Batch 2，最高杠杆）

**现问题。** 一次调用决定 56%–71% 的边；prompt 邀请 merge；无"每个 id 必须落地"；方向可接反。

**改法。** 整段替换 `step6_attach_unvisited` 的返回文本：

```text
You are an argument mining expert. Every component below is currently disconnected. Place each one at its
immediate logical home.

For each unvisited component, choose exactly one action:
1. "attach": name the single component it DIRECTLY supports (its immediate conclusion). The target may be
   another unvisited component, not only a component already in the graph - build chains among the unvisited
   components when the speech builds them.
2. "side_branch": only if the component is procedural/framing or a self-contained aside that supports nothing
   in this speech. Give a one-line justification.

Rules:
- Exactly one outgoing edge per component. The graph must stay acyclic (premise -> conclusion).
- Direction test: the unvisited component must be a reason FOR the target. If the target is the reason for the
  unvisited component, reverse the direction or choose another target.
- NEVER merge components here. Paraphrase merging belongs to step 2. If two components look identical,
  attach each to its own target; a duplicate node costs less than a lost inference step.
- Do not attach a component to the main conclusion just because it is the main conclusion. Use the nearest
  claim it actually supports.
- Do not leave a substantive component unattached.

Current graph edges:
"""
{edges_json}
"""

Unvisited components:
"""
{unvisited_json}
"""

All components:
"""
{components_json}
"""

Output format (JSON):
{{
  "attachments": [
    {{"component_id": 7, "target_id": 3, "relation": "support", "reason": "..."}}
  ],
  "leftover_ids": [1, 2, 3, 4],
  "merges": []
}}
```

`leftover_ids` = 你标成 `side_branch` 的那些 id（其余每个 id 必须出现在 `attachments` 里且恰好一次）。

**runner 侧（必须同时改，`runner.py:695-731`）。**

1. **忽略 `merges`**（永远不执行 step6 merge）；`leftover_ids` 只记录，不进图；
2. 每个 `unvisited_id` 必须恰好出现在 `attachments` 或 `leftover_ids` 之一，否则重跑一次，把缺失 id 明确列进 prompt；
3. `leftover_ids` 若不是程序性/旁支（用 step4 的 procedural_re 判）→ 不允许，退回重跑；
4. 加边后检查"新 sink"：若某节点 `in>0 & out=0 & id≠conclusion`，且不在 `leftover_ids` → 重跑该节点一次（最多 3 个节点/次）。

**硬闸门。** G15（每个 id 恰好落地一次）、G8（新 sink 数 ≤ 1 且必须已在 `leftover_ids` 里）、无环。

**验收。** OO1 三次：`step6.merges == []`；`unvisited` 覆盖率 100%；`dangling ≤10%`；`longest_chain ≥6`；`weak_share ≥85%`。CO1：节点 15、边 ≥14、reach 100%。

### 4.7 step8（⚠️ 待验证，Batch 3）

**现问题。** 所有隐式前提只挂主结论，抬高入度、错挂层级；after 的隐式占比 60%。

**改法。** 在 output format 前追加：

```text
For each implicit premise also output:
- "bridges_from": the explicit component id(s) whose combination needs this assumption
- "bridges_to": the component id the assumption is used to reach
Attach the assumption at "bridges_to", not automatically at the main conclusion. If the assumption licenses
the step from one premise to the main conclusion, bridges_from is that premise and bridges_to is the main
conclusion. Never output more than 3 implicit premises. Never restate an explicit component.
```

**硬闸门。** 隐式节点 ≤3；`implicit_share ≤50%`（否则丢弃多出的、保留 id 最小的 2 个）；`bridges_to` 必须在图里。

**验收。** OO1：隐式 2–3 个，结论入边里隐式 ≤50%，`bridges_to` 至少一个不是主结论（证明它真的分层了）。CO1 不退化。

### 4.8 step10（✅ 边透传 / ⚠️ 类型闸门，Batch 3）

**现问题。** 边从没变过（5/5），但模型可以改类型，可能出现两个 conclusion。

**改法。**

- prompt 追加：

```text
Additional rules:
- Exactly one node may have type "conclusion": the node whose id equals the given main conclusion id.
- Do not add nodes. Do not rewrite node text beyond making it self-contained.
- Keep every given edge; do not add edges and do not drop edges.
```

- runner：**忽略 `model_edges`，直接用 `known_edges`**（既然 5/5 都没变，透传零损失，还省掉一次潜在污染）；
- 类型闸门：把 `main_id` 强制设为唯一 `conclusion`，其他节点若模型给 `conclusion` → 降级为 `premise`。

**验收。** 8 席：`type=="conclusion"` 的节点恰好 1 个且 == `main_id`；边集与 step5/6/8 的并集逐条相等。

### 4.9 step12（⚠️ 待验证，Batch 3）

**现问题。** 覆盖率按数量不按集合；颜色由模型选。

**改法。** prompt 追加：

```text
- Output exactly one diagram node for every node id in the graph. No duplicates, no omissions.
- "color" is determined by node type: conclusion = blue, implicit_premise = gray, everything else = black.
```

runner：`{n.id} == set(graph node ids)` 才算过；颜色直接由类型赋值，忽略模型值。

**验收。** 8 席 `step12` 通过；渲染节点数 == 图节点数；颜色只由类型决定。

### 4.10 step3 / step7 / step9（⛔ 不要动）

- **step3**：本次未发现独立偏差；改写是渲染/下游必需的。唯一可做的是把"原文本长度 > 60 词"的改写行标成 `merge_laundered=true` 供复核——**只是观测，不改行为**。
- **step7**：零消费者；不要用它修图、不要为省调用删掉（12 步契约）。Batch 3 只把它从 `degraded` 判定里摘出去。
- **step9**：本次未发现独立偏差；不要为了让 attack 变多去改判据（会把 support 误判成 attack）。

---

## 5. 硬闸门总表

> **阻断型**会改变输出；**观测型**只写 `meta.quality`，不改结果。所有阻断型闸门失败时**都不得 `run.fail(step)`**——闸门是质量策略，不是步骤失败；`degraded` 只留给"结构缺失/不可用"。

| ID | 类型 | 位置 | 规则 | 阈值 | 触发动作 | 依据 |
|---|---|---|---|---|---|---|
| G1 | 阻断 | step2 | 单组合并大小 | ≤3 | 整组拒绝，保持不合并 | OO1 5–6 / CO1 7 |
| G2 | 阻断 | step2 | 组内角色一致 | 无 claim+premise 混组 | 整组拒绝 | before/after 9/9；s1-baseline 7/9 |
| G3 | 阻断 | step2 | 复述的词汇证据 | 2 元组 Jaccard ≥0.45；3 元组 ≥0.60 | 整组拒绝 | 好 0.50–0.72 vs 坏 ≤0.54 |
| G4 | 阻断 | step2 | 代表节点 | claim 优先，否则最长 | 改写 `keep` | s1-baseline 有 3 组把 claim 降成 premise（`[9..13]`、`[14,15,16,20]`、`[17,18,19,21]`） |
| G5 | 阻断 | 全局 | 合并强度 | `comps/explicit >1.2` 且（chain<4 或 weak<85%） | 丢弃全部模型合并，重跑 5–12 | S1=1.00 vs baseline 3.22 |
| G6 | 观测 | 全局 | 深度 | `longest_chain ≥5`（≥800 词） | 记录；Batch 2 修 step6 | after=2 |
| G7 | 观测 | 全局 | 连通 | `weak_share ≥85%` | 记录；Batch 2 修 step6 | baseline 54.5% |
| G8 | 阻断 | step6 | 新 sink | 非结论节点不得 `in>0 & out=0`（除 leftover） | 该节点重跑一次，≤3 个 | S1 节点 2 |
| G9 | 观测 | 全局 | 接结论 | `reach ≥85%` | 记录；Batch 2 修 step6 | baseline 44% |
| G10 | 阻断 | step10 | 结论唯一 | 恰好 1 个 `conclusion` 且 == `main_id` | 强制重标 | 模型可改类型 |
| G11 | 阻断 | step4 | 程序性结论 | 关键词 + 位置 <15% → 拒绝 | 带候选重跑 1 次；再失败走确定性回退 | OO1 位置 0.2% |
| G12 | 阻断 | step8 | 隐式占比 | `implicit_share ≤50%` | 丢弃多余隐式（保留前 2） | after 60% |
| G13 | 阻断 | step11 | 可达性/无环 | 签名相等 + acyclic | 回退确定性结果 | before 失败 |
| G14 | 阻断 | step12 | 覆盖率 | id 集合相等 | 回退 `_deterministic_diagram` | 现按数量比 |
| G15 | 阻断 | step6 | 每个 id 落地 | 恰好一次（attach ∪ leftover） | 重跑 1 次并列出缺失 id | S1 缺 1 个 |
| G16 | 观测 | step9 | 攻击金丝雀 | 原文有反驳标记但 attacks=0 | 软告警 | attack 被合并吃掉 |
| G17 | 验收 | 跨运行 | 稳定性 | 3 次节点波动 ≤15%，深度波动 ≤1 | 判 Batch 失败 | 未测 |

**运行时修复优先级：确定性修复 > 重跑一次 > 放行并记录。** 单席一次运行 80s/32 次调用，不要为了一个闸门反复重跑整条管线；最多每步重跑 1 次（step2、step4、step6 各 1 次）。

---

## 6. 三色清单

### ✅ 已验证，可直接进 canonical

1. **step2 判据**（S1 文本）：OO1 提示词单独作用时 0 合并/31 节点/链 7；CO1 0 合并/15 节点/链 3。加上 G1–G4 后，OO1 的落点是 27–31 个显式节点（取决于模型提出哪些组），仍过 Q1。
2. **step2 的四道执行闸门** G1–G4：在三个文件的 27 个真实合并组上离线回放，25 组被拒（含全部 chain/enumeration 组）、只放过 2 个 size-2 高重叠对，节点数从 9 拉回 27–31（§4.1）；Jaccard 阈值只在 OO1 校准过，见 §9。
3. **step4 判据**（S1 文本）：OO1 位置 96.2%、实质；`after-prompt-rule` 证明它能独立修"根"；CO1 证明"开头结论"合法。
4. **step11 确定性化**：5/5 零删除、1/5 失败。
5. **step10 边透传**：5/5 raw == final，从未加边。
6. **观测指标模块**（§1.4 的 8 个指标）：纯计算，零 LLM。

### ⚠️ 推断 / 需要再实验

1. **step1 粒度规则 + 子串去重**：方向对（子串对确实存在），但会改变组件数，必须 OO1×3 复验。
2. **step5 允许共享前提**：会让图从森林变 DAG；可能带来环和边数爆炸，需单独验。
3. **step6 重写 + "每个 id 落地" + 无 merge**：收益最大（69% 的边），但没有 A/B 数据；一次跑通不等于稳定。
4. **step8 bridges_from/to**：能修正 warrant 的挂载层级，但会改变隐式节点数。
5. **G5 的复合触发条件**（`ratio>1.2` 且 chain<4 或 weak<85% 才重跑）：CG1（1.56/7）说明单看 ratio 会误杀。
6. **step6 分块**（unvisited >15 时按话语顺序每 6–8 个一批）：防止一次调用 21 个节点的方差，但会多花调用。
7. **roles 改到分支级**：S1 的 `mechanisms=23/impacts=0` 是信号，但怎么改还没设计。

### ⛔ 不要动

1. **step3**：无独立偏差；改写只压缩不展开。
2. **step7**：零消费者；别用它修图，也别删（契约）。
3. **step9**：无偏差；别为了 attack 数量改判据。
4. **step11 的可达性校验**：不要放松去"让它过"——它抓到的是真错误。
5. **环检查 / `_add_edge_safe`**：所有改造都必须继续走它。
6. **`temperature`**：已经是 0.0，仍出现 29 vs 31；换模型/调温度不是杠杆。
7. **8 席批量重跑**：Batch 1 验收前不要跑。

---

## 7. 落地顺序

### Batch 1（收益最高 / 风险最低；全部有 A/B 证据）

**动作（按此顺序提交，便于二分回滚）：**

1. `argument_mining.py::step2_merge_components` → §4.1 文本；
2. `runner.py` step2 merge 循环 → G1–G4（拒绝即不合并，不置 degraded，写 `meta.gates`）；
3. `argument_mining.py::step4_identify_conclusion` → §4.2 文本；
4. `runner.py` step4 → G11 + 确定性回退（`meta.gates.conclusion_fallback`）；
5. `runner.py` step11 → 确定性主路径（G13），LLM 只写 reason；
6. 新增只读指标函数（§1.4）→ 写 `meta.quality`（8 个字段）；
7. `PROMPT_VERSION` 自动变化（它是 canonical 文件哈希），缓存自然失效。

**验收（4 次运行：OO1×3 + CO1×1）：**

- OO1 每次：`nodes 26–34`、`ratio ≤1.2`、`longest_chain ≥6`、`weak_share ≥85%`、`dangling ≤10%`、`reach ≥85%`、`steps_failed=[]`、`degraded=false`、`roles.position` 非程序性且位置 ≥85%；
- OO1 三次之间：节点极差 ≤15%、深度极差 ≤1；
- CO1：`nodes ≥12`、`longest_chain ≥3`、`ratio ≤1.2`、`weak_share=100%`、`reach=100%`、`steps_failed=[]`；
- step2：每席被接受的 `merge_groups` ≤3 且每组 ≤3；被拒绝的组数与理由写入 `meta.gates.step2_rejected`。

**回滚：**

- 三个改动分别独立 commit；回滚粒度 = 单 commit。
- canonical 文件改前 `cp argument_mining.py argument_mining.py.bak-$(date +%Y%m%d)`；
- `AM12_STRICT_GATES=0` 环境变量绕过 G1–G4（只读旧行为，不删代码）；
- 保留 Batch 1 的 4 份 JSON 为 `docs/cases/oo1-b1-r{1,2,3}.json`、`docs/cases/co1-b1.json`，作为下一批的对照。

**失败诊断（按症状定位，不要盲目重跑）：**

| 症状 | 先看 | 结论 |
|---|---|---|
| OO1 节点 <26 | `step1` 组件数 | step1 抽少了 → 不要放宽 step2；转 Batch 2 的 step1 |
| 节点够但 `longest_chain <5` | `step6.unvisited_ids` 与 `attachments` | step6 没建链 → 转 Batch 2，不要动 step2 |
| `ratio >1.2` 但 depth 正常 | `step2_merge_components` 的组大小 | 按 G5 只告警；若同时 chain<4 或 weak<85% 才丢弃合并重跑 |
| 结论又是程序性 | `meta.gates.conclusion_fallback` | 回退没触发；检查 procedural_re 与候选集合 |
| `steps_failed` 非空 | `meta.errors` | 只可能是 step5/6/7/8/9/12 的子调用；step11 应已消失 |
| `steps_failed=[]` 但 `degraded=true` | `meta.errors` 是否有 `roles` | roles 失败被记成 13（§2.13） |

### Batch 2（高收益 / 需实验；一次只改一项）

| 顺序 | 改动 | 单次实验 | 通过标准 | 回滚 |
|---|---|---|---|---|
| 1 | step6 重写 + G8/G15（§4.6） | OO1×3、CO1×1 | OO1 三次 `dangling ≤10%`、`weak_share ≥85%`、`chain ≥6`；`merges=[]`；CO1 不退化 | 单 commit |
| 2 | step1 粒度 + 子串去重（§4.4） | OO1×3、CO1×1 | 组件 27–31；子串 0；`nodes` 波动 ≤15%；CO1 组件 ≥12 | 单 commit |
| 3 | step5 共享前提（§4.5） | OO1×1、CO1×1 | step5 边 ≥12；`chain` 不降；无环；耗时 +≤15% | 单 commit |

> 为什么 step6 排第一：它贡献 56%–71% 的边，但 step2 不先稳定，它拿到的输入每次都不一样，改了也测不出效果。**顺序不能颠倒。**

### Batch 3（健壮性 / 下游质量）

1. step10 类型闸门 + 边透传（G10）；
2. step12 集合覆盖 + 颜色确定（G14）；
3. step8 bridges + 隐式占比（G12）；
4. step7 失败不计入 degraded；step9 金丝雀告警（G16）；
5. roles 改到分支级（仅设计）。

### 补实验清单（都不是 8 席批量，单席可跑）

| 编号 | 实验 | 目的 | 成本 | 判读 |
|---|---|---|---|---|
| E1 | OO1 + 只换 step2（step4 保持旧） | 补 §3.2 缺的那一格，确认"只改 step2 能否连根一起修好" | 1 次（~60s） | 若根仍是 1 → step4 必须保留；若根变实质 → step4 的收益主要是稳定性 |
| E2 | OO1-S1 再跑 2 次 | 稳定性（G17） | 2 次（~160s） | 节点极差 ≤15%、链极差 ≤1 才算"稳定"，而不是"这次好看" |
| E3 | 现行 canonical 跑一次 CO1 并存档 | 现在 `docs/cases/` 没有 CO1 基线 JSON，5 节点/深度 1 只能引 TASKS.md | 1 次（~30s） | 给"5→15"一个可指字段的证据；也是 Batch 1 的回归对照 |

> E1/E3 必须在改 canonical **之前**跑，否则拿不到"改前"快照。E2 在 Batch 1 之内跑。

---

## 8. 不做的事（以及理由）

1. **不加"展开/拆分合并节点"的新步骤。**
   step2 的 `merged_text` 是 5–6 句的拼接，原始 id 已经 alias 掉（`runner.py:516`），拆分要重新猜边界、重新造文本——这是二次发明，且会把 80s 的管线变成 120s+。数据上：`oo1-s1-baseline` 节点 9 的文本包含 5 个组件的全部内容，你无法从中恢复"哪句是 claim、哪句是 premise"。
2. **不把"按时间硬排序"当修法。**
   S1 的 4 个开场组件（1–4）就该是独立旁支（`weak_share=87.1%` 的来源）；硬排序会把它们强行接到结论上，等于制造假边。见 `docs/DISCOURSE-RATIONALE.md` §4。
3. **不要求 step10 "多加几条边"来增加深度。**
   5/5 运行 raw step10 边集 == 最终边集，它从未加过一条边。深度只能来自 step2（别并）和 step6（建链）。
4. **不把"30 节点"当硬指标。**
   CO1 239 词、12 组件，15 节点是合格结果；硬凑 30 会过度切碎。固定节点数只用于"同席三次波动 ≤15%"。
5. **不让模型选颜色/图例。**
   step12 的 color 完全是 `type` 的函数；让模型选只会引入方差，零结构收益。
6. **不放宽 step11 的可达性校验去"消掉 degraded"。**
   `oo1-before` 的失败是一次真实的错误约简（模型删了 1 条边）。正确做法是换掉模型，不是拆掉护栏。
7. **不为了"合并数为 0"而禁止合并。**
   S1 的 0 是 OO1 恰好没有真复述；真复述应该合并。闸门看的是证据（角色、Jaccard、组大小），不是计数。
8. **不用模型写的 `justification` 做验收。**
   `docs/BUGS.md` 里 9 组的 justification 全是"these form a single argument / one line of reasoning"——模型自己承认在并链。判定只看图指标。
9. **不加更多隐式前提来"凑深度/凑入度"。**
   `oo1-after` 的结论入边 60% 是隐式，深度仍是 2。隐式前提只能增加 1 层，且全是"编出来的"；G12 就是防这个。
10. **不在 Batch 1 同时动 step1/step5/step6。**
     step5+step6 决定 67%–93% 的边（step6 单独 56%–71%），step1 决定 100% 的组件边界；同时改，失败时无法归因，只能整批回滚。
11. **不换模型/不改 temperature。**
    `runner.py:392` 已是 `temperature=0.0`，同 prompt 仍 29 vs 31。瓶颈在判据与闸门（已由 CO1 单点实验证明），不在采样温度。
12. **不在单席三次通过前跑 8 席。**
    8 席 = 8×32 次调用 ≈ 11 分钟；Batch 1 没有稳定性数据就批量跑，只会得到 8 份无法解释的差异。

---

## 9. 风险与未知

1. **S1 是单次运行，稳定性未证。** 目前只有"step1 会漂 29–31"和"step11 会偶发失败"两个方差源。Batch 1 的 3 次 OO1 是第一次真正的稳定性测量。**预测**（不是结论）：节点 27–31、链 6–7、ratio 1.0–1.15。若三次里出现一次链 ≤4，说明 step6 是新的方差主源，提前进 Batch 2。
2. **G3 的阈值只在 OO1 的 27 个组上校准。** 换到改写幅度大的席位，真复述可能 Jaccard 只有 0.3 → 被拒 → 多一个重复节点。这是**安全方向的错**（多节点可逆），可接受；但要在 8 席上记录"被拒组"人工抽查 3 组。
3. **G2 继承了 step1 的 role 噪声。** `[1,2]` 被 G2 拒绝，只因为 step1 把 #1 标成 `major_claim`；如果某次把它标成 `other`，G2 放行、G3（0.70）也放行 → 这一对会被合并。合并不致命（是子串对，信息不丢），但说明 G2 不是纯结构校验。Batch 2 的 step1 子串去重会在上游消掉这类对，届时 G2 的负担会变小。落地后要抽查 `meta.gates.step2_rejected` 里 role 相关的拒绝比例。
4. **step7 占 S1 调用量的 41%（13/32）。** 如果 8 席都要 S1 级结果，成本约 8×80s；把 step7 改成非阻断不省调用，只是不让它拖垮 `degraded`。真要省，需要在 Batch 3 里决定"step7 是否按需执行"——这会碰 12 步契约，需要拍板。
5. **图仍是森林（出度最大 1，5/5 验证）。** 这不是 bug，是当前架构：一个前提不能同时支撑两个结论。改它会连带改 step7/step10/渲染，收益不明，不建议本阶段做。
6. **缺一格实验（step2 新 + step4 旧）。** 见 §7 的 E1（一次 OO1，约 60–80s），否则"step4 是否必须"只能靠推断。我判断必须保留，因为 S1 的节点 1 仍被 step1 标成 `major_claim`。
7. **8 席的 `weak_share`/`reach` 从未测过。** `docs/BUGS.md` 的表只有组件/节点/深度/ratio。Batch 1 的指标模块应先对现有 8 席 JSON 做一次只读回算（`docs/results/` 只有 cg1.json，其余需从房间数据重算），再定 Q3/Q5 的席位阈值。

---

## 10. 一句话交付

**先让 step2 不再把链并成点（S1 判据 + 四道拒绝闸门），再让 step4 不再把开场程序句当结论（S1 判据 + 关键词闸门），把 step11 换成确定性算法；然后用六道图指标闸门验收 3×OO1 + 1×CO1。step5/step6 是下一批的事——在 step2 稳定之前，它们拿到的输入每次都不一样。**
