# LuBP · 项目 Handoff

> 更新：2026-11-25 · 给下一次会话 / 下一位协作者
> 先读这份，再读 `report-design/BP-REPORT-FRAMEWORK.md`。
> 当前状态：**report-design v2 可用**；学生版 PDF 5 页静态；HTML 互动版可用；交锋图只在 HTML。

---

## 1. 现在在哪

LuBP 是基于 LLM 的 BP 辩论论证挖掘项目。当前报告线已经把三路结果接进一份学生复盘：

- **论证挖掘**：B 版 31 节点 DAG，CREI 标签，6 条论点泳道 + 开场。
- **辩论分析**：对 OG1 的回应计数、clash/weigh 类型、职责清单、篇幅分配。
- **语言统计**：TTR / MTLD / 句长 / 从句 / 填充词 / 语法标注。

报告经历了三次方向修正，最终定为：

1. **学生版 = 中文叙述式**，不是平台 dashboard。
2. **PDF = 静态、可打印、5 页内**，只放论证图，**不渲染交锋图**。
3. **HTML = 互动版**，点 31 个节点看原文、按泳道筛选、看交锋图。

---

## 2. 这次做了什么

- 读了 B 版 OO1（高考改革）结果：31 节点 / 29 边 / 深度 7；C12 R12 E2 I5；17 条链 6 条完整；5 impact / 2 evidence。
- 查了 BP 权威材料（WUDC Manual §2.3/2.5/2.6/2.11、Cambridge/Manchester/British Council/IDEA/NYU、CREI 赛训资料），把 mechanism / clash / weighing / burden / extension / framing / signposting 落到报告字段。
- 写了 `BP-REPORT-FRAMEWORK.md` v2：五模块（语言、论点构建、辩题理解、辩论反应、职责 fulfillment）+ 四段式（数据 → 语料 → 可尝试的调整 → 验证方式）。
- 做了三版视觉：
  - `sample-oo1.html/pdf`：数据/平台版（五模块数据表 + 图，6 页）。
  - `student-report-oo1.html`：**网页互动版**（PDF 审美 + 可点击论证图 + 交锋图）。
  - `student-report-oo1.pdf`：**学生静态版**（5 页，只放论证图，注明网页版可点击）。
- 试过 PDF 内嵌 JavaScript 交互（类似 Minecraft-in-PDF），能点节点更新详情，但只在 Chromium/Acrobat 生效，且本机 Chrome for Testing 打开 PDF 会崩；已停止，移到 `experiments/pdf-interactive/`。
- 把错误的 DSH memory 写入撤掉（见第 10 节）。

---

## 3. 交付物地图

| 文件 | 用途 |
|---|---|
| `report-design/student-report-oo1.html` | **网页互动版**：PDF 审美 + 31 节点点击 + 泳道筛选 + 交锋图 |
| `report-design/student-report-oo1.pdf` | **学生版 PDF**：5 页，静态论证图，不含交锋图 |
| `report-design/student-report-oo1-print.html` | PDF 的 A4 分页源文件 |
| `report-design/BP-REPORT-FRAMEWORK.md` | 报告框架 v2：五模块、指标、版式、语气规范、数据契约 |
| `report-design/report-schema.example.json` | v2 报告 JSON 骨架 |
| `report-design/graphs/oo1-lanes.html` | B 版原版交互图（拖动/缩放/中英文标签） |
| `report-design/graph-oo1-large.pdf` | A4 横版大图，适合投屏 |
| `report-design/sample-oo1.html/pdf` | 数据/平台版（五模块数据表 + 图） |
| `report-design/assets/oo1-graph.svg` | 浅色矢量论证图（PDF/HTML 内嵌） |
| `report-design/build_pdfs.py` | 重建三个静态 PDF |
| `report-design/experiments/pdf-interactive/` | 早期 PDF JS 交互实验，未采用 |

---

## 4. 关键决定（不要回退）

1. **学生版是叙述式**，不是模块 dashboard；文字串联为主，数据嵌在句子里。
2. **不评分、不排名、不预测胜负**；不加能力带（A/B/C/D）、CEFR、总分。
3. **量化 + 语料定位**：每个判断尽量带节点编号或逐字原句；没有证据就写“未采集”。
4. **PDF 静态、HTML 互动**：
   - PDF 只放静态论证图；
   - PDF 不渲染交锋图；
   - PDF 必须在第 1 页/图注写明“网页版可点击，查看完整论点展开与交锋图”。
5. **页数**：正文 ≤5 页；图另算（学生版 PDF 5 页；数据/平台版 6 页含图）。
6. **不渲染**同伴反馈、教师反馈、比赛结果。
7. **语言模块只回答两件事**：自然度、词汇复杂度/贴切度；不做逐句批改、不评发音。
8. **不要重新引入 PDF JS 交互**；如要实验，放 `experiments/`，不要挡主路径。

### 协作提醒

- 学生报告默认**叙述式**；不要先做 dashboard。
- 不要加评分/能力带/CEFR/排名；评价和打分留给教师/人类。
- 先确认输出形态（PDF 静态 / HTML 互动）和页数，再动手。
- 涉及阅读器/浏览器环境，先验证再演示；不稳定就回退静态 PDF + HTML。
- 用户说话直接、简短；“先不做了”是止损信号，不是继续加功能。

---

## 5. OO1 数据快照

来自 `1116demo/docs/cases/oo1-s1-discourse.json` + `oo1-s1-labels.json`（labels-v1，31 节点）：

- 规模：31 节点 / 29 边 / 深度 7 / 前提起点 18 / 主结论 #29 入边 6。
- CREI：C12 / R12 / E2 / I5。
- 链：17 条；完整 6；断 11；断点集中在 #6/#7/#8。
- 覆盖：impact 5/31（16.1%）；evidence 2/31（6.5%）。
- 隐前提：2（#30/#31）；攻击边：1（#3→#2）。
- 篇幅：程序性 20%、学生压力 33%、不平等 21%、可行性 12%、现状 9.5%、权衡 2.4%。
- 语言：1,075 词；309 词型；TTR 0.287；MTLD 49.2；实词密度 49.3%；平均句长 27.6；近似从句/句 3.62；语法/用法标注 7；ASR 5（godfather→gaokao、bill call→education、lab vise→lab mice、side of health→side of the house、golf→gaokao）。
- 回应：可识别 4 次；明确引用 0；预判 1 / clash 2 / weigh 1；覆盖 OG1 4 个主 claim 中的 3 个（#13/#14/#27），#3 未回应；相关节点约 190 词（17.7%）。
- 职责（OO1）：回应首相“部分”、建立 burden“出现”、实质论点“出现”、impact“出现”、结构预告“出现”、为 OO2 留线“部分”、POI“未采集”。

> 生产 8 席版 OO1 是 12 节点（labels-v2-zh-en）。指标数字会随粒度变化；报告里要写清用的是哪一版。

---

## 6. 怎么运行 / 重建

**看网页版**

```bash
cd /home/lulu444/LuBP
python3 -m http.server 8088 -d report-design
# 打开 http://127.0.0.1:8088/student-report-oo1.html
```

必须从 `report-design/` 作为根目录服务，否则 `graphs/` 和 `assets/` 会 404。

**重建 PDF**

```bash
cd /home/lulu444/LuBP/report-design
python3 build_pdfs.py
```

会生成：

- `student-report-oo1.pdf`（5 页）
- `sample-oo1.pdf`（6 页）
- `graph-oo1-large.pdf`（1 页横版）

脚本用 Playwright 的 Chromium headless shell；路径变了就设 `CHROME_PATH`。

---

## 7. 下一步（按优先级）

1. **接实时数据**：把 `student-report-oo1.html` 里硬编码的 `NODES` 换成管线输出（`step10` + labels + roles），让报告可批量生成。
2. **补 gaokao 的全场交锋图**：现在 HTML 的 4 条交锋是人工对照 OG1 标注的；等 `interactions.json` 跑出来，替换成真实的 clash/rebuttal/weigh。
3. **统一粒度**：决定报告用 31 节点还是 12 节点；如果换，所有数字和 `KEY.md`/HANDOFF 的示例同步更新。
4. **语言模块自动化**：TTR/MTLD/句长/填充词/语法标注从脚本出；LLM 只做“贴切度”的典型问题归纳。
5. **部署**：把 HTML 放到课程/公网地址，PDF 里的“网页版”提示换成真实链接/二维码。
6. **可选**：音频模块（发音/节奏/停顿）；当前明确不在范围。

---

## 8. 坑与注意事项

- **PDF JS 只在 Chromium/Adobe Acrobat 生效**；Firefox PDF.js、Okular、系统预览只显示静态。不要再把交互 PDF 当默认方案。
- **本机 Chrome for Testing 打开 PDF 会崩**（“Aw, Snap”，普通 PDF 也会）。生成 PDF 用 headless shell；演示用正常浏览器/Acrobat。
- **ASR 噪声**：godfather/golf → gaokao，lab vise → lab mice，side of health → side of the house；语言评分前先剔除。
- **节点数不代表论证质量**：31 vs 12 是切分粒度；只看链是否闭合、impact 是否落地。
- **不要写 DSH memory**：本会话是 OpenCode；之前误写到 `~/.dsh/memories`，已撤回。项目记忆以本文件 + `report-design/` 为准。
- **不要加**：评分、能力带、CEFR、排名、同伴/教师/比赛结果。
- **不要在 PDF 渲染交锋图**；交锋图只在 HTML。

---

## 9. 下次开场建议

> 读 `/home/lulu444/LuBP/HANDOFF.md` 和 `report-design/BP-REPORT-FRAMEWORK.md`。
> 当前任务是：把 `student-report-oo1.html` 的硬编码 `NODES` 换成管线数据，并补 gaokao 全场交锋图。
> 不要改 PDF 静态 / HTML 互动的分工；PDF 不渲染交锋图；先确认用的是 31 节点还是 12 节点。

---

## 10. 记忆说明（为什么 DSH 面板里看到）

`dsh-memory-evolve` 是 **DSH** 的记忆插件；当前会话是 OpenCode。我误用了它的 `MemoryStore` 把四条内容写进 `~/.dsh/memories`，所以会出现在 DSH 面板里。

已经处理：

- 主轨条目已删除；
- 归档副本也已清理；
- `~/.dsh/memories` 里不再有 LuBP 相关内容。

LuBP 的项目记忆以后**以本文件 + `MEMORY.md` + `AGENTS.md` 为准**，不要写 DSH 面板。用户之后会挂一个 OpenCode 的记忆插件，届时再迁移。
