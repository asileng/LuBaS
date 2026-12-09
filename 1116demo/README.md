# 1116 Demo — 多端 BP 辩论分析系统

> 本目录是 **D-Day Demo 的作战指挥部**。
> 目标日期：2026-11-16（今天），验收标准见 §3。

---

## 1. 一句话定义

**多台设备进同一个"辩论室"，各自发言 → 服务器按说话人分别转写 → 跑论证分析管线 → 每人拿到一份只属于自己的中文反馈。**

和现有产物的关系：

| 已有 | 这里要补的 |
|---|---|
| `argument-mining/`：3 个辩手的离线分析 | **在线、多端、按说话人隔离** |
| `debate-judge`：单机录音 + 计时 + 转写 | **房间 / 说话人注册 / 多设备** |
| `argument-mining-pipeline`：13 步纯函数 | **编排 + LLM 调用 + 中文反馈** |

---

## 2. 两条独立开发线

```
1116demo/
├── pipeline/     ← 分析管线（纯 Python，可 CLI 独立测试）
└── server/       ← 交互服务器（FastAPI，房间/音频/ASR/网页）
```

两条线**只通过一个函数契约耦合**，可以并行开发、各自测试：

```python
# pipeline/analyze.py
analyze_speech(text: str, role: str, motion: str) -> dict
```

* `pipeline/` 不知道音频、房间、浏览器的存在。
* `server/` 不知道 12 步、prompt、LLM 的存在。
* 契约细节见 [ARCHITECTURE.md](ARCHITECTURE.md)。

---

## 3. 今日验收标准（E2E）

按顺序全部通过，才叫 Demo 跑通：

- [ ] 1. 大屏打开 `/`，输入辩题，生成 6 位房间码
- [ ] 2. 8 台设备打开 `/join`，输入房间码，各选一个席位（OG1 / OO1 / OG2 / OO2 / CG1 / CO1 / CG2 / CO2）
- [ ] 3. 每台设备说 60–90 秒，停止后 **≤ 25 秒**内大屏出现该说话人的全文
- [ ] 4. 大屏点「生成分析」，**≤ 3 分钟**内 8 张反馈卡全部出现
- [ ] 5. 每张卡包含：持方、论点链、隐性假设、漏洞、改法、3 项评分
- [ ] 6. 刷新页面、重启服务，数据不丢
- [ ] 7. 手机 4G 网络可访问（HTTPS，非局域网）

**降级预案**（任何一项卡住时）：

| 挂了 | 兜底 |
|---|---|
| 麦克风/HTTPS | 用 `argument-mining/debate_transcript.json` 里现成文本直接喂管线 |
| ASR 太慢/内存爆 | 换 `base` 模型；或只演示 2 个说话人 |
| LLM 超时 | 预生成 1 份分析 JSON 作为缓存命中 |
| 多端同步 | 单设备轮流录，其余设备只看大屏 |

---

## 4. 运行方式

### 4.1 本地（只测管线）

```bash
cd 1116demo
export DEEPSEEK_API_KEY=sk-...
python -m pipeline.run_cli --role OG1 --motion "Should we privatize prisons?" --file sample.txt
```

### 4.2 服务器（完整 Demo）

见 [docs/DEPLOY.md](docs/DEPLOY.md)。一句话：

```bash
ssh 4agent-pub
cd /opt/1116demo && ./run.sh          # 监听 127.0.0.1:8011
cloudflared tunnel --url http://127.0.0.1:8011   # 拿一个 https 公网地址
```

---

## 5. 指挥约定

| 角色 | 负责 |
|---|---|
| **我（指挥）** | 拆任务、定接口契约、写代码、部署、验收、记录风险 |
| **你（决策/现场）** | 拍板取舍、提供服务器权限、准备 8 台设备（至少 4 台可降级）、现场网络 |

**纪律**：任何需求变更先改 `ARCHITECTURE.md` 的契约，再改代码。今天不做"顺手优化"。

---

## 6. 文档索引

| 文档 | 作用 |
|---|---|
| **[STATUS.md](STATUS.md)** | **两条线的目的 + 当前进度 + 冻结决策** |
| **[TASKS.md](TASKS.md)** | **任务卡：交接给下游执行 agent** |
| [ASSETS.md](ASSETS.md) | 现有资产索引：本地产物、服务器环境、两个 GitHub 仓库、judge-debate |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 端到端数据流、API 契约、失败模式 |
| [PLAN.md](PLAN.md) | 今日时间盒与分工 |
| [docs/DEPLOY.md](docs/DEPLOY.md) | 部署 runbook |
