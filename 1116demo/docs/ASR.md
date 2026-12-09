# ASR 两条路（server/asr.py）

> 2026-11-25 · 适用于 `/opt/1116demo`（4agent）
>
> **2026-12-02 更新**：kodwa Tailscale 离线、`100.68.148.62:9100` 拒连，
> `/opt/1116demo/.env` 已把 `ASR_PROVIDER` 从 `http` 改为 `dashscope`
> （备份 `.env.bak-*`）。`/health` 里 `provider=dashscope` 即为生效。

## 选哪条

| provider | 跑在哪 | 优点 | 限制 |
|---|---|---|---|
| `http`（默认） | kodwa `100.68.148.62:9100`（faster-whisper-large-v3-turbo，`D:\asr\asr_server.py`） | 免费、数据不出内网、可跑任意长度 | kodwa 重启就没了；质量一般（“AI era” 会听成 “AI camera”） |
| `dashscope` | 阿里云百炼 `qwen3-asr-flash` | 质量明显好、不用自己养模型 | 单次 5 分钟 / 10MB（base64），长音频自动切片；按量计费 |

## 配置（`/opt/1116demo/.env`，已写入，权限 600）

```ini
ASR_PROVIDER=http            # 默认；改成 dashscope 就整体切过去
ASR_URL=http://100.68.148.62:9100/transcribe
ASR_TOKEN=...
DASHSCOPE_API_KEY=sk-ws-...  # 百炼 key（已写入）
DASHSCOPE_ASR_MODEL=qwen3-asr-flash
DASHSCOPE_CHUNK_SEC=280      # 切片长度（官方上限 300s，留余量）
```

改完 `ASR_PROVIDER` 需要重启 8011 才生效（`/health` 里能直接看到当前 provider）。

## 单次切换（不改全局）

`POST /api/turns/{id}/retranscribe` 支持带上 `provider`：

```json
{ "take_id": "...", "provider": "dashscope" }
```

`provider` 只能是 `http` / `dashscope`，别的值直接 400。

## /health 长这样

```json
"asr": {
  "configured": true,
  "provider": "http",
  "url": "http://100.68.148.62:9100/transcribe",
  "model": "faster-whisper-large-v3-turbo",
  "chunk_sec": null
}
```

切到 dashscope 后 `provider=dashscope`、`model=qwen3-asr-flash`、`chunk_sec=280`。

## 实现要点

- 两条路共用 `transcribe_file(path, provider=None)`，返回形状不变：
  `{text, duration_sec, elapsed_sec, segments, language}`，所以 `app.py` 的上传/重转/裁切都不用改。
- DashScope 路径：先 `ffmpeg` 转 16k 单声道 wav 拿时长 → 按 `DASHSCOPE_CHUNK_SEC` 切片成 64kbps mp3
  → base64 Data URI → `POST /services/aigc/multimodal-generation/generation`
  （`model=qwen3-asr-flash`，`parameters.asr_options.language=en`）→ 逐段拼接文本。
- 切片后 base64 超过 `DASHSCOPE_MAX_MB`（默认 9.5MB）会直接报错，提示调小 `DASHSCOPE_CHUNK_SEC`。
- 时间戳：DashScope 同步接口不返回 word 级时间轴，`segments` 返回空数组。

## 实测

| 输入 | provider | 用时 | 结果 |
|---|---|---|---|
| 9.7s 英文 | dashscope | 0.8s | 与原文完全一致 |
| 9.7s 英文 | http（kodwa） | 8.5s | 一致，但慢一个量级 |
| 390.4s 整段（CO1 原始录音） | dashscope（切 2 片） | 15.3s | 792 词，开头 “…We remain our examination as the most equal way of evaluation…” |
| 5.7s CG2 残片 | dashscope | 0.9s | **“Because this is an AI era, and if we want to seek jobs in future.”** |
| 同一段 5.7s | http（kodwa） | ~8s | “This is an AI camera and if we want to see jobs in the future” |

最后两行就是切过去的理由：`AI era` 被 faster-whisper 听成了 `AI camera`。
