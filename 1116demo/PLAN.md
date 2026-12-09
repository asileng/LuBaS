# 今日作战计划（时间盒）

> 基准时间 T0 = 现在。**每个时间盒结束必须有可演示的东西**，不允许"再写一会儿"。

## P0 — 指挥部成立（T0 + 20min）✅

- [x] 资产盘点（本地 / 服务器 / 两个仓库）
- [x] 建 `1116demo/`，拆 `pipeline/` 与 `server/`
- [x] 定契约（ARCHITECTURE.md）
- [x] `pipeline/vendor/` 拷贝 13 步纯函数
- [x] 管线骨架 + 服务器骨架

## P1 — 管线跑通（T0 + 50min）

**交付物**：`python -m pipeline.run_cli` 对一段英文发言输出完整 JSON。

- [ ] `pipeline/llm.py`：DeepSeek 调用 + JSON 容错 + 重试
- [ ] `pipeline/analyze.py`：S1→S4→S5→S8→角色→反馈
- [ ] `pipeline/prompts/`：角色标注（复用现成指南）、中文反馈
- [ ] 用 `debate_transcript.json` 里 OG1 的原文跑一次，人工检查 5 项字段是否齐全

**验收人**：我。**判据**：能贴出一段真实输出，且 `feedback.suggestions` 是可执行的（不是"加强论证"这种废话）。

## P2 — 服务器跑通 ASR（T0 + 80min）

**交付物**：`curl -F file=@test.webm .../audio` 返回正确英文转写。

- [ ] 服务器建 venv（复用 HF 模型缓存）
- [ ] `server/asr.py`：ffmpeg → 16k wav → numpy → faster-whisper
- [ ] 用一段 60s 辩论音频测 RTF，确认 ≤ 25s
- [ ] 内存观察：`free -m` 峰值不破 1.2G

**风险**：可用内存仅 527MB。若 OOM → 立刻切 `base`，不纠结。

## P3 — 前端 + 多端（T0 + 120min）

**交付物**：大屏 + 2 台手机，扫码进房、各自录音、各自出全文。

- [ ] `room.html`：建房、6 位码、8 张席位卡、状态轮询
- [ ] `join.html`：选席位、录音按钮、上传、显示自己的全文
- [ ] 占位校验：席位被占返回 409
- [ ] 刷新不丢数据（落盘）

## P4 — 端到端彩排（T0 + 170min）

**交付物**：8 台设备走完一遍（至少 4 台），全程录屏。

- [ ] 4 人各说 60–90s
- [ ] 点分析，≤3min 出 8 张卡
- [ ] 故意制造 1 次故障（关一个页面 / 断网），确认可恢复
- [ ] 把 4 份分析 JSON 存到 `1116demo/data/runs/2026-11-16/`

## P5 — 备份与讲解（T0 + 200min）

- [ ] 预生成一份"离线分析结果"（防现场 LLM 挂）
- [ ] 一张 3 句话的讲稿：问题 → 系统 → 现场看到的差异
- [ ] 隧道 URL 写在大屏角落 + 一张备用二维码

---

## 分工

| 事 | 谁 |
|---|---|
| 写代码、部署、修 bug | 我 |
| 拍板：换 base 模型 / 砍说话人 / 换演示顺序 | 你 |
| 8 台设备 + 现场网络 + 麦克风 | 你 |
| 决定是否把 `1116demo/` 推到 `LuBaS` 仓库 | 你 |

---

## 绝不做的三件事（今天）

1. 不做实时流式 ASR。
2. 不做跨辩手 attack 图合并（`argument_interactions.html` 那套留到以后）。
3. 不重构 `debate-judge`，只抄它的 `recorder.js` / `whisper_engine.py` 思路。

---

## 决策记录（Decision Log）

| 时间 | 决策 | 理由 |
|---|---|---|
| T0 | 用 DeepSeek（复用服务器已有 key） | 零成本、免申请、中文反馈好 |
| T0 | ASR 用服务器本地 faster-whisper small/int8 | 模型已缓存；RTF 0.19 够用；免费 |
| T0 | HTTP 轮询 1s，不用 WebSocket | 状态量小；断线自愈；今天少一类 bug |
| T0 | 说完再传，不流式 | 2 核 / 527MB 可用内存，流式必炸 |
| T0 | 端口 8011，cloudflared quick tunnel 提供 HTTPS | 不撞 8000/8090；手机 4G 可直连 |
| 11-18 | 席位固定 8 席（OG1/OO1/OG2/OO2/CG1/CO1/CG2/CO2） | 对齐现有 3 个案例；自由加人留到以后 |
| 11-18 | 要计时器；**要做 POI** | 用户要求；POI 增强现场真实感 |
| 11-18 | **不做胜负判定** | 用户明确；管线只做结构与个人反馈 |
| 11-18 | 呈现层借 judge-debate，不借后端 | 它是纯前端主持/撰写界面 |
