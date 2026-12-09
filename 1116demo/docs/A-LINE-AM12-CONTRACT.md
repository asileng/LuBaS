# A 线接入 am12：契约与改动清单

> 本文是给 A 线（`server/**`）的对接说明。B 线不改 `server/**`。
> 旧入口 `pipeline.analyze_speech`（fast-v1）继续可用，可灰度切换。

## 1. 调用契约

```python
from pipeline.am12 import analyze_speech

result = analyze_speech(
    text,          # 该席位这一轮的完整英文转写
    role,          # OG1 / OO1 / OG2 / OO2 / CG1 / CO1 / CG2 / CO2
    side,          # "gov" / "opp" —— 必须由 A 线传，B 线不从 role 推断
    speech_type,   # "立论" / "反驳" / "extension" / "总结"
    motion,
    progress=None, # (step, msg) -> None
)
```

耗时：单段约 60–90 秒（12 步 + B3），**必须放后台线程**，不要卡 HTTP 请求。

## 2. A 线需要补的字段

`rooms.py` 的席位 / 轮次至少要有：

| 字段 | 示例 | 谁决定 |
|---|---|---|
| `side` | `gov` / `opp` | 席位固定映射，A 线写入 |
| `speech_type` | `立论` / `反驳` / `extension` / `总结` | 主持人排程 / 房间配置 |
| `speech_order` | `1..8` | 实际发言顺序；B6 的方向依赖它 |

`speech_order` 也可以传 `started_at`（epoch 秒），B6 会按时间排序。

**不能假设固定顺序**。可能出现的 bench 顺序至少两种：

```
OO → OG → CO → CG
OG → OO → CG → CO
```

详见 `docs/A-LINE-INTEGRATION.md`。

## 3. 返回结构

```jsonc
{
  "speaker": "OG1",
  "side": "gov",
  "speech_type": "立论",
  "motion": "...",
  "structure": {
    "step1_argumentative_components": [],
    "step4_conclusion_identification": {},
    "step10_argumentative_graph": {"nodes": [], "edges": []},
    "step11_transitive_reduction": {},
    "step12_diagram_description": {},
    "roles": {
      "position": {},
      "claims": [],
      "mechanisms": [],
      "impacts": [],
      "chains": [],
      "gaps": []
    }
  },
  "items": [],          // B4 预留；现在为空
  "degraded": false,
  "meta": {
    "prompt_version": "46db922c",
    "steps_ok": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
    "steps_failed": [],
    "errors": {},
    "asr_corrections": [],
    "cache_hit": false
  },
  "raw_steps": {}
}
```

与 fast-v1 的差异：

| fast-v1 | am12 |
|---|---|
| `components` | `structure.step1_argumentative_components` |
| `conclusion` | `structure.step4_conclusion_identification` |
| `relations` | `structure.step10_argumentative_graph.edges` |
| `argument_roles` | `structure.roles` |
| `feedback` | `items`（暂空） |
| `stats` | 无；看 `structure` 长度 |
| `scores` | **没有，永久没有** |

## 4. 展示层两条路

### 路线 A：服务端生成 HTML（最快）

分析完成后，A 线调用：

```bash
python -m pipeline.am12.render --json room/{code}/{role}.json --out room/{code}/{role}.html
```

或在 Python 里 `from pipeline.am12.render import render_page`。
手机端用 `<iframe>` 或直接打开 `/rooms/{code}/{role}.html`。

优点：B 线的渲染逻辑不用重写；缺点：交互和房间页割裂。

### 路线 B：JSON + 前端渲染（推荐）

1. 分析结果存进 `room.speakers[role].analysis`；
2. 手机端拉 `/api/rooms/{code}`，拿 `analysis.structure`；
3. 用同一套节点/边渲染逻辑画图（可以把 `render.py` 的 SVG 部分抽成 `graph.js`）。

`structure.roles` 已经带 `position / claims / mechanisms / impacts / chains / gaps`，
前端不需要再猜角色。

## 5. 降级与失败

- `degraded=true`：至少一步失败或模型结果被拒绝后回退。**不是分数，也不要显示成失败**。
- `meta.steps_failed` 和 `meta.errors` 给运维看，不要直接吓用户。
- 全失败时 `degraded=true`，`structure` 仍合法，房间不应白屏。
- 建议 UI 显示一个小标识：“部分步骤已回退”。

## 6. 跨辩手（等 8 席都分析完）

```python
from pipeline.am12.interactions import build_interactions
from pipeline.am12.quadrants import ...   # 或直接调 CLI

inter = build_interactions(analyses, order=speech_order)
```

- `order` 必须来自 A 线的 `speech_order` / `started_at`；
- 四象限页可按 `docs/DEPLOY-AM12.md` 的方式生成静态页；
- 房间页可以在 8 席都 `ready` 后触发一次，生成 `room/{code}/quadrants.html`。

## 7. 灰度切换建议

1. 先保留 `pipeline.analyze_speech`，加 feature flag；
2. 新房间走 am12，旧房间走 fast-v1；
3. 对比同一段发言的两份结果，确认 UI 不崩；
4. 再删 fast-v1。

## 8. 不能做的事

- 不要从 `role` 前缀推断 `side` / `speech_type`；
- 不要把 `degraded` 当分数；
- 不要在结果里加 `scores / total / grade / winner / rank`；
- 不要假设发言顺序固定。

---

## 9. 服务器接入现状（2026-11-18）

### 9.1 A 线已经有的

- `POST /api/turns/{turn_id}/analyze`：`server/app.py`，把分析丢进 `_ANALYSIS` 线程池。
- `_run_analysis(turn_id)`：已经会检查 `analyze_speech` 有没有 `side` 参数，有就按 5 参数调用。
- `rooms.set_analysis(turn_id, structure, items)`：已经能存 `structure` 和 `items`。
- `Turn` 已经有 `side`、`speech_type`、`transcript`、`structure`、`items`。

### 9.2 还差的四件事

1. **服务器进程 import 不到 `pipeline.am12`**。8011 的 cwd 是 `/opt/1116demo`，`pipeline` 包在 `/opt/1116demo/pipeline`；am12 现在在 `/opt/1116demo-am12`。
2. **`_run_analysis` 还在 `from pipeline import analyze_speech`**，拿到的是 fast-v1。
3. **`_seat_view` 没有下发 `structure`**，只下发了 `items`，所以前端拿不到图。
4. **没有生成/托管单席 HTML 和四象限 HTML 的路由**。

### 9.3 改法（A 线照抄即可）

#### 第一步：把 am12 放进服务器已有的 pipeline 包

```bash
# 代码同步（B 线执行过；A 线重启前再做一次即可）
rsync -a /opt/1116demo-am12/pipeline/am12/ /opt/1116demo/pipeline/am12/
rsync -a /opt/1116demo-am12/pipeline/prompts/interactions.md /opt/1116demo/pipeline/prompts/
rsync -a /opt/1116demo-am12/pipeline/llm.py /opt/1116demo/pipeline/llm.py
mkdir -p /opt/1116demo/argument-mining-pipeline
rsync -a /opt/1116demo-am12/argument-mining-pipeline/argument_mining.py /opt/1116demo/argument-mining-pipeline/
mkdir -p /opt/1116demo/pipeline/data/cache
chmod -R a+rX /opt/1116demo/pipeline/am12 /opt/1116demo/pipeline/prompts /opt/1116demo/argument-mining-pipeline
```

不要用 `sys.path.insert` 把 `/opt/1116demo-am12` 塞进来：两个目录都有 `pipeline` 包，Python 只会用先加载的那个。

#### 第二步：`_run_analysis` 换成 am12

```python
def _run_analysis(turn_id: int) -> None:
    try:
        room = rooms.current()
        turn = rooms.get_turn(turn_id)
        if room is None:
            raise RuntimeError("当前房间不见了")

        from pipeline.am12 import analyze_speech

        result = analyze_speech(
            turn.transcript,
            turn.seat,
            turn.side,
            turn.speech_type,
            room.motion,
        )
        rooms.set_analysis(turn_id, result.get("structure"), result.get("items"))
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        rooms.set_analysis_error(turn_id, f"分析失败：{exc}")
```

`speech_type` 现在存的是 `"Prime Minister"` 这类标签；B 线只存不推断，所以能跑。
如果 UI 想显示 `立论 / 反驳 / extension / 总结`，在 A 线加一层映射：

```python
SPEECH_TYPE = {
    "OG1": "立论", "OO1": "立论", "OG2": "反驳", "OO2": "反驳",
    "CG1": "extension", "CO1": "extension", "CG2": "extension", "CO2": "总结",
}
speech_type = SPEECH_TYPE.get(turn.seat, turn.speech_type)
```

#### 第三步：`_seat_view` 下发 structure

现在只下发了 `items`。在最前面加：

```python
entry["structure"] = t.get("structure") if t["status"] == "published" else None
```

这样手机端 `plan[].structure` 就能拿到 `roles / step10 / step11 / step12`。

#### 第四步：生成单席 HTML（可选，但最快）

分析完成后直接生成：

```python
from pipeline.am12.render import render_result

html = render_result(result, f"{turn.seat} · am12")
out_dir = rooms.DATA_DIR / room.code / "am12"
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / f"{turn.id}.html").write_text(html, encoding="utf-8")
```

托管路由（`server/app.py`）：

```python
from fastapi.responses import FileResponse

@app.get("/rooms/{code}/am12/{turn_id}.html")
def am12_page(code: str, turn_id: int):
    path = rooms.DATA_DIR / code / "am12" / f"{turn_id}.html"
    if not path.is_file():
        raise HTTPException(404, "还没有生成")
    return FileResponse(path, media_type="text/html")
```

#### 第五步：8 席都完成后生成四象限

```python
from pipeline.am12.interactions import build_interactions
from pipeline.am12.quadrants import build_payload, render_quadrants

analyses = [t.structure for t in room.plan if t.structure]
# analyses 里的 speaker 字段来自 am12 返回；按发言顺序排
order = [t.seat for t in room.plan if t.structure]   # 或 A 线自己的 speech_order
inter = build_interactions(analyses, order=order)

html = render_quadrants(build_payload(analyses, inter), f"{room.code} · 四象限")
out_dir = rooms.DATA_DIR / room.code / "am12"
(out_dir / "quadrants.html").write_text(html, encoding="utf-8")
```

注意：`build_interactions` 要求 8 席齐全；缺一席会抛 `ValueError`。

### 9.4 耗时与并发

- 单席约 60–90 秒。
- `_ANALYSIS` 现在是 `max_workers=1`，am12 内部还有 `BoundedSemaphore(1)`，8 席约 8–12 分钟。
- 现场要更快就改 `BoundedSemaphore(3)`，再重启服务；内存扛得住（只调 API，不跑模型）。

### 9.5 失败与降级

- `analyze_speech` 对空文本 / 少于 20 词会抛 `ValueError`，A 线要捕获。
- 单步失败不会抛，返回 `degraded=true`，`structure` 仍合法。
- `meta.steps_failed` / `meta.errors` 不向前端展示；前端只显示“部分步骤已回退”。

### 9.6 验证清单

```bash
# 服务器上，用 8011 同一个解释器
/opt/ielts-coach/.venv/bin/python -c "
from pipeline.am12 import analyze_speech
from pipeline.am12.render import render_result
print('import ok')
"
```

跑通后：

1. `POST /api/turns/{id}/analyze` 返回 `queued`；
2. `GET /api/current?view=seat&seat=OG1&device_id=...` 的 `plan[].structure` 非空；
3. 打开 `/rooms/{code}/am12/{turn_id}.html` 能看到单席图；
4. 8 席完成后 `/rooms/{code}/am12/quadrants.html` 能看到四象限。
