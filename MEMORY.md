# LuBP · 本地记忆（OpenCode）

> 更新：2026-11-25
> 项目级 handoff：`HANDOFF.md`；报告框架：`report-design/BP-REPORT-FRAMEWORK.md`。
> 这份文件是 OpenCode 会话的本地长期记忆；不要写到 DSH 的 memory 面板。

## 用户协作偏好

- 面向学生/读者的报告：**叙述式、连贯文字优先**，少用模块化 dashboard/表格堆砌。
- 数据要**量化、可定位到节点编号或逐字原句**；评价、打分、排名留给人类。
- **不要**能力带（A/B/C/D）、CEFR、评分、排名、judgement。
- **PDF**：静态、可打印，正文 ≤5 页 + 图 1 页；只放静态论证图，**不渲染交锋图**。
- **HTML**：承载点击展开、泳道筛选、交锋图等互动。
- 审美：纸张底色、衬线标题、引文、note；避免“平台演示感”。
- 方案依赖特定阅读器/环境时，先说明限制并验证；不稳定就回退“静态 PDF + HTML 互动”。
- 用户说话直接、简短；“先不做了”是止损信号，不是继续加功能。

## 当前交付（report-design）

- `student-report-oo1.html`：网页互动版（31 节点点击、泳道筛选、交锋图）。
- `student-report-oo1.pdf`：学生版 5 页静态 PDF；只放论证图，不含交锋图。
- `student-report-oo1-print.html`：PDF 的 A4 分页源文件。
- `sample-oo1.html/pdf`：数据/平台版（五模块数据表 + 图，6 页）。
- `BP-REPORT-FRAMEWORK.md`：报告框架 v2（五模块 + 四段式）。
- `graphs/oo1-lanes.html`：B 版原版交互图（拖动/缩放/中英文标签）。
- `build_pdfs.py`：重建三个静态 PDF。
- `experiments/pdf-interactive/`：早期 PDF JS 交互实验，未采用。

## 关键决定

1. 学生版是叙述式，不是模块 dashboard。
2. 不评分、不排名、不预测胜负；不加能力带/CEFR/总分。
3. 每个判断尽量带节点编号或原句；没有证据写“未采集”。
4. PDF 静态、HTML 互动；PDF 不渲染交锋图，并写明网页版可点击。
5. 正文 ≤5 页；图另算。
6. 不渲染同伴反馈、教师反馈、比赛结果。
7. 语言模块只回答自然度、词汇复杂度/贴切度；不做逐句批改、不评发音。
8. 不要重新引入 PDF JS 交互；实验放 `experiments/`。

## 技术教训

- **PDF JS 只在 Chromium / Adobe Acrobat 生效**；Firefox PDF.js、Okular 只显示静态。
- 本机 Chrome for Testing 打开 PDF 会崩（“Aw, Snap”，普通 PDF 也会）；生成 PDF 用 headless shell，演示用正常浏览器/Acrobat。
- ASR 噪声：godfather/golf → gaokao，lab vise → lab mice，side of health → side of the house；语言评分前先剔除。
- 节点数不代表论证质量：31 vs 12 是切分粒度；只看链是否闭合、impact 是否落地。
- 不要把 LuBP 记忆写到 DSH；本地以本文件 + `HANDOFF.md` 为准。

## OO1 数据快照

- 31 节点 / 29 边 / 深度 7；C12 R12 E2 I5；17 条链 6 条完整；5 impact / 2 evidence。
- 篇幅：程序性 20%、学生压力 33%、不平等 21%、可行性 12%、现状 9.5%、权衡 2.4%。
- 语言：1,075 词；TTR 0.287；MTLD 49.2；平均句长 27.6；语法标注 7；ASR 5。
- 回应：4 次可识别；明确引用 0；clash 2 / weigh 1；覆盖 OG1 4 个主 claim 中的 3 个。
- 数据源：`1116demo/docs/cases/oo1-s1-discourse.json` + `oo1-s1-labels.json`（labels-v1，31 节点）。
