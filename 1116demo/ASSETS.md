# 资产索引（截至 2026-11-16 实测）

> 原则：**能复用就不重写。** 每项都标注了「demo 里怎么用」。
> 状态标记：✅ 可运行 / 🟡 可用需适配 / ⬜ 未完成

---

## 一、两个 GitHub 仓库

| 仓库 | 可见性 | 默认分支 | 最近推送 | 与本项目的关系 |
|---|---|---|---|---|
| [`asileng/LuBaS`](https://github.com/asileng/LuBaS) | public | `main` | 2026-09-04 | **当前工作仓**（本地 `origin`）。含 `argument-mining/`、`kowledge-base/`、`docs/`、`汇报展示.html` |
| [`asileng/LuBP-5-23`](https://github.com/asileng/LuBP-5-23) | public | `master` | 2026-07-04 | **历史快照仓**。唯一价值是 `debate-judge/`（单机辩论录制 Web App，2465 行） |

> 本地 `LuBP/` 目录 = `LuBaS` 仓库的工作副本。`1116demo/` 尚未提交，提交前需要你确认是否推到 `LuBaS`。

### 1.1 `LuBP-5-23 / debate-judge` 可复用清单（重点）

| 文件 | 行数 | 能力 | demo 里怎么用 |
|---|---|---|---|
| `static/js/recorder.js` | 251 | MediaRecorder 封装：开始/暂停/停止、音量可视化 | 🟡 **直接改写**为「开始发言 / 结束并上传」 |
| `static/js/timer.js` | 177 | BP 8 段计时（6min/4min）+ 剩余 1 分钟音频提醒 | 🟡 可选：给每个说话人加 90s 倒计时 |
| `whisper_engine.py` | 111 | faster-whisper + ffmpeg 转 16k wav + 词级时间戳 | ✅ **直接搬**到 `server/asr.py` |
| `static/js/transcript.js` | 123 | 带时间戳的转写渲染 | 🟡 抄样式 |
| `static/js/export.js` | 16 | TXT / Markdown / JSON 导出 | ✅ 直接搬 |
| `static/js/poi.js` | 122 | POI 规则（保护期、每人 1 次） | ⬜ 今天不做 |
| `app.py` | 359 | Flask：`/api/start_segment` `/api/transcribe` `/api/poi` | 🟡 抄接口形状，**换 FastAPI + 加房间** |

**它的三个硬缺口**（正是我们要补的）：
1. 单设备单麦克风 —— 没有「谁在说话」的概念
2. 没有房间 / 多客户端 —— 只能一个人对着自己的笔记本
3. 转写完就结束 —— **没有任何分析**

---

## 二、本地分析资产（`LuBP/`）

| 资产 | 路径 | 状态 | demo 里怎么用 |
|---|---|---|---|
| 13 步纯函数（英文） | `argument-mining-pipeline/argument_mining.py` | ✅ | 管线直接加载（am12 单一来源，不再 vendor 拷贝） |
| 13 步纯函数（中文） | `argument-mining-pipeline/argument_mining_cn.py` | ✅ | 备用：中文辩题 |
| 角色标注指南 | `argument-mining/role-tagging-prompt.md` | ✅ 定稿 | 直接作为 prompt（已复制到 `pipeline/prompts/`） |
| 已完成案例 OG1/OO1/OG2 | `argument-mining/OG*_argument_mining.json` + `*_graph.html` | ✅ 3/4 | **回归基准**：新管线对同一文本的输出应与之一致 |
| 逐字稿 | `argument-mining/debate_transcript.json` | ✅ | 降级时的现成输入 |
| 汇总可视化 | `argument-mining/argument_graphs.html`、`argument_interactions.html` | 🟡 | 反馈页可嵌入；今天先用简化卡片 |
| 需求对齐 / 避坑 | `docs/NEEDS_ALIGNMENT.md` | ✅ | 设计约束：不过度合并、impact 回溯原文、status quo 独立 |
| 文章 v2/v3 | `report-writing/article-v3.md` | ✅ | 现场讲解稿 |
| 产品页 | `汇报展示.html` | ✅ | 大屏开场页可直接复用视觉 |

**关键设计约束（来自 `NEEDS_ALIGNMENT.md`，写进 prompt 里）**
- 组件合并要看语义，不能只看图论入度/出度
- `impact` 判定必须回溯**原文**，不能只看改写文本
- `position`（持方）≠ `claim`（核心判断）
- `status quo`（现状）是独立 claim，不能被吞成 mechanism

---

## 三、云服务器（4agent）

### 3.1 接入

| 别名 | 地址 | 用户 | 权限 |
|---|---|---|---|
| `4agent-pub` / `4agent-root` | `43.142.83.178`（公网） | `ubuntu` | sudo |
| `4agent-server` | `100.84.178.26`（tailscale） | `4agent` | 普通 |

> ⚠️ `4agent-server` 当前 publickey 被拒；可用的是 `4agent-pub` / `4agent-root`。

### 3.2 规格（实测）

| 项 | 值 |
|---|---|
| OS | Ubuntu 24.04.4 LTS |
| CPU | 2 vCPU |
| 内存 | 1967 MB（**可用约 527 MB**）⚠️ |
| 磁盘 | 40 GB（**剩余 7.1 GB**） |
| GPU | **无** |
| 已装 | python3.12、ffmpeg、nginx、caddy、cloudflared |

### 3.3 服务器上已有的可复用资产

| 资产 | 位置 | 说明 |
|---|---|---|
| **ASR 模型缓存** | `~ubuntu/.cache/huggingface/hub/models--Systran--faster-whisper-small` | 已下载，省 244MB 流量 |
| **ASR 实现** | `/opt/ielts-coach/src/coach/asr/whisper.py` | 实测 RTF 0.19（60s 音频约 11s），含"必须传 numpy 数组"的坑 |
| **运行时** | `/opt/ielts-coach/.venv`（1.6G） | fastapi + uvicorn + torch + faster-whisper |
| **LLM key** | `/opt/ielts-coach/.env` → `DEEPSEEK_API_KEY` | 直接复用，无需再申请 |
| **HTTPS 通道** | cloudflared quick tunnel（现指向 `127.0.0.1:8000`） | 再开一条指向 8011 即可，零配置拿到公网 https |
| **证书** | `~/4agent-server.tail723e8c.ts.net.crt/.key` | tailscale 内网 HTTPS 备用 |

### 3.4 已被占用的端口（别撞）

| 端口 | 服务 |
|---|---|
| 8000 | `/opt/ielts-coach`（ielts 口语教练） |
| 8090 | `/opt/feishu-overleaf` |
| 80 | caddy |
| 2019 | caddy admin |
| **8011** | **本项目（约定）** |

---

## 四、今天新增的资产（持续更新）

| 资产 | 路径 | 说明 |
|---|---|---|
| Demo 指挥部 | `1116demo/README.md` | 验收标准 + 降级预案 |
| 分析管线 | `1116demo/pipeline/` | 6 步精简管线（S1/S4/S5/S8 + 角色 + 反馈） |
| 交互服务器 | `1116demo/server/` | FastAPI：房间 / 说话人 / 音频 / ASR |
| 前端 | `1116demo/server/static/` | `room.html`（大屏）+ `join.html`（手机端） |
