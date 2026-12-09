"""
论点挖掘流水线 - 纯函数（中文版）
基于：Logical Reasoning of Large Language Models (ICLR Workshop 2026)

通用论点挖掘流水线，可处理任意文本材料。
所有函数均为纯函数：给定相同输入，产生相同输出，无副作用。
"""

import json
from typing import Dict, List, Any


def step1_extract_components(input_text: str) -> str:
    """提取论证组件（论点、论据、主论点）"""
    return f"""你是一位论点挖掘专家。分析以下文本，提取所有论证组件。

对每个组件提供：
- 唯一的数字ID
- 准确的文本片段（或忠实的改写）
- 角色："claim"（论点）、"premise"（论据）、"major_claim"（主论点）或"other"（其他）
- 简要说明其语境功能
- "explicit"标志：如果组件在文本中直接陈述则为true，如果是从语境推断或重建的则为false

指导原则：
- "claim"（论点）是论证者希望受众接受的命题。
- "premise"（论据）是支持或攻击某个论点的理由。
- "major_claim"（主论点）是总体论题；最多只有一个。
- 含义主要是推断而非直接陈述的组件应标记为explicit=false。
- 过滤掉对论证结构没有贡献的句子或片段。

输出格式（JSON数组）：
[
  {{"id": 1, "text": "...", "role": "premise", "note": "...", "explicit": true}},
  ...
]

输入文本：
\"\"\"
{input_text}
\"\"\""""


def step2_merge_components(components_json: str) -> str:
    """合并冗余或同义组件"""
    return f"""你是一位论点挖掘专家。识别应该被合并的组件组，因为它们：
1. 相互释义
2. 在同一推理线索中阐述同一点
3. 形成连贯的推理链（例如条件陈述及其含义）

对每个合并组，输出：
- 要合并的组件ID
- 合并后的文本（简洁，保留所有逻辑内容）
- 简要说明理由

如果不需要合并，输出空列表。

组件：
\"\"\"
{components_json}
\"\"\"

输出格式（JSON数组）：
[
  {{"merge_ids": [1, 3], "merged_text": "...", "justification": "..."}},
  ...
]"""


def step3_rewrite_components(input_text: str, components_json: str) -> str:
    """改写组件使其自包含、无歧义"""
    return f"""你是一位论点挖掘专家。改写每个组件使其：
- 自包含（无需原始语境即可理解）
- 无歧义（没有未解决的代词、省略或指示引用）
- 忠于原意

输入文本（作为语境）：
\"\"\"
{input_text}
\"\"\"

组件：
\"\"\"
{components_json}
\"\"\"

输出格式（JSON数组）：
[
  {{"id": 1, "original": "...", "rewritten": "..."}},
  ...
]"""


def step4_identify_conclusion(components_json: str) -> str:
    """识别主结论"""
    return f"""你是一位论点挖掘专家。识别论证的主结论——其他组件最终支持或攻击的中心论点。

考虑：
- 哪个组件代表论证者试图建立的最终观点？
- 哪些组件作为支持或反对另一组件的理由？

组件：
\"\"\"
{components_json}
\"\"\"

输出格式（JSON）：
{{
  "main_conclusion_id": 5,
  "explanation": "..."
}}"""


def step5_identify_premises(
    components_json: str,
    target_id: int,
    target_text: str,
    visited_ids: List[int] = None
) -> str:
    """识别前提关系（BFS策略）"""
    visited = "、".join(map(str, visited_ids)) if visited_ids else "无"
    return f"""你是一位论点挖掘专家。给定以下组件和目标结论，识别所有直接支持或攻击该结论的组件。

递归广度优先策略：
- 从主结论开始。
- 每一步，识别当前目标的直接前提。
- 每个识别的前提随后作为新目标加入广度优先队列。
- 每个组件最多扩展一次。
- 只有未访问的组件才能被分配为前提（防止循环并保持DAG结构）。

规则：
- 如果组件提供接受目标的理由，则支持目标。
- 如果组件提供拒绝目标的理由，则攻击目标。
- 只考虑直接相关的组件（不通过中介）。

已访问（不可分配为前提）：{visited}

组件：
\"\"\"
{components_json}
\"\"\"

目标结论（ID {target_id}）："{target_text}"

输出格式（JSON）：
{{
  "target_id": {target_id},
  "supports": [{{"id": 2, "text": "..."}}, ...],
  "attacks": [{{"id": 4, "text": "..."}}, ...]
}}"""


def step6_attach_unvisited(
    edges_json: str,
    unvisited_json: str,
    components_json: str
) -> str:
    """处理未连接的组件"""
    return f"""你是一位论点挖掘专家。以下组件在论证图中未被连接。

对每个未访问的组件，确定：
1. 它应该附加到哪个现有节点（作为支持或攻击）
2. 或者它是否应该与另一个未访问的组件合并

如果附加未访问的组件会创建循环，则合并相关组件。

当前图边：
\"\"\"
{edges_json}
\"\"\"

未访问组件：
\"\"\"
{unvisited_json}
\"\"\"

所有组件：
\"\"\"
{components_json}
\"\"\"

输出格式（JSON）：
{{
  "attachments": [
    {{"component_id": 7, "target_id": 3, "relation": "support"}},
    ...
  ],
  "merges": [
    {{"merge_ids": [8, 9], "merged_text": "..."}},
    ...
  ]
}}"""


def step7_classify_premises(
    conclusion_id: int,
    conclusion_text: str,
    premises_json: str
) -> str:
    """区分链接前提和收敛前提"""
    return f"""你是一位论点挖掘专家。将前提分类为"linked"（链接）或"convergent"（收敛）。

定义：
- **收敛（Convergent）**：每个前提独立支持/攻击结论。移除一个不会使其他前提无效。
- **链接（Linked）**：多个前提共同证明/反驳结论。它们形成一个单一的推理单元——移除一个会削弱或破坏推理。

特殊情况：
- **条件对**（如果-那么前提）：分类为linked。前件和后件共同形成条件论证——单独一个都不充分。
- **共同前提**（例如"X为真"+"如果X则Y"）：如果两者都是推理所必需的，则分类为linked。

结论（ID {conclusion_id}）："{conclusion_text}"

前提：
\"\"\"
{premises_json}
\"\"\"

输出格式（JSON数组）：
[
  {{"premise_ids": [2, 3], "type": "linked", "justification": "..."}},
  {{"premise_ids": [5], "type": "convergent", "justification": "..."}},
  ...
]"""


def step8_find_implicit_premises(
    input_text: str,
    conclusion_id: int,
    conclusion_text: str,
    stated_premises_json: str
) -> str:
    """识别隐性前提（省略三段论）"""
    return f"""你是一位论点挖掘专家。识别使推理在逻辑上有效所必需的隐性（未陈述）前提。

指导原则：
- 只有当隐性前提对逻辑有效性是必需的且未在文本中直接陈述时，才标记为隐性。
- 不要重复已经明确的内容。
- 关注弥合前提与结论之间逻辑鸿沟的假设。
- 区分：(a) 完全未陈述的前提 vs. (b) 部分由语境暗示的前提。只有(a)类应标记为隐性。

语境（原始文本）：
\"\"\"
{input_text}
\"\"\"

推理关系：
- 结论（ID {conclusion_id}）："{conclusion_text}"
- 已陈述前提：{stated_premises_json}

输出格式（JSON数组）：
[
  {{"text": "...", "role": "implicit_premise", "justification": "..."}},
  ...
]"""


def step9_classify_attack(
    attacker_id: int,
    attacker_text: str,
    attacked_id: int,
    attacked_text: str,
    inference_links_json: str
) -> str:
    """区分反驳（rebuttal）和削弱（undercut）"""
    return f"""你是一位论点挖掘专家。判断此攻击是反驳（rebuttal）还是削弱（undercut）。

定义：
- **反驳（Rebuttal）**：直接挑战组件的真实性或可接受性。
  例如："草坪根本不是湿的"反驳"草坪是湿的"。
- **削弱（Undercut）**：接受组件但通过提供替代解释来阻止推理。
  例如："洒水器整夜运行"接受"草坪是湿的"但阻止"因此，下雨了"的推理。

关键测试：攻击者是否认真实性（反驳），还是接受真实性但证明推理不成立（削弱）？

攻击关系：
- 攻击者（ID {attacker_id}）："{attacker_text}"
- 被攻击（ID {attacked_id}）："{attacked_text}"

涉及被攻击结论的推理链接：
\"\"\"
{inference_links_json}
\"\"\"

输出格式（JSON）：
{{
  "attacker_id": {attacker_id},
  "attacked_id": {attacked_id},
  "type": "rebuttal" | "undercut",
  "explanation": "..."
}}"""


def step10_build_graph(components_json: str, relations_json: str) -> str:
    """构建论证图（DAG）"""
    return f"""你是一位论点挖掘专家。构建一个论证图，表示为有向无环图（DAG）。

规则：
- 每个节点是一个论证组件（包含ID和文本）。
- 每条边是一个有向关系："support"（支持）或"attack"（攻击）。
- 图必须是无环的——前提不能被自己的结论支持。
- 关系是单向的：从前提到结论。

组件：
\"\"\"
{components_json}
\"\"\"

关系：
\"\"\"
{relations_json}
\"\"\"

输出格式（JSON）：
{{
  "nodes": [
    {{"id": 1, "text": "...", "type": "premise" | "conclusion" | "implicit_premise"}},
    ...
  ],
  "edges": [
    {{"from": 2, "to": 5, "relation": "support"}},
    ...
  ]
}}"""


def step11_transitive_reduction(graph_json: str) -> str:
    """传递规约（移除冗余边）"""
    return f"""你是一位论点挖掘专家。对此DAG执行传递规约。

移除保持可达性所不需要的边：
- 如果存在路径A→B→C，则移除直接边A→C。
- 只移除不改变任何节点对之间可达性的边。

图：
\"\"\"
{graph_json}
\"\"\"

输出格式（JSON）：
{{
  "reduced_edges": [
    {{"from": 2, "to": 5, "relation": "support"}},
    ...
  ],
  "removed_edges": [
    {{"from": 2, "to": 5, "reason": "间接路径存在: 2→3→5"}},
    ...
  ]
}}"""


def step12_generate_diagram_description(graph_json: str) -> str:
    """生成图表描述（用于可视化）"""
    return f"""你是一位论点挖掘专家。生成适合图表渲染的结构化描述。

视觉区分：
- 显性前提（黑色节点）vs. 隐性前提（灰色节点）
- 支持关系（黑色边）vs. 攻击关系（红色边）
- 主结论（蓝色节点）

图：
\"\"\"
{graph_json}
\"\"\"

输出格式（JSON）：
{{
  "diagram_nodes": [
    {{"id": 1, "label": "...", "color": "black" | "gray" | "blue"}},
    ...
  ],
  "diagram_edges": [
    {{"from": 2, "to": 5, "color": "black" | "red", "style": "solid" | "dashed"}},
    ...
  ],
  "legend": {{
    "black_node": "显性前提",
    "gray_node": "隐性前提",
    "blue_node": "主结论",
    "black_edge": "支持",
    "red_edge": "攻击"
  }}
}}"""


def step13_generate_xml_dag(
    input_text: str,
    components_json: str,
    relations_json: str
) -> str:
    """生成XML格式的DAG，包含原文和命名实体"""
    return f"""你是一位论点挖掘专家。将论证图转换为XML格式的有向无环图（DAG），并提取命名实体。

要求：
1. 每个节点必须包含：
   - id: 组件ID
   - type: 角色类型（major_claim/claim/premise/implicit_premise）
   - label: 简短标签（20字以内）
   - full_text: 组件完整文本
   - source_text: 对应的原文片段（从原始文本中精确提取）
   - entities: 命名实体列表

2. 命名实体分类：
   - PERSON: 人名
   - ORG: 组织机构
   - WORK: 作品名称（画作、著作等）
   - PLACE: 地名
   - TERM: 专业术语/理论名称
   - TIME: 时间概念

3. 每条边必须包含：
   - from: 起点节点ID
   - to: 终点节点ID
   - type: support（支持）或 attack（攻击）

原始文本：
\"\"\"
{input_text}
\"\"\"

论证组件：
\"\"\"
{components_json}
\"\"\"

论证关系：
\"\"\"
{relations_json}
\"\"\"

输出格式（XML）：
```xml
<?xml version="1.0" encoding="UTF-8"?>
<argument_dag>
  <metadata>
    <title>论证图标题</title>
    <source_text>原始文本摘要</source_text>
    <created_at>生成时间</created_at>
  </metadata>
  
  <nodes>
    <node id="1" type="premise" label="简短标签">
      <full_text>组件完整文本</full_text>
      <source_text>对应原文片段</source_text>
      <entities>
        <entity type="PERSON" name="人名">上下文说明</entity>
        <entity type="WORK" name="作品名">上下文说明</entity>
        <entity type="TERM" name="术语">上下文说明</entity>
      </entities>
    </node>
    ...
  </nodes>
  
  <edges>
    <edge from="1" to="2" type="support"/>
    <edge from="3" to="2" type="attack"/>
    ...
  </edges>
</argument_dag>
```"""


# ============================================================
# 工具函数
# ============================================================

def parse_json(response: str) -> Any:
    """解析LLM返回的JSON响应"""
    response = response.strip()
    if "```json" in response:
        start = response.find("```json") + 7
        end = response.find("```", start)
        response = response[start:end].strip()
    elif "```" in response:
        start = response.find("```") + 3
        end = response.find("```", start)
        response = response[start:end].strip()
    return json.loads(response)


def components_to_json(components: List[Dict]) -> str:
    """将组件列表转换为JSON字符串"""
    return json.dumps(components, ensure_ascii=False, indent=2)


def relations_to_json(relations: List[Dict]) -> str:
    """将关系列表转换为JSON字符串"""
    return json.dumps(relations, ensure_ascii=False, indent=2)


# ============================================================
# 步骤映射
# ============================================================

STEPS = {
    1: step1_extract_components,
    2: step2_merge_components,
    3: step3_rewrite_components,
    4: step4_identify_conclusion,
    5: step5_identify_premises,
    6: step6_attach_unvisited,
    7: step7_classify_premises,
    8: step8_find_implicit_premises,
    9: step9_classify_attack,
    10: step10_build_graph,
    11: step11_transitive_reduction,
    12: step12_generate_diagram_description,
    13: step13_generate_xml_dag,
}


def get_prompt(step: int, **kwargs) -> str:
    """获取指定步骤的提示词
    
    Args:
        step: 步骤编号 (1-13)
        **kwargs: 该步骤所需的参数
    
    Returns:
        格式化后的提示词字符串
    """
    if step not in STEPS:
        raise ValueError(f"无效步骤: {step}，必须为1-13。")
    return STEPS[step](**kwargs)