# am12 部署到 4agent（2026-11-18）

## 1. 线上地址

```
https://am.luluya4.xyz:28443/am12/
```

- 八席总览：`/am12/`
- 八席四象限：`/am12/quadrants.html`
- 八席单席图：`/am12/speakers.html`
- 八席关系数据：`/am12/interactions.json`
- 四席示例：`/am12/bp4/`（同一批素材只取 OG1/OO1/OG2/OO2）

原有 `https://am.luluya4.xyz:28443/`（8011 服务）不动，仍返回 200。

## 2. 服务器路径

| 项 | 值 |
|---|---|
| 代码 | `/opt/1116demo-am12/` |
| 结果 | `/opt/1116demo-am12/results/` |
| 八席分析 JSON | `/opt/1116demo-am12/results/json/` |
| prompt 单一来源 | `/opt/1116demo-am12/argument-mining-pipeline/argument_mining.py` |
| 八席素材 | `/opt/1116demo-am12/data/transcription-result.txt` |
| DeepSeek key | 复用 `/opt/ielts-coach/.env`（`llm.py` 自动读取） |

没有在本机跑模型；服务器只跑 Python 标准库 + 调 DeepSeek API。运行后可用内存约 500MB。

## 3. nginx

在 `/etc/nginx/sites-available/am` 的两个 server 块里各加：

```nginx
location /am12/ {
    alias /opt/1116demo-am12/results/;
    index index.html;
    autoindex off;
}
```

- 改前备份：`/etc/nginx/sites-available/am.bak-*`
- 改前全量：`/tmp/nginx-before-am12.txt`
- 已通过 `nginx -t`，只 reload，没有重启。

## 4. 重跑

```bash
ssh 4agent-root
cd /opt/1116demo-am12

# 1) 切八席
python3 -m pipeline.am12.fixtures --write data/fixture8.json
python3 - <<'PY'
import json
from pathlib import Path
data=json.loads(Path('data/fixture8.json').read_text(encoding='utf-8'))
for s in data['speakers']:
    Path(f"data/{s['role']}.txt").write_text(s['text'], encoding='utf-8')
PY

# 2) 八席逐一分析（约 10 分钟）
MOTION="This house regrets the emphasis on sacrificing when determining the moral value of actions."
for row in "OG1|gov|立论" "OO1|opp|立论" "OG2|gov|反驳" "OO2|opp|反驳" \
           "CG1|gov|extension" "CO1|opp|extension" "CG2|gov|extension" "CO2|opp|总结"; do
  IFS='|' read -r role side stype <<< "$row"
  python3 -m pipeline.run_cli --role "$role" --side "$side" --speech-type "$stype" \
    --motion "$MOTION" --file "data/$role.txt" \
    --out "results/json/$role.json" --no-cache
done

# 3) B6 + B7 + 单席图 + 总览
python3 -m pipeline.am12.interactions \
  --json results/json/OG1.json --json results/json/OO1.json \
  --json results/json/OG2.json --json results/json/OO2.json \
  --json results/json/CG1.json --json results/json/CO1.json \
  --json results/json/CG2.json --json results/json/CO2.json \
  --out results/interactions.json

python3 -m pipeline.am12.quadrants \
  --json results/json/OG1.json --json results/json/OO1.json \
  --json results/json/OG2.json --json results/json/OO2.json \
  --json results/json/CG1.json --json results/json/CO1.json \
  --json results/json/CG2.json --json results/json/CO2.json \
  --interactions results/interactions.json --out results/quadrants.html

python3 -m pipeline.am12.render \
  --json results/json/OG1.json --json results/json/OO1.json \
  --json results/json/OG2.json --json results/json/OO2.json \
  --json results/json/CG1.json --json results/json/CO1.json \
  --json results/json/CG2.json --json results/json/CO2.json \
  --out results/speakers.html --title "am12 · 八席单席论证图"

python3 -m pipeline.am12.landing \
  --json results/json/OG1.json --json results/json/OO1.json \
  --json results/json/OG2.json --json results/json/OO2.json \
  --json results/json/CG1.json --json results/json/CO1.json \
  --json results/json/CG2.json --json results/json/CO2.json \
  --interactions results/interactions.json --out results/index.html

chmod -R a+rX results
```

## 5. 四席模式

B6/B7 不再硬编码 8 席。服务器上已有四席示例：

```bash
J4="--json results/json/OG1.json --json results/json/OO1.json \
    --json results/json/OG2.json --json results/json/OO2.json"
python3 -m pipeline.am12.interactions $J4 --format bp4 --out results/bp4/interactions.json
python3 -m pipeline.am12.quadrants $J4 --format bp4 \
  --interactions results/bp4/interactions.json --out results/bp4/quadrants.html
python3 -m pipeline.am12.render $J4 --out results/bp4/speakers.html
python3 -m pipeline.am12.landing $J4 --format bp4 \
  --interactions results/bp4/interactions.json --out results/bp4/index.html
```

`--format` 可以是 `bp8`、`bp4`，或自定义 format JSON 文件路径。

## 6. 本次服务器结果

| 项 | 值 |
|---|---|
| 席位 | 8 |
| 跨辩手关系 | 101（clash 52 / rebuttal 23 / extension 18 / cross-extension 8） |
| 明确 / 隐含 | 17 / 84 |
| 席位对 | 27 / 28（CO2 → CG1 没有找到关系） |
| 降级席位 | OG1（step11 传递规约回退） |
| 模型 | deepseek-chat，temperature=0 |
| prompt_version | `46db922c` |

同一素材本地跑是 108 条、服务器跑是 101 条，差异来自 LLM 非确定性；
结构规则、方向、剪枝、明确/隐含标记都由代码保证，不靠模型自觉。
