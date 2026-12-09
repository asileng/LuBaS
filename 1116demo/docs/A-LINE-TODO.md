# 给 A 线主管：接 am12 还缺什么

> 来源：B 线（分析管线）。B 线**不改** `server/**`。
> 目标：让房间里的每一轮发言，从“转写文本”变成“可展示的论证结构”。
> 结论：B6 已做；B4 未做但**不挡接入**。真正缺的是下面 6 件事。

## 0. B 线已经准备好的（A 线不用管）

| 项 | 位置 |
|---|---|
| am12 代码 | `/opt/1116demo/pipeline/am12/` |
| canonical prompt | `/opt/1116demo/argument-mining-pipeline/argument_mining.py` |
| `llm.chat_json_raw()` | `/opt/1116demo/pipeline/llm.py` |
| 依赖 | 无新增，纯标准库 + DeepSeek API |
| 缓存目录 | `/opt/1116demo/pipeline/data/cache/` |
| 单席渲染函数 | `pipeline.am12.render.render_result(result, title)` |
| 四象限函数 | `pipeline.am12.interactions.build_interactions` / `quadrants.build_payload` / `render_quadrants` |

服务器 8011 的 cwd 是 `/opt/1116demo`，解释器是 `/opt/ielts-coach/.venv/bin/python`。
不要让 A 线用 `sys.path` 指向 `/opt/1116demo-am12`：两个目录都有 `pipeline` 包，会撞。

## 1. 【必须】`_run_analysis` 换成 am12

文件：`server/app.py`

现在：

```python
from pipeline import analyze_speech
# 再靠签名反射判断有没有 side
```

改成：

```python
from pipeline.am12 import analyze_speech

result = analyze_speech(
    turn.transcript,
    turn.seat,
    turn.side,
    turn.speech_type,
    room.motion,
)
rooms.set_analysis(turn_id, result.get("structure"), result.get("items"))
```

- `side` / `speech_type` / `transcript` Turn 里已有；
- `items` 现在是 `[]`，合法，不要因此报错；
- 单席约 60–90 秒，已经在 `_ANALYSIS` 线程池里，保持后台。

## 2. 【必须】`_seat_view` 下发 `structure`

文件：`server/app.py::_seat_view`

现在每个 `entry` 只有 `items`，**没有 `structure`**，所以前端拿不到图。

加一行：

```python
entry["structure"] = t.get("structure") if t["status"] == "published" else None
```

前端就能拿到：

```
plan[].structure.roles
plan[].structure.step10_argumentative_graph
plan[].structure.step11_transitive_reduction
plan[].structure.step12_diagram_description
```

如果暂时不想给所有人看，至少给本人和 host 看。

## 3. 【必须】确认 `speech_type` 传什么

`rooms.DEFAULT_PLAN` 现在存的是 `"Prime Minister"` 这类标签，不是 `"立论"`。

B 线只存不推断，所以**能跑**。但如果 UI 要显示中文轮次，建议加映射：

```python
SPEECH_TYPE = {
    "OG1": "立论", "OO1": "立论", "OG2": "反驳", "OO2": "反驳",
    "CG1": "extension", "CO1": "extension", "CG2": "extension", "CO2": "总结",
}
```

传 `SPEECH_TYPE.get(turn.seat, turn.speech_type)`。

## 4. 【推荐】保存 `degraded` / `meta`

`rooms.set_analysis(turn_id, structure, items)` 现在只存结构，**丢掉了**：

```json
"degraded": true,
"meta": {"steps_failed": [11], "errors": {...}, "asr_corrections": [...]}
```

如果 UI 想显示“部分步骤已回退”，需要给 Turn 加一个 `analysis_meta` 字段，或把整个 result 存下来。
不显示也可以，但不能把 `degraded` 当失败/分数。

## 5. 【推荐】单席 HTML 路由

分析完成后直接生成：

```python
from pipeline.am12.render import render_result

html = render_result(result, f"{turn.seat} · am12")
out_dir = rooms.DATA_DIR / room.code / "am12"
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / f"{turn.id}.html").write_text(html, encoding="utf-8")
```

路由：

```python
@app.get("/rooms/{code}/am12/{turn_id}.html")
def am12_page(code: str, turn_id: int):
    path = rooms.DATA_DIR / code / "am12" / f"{turn_id}.html"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="text/html")
```

这条最快：手机端直接 iframe / 打开链接就能看到图。

## 6. 【可选】8 席完成后生成四象限

```python
from pipeline.am12.interactions import build_interactions
from pipeline.am12.quadrants import build_payload, render_quadrants

analyses = [t.structure for t in room.plan if t.structure]
order = [t.seat for t in room.plan if t.structure]
inter = build_interactions(analyses, order=order, format="bp8")
html = render_quadrants(build_payload(analyses, inter, "bp8"), f"{room.code} · 四象限")
```

注意：

- 必须 8 席齐全，缺一席会抛 `ValueError`；
- 发言顺序用 `room.plan` 的实际顺序，不要写死；
- 4 人赛制传 `format="bp4"`，布局会自动变成两块 bench。

## 7. 不要做

- 不要从 `role` 推断 `side` / `speech_type` / 人数；
- 不要把 `degraded` 当分数或失败；
- 不要加 `scores / total / grade / winner / rank`；
- 不要假设发言顺序固定（`speech_order` 以实际为准）；
- 不要 `sys.path` 指向 `/opt/1116demo-am12`。

## 8. 验收

```bash
# 用 8011 同一个解释器
cd /opt/1116demo
/opt/ielts-coach/.venv/bin/python -c "
from pipeline.am12 import analyze_speech
from pipeline.am12.render import render_result
print('import ok')
"
```

然后：

1. `POST /api/turns/{id}/analyze` 返回 `queued`；
2. `GET /api/current?view=seat&seat=OG1&device_id=...` 的 `plan[].structure` 非空；
3. `/rooms/{code}/am12/{turn_id}.html` 能打开；
4. 8 席完成后 `/rooms/{code}/am12/quadrants.html` 能打开。

## 9. 当前不挡接入的东西

- **B4 条目/反馈**：`items=[]`，用户已明确留作未来开发；
- **B6 交锋层**：已完成，属于第 6 条的可选增强；
- **B5 对拍**：和 A 线接入无关。

最小可演示路径：**第 1 + 2 条**。做完这两条，房间里就能看到每个人的论证结构。
