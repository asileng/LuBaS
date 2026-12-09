# ABP 2023 总决赛 · am12 标注结果

> 本文已被 `docs/results/` 取代。最新结果与数字以那里为准：
>
> - `docs/results/index.html`：OG1 / CG1 交互式论证图
> - `docs/results/summary.md`：同一批数据的文字版
> - `docs/results/og1.json`、`cg1.json`：去掉 `raw_steps` 的结果
>
> 本文保留为第一轮（B1/B2）的记录，不再逐条维护。

## 第一轮结论（已被取代）

- 30 条组件 → 合并 14 组 → 15 节点 / 14 边；只有 `premise / conclusion / implicit` 三种节点类型。
- CG1 的 step11 模型结果改变可达性，回退确定性规约。
- 没有 B3 角色链，所以图上看不出 position / claim / mechanism / impact。

## 现在多了什么

1. **B3 角色链**：position / claim / mechanism / impact，带 `claim_line` 和 `stakeholder`。
2. **ASR 明显错误修正**：`our Cuban history` → `our human history`，修正记录在 `meta.asr_corrections`。
3. **交互式图**：菱形 / 矩形 / 六边形、claim_line 配色、隐性虚线、stakeholder 红字、链条高亮、缩放拖动。
4. **`temperature=0`**：同一输入的可复现性显著提高，但仍不承诺逐字节相同。
