# 架构与接口契约

> **纪律**：两条线只通过本文档的契约通信。改契约 = 改这里 + 通知另一条线。

---

## 1. 端到端数据流

```
┌──────────┐   ① 建房/轮询状态(1s)    ┌─────────────────────────────┐
│ 大屏 room │ ◀───────────────────────▶ │                             │
│ (主持人)  │   ⑥ 展示 8 张反馈卡       │   FastAPI  (server/app.py)  │
└──────────┘                          │                             │
                                      │   rooms.py   内存 + JSON 落盘│
┌──────────┐  ② 输入房间码 + 选席位    │   asr.py     faster-whisper  │
│ 手机 join │ ───────────────────────▶ │                             │
│ OG1/OO1/ │  ③ 录音(webm/opus)        │                             │
│ OG2/OO2  │ ───────────────────────▶ │                             │
└──────────┘  ④ 返回全文(≤25s)        │                             │
                                      │   ⑤ analyze_speech()         │
                                      └──────────────┬──────────────┘
                                                     │ 函数调用（无网络）
                                                     ▼
                                      ┌─────────────────────────────┐
                                      │  pipeline/analyze.py        │
                                      │  S1 → S4 → S5 → S8 → 角色   │
                                      │  → 中文反馈（DeepSeek）      │
                                      └─────────────────────────────┘
```

**关键点**：服务器**不**通过 HTTP 调管线，是 `import` 直接调用。这样管线可以单独 CLI 跑、单测、换模型，服务器完全不感知。

---

## 2. 管线契约（pipeline → server）

> 旧的 fast-v1 契约仍按本节执行，A 线不动。
> 新的 12 步契约在 `pipeline.am12.analyze_speech`，见 [docs/AM12.md](docs/AM12.md)；
> 它在旧签名上**显式增加** `side` 与 `speech_type`，不从 role 推断。
> A 线未来切换时只需改 import 并补这两个参数。

```python
def analyze_speech(
    text: str,              # 该说话人的完整转写（英文）
    role: str,              # "OG1" | "OO1" | "OG2" | "OO2" | 其它自定义
    motion: str,            # 辩题原文
    *,
    progress: Callable[[str, str], None] | None = None,  # (step_key, human_msg)
) -> dict
```

### 2.1 返回结构（稳定，前端依赖它）

```json
{
  "role": "OG1",
  "stance": "支持私有化",
  "motion": "Should we privatize prisons?",
  "stats": { "words": 212, "components": 15, "implicit": 4, "duration_sec": 78 },

  "components": [
    { "id": 1, "text": "...", "role": "premise", "explicit": true }
  ],
  "conclusion": { "id": 14, "text": "..." },
  "relations": [
    { "source": 5, "target": 14, "relation": "support" }
  ],
  "implicit_premises": [
    { "text": "...", "supports": 5, "why_needed": "..." }
  ],
  "argument_roles": {
    "position":  { "id": 14, "text": "..." },
    "claim":     [ { "id": 2, "text": "...", "claim_line": "合同模型" } ],
    "mechanism": [ { "id": 5, "text": "...", "claim_line": "合同模型" } ],
    "impact":    [ { "id": 7, "text": "...", "stakeholder": "囚犯", "claim_line": "合同模型" } ]
  },

  "feedback": {
    "one_liner": "结构完整，但缺一条 impact 收尾。",
    "strengths":  ["..."],
    "gaps":       ["..."],
    "suggestions":["..."],
    "scores": { "logic": 7, "evidence": 5, "impact": 6, "total": 6.0 }
  },

  "raw_steps": { "s1": {}, "s4": {}, "s5": {}, "s8": {}, "roles": {} },
  "meta": { "model": "deepseek-chat", "elapsed_sec": 96, "pipeline": "fast-v1" }
}
```

> `raw_steps` 必须保留：出问题时能定位到是哪一步错了，也能直接对拍 `AG1_argument_mining.json`。

### 2.2 精简管线（fast-v1）vs 完整管线

| 模式 | 步骤 | LLM 调用 | 耗时 | 用途 |
|---|---|---|---|---|
| **fast-v1**（今天） | S1 抽组件 → S4 定主结论 → S5 找前提 → S8 隐式前提 → 角色标注 → 中文反馈 | 6 次/人 | 约 60–120s | Demo |
| full-v1（后续） | 13 步全跑 + 图合并 + 跨辩手 attack | 13+ 次/人 | 5–8 min | 正式分析 |

fast-v1 **故意跳过** S2 合并 / S3 改写 / S7 linked 分类 / S11 传递约简。理由：这些提升的是结构精度，不影响 Demo 的说服力；而 S1/S4/S5/S8 已经能产出「论点链 + 隐性假设 + 漏洞」。

---

## 3. 服务器 API（server → 前端）

Base: `http://127.0.0.1:8011`（外网走 HTTPS 隧道）

### 3.1 建房

```http
POST /api/rooms
{ "motion": "Should we privatize prisons?", "seats": ["OG1","OO1","OG2","OO2","CG1","CO1","CG2","CO2"] }
→ 200 { "code": "K7Q2M9", "motion": "...", "seats": [...] }
```

### 3.2 加入（手机端）

```http
POST /api/rooms/{code}/join
{ "role": "OG1", "name": "小林" }
→ 200 { "ok": true, "role": "OG1" }
→ 409 { "detail": "该席位已被占用" }
```

### 3.3 轮询房间状态（大屏 + 手机都轮询，1s）

```http
GET /api/rooms/{code}
→ 200 {
  "code": "K7Q2M9", "motion": "...", "status": "lobby|speaking|transcribing|analyzing|done",
  "speakers": {
    "OG1": { "name": "小林", "online": true, "state": "idle|recording|transcribing|ready|analyzed",
             "transcript": "…", "duration_sec": 78, "analysis": null }
  }
}
```

### 3.4 上传音频（说完再传，不做流式）

```http
POST /api/rooms/{code}/audio    multipart/form-data
  role=OG1
  file=<webm/opus blob>
→ 200 { "role":"OG1", "transcript":"…", "duration_sec":78, "elapsed_sec":11 }
```

服务端流程：`ffmpeg → 16k mono wav → numpy → faster-whisper(small,int8) → 文本`

**为什么不用流式**：决策已定「说完再一键分析」。流式 ASR 在 2 核 CPU 上会挤爆内存（可用仅 527MB），收益不抵风险。

### 3.5 触发分析（大屏按钮）

```http
POST /api/rooms/{code}/analyze   { "roles": ["OG1","OO1"] }   // 省略 = 所有有转写的席位
→ 202 { "job": "…", "queued": ["OG1","OO1"] }
```

异步执行，串行（一次只跑一个说话人，避免 LLM 429 和内存叠加）。进度靠 3.3 的 `state` 字段。

### 3.6 其它

| 方法 | 路径 | 作用 |
|---|---|---|
| `POST` | `/api/rooms/{code}/reset` | 清空转写与分析 |
| `GET` | `/api/rooms/{code}/export?fmt=json\|md` | 导出全场记录 |
| `GET` | `/health` | 存活 + 模型/API key 检查 |

---

## 4. 状态机

```
        join              录音开始            上传完成          analyze
idle ───────▶ idle ─────────────▶ recording ────────▶ transcribing ──▶ ready ──▶ analyzing ──▶ analyzed
  ▲                                                                                            │
  └────────────────────────────── reset ◀──────────────────────────────────────────────────────┘
```

房间级状态由所有席位推导：全 `idle` → `lobby`；任一 `recording` → `speaking`；任一 `transcribing` → `transcribing`；正在跑分析 → `analyzing`；全部 `analyzed` → `done`。

---

## 5. 失败模式与处理

| 失败 | 现象 | 处理 |
|---|---|---|
| 无 `DEEPSEEK_API_KEY` | 管线第一步就抛 | `/health` 提前暴露；管线返回明确错误 |
| LLM 返回非 JSON | `chat_json` 解析失败 | 去 ``` 围栏 → 截取首尾括号 → 重试 1 次 → 仍失败则降级为「原文 + 提示」 |
| 音频太短（<2s） | whisper 输出空/幻觉 | 服务端拒绝：`400 audio too short` |
| 内存不足 | 进程被 OOM kill | systemd `MemoryMax=1200M` + 2G swap；模型降 `base` |
| 两设备同时上传 | 2 个 whisper 并发 → OOM | `asr.py` 全局锁，串行转写 |
| 隧道 URL 过期 | 手机打不开 | 备用 tailscale HTTPS 地址；现场提前 10 分钟换新链接 |
| 刷新丢状态 | 大屏空白 | 每次状态变更落盘 `data/rooms/{code}.json`，启动时重建 |

---

## 6. 目录职责

```
pipeline/           不含 Flask/FastAPI/音频，只吃文本
  ├── llm.py        DeepSeek 客户端（stdlib urllib，零依赖）
  ├── analyze.py    fast-v1 编排 + 结果组装（A 线在用）
  ├── am12/         12 步新契约（B 线）：schema / prompts / runner / fixtures
  ├── prompts/      fast-v1 的 prompt 文本
  └── run_cli.py    CLI 入口（默认 am12，--legacy 回 fast-v1）

server/             不含 prompt/LLM 细节
  ├── app.py        路由
  ├── rooms.py      房间状态 + 落盘
  ├── asr.py        ffmpeg + faster-whisper
  └── static/       room.html / join.html / *.js
```

## 7. 冻结决策（2026-11-18）

以下几条已拍板，改之前先说一声：

| 决策 | 内容 | 落点 |
|---|---|---|
| 席位 | 固定 **8 席** `OG1 / OO1 / OG2 / OO2 / CG1 / CO1 / CG2 / CO2`，不做自由加人 | `rooms.create_room()` 默认值 |
| 同步 | HTTP 轮询 1.2s，不用 WebSocket | `room.js` / `join.js` |
| 录音 | 说完再传整段，不做流式 | `join.js` → `/audio` |
| 计时 | **要**：显示剩余时间，到点提示（不做强制掐断） | `join.js` 前端计时 |
| POI | **要做**：请求 / 接受拒绝 / 15 秒 / 时间戳 | `/api/rooms/{code}/poi` + `join.js` |
| 胜负 | **不做**，管线输出永远不含"谁赢" | `pipeline/analyze.py` |
| 呈现 | 借 judge-debate 的版式（步骤条 / 转录+撰写双栏 / 档位卡），**不借后端** | `room.html` 后续改造 |

### 7.1 呈现层映射（judge-debate → 我们）

| judge-debate | 我们的用法 |
|---|---|
| `RoleSteps` 5 段流程 | 8 席位进度条（待发言 / 发言中 / 已转写 / 已分析） |
| `TranscriptSection` 左栏 | 该说话人的英文全文 |
| `TranscriptSection` 右栏 Reason | 中文教练反馈（对应 `feedback` 字段） |
| `ScoringRubric` 档位卡 | 可选的评分呈现方式（是否采用 16 项口径待定） |
| `VideoPlayer` | 今天不做（无录像） |

---
