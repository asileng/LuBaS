# 与 A 线衔接：发言时序是 B6 的前置条件

> 状态：**未决，需 A 线在打标签时提供。**
> 影响：B6 的方向铁律、四象限图的箭头方向、以及“谁在回应谁”。

## 1. 问题

B6 的唯一硬方向是：

> **只有后发言者可以指向先发言者。**

现在的代码默认 BP 标准序：

```
OG1 → OO1 → OG2 → OO2 → CG1 → CO1 → CG2 → CO2
```

但实际比赛/训练可能不是这个顺序。已知可能出现的 bench 顺序至少两种：

```
OO → OG → CO → CG
OG → OO → CG → CO
```

同一 bench 内两个席位的先后也可能变。**不能把顺序写死在 B 线。**

## 2. A 线必须提供什么

每条发言至少带一个时间字段：

| 字段 | 类型 | 用途 |
|---|---|---|
| `speech_order` | int | 直接给出顺序，1 最早 |
| 或 `started_at` | epoch 秒 | B6 按时间排序 |

同时保留：

- `role`：OG1 / OO1 / ... / CO2
- `side`：gov / opp
- `speech_type`：立论 / 反驳 / extension / 总结
- `bench`：og / oo / cg / co

`analyze_speech` 本身不需要时序；**只有 B6 需要**。

## 3. B 线怎么接

```python
from pipeline.am12.interactions import build_interactions

result = build_interactions(
    analyses,                 # 8 份 am12 结果
    order=["OO1", "OO2", "OG1", "OG2", "CO1", "CO2", "CG1", "CG2"],
)
```

也可以：

- 在每份分析结果的 `meta.speech_order` 或 `meta.started_at` 里写；
- 或 CLI：`--order OO,OG,CO,CG`（四 bench）或 `--order OO1,OO2,OG1,...`（八席）。

优先级：

```
CLI order > analysis.meta.speech_order > analysis.meta.started_at > 默认 BP 序
```

结果里会写：

```json
"meta": {
  "speaker_order": ["OO1", "OO2", ...],
  "order_source": "cli" | "analysis.meta" | "analysis.meta.started_at" | "default"
}
```

## 4. 显示层

- 四象限的**位置**仍按 bench 固定（OG / OO / CG / CO），不随顺序动。
- **箭头方向**按 `speaker_order`。
- 四象限页顶部已有“发言顺序”时间条（1–8），每张席位卡右上角也有序号；象限标题带 bench 序号（1–4）。

## 5. 待 A 线确认

1. 实际打标签时，`speech_order` 能不能随每次上传一起写进房间数据？
2. bench 顺序是否固定？如果不固定，前端象限是否也要跟着换位？
3. 同一 bench 内两个席位的先后顺序由谁决定（主持人排程 / 房间配置）？
