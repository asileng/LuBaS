# Gaokao 场 · 转写修复工作稿（2026-11-18）

> 目的：原始 ASR 有「上一段收尾落进下一段」「网络中断」「手机补录」三类问题。
> 这里按席位归档，做归位 / 拼接 / 清洗，最后回灌线上 8 个轮次并重跑 B 分析。
> 标注约定：`[…?]` = 我听不准、需要你确认；`[补]` = 从别的段/手机录音接回来的内容。

## 席位进度

| 席位 | 角色 | 来源 | 状态 |
|---|---|---|---|
| OG1 | 正方一辩 | 线上 console 录音（223.7s / 511 词） | ⬜ 待你发 / 用线上原文 |
| OO1 | 反方一辩 | 线上 console（397.7s / 1218 词，开头混入 OG1 收尾 ≈130 词） | ⬜ |
| OG2 | 正方二辩 | 线上 console（331.7s / 675 词，结尾混入 OO2 开场） | ⬜ |
| OO2 | 反方二辩 | 线上 console（277.1s / 465 词） | ⬜ |
| CG1 | 正方 extension | 线上 console（241.6s / 619 词） | ⬜ |
| CO1 | 反方 extension | 线上 console（390.4s / 747 词） | ⬜ |
| CG2 | 正方总结（四战场） | 手机补录（线上只有 15 词残片） | ✅ 已收（见下） |
| CO2 | 反方总结 | 手机补录（线上只有 7 词残片） | ⬜ |

---

## CG2 · 正方总结（用户提供文本，2026-11-25）

### 整理版

All right, the first question is about the test. We believe that the test standard today is not
practical — for students to be tested fairly and more specifically in the AI era, and if we want
them to see jobs in the future, we want them to get practical material resources in the future, so
that it is beneficial to students in a practical way. We need to change. That's why we ask for more
reforms to the Gaokao system.

The opposition side have mentioned that they care about the development of China, and I believe the
development of China actually requires new talented people.

OK, now the second clash of today. It is about the benefits and the necessity. We believe that it is
necessary and beneficial for the students today if we can reform the Gaokao, because at least we can
improve the health condition and the mental health condition of the students; at least we can
[free?] them from one test, one score that decides their whole learning process and their efforts,
and we can give them more chances. So they don't have to be that anxious about their scores, and
their parents don't have to push them too hard — that's our second clash today.

The third clash today is about fairness. The opposition claims that the Gaokao system is actually the
fairest way to select talented people, or to give poor children a chance to get into [Harvard?], to
get to university, and to see a bigger world. But actually we already emphasized that students in
developed areas and students in developing areas are unequal even under the Gaokao system — its
procedural fairness is being eroded in the first place. And adding some more chances to that will
actually [alleviate?] the pressure. So that is our third clash today.

And now comes the fourth clash, the most important clash — it is about the feasibility. To talk about
feasibility means to talk about the sacrifice of time, of resources and people, and we need to…
[录音到此中断]

### 改动清单

- `AR` → `All right`；`Wea our beliefs` → `We believe`
- `gco system` / `g` → `Gaokao system` / `Gaokao`（全篇统一）
- `second/third/fourth clashes` → 统一单数 `clash`，按“第二/三/四战场”分段
- `served classsh` → `third clash`（原文自己说了 “that is our … clash today”）
- `visibility` → `feasibility`（后半句紧跟 “sacrifice of time, of resources and people”，且第四个战场讲可行性）
- `Test A1score` → `one test, one score`
- `amim a sudden pressure` → `[alleviate?] the pressure`（**最不确定的一处**）
- 结尾 `we need to.` 后面没有内容 → 标为录音中断，等你补手机录音后半段

### 拿不准（请确认）

1. `for students to test fairly and more specific AI era` → 我写成 `tested fairly and more specifically in the AI era`。
2. `get into a heart` → 我猜是 `get into Harvard`，也可能是 `get into a higher` / 别的学校名。
3. `adding some more chances … will actually amim a sudden pressure` → 我暂写 `alleviate the pressure`，但语义上也可能相反（`amplify`）。
4. 这段是否就是 **CG2**（正方最后一位总结）？如果是，赛制表里 CG2 现在标的是 `extension`，需要改成 `总结`（CO2 同理）。

---

## 自动切分结果（2026-11-25）

把 8 个音频文件的转写和用户提供的 3 段文本做连续词串比对 + 语义边界判断，得到实际归属：

| 文件 | 实际包含 | 证据 / 判断 |
|---|---|---|
| t1 OG1（223.7s） | OG1 本段，**缺结尾** | 结尾停在 “…Google Star will provide a dedicated budget”，下一句在 t2 开头 |
| t2 OO1（397.7s） | **OG1 收尾（≈118 词 / ≈39s）** + OO1 本段 | 与 seg3 连续 13 词重合；之后是 “I'm sorry, I'm at first word. I believe this is a very unbalanced motion…” |
| t3 OG2（331.7s） | OG2 本段 + **OO2 开场（≈25 词 / ≈12s）** | 结尾是 “I'm Tom Oden, the capital leader of the opposition. First I want to ask our government” |
| t4 OO2（277.1s） | OO2 本段，**缺开场** | 开头直接是 “The first one is, you said that health is more important…” |
| t5 CG1（241.6s） | CG1 本段，**缺结尾** | 停在 “…First of all, we do not call”，句子未完成 |
| t6 CO1（390.4s） | **CO1 本段 + CO2 全场 + CG2 开场一句** | 第 ≈237 词 “I'll call over the member of the opposition… It is a selection mechanism…” 起是 CO2；末尾 “I'll summarize the debate with four classes today. The first question is about the test standard.” 是 CG2 |
| t7 CG2（5.7s） | CG2 的 15 词残片 | 与 seg1 “…if we want to see job in the future” 对应 |
| t8 CO2（5.0s） | 无效（“plywood shit”） | 手机录音 seg2 才是真的 CO2 |

### 用户提供文本的归属

| 文本 | 席位 | 依据 |
|---|---|---|
| seg1（四个 clash） | **CG2 正方总结** | 与 t7 残片同句；四战场结构；结尾 “we proudly propose” |
| seg2（selection / AI / health / spring） | **CO2 反方总结** | 与 t6 第 237 词之后逐段对应（20 词连续重合） |
| seg3（too expensive / proudly propose） | **OG1 结尾** | 与 t2 开头 13 词连续重合 |

### 估算切点（按词位置比例，±3 秒）

| 动作 | 值 |
|---|---|
| OO1 去掉开头（OG1 收尾） | `start_sec ≈ 39`（建议填 40） |
| OG2 去掉结尾（OO2 开场） | `end_sec ≈ 319`（建议填 319） |
| CO1 只保留自己（到 CO2 开始） | `end_sec ≈ 124` |
| CO2 从 t6 取（如需音频） | `start 124` → `end 382` |

词速核对：OO1 3.06 w/s（去掉 OG1 收尾后 2.74）、OG2 2.03、CG1 2.56、CO1 1.91，均在正常范围。

## 待补

- **CG1 结尾**：停在 “First of all, we do not call”，缺一句到几句。
- **CG2 结尾**：seg1 停在 “we need to.”，缺后半段。
- OO2 开场可以直接从 t3 的结尾接回来（已有，不用重录）。
- 其余：等你发剩余手机录音。

---

## 回灌记录（2026-11-25 13:2x）

- 房间：**恢复原 Gaokao 场**（`backup-before-trim-20261118-193143.json` → `current.json`），没有新开房。
  原来的临时房 “12” 备份为 `backup-room12-20261125-131222.json`。
- 8 段全部写入整理版全文，并挂上对应的 B 分析（structure / meta / items）：
  640 / 1074 / 658 / 481 / 619 / 239 / 347 / 469 词，`analysis_stale` 全部 false。
- `CG2` 的 `speech_type` 从 `extension` 改成 `总结`（与 `CO2` 一致）；已开始的轮次只允许改这个标签字段。
- 新字段 `transcript_manual`：手工写回的全文不会被之后的上传/重转覆盖。
- `/b` 现在有 8 个 tab（每个席位一张论证图）。

### 新增接口（顺带解耦“分析绑定房间”）

```http
POST /api/turns/{id}/transcript
{ "text": "...", "structure": {...}, "analysis_meta": {...}, "items": [] }

POST /api/analyze          # 纯文本，不需要房间
{ "text": "...", "seat": "OG1", "side": "gov", "speech_type": "立论", "motion": "..." }
-> { "structure": ..., "items": [], "degraded": false, "meta": {...} }
```

`/api/analyze` 与房间完全无关：同一个 `pipeline.am12.analyze_speech` 既被房间调用，
也能被离线批处理 / 别的工具直接调用。房间只负责“存这份结果”，不再决定能不能分析。
