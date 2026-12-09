# 任务卡（交接给下游执行 agent）

> 更新：2026-11-18 · 维护：指挥
> 本文档只定义**做什么、做到什么算完**。执行由更小的 agent 分步完成。

---

## NEXT（2026-11-25 盘点：今天的 + 存量的一起）

> 状态来源：今天的几项是实做结果；存量的 A/B 项做了一次代码核对（grep 证据写在「核对」列），
> 核不到的标「待确认」，不猜。

### P0 现在做（有先后）

| # | 动作 | 状态 | 核对 |
|---|---|---|---|
| 1 | **E1 实验**：OO1「step2 新 + step4 旧」跑一次（约 80s），补 2×2 归因表缺的那格 | ⬜ 待跑 | — |
| 2 | **Batch 1 落地**：canonical 换 step2/step4 判据；`runner.py` 加 G1–G4/G11/G13；step11 改确定性 | ⬜ 待用户点头 | 计划见 `docs/AM-QUALITY-PLAN.md` |
| 3 | **验收**：3×OO1 + 1×CO1 过 Q1–Q6 六道闸门 | ⬜ | 阈值见计划 §3.1 |
| 4 | **重跑 7 席**（CG1 可不动）+ 重出 8 页 + 交锋图 | ⬜ | — |
| 5 | **拍板**：OO1 房间里是 12 节点人工监督版，重跑会覆盖 | ⬜ 待定 | — |
| 6 | `?focus=` 做进 `seats.html`（每席一个「交锋」入口） | ⬜ 小活 | 现已支持手写 URL |

### P1 存量未完成（按价值排，不是按编号）

| 项 | 一句话 | 状态 | 核对 |
|---|---|---|---|
| **A2 计时器** | 每段发言倒计时、剩 60s 变红 | ⬜ | ⚠️ 任务卡写的 `join.js` **已不存在**（UI 已拆成 `rec.js`/`room.js`/`seat.js`），需重写范围 |
| **A5 并发与幂等** | 同席位重复上传只留一条转写；连点分析只排一个 job | ⬜ | `server/app.py` 无 `lock`/`idempot` |
| **A6 部署固化** | systemd + 内存上限 + 日志轮转 + 重启自恢复 | ⬜ | 仓库里**没有** `.service` 文件 |
| **A7 8 端联调与彩排** | 4 台以上走完 建房→发言→转写→分析→反馈 | ⬜ | 无 `docs/REHEARSAL.md` |
| **A4 大屏改版** | 8 席分「分段进度 + 选中态」 | ⬜ | `room.html` 无分段结构 |
| **B1 与历史案例对拍** | 拿旧案例回归，防"越改越差" | ⬜ 待确认 | 本轮未动 |
| **B2 评分口径落地** | 评委按席位打分、不判胜负 | ⬜ 待确认 | 本轮未动 |
| **B3 结果缓存** | 同文本不重复调用 | 🟡 部分 | `am12/runner.py` 有 `use_cache`，`pipeline/analyze.py` 无 |
| **B4 失败降级** | 单步失败不拖垮整份 | 🟡 部分 | `runner.py` 已有 `degraded`（6 处） |
| **B5 并发约束** | 限制同时跑的分析数 | ⬜ 待确认 | 本轮未动 |
| **B6 反馈质量评测集** | 人工标注集 + 打分脚本 | ⬜ | 与本轮 N9 的六道闸门相邻，可合并设计 |
| **N5 治理项** | 不改管线也能做的清理 | ⬜ 可选 | — |
| **N6 话语结构优先** | 时间顺序作 soft prior | 🟡 已实验未落地 | S1 实验证明有效（见 `docs/cases/oo1-s1-discourse.json`），但属于渲染+排序口径，尚未进 canonical |
| **N10 反思项** | 数据自相矛盾怎么更早发现 | ⏸ 待激活 | 等用户要求 reflect 时再做 |

### 已作废 / 已并入（别再单独派）

| 项 | 处置 | 依据 |
|---|---|---|
| **A3 POI v1** | ❌ 作废 | 品牌统一 AMdebate 时决定「POI 全线移除」 |
| **N1 BUG-001（主结论误选）** | → 并入 N9/Batch 1（step4 判据 + G11） | `AM-QUALITY-PLAN.md §4.2` |
| **N2 BUG-002（step11）** | → 并入 N9/Batch 1（改确定性） | `§4.3` |
| **N3 BUG-003（step2 合并过度）** | → 并入 N9/Batch 1（换判据 + G1–G4） | `§4.1` |
| **N7 结构预告提示词** | ✅ 完成（未接报告生成器） | `docs/REPORT-PROMPT.md` |
| **N8 8 席 + 交锋图** | ✅ 完成 | `seats.html` / `clashes.html` |
| **N4 渲染改版** | 🟡 预览与 8 席已上线；**正式 `pipeline/am12/render.py` 未改**（需点头） | `tools/lane_render.py` |

> 计划全文：`docs/AM-QUALITY-PLAN.md`
> 今日交接：`docs/HANDOFF-2026-11-25.md`
> 文档索引：`docs/README.md`

## 0. 全局约束（每个 agent 必读）

1. **只改自己任务卡里列出的文件**。要动别的，先报指挥。
2. **不改契约**。两线唯一契约是 `analyze_speech(text, role, motion) -> dict`（见 `ARCHITECTURE.md §2`）。
3. **验收必须给证据**：命令输出、JSON 片段、或截图路径。不接受"应该可以"。
4. **不碰服务器上的其他服务**：8000（ielts-coach）、8090（feishu-overleaf）。
5. **不启停 8011**，除非任务卡明确要求；当前状态：**已停止，目录 `/opt/1116demo` 保留**。
6. 本地仓库：`/home/lulu444/LuBP`；demo 目录：`1116demo/`。

---

## A 线：交互服务器

### A0 ✅ 契约冻结

- **产出**：`ARCHITECTURE.md §2–§4`
- **状态**：已完成，只读

### A1 ✅ 8 席改造

- **产出**：`server/rooms.py`（`DEFAULT_SEATS`）、`pipeline/analyze.py`（`STANCES`）、`server/static/join.html`、`room.js`
- **状态**：代码完成，**未在服务器验证**
- **验收**：`create_room()` 返回 8 席；下拉框 8 项；`ROLE_LABEL` 8 项

### A2 ⬜ 计时器（⚠️ 范围已过期：`join.js` 不存在，见 NEXT）

- **目标**：每段发言默认 420 秒，显示剩余时间；剩 60 秒变红；到 0 提示但不强制停止
- **输入**：`join.js` 现有 `startedAt` / `tick`
- **输出**：剩余时间显示 + 到点提示（震动/文字）
- **改动范围**：`server/static/join.js`、`join.html`
- **验收**：把总时长改 10 秒测试，10 秒后出现提示，录音不中断

### A3 ❌ POI v1（已作废：品牌统一时决定 POI 全线移除）

- **目标**：反方在对方发言期间请求 POI；发言者接受/拒绝；接受后 15 秒录音并转写；按时间戳插回对方全文
- **规则**：第 1 分钟与最后 1 分钟不可请求；每段发言最多接受 1 次；超时 15 秒自动结束
- **数据模型**：`Room.pois: [{id, from, to, at_sec, state, transcript, duration_sec}]`
- **接口**（新增，不改旧接口）：
  - `POST /api/rooms/{code}/poi/request` `{from, to, at_sec}` → `{poi_id}`
  - `POST /api/rooms/{code}/poi/{poi_id}/respond` `{action: accept|decline}`
  - `POST /api/rooms/{code}/poi/{poi_id}/audio`（multipart）→ `{transcript}`
  - `GET /api/rooms/{code}` 返回值增加 `pois[]`
- **改动范围**：`server/rooms.py`、`server/app.py`、`server/static/join.js`、`join.html`、`room.js`
- **依赖**：A1
- **验收**：两台设备跑一次"请求 → 接受 → 录 15 秒 → 出现转写"；再跑一次"拒绝"，两条记录都在 `pois[]` 里；保护期请求被 400 拒绝

### A4 ⬜ 大屏改版（借 judge-debate）

- **目标**：8 席位从"平铺卡片"改为"分段进度 + 选中态"
- **参考**：`/home/lulu444/kodwa/coding/judge-debate/src/components/RoleSteps.tsx`、`TranscriptSection.tsx`
- **要求**：左栏对方全文，右栏该席位的中文反馈；不引入 React，保持原生 JS
- **改动范围**：`server/static/room.html`、`room.js`、`style.css`
- **验收**：8 席可点选；选中席位显示全文 + 反馈；1280px 宽不溢出

### A5 ⬜ 并发与幂等

- **目标**：同一席位重复上传不产生两条转写；两人同时上传不互相覆盖；重复点分析不重复排队
- **做法**：房间级锁 + 客户端幂等键（role + 开始时间）；`state == transcribing` 时拒绝新上传
- **改动范围**：`server/app.py`、`server/rooms.py`
- **验收**：脚本并发 2 个上传，最终 transcript 只有 1 条；连点 3 次分析只有 1 个 job

### A6 ⬜ 部署固化

- **目标**：重启服务器后自动恢复；日志可查；内存不爆
- **内容**：systemd unit（`MemoryMax=1300M`）、`HF_HUB_OFFLINE=1`、`ASR_WARMUP=1`、固定隧道或 tailscale HTTPS、日志轮转
- **参考**：`docs/DEPLOY.md`
- **验收**：`systemctl restart` 后 30 秒内 `/health` 正常；`journalctl -u` 有启动日志

### A7 ⬜ 8 端联调与彩排

- **目标**：8 台设备（至少 4 台）走完 建房 → 加入 → 发言 → 转写 → 分析 → 反馈
- **产出**：`docs/REHEARSAL.md`（步骤 + 故障演练 + 回滚）
- **验收**：全程录屏 + 8 份分析 JSON 存到 `data/runs/<date>/`

---

## B 线：分析管线

### B0 ✅ Schema 与编排冻结

- **产出**：`pipeline/analyze.py`、`pipeline/prompts/`
- **状态**：已完成；`python -m pipeline.selftest` 通过
- **评分口径**：仅 `logic / evidence / impact`，**不采用** judge-debate 的 16 项

### B1 ⬜ 与历史案例对拍

- **目标**：证明新管线对 OG1/OO1/OG2 的输出没有结构退步
- **基准**：`argument-mining/OG1_argument_mining.json`、`OO1_*`、`OG2_*`
- **方法**：同一份原文跑 fast-v1，比较
  - 组件数（允许 ±30%）
  - 主结论语义是否一致（人工判定）
  - 隐性假设数量（允许 ±1）
  - impact 是否都带 stakeholder
- **产出**：`docs/REGRESSION.md`（表格 + 结论）
- **验收**：3 个案例全部有结论；不一致处写明原因

### B2 ⬜ 评分口径落地

- **目标**：把 logic / evidence / impact 三项写成可判定的档位描述，减少 LLM 随意给分
- **产出**：`pipeline/prompts/scoring.md` + 在 `feedback.md` 中引用
- **验收**：同一段文本跑 3 次，总分极差 ≤ 1.5

### B3 ⬜ 结果缓存

- **目标**：同一 `(text, role, motion, prompt_version)` 不重复花钱
- **做法**：`sha256` 键 → `pipeline/data/cache/{hash}.json`；命中直接返回
- **改动范围**：`pipeline/analyze.py`（新增装饰层，不改内部步骤）
- **验收**：第二次调用 0 次 LLM（用日志或耗时 <1s 证明）

### B4 ⬜ 失败降级

- **目标**：LLM 完全不可用时，页面仍有内容可看
- **做法**：捕获异常 → 返回 `degraded: true` + 原文 + 空结构 + 一句"分析服务暂不可用"；不抛 500
- **改动范围**：`pipeline/analyze.py`、`server/app.py`
- **验收**：把 key 改错后上传，页面显示降级提示而不是报错白屏

### B5 ⬜ 并发约束

- **目标**：管线层自带串行/限流，不依赖调用方
- **做法**：模块级 `threading.Semaphore(1)` + 超时
- **验收**：并发 4 个调用，总耗时不爆炸，无 429

### B6 ⬜ 反馈质量评测集

- **目标**：能回答"反馈到底好不好"
- **内容**：10 段真实发言（可来自 `debate_transcript.json`），人工给"可执行性 / 引用准确性 / 不空洞"三项 1–5 分
- **产出**：`docs/EVAL.md` + 打分表
- **验收**：平均分 ≥ 3.5；低于 3 分的样本写明原因

---

## 依赖与顺序

```
A1 ──▶ A3 ──▶ A7
A2 ──▶ A4 ──▶ A7
A5 ──▶ A7
A6 ──▶ A7

B1 ──▶ B2 ──▶ B6
B3, B4, B5 可并行，互不依赖
```

**可立即开工**：A2、A5、B1、B3、B4、B5（互不依赖）
**需串行**：A3 依赖 A1；A7 依赖 A2–A6

---

## vNext（下一版待办）

> 来源：2026-11-25 Gaokao 场真实数据复核。详细复现与证据见 `docs/BUGS.md`、判定清单见 `docs/CASES.md`。

### N1 🟡 BUG-001：B 线主结论误选“程序性/元主张”（→ 并入 N9 Batch 1，见 `AM-QUALITY-PLAN.md §4.2`）

- **改哪**：canonical prompt `/opt/1116demo/argument-mining-pipeline/argument_mining.py`
  （`step4_identify_conclusion` / `step10_build_graph` 的规则）
- **改什么**：加入“主结论必须优先实质政策主张；程序性/赛制/举证责任评价只能作为旁支”的规则；
  再补一条“实质论点必须全部连到主结论”（当前对照版里“不平等”仍挂在 burden 支线）
- **验收**：
  - 8 席重跑，逐席 `roles.position.text` 都是实质主张；
  - `docs/CASES.md` CASE-001 判定清单 6 条全过；
  - 更新 `PROMPT_VERSION`，`analysis_meta.prompt_version` 变化可见
- **证据基线**：`docs/cases/oo1-before.json`（错）vs `docs/cases/oo1-after-prompt-rule.json`（对）

### N2 🟡 BUG-002：step 11 传递约简（→ 并入 N9 Batch 1，改确定性，见 `§4.3`）

- **改哪**：`pipeline/am12/runner.py` step 11
- **改什么**：直接用确定性 `_transitive_reduction` 的结果；LLM 只（可选）写 `removed_edges[].reason`
- **验收**：8 席 `steps_failed` 为空；`reachability(reduced) == reachability(edges)`、`acyclic(reduced)`

### N3 🟡 BUG-003：step 2 合并过度（→ 并入 N9 Batch 1，见 `§4.1`；单点实验见 `docs/cases/co1-step2-fix.json`）

- **改哪**：`argument-mining-pipeline/argument_mining.py` 的 step2 合并提示词
- **改什么**：只合并同义复述；禁止 claim 与其 premise 合并；合并组 ≤ 3；
  加质量闸门（深度 ≥ 3、组件/节点 ≤ 2.0、最大合并 ≤ 3），不达标重跑 step2
- **验收**：8 席重跑后 `docs/CASES.md` CASE-003 的 5 条清单全过；
  OO1 的可行性链/不平等链在图上能看到中间节点
- **证据基线**：`docs/BUGS.md` BUG-003 的全席对比表

### N4 🟡 渲染：结论在顶部 + 全矩形 + 文字/CREI（预览与 8 席已上线；正式 `render.py` 未改）

- **改哪**：`pipeline/am12/render.py`（正式）；预览器在 `tools/lane_render.py`
- **视觉规则**：以 `tools/lane_render.py` 顶部 docstring 为**唯一真源**，此处只留摘要：
  1. 所有节点**同一种矩形**，不用颜色/形状区分角色；
  2. 区分只靠文字：`C/R/E/I` 字母 + ≤15 字中文概括（两行内，尽量一行）；
  3. 边一律带箭头；虚线 = attack；
  4. 结论在最上面（`y = 80 + level*160`，不再倒着画）；
  5. 与结论不连通的组件单独一行「旁支」，用虚线分隔。
- **CREI**：`C` 主张 / `R` 推理 / `E` 证据 / `I` 影响；图上一律标字母，
  页头给一行很小的覆盖统计（OO1：C12 R12 E2 I5）
- **预览**：`https://am.luluya4.xyz:28443/static/cases/oo1-s1-rect.html`
  - 标签数据：`docs/cases/oo1-s1-labels.json`（LLM 生成，可人工改）
  - 生成：`python -m tools.oo1_labels` → `python -m tools.rect_render`
- **阅读顺序 = 发言顺序（2026-11-25 三轮定）**：`00 开场（旁支，灰显）` → 路线图条 `#5`
  → 01 可行性 → 02 学生压力
  → 03 不平等 → 04 现状可取 → 05 利弊权衡 → 主结论条 `#29`。
  旁支按发言顺序放最上面，不因为「不进结论」就丢到末尾。
- **路线图条**：被 ≥2 条带子树的论点共同支撑、又直接进结论的节点（OO1 的 `#5`），
  **按它实际被说出的位置放在开头**（开场之后、论点线之前），不放到末尾当「汇总」——
  否则读者读到它时整段论证已经讲完，纵向读序就断了。
  三条支撑线用右侧导流条**向上**汇入条子下边缘；`#5 → #29` 走最外侧一路到底；
  直接进结论的侧支（`#16/#20/#30/#31/#28`）用第二条导流条**向下**汇入结论条。
- **纵向折叠**：`--max-rows N`，某列超过 N 个就折成多子列并画「并列 N」虚线框。
  默认 `0`（不折）；建议阈值 6。折叠会把高度换成宽度，全图缩放后字号变小，慎用。
- **元标签（左侧栏目）**：索引 9.5px 淡色、名称 13px 600、副标题 9.5px（`#head 收口标签 · 组件数`）、
  栏目与卡片之间一条 1px 竖细线；GUTTER 194px，保证中英文副标题都不压卡片。
- **交互（2026-11-25 定）**：
  - 点卡片 → **卡片右侧浮出原文**（自动避让边界，点空白关闭），同时侧栏显示概括/原文/上下游；
  - 右上角 `中文 / EN` **只切标签**：卡片概括、泳道名、副标题、路线图/结论条、CREI 图例名、
    侧栏概括与上下游列表；**原文永远不译**。
  - 英文标签存放：`docs/cases/oo1-s1-labels.json` 的 `label_en`（31 条手写）与 `line_en`（claim_line→英文）。
- **待做**：样式搬进 `render.py`（要点头）；折叠泳道（8 席数据出来再定）

### N5 ⬜ 治理项（可选，不改管线也能做）

- `/review` 对“position 疑似元主张”标黄（关键词：motion / burden / unbalanced / 举证责任）
- `/b` 把 `degraded` 文案改成“已用确定性传递约简”，避免误读成图有问题

### N6 ⬜ 话语结构优先（时间顺序作为 soft prior）—— 结构性升级

- **设计哲学与 rationale**：`docs/DISCOURSE-RATIONALE.md`（为什么“先话语、后逻辑”，边界在哪）
- **为什么合并到一条**：`BUG-001` 和 `BUG-003` 是同一个缺失——管线不使用组件的**位置/段落归属**，
  而 step 1 的 id 顺序本来就带着这个信息，step 2 一合并就永久丢失
- **改哪**：`argument-mining-pipeline/argument_mining.py` 的 `step2_merge_components` / `step4_identify_conclusion`
  （+ 后续可选 `step5` / `step10` 的跨段连边）
- **改什么（S1 最小集）**：
  1. step2 只合并**同义复述**，禁止因果链 / 并列枚举 / claim+premise 合并，单组 ≤ 3；
  2. step4 加**位置先验**：开场程序性话语（motion / burden / unbalanced）不作结论；
     收束段（`even if …, not enough to outweigh` / `therefore`）优先；
  3. roadmap 句（“there are three burdens …”）标为结构预告，不与它枚举的条目合并
- **不做**：硬按时间排序（会画错 rebuttal 回溯与嵌套引用）
- **验收（OO1 单席已跑通，见下）**：
  - 结论词位置 > 85% 且非程序性
  - 组件/节点 ≤ 1.5、最大合并 ≤ 3、最长链 ≥ 4
  - `docs/CASES.md` CASE-004 四条全过
- **证据**：`docs/cases/oo1-s1-baseline.json`（现行）、`docs/cases/oo1-s1-discourse.json`（S1）；
  复跑：`python -m tools.oo1_discourse_probe --variant s1 --out <path>`（只 monkeypatch，不改 canonical）
- **预览**：
  - 矩形/CREI 版：`https://am.luluya4.xyz:28443/static/cases/oo1-s1-rect.html`
  - 旧渲染对照：`https://am.luluya4.xyz:28443/static/cases/oo1-s1-graph.html`
- **已知残留（进 S2 再解）**：
  - roadmap 节点（“三个 burden”）成了三个分支的汇合点，而不是纯标注 → 分支逻辑上仍绕了一层；
  - 开场 meta 那 4 个组件与结论无连接，渲染上归入 `00 开场` 泳道灰显；
    **不标 framing**（2026-11-25 定：结构预告只在报告里评，见 N7）；
  - 31 个节点需要渲染折叠，否则手机端不可读

### N10 ⬜ 反思项：数据自相矛盾，怎么更早发现（待激活）

- **状态**：只登记，**等用户明确要求 reflect 时再一起做**。
- **触发事件**：`roles`（claim/mechanism/impact）与 step1 的 role 在 OO1 的 12 个节点里
  有 3 个真冲突（`#10` `#19` `#23`），是用户看出来的，不是系统报出来的。
- **要回答的问题**：
  1. 这类「同一份数据里两套标注互相矛盾」当时有哪些信号？（同一 id 两处角色不一致、
     节点 type 全是 `premise`、`claim_line` 与 roles 分组成员数不匹配……）
  2. 哪一步本该发现它？（渲染前的一致性校验？selftest？还是 12 步之间的字段交叉检查？）
  3. 能不能做成一条**自动断言**，进 `pipeline/am12/selftest.py`，让"两套标签打架"直接测试失败？
  4. 当时为什么没发现：一直在看"图好不好看"，没有对数据做交叉验证。
- **产出**：一条可执行的一致性检查 + 一条 checklist（新数据入库前跑什么）。

### N9 ⬜ 让 argument mining 稳定产出「OO1 级」结果（设计 → 落地 → 重跑）

- **背景**：OO1 的 S1 实验（`docs/cases/oo1-s1-discourse.json`）31 节点 / 深度 7 / 12 步全通，
  质量明显高于现行 canonical 的 11–12 节点 / 深度 3。CO1 的 step2 单点实验（`docs/cases/co1-step2-fix.json`）
  也把 5 节点 / 深度 1 拉到 15 节点 / 深度 3。说明**瓶颈在 prompt 判据，不在模型能力**。
- **分三步，不要跳**：
  1. **区分**（本阶段）：把 OO1 的结论按 step 拆开，逐条写清「现行 canonical 怎么写 / OO1 试出来该怎么写 /
     为什么 / 怎么验收」。产出 `docs/AM-QUALITY-PLAN.md`，明确哪些是实验、哪些要进 canonical。
  2. **改管线**：按计划改 `/opt/1116demo/argument-mining-pipeline/argument_mining.py`（canonical 真源），
     并同步 `runner.py` 的硬闸门（角色校验、单组 ≤3、深度/组件比下限、代表节点取 claim 不取 `ids[0]`），
     更新 `PROMPT_VERSION`。改前留备份。
  3. **重跑**：先单席（CO1）复验，再批量；OO1 房间里是 12 节点人工监督版，**是否覆盖需单独拍板**。
- **ODoD**：同一席跑三次，节点数波动 ≤15%、深度 ≥3、组件/节点 ≤1.2、12 步无 degraded。
- **分工**：设计由一个 subagent（counselor 角色，deepseek flash）产出；落地与验收由主 agent 做。

### N8 ✅ 8 席全量渲染 + 跨辩手交锋图（2026-11-25）

- **产出**
  - `tools/render_seats.py`：读房间 JSON → 每席标签（中文概括/英文/CREI）→ 泳道图。
    标签缓存 `docs/cases/seats/labels-{SEAT}.json`，加 `--relabel` 才重生成。
  - `tools/clash_extract.py`：一次 LLM 抽跨席 claim 关系（attack/answer/concede/extend），
    落盘 `docs/cases/clashes.json`（21 条，0 条被丢弃）。
  - `tools/clash_render.py`：8 列时序交锋图，悬停聚焦、只看攻击、点卡片看原文。
  - 线上：`/static/cases/seats.html`（索引）、`seat-{OG1..CO2}.html`、`clashes.html`
- **口径**：8 席 = 房间里那份（OO1 是 12 节点监督版），不是 31 节点的 S1 实验版。
- **验收**：8 页全部 200；元标签不压卡片；`clash` 页 30 张卡 / 21 条关系，悬停高亮 3 条、其余变暗。

### N7 ✅ 报告提示词：结构预告（signposting）（未接报告生成器）

- **定点**：不进论证图（已定），只在最终辩论报告的「结构与铺陈」一节评。
- **产出**：`docs/REPORT-PROMPT.md`（提示词 + 输出 JSON + OO1 验收基准）——**已落盘**
- **口径**：
  - 结构预告 = 对自己**怎么讲**的承诺（"I will make three points…"）；
    区别于 framing（改写评判标准）和普通论点（对世界的主张）；
  - 归属「结构 / 表达」维度，**不参与论证强度**；
  - 三层评分：有没有预告 → 有没有兑现（delivered / missing / drift / reorder）→ 是否降低理解成本；
  - 必须写出「预告放大缺口」的那一面，不能只夸结构清晰。
- **验收（OO1）**：`has_roadmap=true`，quote_id=`#5`，
  delivered=可行性(#9–13)/必要性(#26–27)/危害(#21–25)，
  drift=学生压力(#14–20,#30,#31)，`cost_of_promise` 指出第三项偏薄。

---

## 交接模板（下游 agent 回报格式）

```
任务：A3
改了什么：server/app.py 新增 3 个路由；rooms.py 增加 pois[]
证据：<命令输出 / JSON 片段 / 截图路径>
验收结果：通过 / 未通过（原因）
遗留：<需要指挥决策的点>
```
