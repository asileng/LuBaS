"""
Argument Mining Pipeline - Pure Functions
Based on: Logical Reasoning of Large Language Models (ICLR Workshop 2026)

通用论点挖掘流水线，可处理任意文本材料。
所有函数均为纯函数：给定相同输入，产生相同输出，无副作用。
"""

import json
from typing import Dict, List, Any


def step1_extract_components(input_text: str) -> str:
    """提取论证组件（claims, premises, major_claim）"""
    return f"""You are an argument mining expert. Analyze the following text and extract all argumentative components.

For each component, provide:
- A unique numeric ID
- The exact text span (or a faithful paraphrase)
- Its role: "claim", "premise", "major_claim", or "other"
- A brief note on its contextual function
- An "explicit" flag: true if directly stated, false if inferred from context

Guidelines:
- A "claim" is a proposition the arguer wants the audience to accept.
- A "premise" is a reason offered to support or attack a claim.
- The "major_claim" is the overarching thesis; there is at most one.
- Filter out sentences that do not contribute to argumentative structure.

Output format (JSON array):
[
  {{"id": 1, "text": "...", "role": "premise", "note": "...", "explicit": true}},
  ...
]

Input text:
\"\"\"
{input_text}
\"\"\""""


def step2_merge_components(components_json: str) -> str:
    """合并冗余或同义组件"""
    return f"""You are an argument mining expert. Identify groups of components that should be MERGED because they:
1. Paraphrase one another
2. Elaborate on the same point within the same line of reasoning
3. Form a coherent reasoning chain (e.g., a conditional statement and its implication)

For each merge group, output:
- The IDs of components to merge
- The merged text (concise, preserving all logical content)
- A brief justification

If no merging is needed, output an empty list.

Components:
\"\"\"
{components_json}
\"\"\"

Output format (JSON array):
[
  {{"merge_ids": [1, 3], "merged_text": "...", "justification": "..."}},
  ...
]"""


def step3_rewrite_components(input_text: str, components_json: str) -> str:
    """改写组件使其自包含、无歧义"""
    return f"""You are an argument mining expert. Rewrite each component so that it is:
- Self-contained (can be understood without the original context)
- Unambiguous (no unresolved pronouns, ellipses, or deictic references)
- Faithful in meaning to the original

Input text (for context):
\"\"\"
{input_text}
\"\"\"

Components:
\"\"\"
{components_json}
\"\"\"

Output format (JSON array):
[
  {{"id": 1, "original": "...", "rewritten": "..."}},
  ...
]"""


def step4_identify_conclusion(components_json: str) -> str:
    """识别主结论"""
    return f"""You are an argument mining expert. Identify the MAIN CONCLUSION of the argument — the central claim that other components ultimately support or attack.

Consider:
- Which component represents the ultimate point the arguer is trying to establish?
- Which components serve as reasons FOR or AGAINST another component?

Components:
\"\"\"
{components_json}
\"\"\"

Output format (JSON):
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
    visited = ", ".join(map(str, visited_ids)) if visited_ids else "none"
    return f"""You are an argument mining expert. Given the following components and a TARGET CONCLUSION, identify all components that DIRECTLY support or attack this conclusion.

RECURSIVE BREADTH-FIRST strategy:
- Start from the main conclusion.
- At each step, identify direct premises for the current target.
- Each identified premise is then expanded as a new target.
- Each component is expanded AT MOST ONCE.
- Only UNVISITED components may be assigned as premises.

Rules:
- A component supports the target if it provides a reason to accept it.
- A component attacks the target if it provides a reason to reject it.
- Only consider DIRECTLY related components (not through intermediaries).

Already visited (do not assign as premises): {visited}

Components:
\"\"\"
{components_json}
\"\"\"

Target conclusion (ID {target_id}): "{target_text}"

Output format (JSON):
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
    return f"""You are an argument mining expert. The following components were NOT connected to the argument graph.

For each unvisited component, determine:
1. Which existing node it should attach to (as support or attack)
2. OR whether it should be merged with another unvisited component

If attaching would create a cycle, merge the components involved.

Current graph edges:
\"\"\"
{edges_json}
\"\"\"

Unvisited components:
\"\"\"
{unvisited_json}
\"\"\"

All components:
\"\"\"
{components_json}
\"\"\"

Output format (JSON):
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
    return f"""You are an argument mining expert. Classify premises as either LINKED or CONVERGENT.

Definitions:
- **Convergent**: each premise independently supports/attacks the conclusion. Removing one does not invalidate the others.
- **Linked**: multiple premises jointly justify/refute the conclusion. Removing one weakens or destroys the reasoning.

Special cases:
- **Conditional pairs** (if-then premises): classify as LINKED.
- **Co-premises** (e.g., "X is true" + "if X then Y"): classify as LINKED if both are needed.

Conclusion (ID {conclusion_id}): "{conclusion_text}"

Premises:
\"\"\"
{premises_json}
\"\"\"

Output format (JSON array):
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
    return f"""You are an argument mining expert. Identify IMPLICIT (unstated) premises necessary for the inference to be logically valid.

Guidelines:
- Only mark as IMPLICIT if NECESSARY for logical validity AND NOT directly stated.
- Do not restate what is already explicit.
- Focus on assumptions that bridge the logical gap between premises and conclusion.
- Distinguish: (a) wholly unstated vs. (b) partially implied. Only (a) should be flagged.

Context (original text):
\"\"\"
{input_text}
\"\"\"

Inferential relation:
- Conclusion (ID {conclusion_id}): "{conclusion_text}"
- Stated premises: {stated_premises_json}

Output format (JSON array):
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
    return f"""You are an argument mining expert. Determine whether this attack is a REBUTTAL or an UNDERCUT.

Definitions:
- **Rebuttal**: directly challenges the truth or acceptability of a component.
  Example: "The lawn isn't wet at all" rebuts "The lawn is wet."
- **Undercut**: accepts the component but blocks the inference by offering an alternative explanation.
  Example: "The sprinkler ran overnight" accepts "The lawn is wet" but blocks "Therefore, it rained."

Key test: Does the attacker deny the truth (rebuttal), or accept it but show inference doesn't hold (undercut)?

Attack relation:
- Attacker (ID {attacker_id}): "{attacker_text}"
- Attacked (ID {attacked_id}): "{attacked_text}"

Inference links involving the attacked conclusion:
\"\"\"
{inference_links_json}
\"\"\"

Output format (JSON):
{{
  "attacker_id": {attacker_id},
  "attacked_id": {attacked_id},
  "type": "rebuttal" | "undercut",
  "explanation": "..."
}}"""


def step10_build_graph(components_json: str, relations_json: str) -> str:
    """构建论证图（DAG）"""
    return f"""You are an argument mining expert. Construct an argumentative graph as a DAG.

Rules:
- Each node is an argumentative component (with ID and text).
- Each edge is a directed relation: "support" or "attack".
- The graph must be acyclic.
- Relations are unidirectional: from premise to conclusion.

Components:
\"\"\"
{components_json}
\"\"\"

Relations:
\"\"\"
{relations_json}
\"\"\"

Output format (JSON):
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
    return f"""You are an argument mining expert. Perform transitive reduction on this DAG.

Remove edges that are NOT necessary to preserve reachability:
- If path A→B→C exists, remove direct edge A→C.
- Only remove edges that don't change reachability between any node pair.

Graph:
\"\"\"
{graph_json}
\"\"\"

Output format (JSON):
{{
  "reduced_edges": [
    {{"from": 2, "to": 5, "relation": "support"}},
    ...
  ],
  "removed_edges": [
    {{"from": 2, "to": 5, "reason": "indirect path exists: 2→3→5"}},
    ...
  ]
}}"""


def step12_generate_diagram_description(graph_json: str) -> str:
    """生成图表描述（用于可视化）"""
    return f"""You are an argument mining expert. Produce a structured description for diagram rendering.

Visual distinctions:
- Explicit premises (black nodes) vs. implicit premises (gray nodes)
- Support relations (black edges) vs. attack relations (red edges)
- Main conclusion (blue node)

Graph:
\"\"\"
{graph_json}
\"\"\"

Output format (JSON):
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
    "black_node": "explicit premise",
    "gray_node": "implicit premise",
    "blue_node": "main conclusion",
    "black_edge": "support",
    "red_edge": "attack"
  }}
}}"""


def step13_generate_xml_dag(
    input_text: str,
    components_json: str,
    relations_json: str
) -> str:
    """Generate XML format DAG with source text and named entities"""
    return f"""You are an argument mining expert. Convert the argument graph into XML format DAG and extract named entities.

Requirements:
1. Each node must contain:
   - id: Component ID
   - type: Role type (major_claim/claim/premise/implicit_premise)
   - label: Short label (within 20 characters)
   - full_text: Complete component text
   - source_text: Corresponding original text excerpt (extracted precisely)
   - entities: Named entity list

2. Named entity categories:
   - PERSON: Person names
   - ORG: Organizations
   - WORK: Artwork/book titles
   - PLACE: Place names
   - TERM: Technical terms/theory names
   - TIME: Temporal concepts

3. Each edge must contain:
   - from: Source node ID
   - to: Target node ID
   - type: support or attack

Original text:
\"\"\"
{input_text}
\"\"\"

Components:
\"\"\"
{components_json}
\"\"\"

Relations:
\"\"\"
{relations_json}
\"\"\"

Output format (XML):
```xml
<?xml version="1.0" encoding="UTF-8"?>
<argument_dag>
  <metadata>
    <title>Argument graph title</title>
    <source_text>Original text summary</source_text>
    <created_at>Generation time</created_at>
  </metadata>
  
  <nodes>
    <node id="1" type="premise" label="Short label">
      <full_text>Complete component text</full_text>
      <source_text>Corresponding original text</source_text>
      <entities>
        <entity type="PERSON" name="Name">Context description</entity>
        <entity type="WORK" name="Title">Context description</entity>
        <entity type="TERM" name="Term">Context description</entity>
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
}


def get_prompt(step: int, **kwargs) -> str:
    """获取指定步骤的提示词
    
    Args:
        step: 步骤编号 (1-12)
        **kwargs: 该步骤所需的参数
    
    Returns:
        格式化后的提示词字符串
    """
    if step not in STEPS:
        raise ValueError(f"Invalid step: {step}. Must be 1-12.")
    return STEPS[step](**kwargs)