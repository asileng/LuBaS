# Role Tagging Prompt — 论证组件角色标注指南

## 背景反思：之前犯的错误

1. **过度合并**：把独立 claim（如"合同模型"）降级为 mechanism，导致论证结构失真。原因是只看图论结构（入度/出度），忽略了组件本身的语义独立性。
2. **对 impact 过于严格**：只看提取后的命题文本，忽略了原文中已有的 stakeholder 描述。正确做法是回溯原文。
3. **混淆 position 与 claim**：major_claim 应标记为 position，不是 claim。
4. **错误合并 status quo**：status quo（现状描述）是独立 claim，不应被吞入其他链条作为 mechanism。
5. **忽略链条完整性**：没有系统性检查每条 mechanism 链是否有 impact 终点。

---

## 标注流程

### 第一步：理解组件，回溯原文

对 step1 的每个组件，**必须同时阅读原文（text 字段）和改写文本（step3 rewriting）**。原文包含改写中可能丢失的关键信息，尤其是 stakeholder 描述。

### 第二步：分配 Role

四种 role，按论证链条中的位置区分：

| Role | 定义 | 在链条中的位置 | 视觉标记 |
|------|------|---------------|---------|
| **position** | 辩手的持方，唯一的总论点 | 链条汇聚的终点 | 蓝色菱形 |
| **claim** | 核心判断，关于世界如何变化的宏观结论 | 链条的**起点** | 彩色菱形 |
| **mechanism** | 因果链条中的中间环节，解释变化过程 | 链条的**中间** | 彩色矩形 |
| **impact** | 因果链条的最终落脚点，有明确的群体受益/受损分析 | 链条的**终点** | 彩色六边形 |

**链条结构**：`claim → mechanism → mechanism → ... → impact`

### 第三步：检查光杆 claim

对每个 claim 节点，检查三种情况：

1. **展开不足**：无 mechanism 支撑也无 impact → 保留为 claim，标记为论证缺口
2. **本身含 stakeholder**：原文明确描述了某群体的受益/受损 → **改为 impact**
   - 判断标准：回到**原文**（非改写文本），寻找任何群体的利益描述
   - 关键词：prisoners gain/achieve/receive, community safety, women/children benefit, people return to society...
3. **应并入其他链条**：该节点实际是另一个 claim 的支撑论据 → 取消 claim 地位，改为 mechanism，调整节点位置到支撑目标的后方

### 第四步：检查机制链条完整性

对每条机制链条：
- 有 impact 终点 ✓
- 无 impact 终点 → 论证有缺口（辩手没有说明"这为什么重要"）

### 第五步：检查 mechanism 合法性

mechanism 的网络特征：
- **必须连接到**一个 claim 或 mechanism（上游）
- **必须连接到**一个 mechanism 或 impact（下游），少数情况下可无下游
- 如果一个节点既无上游也无下游连接，它不应该被标为 mechanism

---

## impact 判定核心规则

> **回溯原文，而非看改写后的命题。**

判定一个节点是否为 impact 的唯一标准：**原文中是否存在对某一群体的利益分析（受益或受损）**。

- 改写后的命题可能丢失 stakeholder 信息
- 原文中的 "ensuring prisoners gain skills" "prisoners do not have to travel" "women and children" "community safety" 都是 stakeholder 信号
- 如果原文没有提及任何群体 → 不是 impact
- impact 永远在 mechanism 链条的末端

---

## Claim Line（颜色线）分配规则

每条 claim 线用不同颜色区分，该 claim 下的所有 mechanism 和 impact 继承同色：
- 同一条因果链上的所有节点归属同一个 claim line
- position 始终为蓝色
- implicit 节点（隐性前提）用 45% 透明度

---

## 示例：OG1 标注结果

```
Position: id=14（蓝色）

Claim: id=6（效率）, id=2（合同模型）

Mechanism:
  效率线(绿): id=5(竞争), id=8(服务), id=10(外部企业)
  合同线(紫): id=3(人道标准), id=4(服务+检查)
  家庭线(绿): id=12(更多监狱→家庭联系)

Impact:
  id=1（SH: 囚犯）— 原文: "prisoners do not receive services, recidivism cycle"
  id=7（SH: 囚犯）— 原文: "ensuring prisoners gain skills for employment"
  id=9（SH: 社区）— 原文: "prevention strategies, addressing root causes of crime"
  id=11（SH: 妇女、儿童）— 原文: "specialized prisons for women and children"
  id=13（SH: 囚犯及家庭）— 原文: "rehabilitation is most effective with family"

链条完整性:
  效率链: 6→5,8,10→11(impact) ✓ + 1(impact) ✓
  合同链: 2→3,4→7(impact) ✓
  预防: 9(impact, 含stakeholder) ✓
  家庭链: 12→13(impact) ✓
```
