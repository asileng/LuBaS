"""am12 结果契约与结构校验。

这个模块只定义“形状”和“硬不变量”，不调用 LLM、不读 prompt。
B1 的空实现和 B2 的 runner 都从这里拿空结构、做最终校验。
"""

from __future__ import annotations

import json
from typing import Any, Iterable

PIPELINE = "am12-v1"

STEP_KEYS = [
    "step1_argumentative_components",
    "step2_merge_components",
    "step3_component_rewriting",
    "step4_conclusion_identification",
    "step5_premise_relations",
    "step6_unvisited_premises",
    "step7_linked_convergent",
    "step8_implicit_premises",
    "step9_rebuttal_undercut",
    "step10_argumentative_graph",
    "step11_transitive_reduction",
    "step12_diagram_description",
]

STEP_NUMBERS = list(range(1, 13))

# 键名层面的禁令。值里出现英文单词（例如原文里的 "rank"）不在这里判。
FORBIDDEN_KEYS = {
    "score",
    "scores",
    "total",
    "grade",
    "grades",
    "winner",
    "rank",
    "ranking",
    "percent",
    "percentage",
    "points",
}

EMPTY_ROLES = {
    "position": None,
    "claims": [],
    "mechanisms": [],
    "impacts": [],
    "chains": [],
    "gaps": [],
}


def empty_result(
    role: str,
    side: str,
    speech_type: str,
    motion: str,
    *,
    model: str = "",
    prompt_version: str = "unavailable",
    degraded: bool = True,
    steps_failed: Iterable[int] | None = None,
) -> dict:
    """返回一个合法空结构。

    B1 用它作为空实现；B2 用它作为失败兜底。
    `degraded=True` 是刻意的：空结构不是“分析可用”，只是“字段齐全”。
    """
    failed = sorted({int(x) for x in (steps_failed if steps_failed is not None else STEP_NUMBERS)})
    return {
        "speaker": role,
        "side": side,
        "speech_type": speech_type,
        "motion": motion,
        "structure": {
            "step1_argumentative_components": [],
            "step2_merge_components": [],
            "step3_component_rewriting": [],
            "step4_conclusion_identification": {},
            "step5_premise_relations": [],
            "step6_unvisited_premises": {
                "unvisited_ids": [],
                "attachments": [],
                "merges": [],
            },
            "step7_linked_convergent": [],
            "step8_implicit_premises": [],
            "step9_rebuttal_undercut": [],
            "step10_argumentative_graph": {"nodes": [], "edges": []},
            "step11_transitive_reduction": {"reduced_edges": [], "removed_edges": []},
            "step12_diagram_description": {
                "diagram_nodes": [],
                "diagram_edges": [],
                "legend": {},
            },
            "roles": dict(EMPTY_ROLES),
        },
        "items": [],
        "degraded": degraded,
        "meta": {
            "pipeline": PIPELINE,
            "model": model,
            "prompt_version": prompt_version,
            "steps_ok": [],
            "steps_failed": failed,
        },
    }


def _walk_keys(obj: Any):
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield str(key)
            yield from _walk_keys(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _walk_keys(value)


def forbidden_keys(result: dict) -> list[str]:
    found = sorted({key for key in _walk_keys(result) if key.lower() in FORBIDDEN_KEYS})
    return found


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _node_ids(graph: dict) -> set[int]:
    ids: set[int] = set()
    for node in graph.get("nodes", []) or []:
        if isinstance(node, dict):
            try:
                ids.add(int(node.get("id")))
            except (TypeError, ValueError):
                pass
        else:
            try:
                ids.add(int(node))
            except (TypeError, ValueError):
                pass
    return ids


def _edge_pair(edge: dict) -> tuple[int, int] | None:
    if not isinstance(edge, dict):
        return None
    try:
        return int(edge.get("from")), int(edge.get("to"))
    except (TypeError, ValueError):
        return None


def is_acyclic(nodes: Iterable[Any], edges: Iterable[dict]) -> bool:
    """Kahn 拓扑排序。节点可以是 int 或带 id 的 dict。"""
    ids: set[int] = set()
    for node in nodes:
        try:
            ids.add(int(node.get("id") if isinstance(node, dict) else node))
        except (TypeError, ValueError):
            continue

    adjacency: dict[int, set[int]] = {node_id: set() for node_id in ids}
    indegree: dict[int, int] = {node_id: 0 for node_id in ids}
    for edge in edges:
        pair = _edge_pair(edge)
        if pair is None:
            continue
        source, target = pair
        if source not in ids or target not in ids:
            continue
        if target in adjacency[source]:
            continue
        adjacency[source].add(target)
        indegree[target] += 1

    queue = [node_id for node_id, degree in indegree.items() if degree == 0]
    seen = 0
    while queue:
        node_id = queue.pop()
        seen += 1
        for nxt in adjacency[node_id]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    return seen == len(indegree)


def _check_step1(step1: Any, errors: list[str]) -> None:
    if not isinstance(step1, list):
        errors.append("step1 不是列表")
        return
    ids: list[int] = []
    for item in step1:
        if not isinstance(item, dict):
            errors.append("step1 存在非对象条目")
            continue
        try:
            component_id = int(item.get("id"))
        except (TypeError, ValueError):
            errors.append("step1 存在非整数 id")
            continue
        if not str(item.get("text", "")).strip():
            errors.append(f"step1 组件 {component_id} 文本为空")
        ids.append(component_id)
    if len(ids) != len(set(ids)):
        errors.append("step1 组件 id 重复")
    if ids and sorted(ids) != list(range(1, len(ids) + 1)):
        errors.append("step1 组件 id 不是 1..N 连续")


def validate_result(result: dict, source_text: str | None = None) -> list[str]:
    """返回错误列表；空列表表示满足契约硬不变量。"""
    errors: list[str] = []

    for key in ("speaker", "side", "speech_type", "motion", "structure", "items", "degraded", "meta"):
        if key not in result:
            errors.append(f"缺少顶层字段 {key}")
    if errors:
        return errors

    structure = result.get("structure")
    if not isinstance(structure, dict):
        return ["structure 不是对象"]

    for key in STEP_KEYS + ["roles"]:
        if key not in structure:
            errors.append(f"缺少 structure.{key}")

    _check_step1(structure.get("step1_argumentative_components"), errors)

    step4 = structure.get("step4_conclusion_identification") or {}
    main_id = step4.get("main_conclusion_id") if isinstance(step4, dict) else None
    if main_id is not None:
        try:
            main_id = int(main_id)
        except (TypeError, ValueError):
            errors.append("step4.main_conclusion_id 不是整数")
            main_id = None
    if main_id is not None:
        component_ids = {
            int(item["id"])
            for item in structure.get("step1_argumentative_components", [])
            if isinstance(item, dict) and str(item.get("id", "")).lstrip("-").isdigit()
        }
        if component_ids and main_id not in component_ids:
            errors.append(f"step4.main_conclusion_id={main_id} 不在 step1 组件里")

    graph = structure.get("step10_argumentative_graph") or {}
    if not isinstance(graph, dict):
        errors.append("step10 不是对象")
    else:
        nodes = graph.get("nodes", []) or []
        edges = graph.get("edges", []) or []
        if not is_acyclic(nodes, edges):
            errors.append("step10 图有环")
        graph_ids = _node_ids(graph)
        for edge in edges:
            pair = _edge_pair(edge)
            if pair is None:
                errors.append("step10 存在非法边")
                continue
            source, target = pair
            if graph_ids and (source not in graph_ids or target not in graph_ids):
                errors.append(f"step10 边 {source}->{target} 指向不存在的节点")
            if edge.get("relation") not in ("support", "attack"):
                errors.append(f"step10 边 {source}->{target} 关系不是 support/attack")

    roles = structure.get("roles")
    if not isinstance(roles, dict):
        errors.append("roles 不是对象")
    else:
        for key in ("position", "claims", "mechanisms", "impacts", "chains", "gaps"):
            if key not in roles:
                errors.append(f"roles 缺少 {key}")
        if roles.get("position") not in (None, {}) and not isinstance(roles.get("position"), dict):
            errors.append("roles.position 不是对象或 null")
        graph_ids = _node_ids(graph) if isinstance(graph, dict) else set()
        for key in ("claims", "mechanisms", "impacts"):
            value = roles.get(key)
            if not isinstance(value, list):
                errors.append(f"roles.{key} 不是列表")
                continue
            for item in value:
                if not isinstance(item, dict):
                    errors.append(f"roles.{key} 存在非对象条目")
                    continue
                role_id = _int(item.get("id"))
                if role_id is None:
                    errors.append(f"roles.{key} 存在非整数 id")
                elif graph_ids and role_id not in graph_ids:
                    errors.append(f"roles.{key} 的 id {role_id} 不在图里")
        position = roles.get("position")
        if isinstance(position, dict) and position.get("id") is not None:
            position_id = _int(position.get("id"))
            if position_id is None or (graph_ids and position_id not in graph_ids):
                errors.append("roles.position.id 不在图里")

    if not isinstance(result.get("items"), list):
        errors.append("items 不是列表")
    else:
        seen_quotes: set[str] = set()
        for item in result["items"]:
            if not isinstance(item, dict):
                errors.append("items 存在非对象条目")
                continue
            quote = str(item.get("quote", ""))
            if not quote:
                errors.append("items 条目 quote 为空")
            elif quote in seen_quotes:
                errors.append("items 条目 quote 重复")
            elif source_text is not None and quote not in source_text:
                errors.append(f"items quote 不是原文子串：{quote[:40]!r}")
            seen_quotes.add(quote)

    meta = result.get("meta")
    if not isinstance(meta, dict):
        errors.append("meta 不是对象")
    else:
        for key in ("pipeline", "model", "prompt_version", "steps_ok", "steps_failed"):
            if key not in meta:
                errors.append(f"meta 缺少 {key}")
        if not str(meta.get("prompt_version", "")).strip():
            errors.append("meta.prompt_version 为空")
        for key in ("steps_ok", "steps_failed"):
            value = meta.get(key)
            if not isinstance(value, list) or any(not isinstance(x, int) for x in value):
                errors.append(f"meta.{key} 不是整数列表")

    bad_keys = forbidden_keys(result)
    if bad_keys:
        errors.append("出现禁止的分数字段：" + ", ".join(bad_keys))

    # 保证结果可 JSON 序列化。
    try:
        json.dumps(result, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        errors.append(f"结果不可 JSON 序列化：{exc}")

    return errors


def assert_valid_result(result: dict, source_text: str | None = None) -> None:
    errors = validate_result(result, source_text)
    if errors:
        raise AssertionError("结果不满足契约：\n- " + "\n- ".join(errors))
