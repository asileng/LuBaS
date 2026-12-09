# pipeline —— 分析管线

**只吃文本，不碰音频、房间、浏览器。**

两条入口并存：

| 入口 | 用途 | 调用量 |
|---|---|---|
| `pipeline.analyze_speech` | fast-v1，A 线正在用 | 6 次 |
| `pipeline.am12.analyze_speech` | 12 步新契约 | 12 步 + BFS |

新契约详见 [../docs/AM12.md](../docs/AM12.md)。

## 用法（am12）

```bash
export DEEPSEEK_API_KEY=sk-...
cd 1116demo
../.venv/bin/python -m pipeline.run_cli \
  --role OG1 --side gov --speech-type 立论 \
  --motion "Should we privatize prisons" \
  --file pipeline/sample_og1.txt \
  --out /tmp/og1_am12.json
```

服务器将来切换只需要：

```python
from pipeline.am12 import analyze_speech
result = analyze_speech(text, role, side, speech_type, motion)
```

`side` / `speech_type` 必须由调用方给出，管线不会从 role 推断。

## 文件

| 文件 | 作用 |
|---|---|
| `am12/schema.py` | 结果契约、空结构、无环检查、禁止字段 |
| `am12/prompts.py` | 直接加载 canonical `argument_mining.py`，算 prompt 版本 |
| `am12/runner.py` | 12 步编排、BFS、失败隔离、缓存 |
| `am12/selftest.py` | 离线假 LLM 自检 |
| `am12/fixtures.py` | 把 ABP 八席转写切成 8 段 |
| `am12/render.py` | 把结果 JSON 渲染成可单独打开的 HTML（单席论证图） |
| `am12/format.py` | 赛制/席位配置：`bp8`、`bp4`、自定义 JSON |
| `am12/interactions.py` | B6：按赛制两两比较，产出 clash / rebuttal / extension / cross_extension |
| `am12/quadrants.py` | B7：四象限交锋图 |
| `analyze.py` | fast-v1 旧编排（保留给 A 线） |
| `llm.py` | DeepSeek 调用（标准库），JSON 容错 |
| `prompts/role_tagging.md` | 角色标注（fast-v1 用） |
| `prompts/feedback.md` | 中文个人反馈（fast-v1 用） |
| `run_cli.py` | CLI 入口（默认 am12，`--legacy` 回旧线） |

`pipeline/vendor/` 已删除。prompt 只保留 `argument-mining-pipeline/argument_mining.py` 一份。

## 自检

```bash
../.venv/bin/python -m pipeline.am12.selftest
../.venv/bin/python -m pipeline.selftest
```
