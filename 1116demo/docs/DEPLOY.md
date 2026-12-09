# 部署 Runbook（服务器：4agent-pub）

> 目标：5 分钟内把 `1116demo/` 跑起来，并拿到一个手机能打开的 HTTPS 地址。

---

## 0. 前提（已确认）

| 项 | 值 |
|---|---|
| 主机 | `ssh 4agent-pub`（ubuntu，sudo） |
| CPU/内存 | 2 核 / 1967MB（可用约 527MB） |
| Python | 3.12（系统） |
| ffmpeg | 已装 |
| ASR 模型 | `~/.cache/huggingface/hub/models--Systran--faster-whisper-small` 已缓存 |
| DeepSeek key | `/opt/ielts-coach/.env`（管线会自动读取） |
| 端口 | **8011**（8000=ielts-coach，8090=feishu-overleaf，别撞） |

---

## 1. 上传代码

在本地仓库根目录：

```bash
rsync -az --delete \
  --exclude 'data/' --exclude '__pycache__/' --exclude '.venv/' \
  1116demo/ 4agent-pub:/opt/1116demo/
```

首次需要目录权限：

```bash
ssh 4agent-pub 'sudo mkdir -p /opt/1116demo && sudo chown -R ubuntu:ubuntu /opt/1116demo'
```

---

## 2. 依赖策略（二选一）

### 方案 A（今天推荐）：借用 ielts-coach 的 venv

已经装好 fastapi / uvicorn / faster-whisper，**不安装任何东西**，零风险：

```bash
ssh 4agent-pub
cd /opt/1116demo
/opt/ielts-coach/.venv/bin/python -c "import fastapi, faster_whisper; print('deps ok')"
```

### 方案 B（干净）：自建 venv

```bash
ssh 4agent-pub
cd /opt/1116demo
python3 -m venv .venv
.venv/bin/pip install -U pip
.venv/bin/pip install -r requirements.txt      # 约 200MB
```

> 磁盘只剩 7.1G，方案 B 装完约剩 6.5G，够用。内存不受影响（依赖是磁盘）。

---

## 3. 加 swap（必做）

可用内存只有 527MB，whisper small int8 峰值接近 1G。**没有 swap 就会被 OOM kill**。

```bash
ssh 4agent-pub
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
free -m
```

---

## 4. 启动

```bash
ssh 4agent-pub
cd /opt/1116demo
# 方案 A
ASR_MODEL=small HF_HOME=/home/ubuntu/.cache/huggingface \
  nohup /opt/ielts-coach/.venv/bin/python -m uvicorn server.app:app \
  --host 127.0.0.1 --port 8011 --workers 1 > /tmp/1116demo.log 2>&1 &

sleep 2 && curl -s localhost:8011/health | python3 -m json.tool
```

看到 `"key": "ok"` 和 `"asr": {"model": "small"}` 就对了。

### 用 systemd 托管（彩排前切）

```ini
# /etc/systemd/system/debate-demo.service
[Unit]
Description=AMdebate
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/opt/1116demo
Environment=ASR_MODEL=small
Environment=HF_HOME=/home/ubuntu/.cache/huggingface
Environment=PYTHONUNBUFFERED=1
ExecStart=/opt/ielts-coach/.venv/bin/python -m uvicorn server.app:app --host 127.0.0.1 --port 8011 --workers 1
Restart=always
RestartSec=3
MemoryMax=1300M

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now debate-demo
journalctl -u debate-demo -f
```

---

## 5. 开 HTTPS（手机必需要）

浏览器只在 **HTTPS 或 localhost** 下给麦克风权限。用 cloudflared quick tunnel，零配置：

```bash
ssh 4agent-pub
nohup cloudflared tunnel --url http://127.0.0.1:8011 --no-autoupdate \
  > /tmp/1116tunnel.log 2>&1 &
sleep 6
grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' /tmp/1116tunnel.log | tail -1
```

把打印出的地址发给手机即可（大屏用同一地址，保证同源）。

> ⚠️ quick tunnel 重启会换 URL。彩排时用 systemd 托管隧道，或改用 tailscale 内网 HTTPS：
> `https://4agent-server.tail723e8c.ts.net`（需手机装 tailscale）。

---

## 6. 冒烟测试

```bash
# 1) 健康检查
curl -s localhost:8011/health

# 2) 建房
CODE=$(curl -s -X POST localhost:8011/api/rooms \
  -H 'Content-Type: application/json' \
  -d '{"motion":"Should we privatize prisons?"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["code"])')
echo $CODE

# 3) 上传一段测试音频（先用 ffmpeg 造 8 秒英文？没有就录一段）
curl -s -X POST localhost:8011/api/rooms/$CODE/audio \
  -F role=OG1 -F file=@/tmp/test.webm

# 4) 触发分析
curl -s -X POST localhost:8011/api/rooms/$CODE/analyze \
  -H 'Content-Type: application/json' -d '{}'

# 5) 看结果
curl -s localhost:8011/api/rooms/$CODE | python3 -m json.tool
```

---

## 7. 排障表

| 现象 | 原因 | 处理 |
|---|---|---|
| `Killed` / 502 | OOM | `free -m` 看 swap；`ASR_MODEL=base`；确认没有两个 worker |
| 转写返回英文乱码/空 | 音频太短或静音 | 说满 5 秒；`vad_filter` 已开 |
| `ffmpeg 解码失败` | 浏览器给的是 mp4 而非 webm | 代码已兼容；确认 ffmpeg 在 PATH |
| `DEEPSEEK_API_KEY 未配置` | 换了用户跑 | 显式 `export DEEPSEEK_API_KEY=...`，或确认能读 `/opt/ielts-coach/.env` |
| 手机点录音没反应 | 不是 HTTPS | 换 trycloudflare 地址；`/health` 里看是否 8011 |
| 分析很慢（>3min） | 4 人串行 + LLM 波动 | 先演示 2 人；或提前跑一遍存缓存 |
| 大屏空白 | 房间码失效 | localStorage 里 `debateRoom` 删掉重进 |

---

## 8. 回滚

```bash
sudo systemctl stop debate-demo
pkill -f 'cloudflared tunnel --url http://127.0.0.1:8011'
```

数据都在 `/opt/1116demo/server/data/`（房间 JSON + 音频），`rsync` 回本地即可留档。
