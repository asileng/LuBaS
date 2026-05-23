# Argument Mining Pipeline — Prompt Suite

Based on the 12-step pipeline from *Logical Reasoning of Large Language Models* (ICLR Workshop 2026).

---

## Step 1: Argumentative Components

Identify and extract all argumentative components from the input text. Distinguish elements that contribute to the argument (claims, premises, conclusions) from irrelevant content.

```
You are an argument mining expert. Analyze the following text and extract all argumentative components.

For each component, provide:
- A unique numeric ID
- The exact text span (or a faithful paraphrase)
- Its role: "claim", "premise", "major_claim", or "other"
- A brief note on its contextual function
- An "explicit" flag: true if the component is directly stated in the text, false if its meaning is inferred or reconstructed from context

Guidelines:
- A "claim" is a proposition the arguer wants the audience to accept.
- A "premise" is a reason offered to support or attack a claim.
- The "major_claim" is the overarching thesis; there is at most one.
- Components whose meaning is largely inferred rather than directly stated should have explicit=false.
- Filter out sentences or spans that do not contribute to the argumentative structure.

Output format (JSON array):
[
  {"id": 1, "text": "...", "role": "premise", "note": "...", "explicit": true},
  ...
]

Input text:
"""
{input_text}
"""
```

---

## Step 2: Merge Components (Optional)

Detect and merge argumentative components that are redundant, paraphrase each other, or form a coherent reasoning chain.

```
You are an argument mining expert. Below is a list of argumentative components extracted from a text.

Your task: identify groups of components that should be MERGED because they:
1. Paraphrase one another
2. Elaborate on the same point within the same line of reasoning
3. Form a coherent reasoning chain (e.g., a conditional statement and its implication)

For each merge group, output:
- The IDs of components to merge
- The merged text (concise, preserving all logical content)
- A brief justification

If no merging is needed, output an empty list.

Components:
"""
{components_json}
"""

Output format (JSON array):
[
  {"merge_ids": [1, 3], "merged_text": "...", "justification": "..."},
  ...
]
```

---

## Step 3: Component Rewriting (Optional)

Rewrite each component to be self-contained and unambiguous. Resolve pronouns, ellipses, and context-dependent expressions.

```
You are an argument mining expert. Below is a list of argumentative components extracted from a text.

Your task: rewrite each component so that it is:
- Self-contained (can be understood without the original context)
- Unambiguous (no unresolved pronouns, ellipses, or deictic references)
- Faithful in meaning to the original

For each component, provide:
- Original ID
- Original text
- Rewritten text

Input text (for context):
"""
{input_text}
"""

Components:
"""
{components_json}
"""

Output format (JSON array):
[
  {"id": 1, "original": "...", "rewritten": "..."},
  ...
]
```

---

## Step 4: Conclusion Identification

Identify the main conclusion from the set of argumentative components.

```
You are an argument mining expert. Below is a list of argumentative components extracted from a text.

Your task: identify the MAIN CONCLUSION of the argument — the central claim that other components ultimately support or attack.

Consider:
- Which component represents the ultimate point the arguer is trying to establish?
- Which components serve as reasons FOR or AGAINST another component?

Provide:
- The ID of the main conclusion
- A brief explanation of why it is the main conclusion

Components:
"""
{components_json}
"""

Output format (JSON):
{
  "main_conclusion_id": 5,
  "explanation": "..."
}
```

---

## Step 5: Premise Relation

Using a recursive breadth-first strategy, identify support and attack relations between components, starting from the main conclusion.

```
You are an argument mining expert. Given the following argumentative components and a TARGET CONCLUSION, identify all components that DIRECTLY support or attack this conclusion.

This step uses a RECURSIVE BREADTH-FIRST strategy:
- Start from the main conclusion.
- At each step, identify direct premises for the current target conclusion.
- Each identified premise is then expanded as a new target in a breadth-first queue.
- Each component is expanded AT MOST ONCE.
- Only UNVISITED components may be assigned as premises (prevents cycles and preserves DAG structure).

Rules:
- A component supports the target if it provides a reason to accept it.
- A component attacks the target if it provides a reason to reject it.
- Only consider components that are DIRECTLY related (not through intermediaries).
- If no component directly supports or attacks the target, return an empty list.

Already visited (do not assign as premises): {visited_ids}

Components:
"""
{components_json}
"""

Target conclusion (ID {target_id}): "{target_text}"

Output format (JSON):
{
  "target_id": {target_id},
  "supports": [{"id": 2, "text": "..."}, ...],
  "attacks": [{"id": 4, "text": "..."}, ...]
}
```

---

## Step 6: Check Unvisited Premises (Optional)

Examine any argumentative components that were not assigned as premises in Step 5, and determine where they should attach to the argument graph.

```
You are an argument mining expert. The following argumentative components were NOT connected to the main argument graph during premise identification.

For each unvisited component, determine:
1. Which existing node it should attach to (as support or attack)
2. OR whether it should be merged with another unvisited component

If attaching an unvisited component would create a cycle, merge the components involved and re-evaluate.

Current graph edges:
"""
{edges_json}
"""

Unvisited components:
"""
{unvisited_json}
"""

All components:
"""
{components_json}
"""

Output format (JSON):
{
  "attachments": [
    {"component_id": 7, "target_id": 3, "relation": "support"},
    ...
  ],
  "merges": [
    {"merge_ids": [8, 9], "merged_text": "..."},
    ...
  ]
}
```

---

## Step 7: Linked and Convergent Premises (Optional)

Classify relations between premises at the same hierarchical level as either linked (jointly justify a conclusion) or convergent (independently justify a conclusion).

```
You are an argument mining expert. Below are premises that support or attack the same conclusion. Classify their relation as either LINKED or CONVERGENT.

Definitions:
- **Convergent**: each premise independently supports/attacks the conclusion. Removing one does not invalidate the others.
- **Linked**: multiple premises jointly justify/refute the conclusion. They form a single inferential unit — removing one weakens or destroys the reasoning.

Special cases:
- **Conditional pairs** (if-then premises): classify as LINKED. The antecedent and consequent jointly form a conditional argument — neither alone is sufficient.
- **Co-premises** (e.g., "X is true" + "if X then Y"): classify as LINKED if both are needed for the inference.

For each group, provide:
- The IDs of the premises involved
- The classification: "linked" or "convergent"
- A brief justification

Conclusion (ID {conclusion_id}): "{conclusion_text}"

Premises:
"""
{premises_json}
"""

Output format (JSON array):
[
  {"premise_ids": [2, 3], "type": "linked", "justification": "..."},
  {"premise_ids": [5], "type": "convergent", "justification": "..."},
  ...
]
```

---

## Step 8: Implicit Premises (Optional)

Identify unstated premises (enthymemes) that are necessary for the argument's logical structure.

```
You are an argument mining expert. Below is an inferential relation from an argument. The stated premises may not fully justify the conclusion — there may be IMPLICIT (unstated) premises.

Your task: identify any implicit premises that are assumed but not explicitly stated. These are premises necessary to make the inference logically valid.

Guidelines:
- Only mark a premise as IMPLICIT if it is NECESSARY for the inference to be logically valid AND is NOT directly stated in the text.
- Do not restate what is already explicit.
- Focus on assumptions that bridge the logical gap between premises and conclusion.
- Avoid trivial or self-evident statements unless they are genuinely load-bearing.
- For convergent premises, identify common assumptions underlying the entire set.
- Distinguish between: (a) premises that are wholly unstated vs. (b) premises that are partially implied by context. Only category (a) should be flagged as implicit.

Context (original text):
"""
{input_text}
"""

Inferential relation:
- Conclusion (ID {conclusion_id}): "{conclusion_text}"
- Stated premises: {stated_premises_json}

Output format (JSON array):
[
  {"text": "...", "role": "implicit_premise", "justification": "..."},
  ...
]
```

---

## Step 9: Rebuttal and Undercut (Optional)

Distinguish between rebuttals (directly challenging a component) and undercuts (targeting the inference link itself).

```
You are an argument mining expert. Below is an attacking relation in an argument. Determine whether this attack is a REBUTTAL or an UNDERCUT.

Definitions and example:
- **Rebuttal**: directly challenges the truth or acceptability of a premise or conclusion.
  Example: "The lawn isn't wet at all" — rebuts the premise "The lawn is wet."
- **Undercut**: accepts the premise but blocks the inference to the conclusion by offering an alternative explanation or questioning the inferential link.
  Example: "The sprinkler ran overnight" — accepts "The lawn is wet" but blocks the inference "Therefore, it rained" by offering an alternative cause.

Key test: Does the attacker deny the truth of a component (rebuttal), or does it accept the component but show the inference doesn't hold (undercut)?

For context, all inference links involving the attacked conclusion are provided.

Attack relation:
- Attacker (ID {attacker_id}): "{attacker_text}"
- Attacked (ID {attacked_id}): "{attacked_text}"

All inference links involving the attacked conclusion:
"""
{inference_links_json}
"""

Output format (JSON):
{
  "attacker_id": {attacker_id},
  "attacked_id": {attacked_id},
  "type": "rebuttal" | "undercut",
  "explanation": "..."
}
```

---

## Step 10: Argumentative Graph Construction

Assemble all components and relations into a directed acyclic graph (DAG).

```
You are an argument mining expert. Given the following argumentative components and their relations, construct an argumentative graph represented as a DAG.

Rules:
- Each node is an argumentative component (with ID and text).
- Each edge is a directed relation: "support" or "attack".
- The graph must be acyclic — no premise may be supported by its own conclusion.
- Relations are unidirectional: from premise to conclusion.

Components:
"""
{components_json}
"""

Relations:
"""
{relations_json}
"""

Output format (JSON):
{
  "nodes": [
    {"id": 1, "text": "...", "type": "premise" | "conclusion" | "implicit_premise"},
    ...
  ],
  "edges": [
    {"from": 2, "to": 5, "relation": "support"},
    {"from": 4, "to": 5, "relation": "attack"},
    ...
  ]
}
```

---

## Step 11: Transitive Reduction (Optional)

Remove redundant edges where an indirect path already exists between the same nodes.

```
You are an argument mining expert. Given the following argumentative graph (DAG), perform a transitive reduction.

A transitive reduction removes edges that are NOT necessary to preserve reachability. Specifically:
- If there is a path from node A to node C through node B, the direct edge A→C is redundant and should be removed.
- Only remove edges that do not change the reachability between any pair of nodes.

Graph:
"""
{graph_json}
"""

Output format (JSON):
{
  "reduced_edges": [
    {"from": 2, "to": 5, "relation": "support"},
    ...
  ],
  "removed_edges": [
    {"from": 2, "to": 5, "reason": "indirect path exists: 2→3→5"},
    ...
  ]
}
```

---

## Step 12: Diagram Description (Optional)

Generate a textual description of the argumentative graph suitable for visual rendering.

```
You are an argument mining expert. Given the following argumentative graph, produce a structured description suitable for diagram rendering.

The diagram should visually distinguish:
- Explicit premises (black nodes) vs. implicit premises (gray nodes)
- Support relations (black edges) vs. attack relations (red edges)
- Convergent premises (small gray nodes) vs. linked premises (intermediate empty nodes)
- Undercutting attacks (small red nodes targeting inference links)
- The main conclusion (blue node)

Graph:
"""
{graph_json}
"""

Output format (JSON):
{
  "diagram_nodes": [
    {"id": 1, "label": "...", "color": "black" | "gray" | "blue" | "small_gray" | "small_red"},
    ...
  ],
  "diagram_edges": [
    {"from": 2, "to": 5, "color": "black" | "red", "style": "solid" | "dashed"},
    ...
  ],
  "legend": {
    "black_node": "explicit premise",
    "gray_node": "implicit premise",
    "blue_node": "main conclusion",
    "black_edge": "support",
    "red_edge": "attack",
    "small_gray_node": "convergent premise",
    "small_red_node": "undercut"
  }
}
```
