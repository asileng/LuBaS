# BP 辩论发言分析报告 · 框架 v2

> 目标：把论证挖掘、辩论分析、语言统计合成一份**中文、量化、可定位到语料、无评分**的报告。
> 用途：课堂/赛后复盘（evaluation），不是裁判判分，也不是能力评级。
> 版式：**正文 5 页以内 + 图 1 页**；同伴反馈、教师反馈、比赛结果不渲染。
> 样例：`report-design/sample-oo1.html` / `sample-oo1.pdf`。

---

## 0. 一句话结论

推荐 **“五模块 + 四段式”**：

| 模块 | 回答的问题 | 主要数据 |
|---|---|---|
| **语言能力** | 词汇、句法、自然度、语法/用法在本场是什么水平？ | TTR、MTLD、实词密度、句长、从句/句、填充/重复、语法标注 |
| **论点构建** | 论点链有多深、断在哪、有没有落到 impact？ | 节点/边、深度、CREI、链完整率、impact/evidence 覆盖、隐前提 |
| **辩题理解** | 有没有界定动议、建立 burden、把结论接回动议？ | 核心词覆盖、定义动作、burden 来源、结论-动议桥、stakeholder |
| **辩论反应** | 对对手回应了几次、什么类型、覆盖多少？ | 明确/隐含回应、clash/rebuttal/weigh、覆盖 claim 数、回应词数 |
| **职责 fulfillment** | 这个席位该做的事，哪些出现、哪些部分、哪些未采集？ | 角色清单、结构预告、篇幅分配、交接 |

每个模块都按 **“数据 → 语料定位 → 可尝试的调整 → 验证方式”** 四段写。没有档位、没有总分、没有“好/差”的判断。

---

## 1. 边界：这份报告做什么、不做什么

**做：**

- 把可复算的指标列出来（词数、TTR、MTLD、节点/边、链完整率、回应次数等）。
- 每个判断都指回节点编号或逐字原句。
- 给“可尝试的调整”，并用可观察的验证方式收尾。
- 用中文写；英文只出现在原句引用里。

**不做：**

- 不评分、不排名、不预测胜负。
- 不划分能力等级（A/B/C/D、CEFR、初/中/高）。
- 不评价发音、口音、台风；本版无音频。
- 不替代裁判或教师；是否采纳调整由人决定。
- 不渲染同伴反馈、教师反馈、比赛结果。

**语气：**

- 用“本场数据是…”“可观察到…”“若目标是…，可尝试…”。
- 不用“强/弱、好/差、优秀/不足、优先/次要、应该”。
- 不用“错误”形容学生；用“语法/用法标注”并给出中性改写。
- 不写“超过 XX% 的同龄人”；不做常模。

---

## 2. B 版图的数据基础

以 `1116demo` 当前 B 线为准：

| 产物 | 文件 | 用途 |
|---|---|---|
| 单席图 | `docs/cases/oo1-s1-discourse.json` + `oo1-s1-labels.json` | 节点、边、CREI、角色链、隐前提 |
| 泳道图 | `server/static/cases/oo1-s1-lanes.html` | 正文插图（转成静态 PNG） |
| 角色链 | `result.structure.roles` | position / claims / mechanisms / impacts / chains / gaps |
| 跨席关系 | `docs/results/interactions.json` | clash / rebuttal / extension / cross-extension |
| 八席批量 | `docs/cases/seats/labels-*.json` | 生产 8 席版（labels-v2-zh-en，粒度更粗） |

**能直接用的：** 节点数/边数、链深、CREI 分布、链是否闭合、impact/evidence 覆盖、隐前提、跨席关系、谁回应了谁。

**不能直接当结论的：**

| 误读 | 实际 | 报告写法 |
|---|---|---|
| 节点多 = 论证强 | 节点数受切分粒度影响；同一发言有 31 节点版和 12 节点版 | 只写“本图 31 节点”，不拿节点数排名 |
| 没有 impact 标签 = 没讲影响 | 影响可能在文本里，但被接到 burden 节点 | 区分“内容缺失”和“结构没接上” |
| E 标签 = 证据可靠 | E 只表示功能，不表示来源质量 | 另写“证据 2/31，均为常识性断言” |
| 图上的结论 = 胜负 | 图只描述结构 | 明确写“不替代裁判” |
| 转写错误 = 语言错误 | ASR 会把 gaokao 听成 godfather | 语言评分前先剔除 ASR |

---

## 3. BP 术语与五模块的对应

| 术语 | 一句话定义 | 进哪个模块 | 常见误判 |
|---|---|---|---|
| **Claim** | 要听众接受的断言，可被反驳 | 论点构建 | “说了观点”≠“论证了” |
| **Mechanism** | 从 claim 到 impact 的因果/逻辑链 | 论点构建 | 有机制 ≠ 机制成立 |
| **Evidence** | 例子、数据、先例、制度对比 | 论点构建 / 语言 | BP 不强制 evidence；E 标签 ≠ 可靠 |
| **Impact** | 后果 + 受影响群体 + 大小 | 论点构建 | 有 impact 标签 ≠ 有量级 |
| **Clash** | 对同一命题的相反判断 + 直接回应 | 辩论反应 | “我不同意”不是 clash |
| **Weighing** | 明确比较：更大/更可能/更早/更不可逆 | 辩论反应 / 辩题理解 | 说了 “outweigh” ≠ 权衡 |
| **Burden** | 一方为赢必须证明的东西 | 辩题理解 / 职责 | 宣布 ≠ 建立（WUDC §2.6） |
| **Extension** | Closing 的新材料，必须新且能改善本方位置 | 职责 fulfillment | 换例子 ≠ extension |
| **Framing** | 改写评判标准 | 辩题理解 | framing 不是普通论点 |
| **Signposting** | 对自己发言结构的预告 | 职责 fulfillment | 预告 ≠ 兑现 |

> **CREI 的定位：** Claim / Reasoning / Evidence / Impact 是课堂训练脚手架，**不是 WUDC 官方判准**。WUDC 用的是 persuasiveness、matter/manner、burden、rebuttal/engagement。报告里只把 C/R/E/I 当作“节点功能标签”。

**四个 BP 判准对报告的约束：**

1. 比较是核心：不能把 impact 数量当胜负；报告单列“辩论反应/权衡”。
2. burden 不能靠断言：WUDC §2.6 明确说，burden 要由动议或具体分析建立。
3. rebuttal 不等于否定：WUDC §2.5 把 rebuttal 定义为“证明对方错误、无关、比较上不重要、不足或不充分”的材料；报告分 deny / undercut / turn / weigh。
4. closing 的 extension 必须新且有用：WUDC §2.11；报告在 CG/CO 单独看“新不新、有没有用”。

---

## 4. 五个模块：指标与写法

### 4.1 语言能力

只回答两件事：**句子自然吗？词够复杂、够贴切吗？** 不做逐句批改，只归纳 2–3 类典型问题。

| 指标 | 计算 | 样例值（OO1） | 说明 |
|---|---|---|---|
| 词汇丰富度 | TTR = 词型/词数；MTLD；≥7 字母词占比；实词密度 | TTR 0.287；MTLD 49.2；17.5%；49.3% | TTR 受长度影响，MTLD 更稳 |
| 句法复杂度 | 平均句长；中位句长；近似从句/句；从属/并列连词数 | 27.6；16；3.62；50/52 | 转写缺标点，均值仅作参照 |
| 自然度 | 填充词/重复每 100 词；自我修正次数 | going to be 2.05；for example 1.86；very 1.21；I think 0.56；right? 0.65；自我修正 3 | 重复不等于错误，但稀释信息密度 |
| 语法/用法 | 人工标注数 / 100 词；类型分布 | 7 处（0.65/100 词）：词形/搭配 3、动词/副词 2、一致性 1、平行 1 | 剔除 ASR 与口语重复 |
| 词汇贴切度 | 3 类典型问题 + 原句 + 中性改写 | 词形/搭配、指代、语域 | 不逐句批改 |

**典型问题的写法：**

- 每类给 1–2 个原句，不列全篇。
- 改写要“中性、保原意”，不要求换成大词。
- 例：
  - `no necessity` → `not necessary`
  - `pose on you` → `impose on you`
  - `their world / our world` → 先定义 `their model / our model`
  - `really, really bad` → `creates additional stress for students`

**可尝试的练习：**

- 3 分钟录音：三类填充词各减半（目标 ≤10 / ≤8 / ≤6 次）。
- 例子前后加机制句：`The mechanism is…` / `which means…`。
- 改写 7 处标注，保持原意；下次录音检查同类结构是否减少。

### 4.2 论点构建

| 指标 | 计算 | 样例值（OO1） |
|---|---|---|
| 规模 | 节点、边、最长链、前提起点、主结论入边 | 31 / 29 / 7 / 18 / 6 |
| CREI | C/R/E/I 计数 | C12 / R12 / E2 / I5 |
| 覆盖 | impact 节点/总节点；evidence 节点/总节点 | 5/31（16.1%）；2/31（6.5%） |
| 链 | 总数、完整数、断点数、断点位置 | 17；6（35.3%）；11；#6/#7/#8 |
| 隐前提/攻击 | 隐前提数；攻击边数 | 2（#30/#31）；1（#3→#2） |

**案例写法：**

- **到达结论的链**：`#17/#18/#19 + #14/#15 → #16 → #29`；引 #19。
- **停在 burden 的链**：`#13 → #6`；引 #13，说明“成本落在谁身上、多大、多久”没有说。
- **结构没接上**：`#24 → #21 → #8`；#24 是 impact，但被接到 burden，链被标成“断”。

**可尝试的调整：**

- 每条线最后一句按“谁 / 多少人 / 多严重 / 多快 / 可不可逆”补一个 impact。
- 把 #24 直接接到 #29，或加一句桥。
- 验证：6/6 条线到达 impact 或结论；教师抽查 3 条，能指出具名群体 + 量级。

### 4.3 辩题理解

| 指标 | 计算 | 样例值（OO1） |
|---|---|---|
| 核心词覆盖 | 动议核心词的出现次数 | 9/9：reform 17、exam/test 22、student 8、school 6、university 2、government 6、inequality 3、feasibility 2、necessity 1、stability 1 |
| 定义动作 | 是否说明“reform 指哪一类改革” | 0 处；只区分 trial / full / gradual（#17–#19） |
| burden 来源 | burden 数；引用动议文本的 burden 数 | 3 项（#6/#7/#8）；0 项引用动议 |
| 结论-动议桥 | 主结论与动议之间的隐前提/桥接数 | 1 个（#30）；#29 是价值主张，不是政策主张 |
| stakeholder | 具名群体数 | 8 类（学生、学校、政府、大学、培训机构、农村/贫困学生、下一届考生、教师） |

**案例写法：**

- 引 #30：“If students will be more stressed…, then stability should be the most important thing…”；说明从“压力”到“稳定优先”需要一步规范判断，这一步没有在原句里说明理由。
- 指出 #29 是 `stability first` 的价值主张，不是 `we should not reform` 的政策主张；两者之间需要桥。

**可尝试的调整：**

- 开场加一句定义：`By reform I mean X, not Y.`
- 每个 burden 对应动议条款：`The motion asks whether…, so we must prove…`
- 主结论前加一句政策句：`Therefore we should not adopt this reform.`

### 4.4 辩论反应

| 指标 | 计算 | 样例值（OO1） |
|---|---|---|
| 回应次数 | 可识别回应数；明确引用数；泛化指代数 | 4；0；1（according to you） |
| 回应类型 | pre-empt / deny / undercut / turn / weigh | 预判 1（#3）；clash 2（#16 vs OG1 #13；#19/#23 vs OG1 #14）；weigh 1（#28/#30 vs OG1 #27） |
| 覆盖 | 对手主 claim 中，有回应的数量 | OG1 4 个主 claim 中 3 个（#13/#14/#27）；#3 未回应 |
| 回应词数 | 相关节点词数 / 总词数 | 6 个节点约 190 词（17.7%） |
| POI | 是否采集 | 未采集 |

**案例写法：**

- 左栏放对手原句/编号，右栏放本方原句/编号，下面标类型。
- 例：
  - OG1 #23 “more than one aspect… reduce the pressure” vs OO1 #16 “reform will be really bad for students” → clash。
  - OG1 #14 “unequal access to resources” vs OO1 #23 “reform worsens inequality” → clash（“哪个制度更不平等”）。

**可尝试的调整：**

- 开头 60–90 秒用 `They said X; we respond Y` 逐条回应；至少点名 2 个对手 claim。
- 每次回应前先想类型：deny / undercut / turn / weigh；至少用两种。
- 验证：明确引用 ≥2；覆盖 4/4；回应类型 ≥2 种。

### 4.5 职责 fulfillment

按席位列清单；只写“出现 / 部分 / 未采集”，不评分。

**OO1（反对党领袖）样例：**

| 职责 | 本场证据 | 状态 |
|---|---|---|
| 回应首相立论 | 4 个主 claim 中 3 个有回应；明确引用 0 | 部分 |
| 建立反方框架 / burden | #5 + #6/#7/#8 | 出现 |
| 提出实质反方论点 | 5 条线 | 出现 |
| 给出 impact | 5 个 impact | 出现 |
| 结构预告 | #5 + #6/#7/#8 | 出现 |
| 为 OO2 留延伸 | 不平等/现状线；未明确指派 | 部分 |
| POI / 质询 | 转写不含 POI | 未采集 |

**八个席位的清单（框架用，不全部进单席报告）：**

| 席位 | 关键职责 |
|---|---|
| OG1（PM） | 定义动议；设政府 burden；2–3 条建构论点；预判反对；给 impact |
| OO1（LO） | 回应 PM；设反对 burden；建构论点；给 impact；为 OO2 留线 |
| OG2（DPM） | 回应 LO；守 PM；扩展政府 case；不另起新 case |
| OO2（DLO） | 回应 DPM；守 LO；扩展反对 case |
| CG1（Member Gov） | 新 extension；回应反对；不 knifing |
| CO1（Member Opp） | 新 extension；回应政府；不 knifing |
| CG2（Gov Whip） | 总结/权衡；不引入新论点；回应关键交锋 |
| CO2（Opp Whip） | 总结/权衡；不引入新论点；回应关键交锋 |

**篇幅分配：**

- 用节点词数估算每条线的占比；样例：程序性 20%、学生压力 33%、不平等 21%、可行性 12%、现状 9.5%、权衡 2.4%。
- 只报数字，不写“分配合理/不合理”；把“可尝试的调整”写成选项（如“把程序性压到 ≤15%”）。

---

## 5. 版式：正文 5 页 + 图 1 页

| 页 | 内容 | 关键要求 |
|---|---|---|
| 1 | 标题/元信息 + 4 行数据摘要 + 五模块总表 | 30 秒能扫完；不出现评价词 |
| 2 | 语言能力 | 指标表 + 2–3 类典型问题 + 3 个练习 |
| 图 1 | B 版泳道图（静态 PNG） | 图注 + 读图说明 + 关键计数 |
| 3 | 论点构建 + 辩题理解 | 各 1 个数据表 + 2 个案例 + 可尝试的调整 |
| 4 | 辩论反应 + 职责 fulfillment | 回应计数/类型/覆盖 + 角色清单 + 篇幅分配 |
| 5 | 四个可操作点 + 口径与限制 | 每个点：数据 → 语料 → 动作 → 验证 |

**为什么这样排：**

- 第 1 页先给“全局数据”，学生/教师可以决定看哪块。
- 语言单独一页：它是载体，不和论证混在一起。
- 图放在正文中间：读完语言后看结构，再读论点/辩题/反应。
- 第 5 页只给“可操作点”，把“怎么变好”落在行为上，而不是评价上。

**图的处理：**

- 用 B 版泳道图（`oo1-s1-lanes.html`）转成浅色静态 PNG，嵌在正文；不依赖交互。
- 图注写清：节点/边、CREI、泳道、虚线=攻击、灰色=旁支。
- 图页不计入“正文 5 页”。

---

## 6. 语气规范（写作检查表）

**可以写：**

- “本场 31 节点 / 29 边；最长链 7 层。”
- “17 条链中 6 条到达主结论或 impact。”
- “对 OG1 的可识别回应 4 次；明确引用 0 次。”
- “可尝试：把 #13 补一句 impact；验证：6/6 条线到达 impact。”
- “本场数据与 XX 相关；是否采纳由学生/教师决定。”

**不要写：**

- “论证能力强/弱；语言好/差；反应快/慢。”
- “优先改进…；最重要的短板是…”
- “达到 B2 / 超过 70% 同龄人。”
- “应该/必须/显然。”
- “得分/总分/排名/胜负预测。”

**每段的四段式：**

1. **数据**：一个可复算的数。
2. **语料**：节点编号 + 原句。
3. **可尝试的调整**：一个具体动作，不评价。
4. **验证方式**：下次录音/写作可观察的指标。

---

## 7. 数据契约（v2）

```jsonc
{
  "meta": {
    "report_id": "rpt-oo1-01",
    "student_id": "anon-001",
    "seat": "OO1",
    "speech_type": "立论",
    "motion": "The house would reform Gaokao",
    "date": "2026-11-25",
    "duration_sec": 420,
    "word_count": 1075,
    "pipeline": "am12-v1",
    "graph_labels_version": "labels-v1",
    "report_version": "2.0",
    "transcript_confidence": "medium",
    "asr_flags": [
      {"quote": "godfather system", "likely": "gaokao system"},
      {"quote": "bill call system", "likely": "education system"},
      {"quote": "lab vise", "likely": "lab mice"},
      {"quote": "side of health", "likely": "side of the house"},
      {"quote": "golf", "likely": "gaokao"}
    ]
  },

  "language": {
    "lexical": {"tokens": 1075, "types": 309, "ttr": 0.287, "mtld": 49.2,
                 "long_word_ratio": 0.175, "content_word_ratio": 0.493},
    "syntax": {"mean_sentence_len": 27.6, "median_sentence_len": 16,
               "clauses_per_sentence": 3.62, "subordinators": 50, "coordinators": 52},
    "naturalness": {"fillers_per_100w": {"going to be": 2.05, "for example": 1.86,
                    "very": 1.21, "I think": 0.56, "right?": 0.65},
                    "self_repairs": 3},
    "grammar": {"annotated": 7, "per_100w": 0.65,
                 "types": {"word_form_collocation": 3, "verb_adverb": 2,
                           "agreement": 1, "parallelism": 1}},
    "aptness": {"patterns": ["word_form_collocation", "reference", "register"],
                 "examples": [{"quote": "no necessity", "rewrite": "not necessary"}]}
  },

  "argument": {
    "nodes": 31, "edges": 29, "depth": 7, "premise_roots": 18,
    "crei": {"C": 12, "R": 12, "E": 2, "I": 5},
    "impact_coverage": 0.161, "evidence_coverage": 0.065,
    "chains_total": 17, "chains_complete": 6,
    "implicit_premises": 2, "attack_edges": 1,
    "cases": [
      {"type": "complete", "path": [17, 16, 29], "quote_id": 19},
      {"type": "stops_at_burden", "path": [13, 6], "quote_id": 13},
      {"type": "structural_disconnect", "path": [24, 21, 8], "quote_id": 24}
    ]
  },

  "motion": {
    "core_terms": {"reform": 17, "exam/test": 22, "student": 8, "school": 6,
                    "university": 2, "government": 6, "inequality": 3,
                    "feasibility": 2, "necessity": 1, "stability": 1},
    "definition_moves": 0,
    "burdens": {"count": 3, "from_motion": 0, "ids": [6, 7, 8]},
    "conclusion_motion_bridge": {"count": 1, "id": 30},
    "stakeholders": 8
  },

  "response": {
    "count": 4, "explicit": 0, "generic_reference": 1,
    "types": {"preempt": 1, "clash": 2, "weigh": 1},
    "opponent_claims_total": 4, "opponent_claims_covered": 3,
    "covered_ids": [13, 14, 27], "uncovered_ids": [3],
    "response_words": 190, "response_word_ratio": 0.177,
    "poi": "not_collected"
  },

  "role": {
    "checklist": [
      {"item": "respond_to_pm", "status": "partial", "evidence": "3/4 claims"},
      {"item": "set_burden", "status": "present", "evidence": [5, 6, 7, 8]},
      {"item": "constructive_arguments", "status": "present", "evidence": "5 lanes"},
      {"item": "impact", "status": "present", "evidence": 5},
      {"item": "signposting", "status": "present", "evidence": [5]},
      {"item": "setup_oo2", "status": "partial", "evidence": "inequality/status quo"},
      {"item": "poi", "status": "not_collected"}
    ],
    "time_share": {"procedural": 0.199, "student_stress": 0.327,
                    "inequality": 0.206, "feasibility": 0.121,
                    "status_quo": 0.095, "weighing": 0.024, "conclusion": 0.021}
  },

  "actions": [
    {"id": 1, "data": "11/17 chains stop at burden",
     "locate": [13, 24, 6, 8, 29],
     "try": "add one impact sentence per lane; connect #24 to #29",
     "verify": "6/6 lanes reach impact/conclusion"}
  ]
}
```

**原则：** 所有数值可复算；所有案例带节点 ID 或原句；没有 `score` / `grade` / `rank` / `band` 字段。

---

## 8. 指标口径与局限

| 指标 | 口径 | 局限 |
|---|---|---|
| TTR | 词型/词数 | 受长度影响；短文本偏高 |
| MTLD | 移动平均类符-形符比 | 对极短文本不稳定；本场 1,075 词可用 |
| 实词密度 | 实词/总词 | 依赖停用词表 |
| 句长/从句 | 按转写标点切分；连词近似计数 | 转写缺标点，最长句 255 词；仅作参照 |
| 语法/用法 | 人工标注；剔除 ASR 与口语重复 | 标注者判断边界 |
| 链完整 | claim 能走到主结论或 impact | 依赖图标注；粒度会影响 |
| 回应 | 可识别语义对应；分明确/隐含 | 人工标注；边界案例需复核 |
| 职责 | 席位清单；出现/部分/未采集 | 依赖赛制与角色定义；POI 未采集 |

**最重要的三条限制：**

1. 无音频：不评发音、口音、节奏；语言只看转写。
2. 无 POI：质询环节未纳入“辩论反应”。
3. 图是模型标注：节点切分粒度会影响计数；不能拿节点数排名。

---

## 9. 与现有管线对接

| 报告字段 | 现有来源 |
|---|---|
| `argument.*` | `step10_argumentative_graph` + `roles` + labels |
| `argument.cases` | 人工挑选：完整链、停在 burden、结构断链 |
| `motion.*` | 动议文本 + 原句关键词统计 + burden/隐前提 |
| `response.*` | `interactions.json`；本场无数据时写 `not_collected`，不编 |
| `role.*` | 席位清单 + `speech_type` + 词数占比 |
| `language.*` | 新模块：统计脚本 + 人工标注 |
| `actions.*` | 从 `argument` / `response` / `language` 的缺口生成，不新增判断 |

**实现顺序：**

1. 先出图与 `argument` 数据（已有）。
2. 加语言统计脚本（TTR/MTLD/句长/填充/语法标注）。
3. 加 `motion` 统计（关键词、定义动作、burden 来源）。
4. 加 `response`（有 interactions 就用；没有就 `not_collected`）。
5. 最后拼版式；不要先做 UI 再补数据。

---

## 10. 参考与依据

- WUDC Debating & Judging Manual（Panama 2025 / Ottawa 2027），§2.3 Persuasiveness、§2.5 Rebuttal/Engagement/Comparisons、§2.6 Burdens、§2.11 Extensions。https://www.worlddebating.org/wudc-manual
- Cambridge Schools BP Debating Guide（REEL：Reason–Explanation–Evidence–Link）。https://cambridgedebating.com/wp-content/uploads/2024/09/cambridge_schools_bp_debating_guide.pdf
- Manchester Debating Union, *An Introduction into British Parliamentary Debating*（mechanism / impact）。https://debatingunion.ssmu.ca/wp-content/uploads/2023/10/Introduction-to-British-Parliamentary-Debating.pdf
- British Council, *Debater Training Manual*（Claim–Explanation–Evidence–Link）。https://www.britishcouncil.ps/sites/default/files/debater_training_manual_full_version.pdf
- IDEA, *On That Point!*（Assertion–Reasoning–Evidence）。https://idebate.net/Publications/PDFs/On%20That%20Point!%20An%20Introduction%20to%20Parliamentary%20Debate%20-%20%C2%A0John%20Meany;%20Kate%20Shuster.pdf
- NYU PDU Beginner’s Guide（Claim–Warrant–Impact；weighing：magnitude, probability, timeframe, reversibility）。https://nyupdu.github.io/beginner.html
- 上海科普英语辩论邀请赛 2025 培训资料（CREI 作为赛训脚手架）。https://www.shkp.org.cn/articles/2025/01/wx510764.html

---

*版本：v2 · 2026-11-25 · 样例：`report-design/sample-oo1.html` / `sample-oo1.pdf`*
