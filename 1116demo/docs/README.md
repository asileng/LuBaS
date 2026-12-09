# 文档索引（先读这一页）

> 1116demo 的文档有点多。这页只回答一个问题：**我想知道 X，该读哪个文件。**

## 30 秒入口

- 想知道**现在做到哪了 / 下一步做什么** → `../TASKS.md` 顶部的 **NEXT** 表
- 想知道**今天为什么这么改** → `HANDOFF-2026-11-25.md`
- 想知道**分析质量怎么提** → `AM-QUALITY-PLAN.md`

## 地图

| 文件 | 回答什么问题 | 什么时候读 |
|---|---|---|
| `../TASKS.md` | 待办、验收口径、每个 N 项的状态 | 接手 / 排期 |
| `HANDOFF-2026-11-25.md` | 今天做了什么、为什么这么定、坑在哪 | 接手第一天 |
| `AM-QUALITY-PLAN.md` | 12 步逐步诊断、六道图闸门、Batch 1–3 改造方案 | 改管线前 |
| `BUGS.md` | 已知缺陷的复现、根因、线上处置 | 遇到"图不对" |
| `CASES.md` | 经典案例（含原标签取用口径、渲染规则摘要） | 想知道某个决定从哪来 |
| `DISCOURSE-RATIONALE.md` | 为什么"时间顺序只做 soft prior" | 质疑排序规则时 |
| `REPORT-PROMPT.md` | 报告里的「结构预告」怎么评 | 做报告生成时 |
| `AM12.md` / `A-LINE-*.md` | 12 步管线的接口与契约 | 改 `pipeline/` |
| `DEPLOY*.md` / `SINGLE-DEVICE.md` / `ASR.md` | 部署、单设备代录、转写 | 上线 / 排障 |

## 单一真源（别在别处抄）

| 内容 | 真源 |
|---|---|
| 泳道图的视觉规则 | `../tools/lane_render.py` 顶部 docstring |
| 12 步 prompt | 服务器 `/opt/1116demo/argument-mining-pipeline/argument_mining.py` |
| 标签（中文/英文/CREI） | `cases/seats/labels-{SEAT}.json`、`cases/oo1-s1-labels.json` |
| 跨席交锋关系 | `cases/clashes.json`（由 `tools/clash_extract.py` 生成） |
| 8 席结构 | 房间 `server/data/rooms/current.json` 的 `plan[].structure` |

> 数字引用请写清"来自哪次运行"（如 `oo1-s1-discourse`），不同运行的组件数/节点数不能混着比。

## 产物在哪

- 图：`https://am.luluya4.xyz:28443/static/cases/`（索引 `seats.html`）
- 本地生成目录：`../server/static/cases/`
- 本地→线上：`rsync -az server/static/cases/ 4agent-root:/opt/1116demo/server/static/cases/`
