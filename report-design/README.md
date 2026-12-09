# report-design · BP 辩论发言分析报告

> 项目级 handoff：`../HANDOFF.md`（下次继续先读这份）。
> 经验总结（以 OO1 样板为例）：`../0-报告生成经验总结.md`。

这个目录是为「论证挖掘 + 辩论分析 + 语言统计」三路结果做的**中文、量化、可定位、无评分**报告框架，以及一份用真实 B 版数据渲染的样例。

## 文件

| 文件 | 用途 |
|---|---|
| `BP-REPORT-FRAMEWORK.md` | 主文档：五模块、指标、版式、语气规范、数据契约 |
| `student-report-oo1.html` | **网页互动版**：PDF 审美 + 可点击论证图 + 交锋图 |
| `student-report-oo1.pdf` | 学生版 A4 PDF（5 页）：静态论证图，不含交锋图 |
| `student-report-oo1-print.html` | PDF 的 HTML 源文件（A4 分页版） |
| `graphs/oo1-lanes.html` | B 版原版交互图（拖动、缩放、中英文标签切换） |
| `graph-oo1-large.html` / `graph-oo1-large.pdf` | A4 横版大图，适合投屏/放大看 |
| `sample-oo1.html` | 数据/平台版：五模块数据表 + 图，5 页正文 + 1 页图 |
| `sample-oo1.pdf` | 数据/平台版 A4 PDF（6 页） |
| `report-schema.example.json` | v2 报告 JSON 骨架（与框架第 7 节一致） |
| `assets/oo1-graph.svg` | B 版泳道图的浅色矢量版，PDF/HTML 内嵌，放大不糊 |
| `assets/oo1-graph.png` | 同图位图版，备用 |

> **PDF 只放静态论证图，不渲染交锋图。** 需要点击节点、查看完整论证展开和交锋图时，用网页版 `student-report-oo1.html`。
>
> `experiments/pdf-interactive/` 里是早期的“PDF 内嵌 JavaScript 交互图”实验（点击节点更新详情面板），**未采用**；PDF JS 只在 Chromium/Acrobat 生效，稳定性不如 HTML。

## 一句话结论

报告 = **五个模块 + 四段式**：

- **语言能力**：词汇丰富度、句法复杂度、自然度、语法/用法、词汇贴切度。
- **论点构建**：节点/边、深度、CREI、链完整率、impact/evidence 覆盖、隐前提。
- **辩题理解**：核心词覆盖、定义动作、burden 来源、结论-动议桥、stakeholder。
- **辩论反应**：明确/隐含回应、clash/rebuttal/weigh、覆盖 claim 数、回应词数。
- **职责 fulfillment**：席位清单、结构预告、篇幅分配、交接。

每个模块按 **“数据 → 语料定位 → 可尝试的调整 → 验证方式”** 写。**没有档位、没有总分、没有“好/差”的判断。**

## 样例说明

`sample-oo1.html` 用的是：

- 发言：OO1（Leader of Opposition），辩题 “The house would reform Gaokao”；
- 图：`1116demo/docs/cases/oo1-s1-discourse.json` + `oo1-s1-labels.json`（31 节点 / labels-v1）；
- 语言：`docs/transcripts-fix/OO1.txt` 的转写统计（1,075 词、TTR 0.287、MTLD 49.2 等）；
- 同场 OG1 对照：`/tmp/opencode/room-current.json`（用于“辩论反应”的 4 个主 claim 与 3/4 覆盖）；
- 跨席关系：本场未生成 interactions，报告用人工标注的 4 次可识别回应，不硬编 clash/rebuttal 总量。

> 生产 8 席版使用 `docs/cases/seats/labels-*.json`（labels-v2-zh-en，OO1 为 12 节点压缩版）。两版是同一发言的不同粒度；报告框架不依赖粒度，但指标数字要记录用的是哪一版。

打开方式：

```bash
xdg-open report-design/sample-oo1.html
# 或
python3 -m http.server 8080 -d report-design
```

打印：浏览器 → 打印 → A4；正文 5 页，图 1 页；不包含同伴/教师/比赛结果。

## 语气与边界

**做：**

- 列可复算的指标（TTR、MTLD、节点/边、链完整率、回应次数等）。
- 每个判断指回节点编号或逐字原句。
- 给“可尝试的调整”，并用可观察的验证方式收尾。
- 中文正文；英文只出现在原句引用里。

**不做：**

- 不评分、不排名、不预测胜负。
- 不划分能力等级（A/B/C/D、CEFR、初/中/高）。
- 不评价发音/口音/台风（本版无音频）。
- 不渲染同伴反馈、教师反馈、比赛结果。
- 不写“强/弱、好/差、优秀/不足、优先/次要、应该”。

## BP 理论锚点

- **CREI**：Claim / Reasoning / Evidence / Impact，是课堂脚手架，不是 WUDC 官方判准。
- **Mechanism**：从 claim 到 impact 的因果链。
- **Clash**：对同一命题的相反判断 + 直接回应。
- **Weighing**：magnitude / probability / timeframe / reversibility + meta-weigh。
- **Burden**：来自动议或具体分析；WUDC §2.6 明确说不能靠断言创造 burden。
- **Extension**：Closing 的新材料，必须新且能改善本方位置。
- **Framing / Signposting**：改写评判标准 / 预告结构；都不进论证强度。

详细定义与出处见 `BP-REPORT-FRAMEWORK.md` 第 3 节。

## 实现建议

1. **先接图**：`step10_argumentative_graph` + `roles` + labels → `argument`。
2. **语言模块独立**：先做可复算统计（TTR/MTLD/句长/填充/ASR 标记），LLM 只做“贴切度”的典型问题归纳；所有案例带 quote。
3. **辩题理解**：关键词统计 + 定义动作 + burden 来源 + 结论-动议桥；不靠主观判断。
4. **辩论反应**：有 `interactions.json` 就用；没有写 `not_collected`，不编。
5. **职责 fulfillment**：按席位列清单；只写出现/部分/未采集。
6. **版式固定**：正文 5 页 + 图 1 页；不要先做 UI 再补数据。

## 还需要确认的事

1. 语言模块是否要接音频（发音/节奏）？当前只做转写层。
2. 语法/用法标注用人工还是 LLM + 人工复核？当前样例是人工标注 7 处。
3. 同场 8 席的 `interactions.json` 是否要补跑？当前“辩论反应”用人工标注的 4 次回应。
4. 生产版用 31 节点还是 12 节点粒度？报告数字要随粒度更新。

---

*2026-11-25 · v2 · 依据：`1116demo/docs/AM12.md`、`DISCOURSE-RATIONALE.md`、`REPORT-PROMPT.md`、`BUGS.md`、`CASES.md`；WUDC Manual；Cambridge/Manchester/British Council BP 教材；CREI 赛训资料。*
