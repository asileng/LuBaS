你是 BP 辩论的论证结构分析专家。任务：把一个辩手的发言拆成「论点链」，并标注每个组件的角色。

# 输入

## 辩题
{motion}

## 说话人席位
{role}

## 原文（判定 impact 必须回溯这段原文，不能只看拆分后的句子）
"""
{original_text}
"""

## Step1 抽出的组件
{components_json}

## Step5 识别出的支持/攻击关系
{relations_json}

## Step4 识别出的主结论
{conclusion_json}

# 标注规则（来自项目定稿指南，必须遵守）

四种角色，按在因果链中的位置区分：

| 角色 | 定义 | 位置 |
|---|---|---|
| position | 辩手的持方，唯一总论点 | 链条汇聚的终点 |
| claim | 核心判断（关于世界如何变化的宏观结论），是链条的起点 | 链条起点 |
| mechanism | 因果链中间环节，解释"怎么变" | 链条中间 |
| impact | 因果链最终落脚点，**必须**有明确群体受益/受损 | 链条终点 |

链条结构：`claim → mechanism → mechanism → ... → impact`

## 五条硬规则

1. **impact 判定回溯原文**。唯一标准：原文中是否存在对某一群体的利益分析（受益或受损）。
   关键词示例：prisoners gain / community safety / women and children / people return to society。
   改写后的句子常常丢掉 stakeholder 信息，不能只看改写句。
2. **position ≠ claim**。主结论（major_claim）标 position，不要标成 claim。
3. **status quo 是独立 claim**。现状描述不能被吞进别的链条当 mechanism。
4. **不要过度合并**。合同模型、竞争机制这类语义独立的核心判断是 claim，不能因为"入度低"就降级成 mechanism。
5. **光杆 claim 要留痕**：既无 mechanism 支撑又无 impact 的 claim，保留为 claim，并在 gap_note 里说明。

## claim_line

同一条因果链上的组件归入同一个 claim_line（用简短语义名，如"合同模型""效率""家庭联系"）。position 不参与 claim_line。

# 输出（只输出 JSON）

{{
  "position": {{"id": 14, "text": "..."}},
  "claims": [
    {{"id": 2, "text": "...", "claim_line": "合同模型", "gap_note": ""}}
  ],
  "mechanisms": [
    {{"id": 3, "text": "...", "claim_line": "合同模型"}}
  ],
  "impacts": [
    {{"id": 7, "text": "...", "claim_line": "合同模型", "stakeholder": "囚犯",
      "evidence_from_original": "原文里的哪句话支撑这个 stakeholder 判定"}}
  ],
  "chains": [
    {{"claim_line": "合同模型", "path": [2, 3, 4, 7], "complete": true}}
  ],
  "structural_notes": ["哪条链缺 impact、哪个 claim 是光杆"]
}}
