"""B2：12 步论证挖掘编排器。

入口：
    analyze_speech(text, role, side, speech_type, motion) -> dict

设计约束（见 HANDOFF-B §4）：
- `side` / `speech_type` 必须由调用方传入，绝不从 role 前缀推断。
- 每一步单独失败隔离，不因一步崩掉整条管线。
- step10/11 的模型输出必须过结构校验；不合法就回退到确定性结果。
- id 一律重编号为 1..N，后续步骤只认新 id。
- 不产生任何分数字段。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Iterable

from .. import llm
from . import prompts as am
from .asr_fixes import clean_text
from .schema import STEP_KEYS, empty_result, is_acyclic, validate_result

PIPELINE = "am12-v1"
CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "cache"
ROLE_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "role_tagging.md"

Progress = Callable[[str, str], None]

# 一次只跑一条完整管线：12 步调用已经够重，并发只会把延迟叠起来。
_SEMAPHORE = threading.BoundedSemaphore(1)

_ALLOWED_COMPONENT_ROLES = {"claim", "premise", "major_claim", "other"}
_ALLOWED_RELATIONS = {"support", "attack"}
_ALLOWED_GRAPH_TYPES = {"premise", "conclusion", "implicit_premise"}

_SIDE_ALIASES = {
    "gov": "gov",
    "government": "gov",
    "opening government": "gov",
    "closing government": "gov",
    "opp": "opp",
    "opposition": "opp",
    "opening opposition": "opp",
    "closing opposition": "opp",
}


def _noop(step: str, msg: str) -> None:  # pragma: no cover
    pass


# ---------------------------------------------------------------- 基础工具


def _norm_side(side: str) -> str:
    value = str(side or "").strip().lower()
    if value in _SIDE_ALIASES:
        return _SIDE_ALIASES[value]
    raise ValueError(
        f"side 必须是 gov/opp（收到 {side!r}）。side 由调用方传入，不从 role 推断。"
    )


def _as_list(data: Any, *keys: str) -> list[Any]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in keys:
            value = data.get(key)
            if isinstance(value, list):
                return value
        # 常见兜底：dict 里只有一个列表字段
        lists = [v for v in data.values() if isinstance(v, list)]
        if len(lists) == 1:
            return lists[0]
    return []


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _edge_pair(edge: dict) -> tuple[int, int] | None:
    source = _int(edge.get("from", edge.get("source")))
    target = _int(edge.get("to", edge.get("target")))
    if source is None or target is None:
        return None
    return source, target


def _dedupe_edges(edges: Iterable[dict]) -> list[dict]:
    seen: set[tuple[int, int, str]] = set()
    out: list[dict] = []
    for edge in edges:
        pair = _edge_pair(edge)
        if pair is None:
            continue
        relation = edge.get("relation") if edge.get("relation") in _ALLOWED_RELATIONS else "support"
        key = (pair[0], pair[1], relation)
        if key in seen:
            continue
        seen.add(key)
        out.append({"from": pair[0], "to": pair[1], "relation": relation})
    return out


def _reachable(start: int, goal: int, edges: Iterable[dict]) -> bool:
    adjacency: dict[int, set[int]] = {}
    for edge in edges:
        pair = _edge_pair(edge)
        if pair is None:
            continue
        adjacency.setdefault(pair[0], set()).add(pair[1])
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == goal:
            return True
        for nxt in adjacency.get(node, ()):  # type: ignore[arg-type]
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return False


def _add_edge_safe(edges: list[dict], edge: dict) -> bool:
    """加入一条边，若会产生环则拒绝。"""
    pair = _edge_pair(edge)
    if pair is None:
        return False
    source, target = pair
    if source == target:
        return False
    if _reachable(target, source, edges):
        return False
    edges.append({"from": source, "to": target, "relation": edge.get("relation", "support")})
    return True


def _reachability_signature(nodes: Iterable[int], edges: Iterable[dict]) -> set[tuple[int, int]]:
    node_ids = {_int(node) for node in nodes}
    node_ids.discard(None)
    pairs = _dedupe_edges(edges)
    signature: set[tuple[int, int]] = set()
    for source in node_ids:  # type: ignore[union-attr]
        for target in node_ids:  # type: ignore[union-attr]
            if source == target:
                continue
            if _reachable(source, target, pairs):
                signature.add((source, target))
    return signature


def _transitive_reduction(nodes: Iterable[int], edges: Iterable[dict]) -> tuple[list[dict], list[dict]]:
    """确定性传递规约：删除能通过其他路径到达的直边。"""
    node_ids = {_int(node) for node in nodes}
    node_ids.discard(None)
    unique = _dedupe_edges(edges)

    reduced: list[dict] = []
    removed: list[dict] = []
    for index, edge in enumerate(unique):
        source, target = edge["from"], edge["to"]
        others = [item for j, item in enumerate(unique) if j != index]
        if _reachable(source, target, others):
            removed.append(
                {
                    "from": source,
                    "to": target,
                    "relation": edge["relation"],
                    "reason": f"indirect path exists: {source}->...->{target}",
                }
            )
        else:
            reduced.append(dict(edge))
    return reduced, removed


_NORM_RE = re.compile(r"[a-z0-9']+")

# 出现这些词说明长句在"下结论"，短句可能只是它的前提，不能当同一句话合并。
_CONCLUSION_MARKERS = (
    "because",
    "therefore",
    "thus",
    "hence",
    "so",
    "consequently",
    "we argue",
    "we propose",
    "we prefer",
    "we think",
    "which is why",
    "this is why",
)

_MIN_MERGE_TOKENS = 8


def _norm_text(value: str) -> str:
    return " ".join(_NORM_RE.findall((value or "").lower()))


def _has_marker(normalized: str) -> bool:
    padded = f" {normalized} "
    return any(f" {marker} " in padded for marker in _CONCLUSION_MARKERS)


def _is_subclause(short_norm: str, long_norm: str) -> bool:
    if not short_norm or not long_norm or short_norm == long_norm:
        return False
    if len(short_norm.split()) < _MIN_MERGE_TOKENS:
        return False
    if f" {short_norm} " not in f" {long_norm} ":
        return False
    # 长句带结论标记而短句没有：更像"前提 → 结论"，不合并。
    if _has_marker(long_norm) and not _has_marker(short_norm):
        return False
    return True


def _deterministic_premerge(components: list[dict]) -> tuple[list[dict], dict[int, int]]:
    """把"一句话被抽成父句 + 子句"的组件合并。

    只处理短文本是长文本连续子串的情况；改写型重复交给 step2 模型。
    返回 (merge 记录, alias{被合并 id: 代表 id})。
    """
    normalized = {item["id"]: _norm_text(item.get("text", "")) for item in components}
    parent = {item["id"]: item["id"] for item in components}

    def find(node: int) -> int:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(a: int, b: int) -> None:
        root_a, root_b = find(a), find(b)
        if root_a != root_b:
            parent[max(root_a, root_b)] = min(root_a, root_b)

    long_first = sorted(components, key=lambda item: len(normalized[item["id"]].split()), reverse=True)
    for index, long_item in enumerate(long_first):
        long_norm = normalized[long_item["id"]]
        if not long_norm:
            continue
        for short_item in long_first[index + 1 :]:
            short_norm = normalized[short_item["id"]]
            if _is_subclause(short_norm, long_norm):
                union(long_item["id"], short_item["id"])

    groups: dict[int, list[int]] = {}
    for item in components:
        groups.setdefault(find(item["id"]), []).append(item["id"])

    by_id = {item["id"]: item for item in components}
    merges: list[dict] = []
    alias: dict[int, int] = {}
    for root, members in groups.items():
        if len(members) < 2:
            continue
        representative = min(members)
        longest = max(members, key=lambda item_id: len(normalized[item_id].split()))
        # 代表节点承载最长文本；角色也跟随最长文本，避免把结论降成前提。
        by_id[representative]["text"] = by_id[longest]["text"]
        by_id[representative]["role"] = by_id[longest].get("role", by_id[representative].get("role", "other"))
        for member in members:
            if member != representative:
                alias[member] = representative
        merges.append(
            {
                "merge_ids": sorted(members),
                "merged_text": by_id[representative]["text"],
                "justification": f"deterministic: sub-clause of component {longest}",
                "source": "deterministic",
            }
        )

    return merges, alias


def _duplicate_suspects(components: list[dict], limit: int = 20) -> list[dict]:
    """合并后仍高度重叠的组件对，只记录不处理。"""
    normalized = {item["id"]: _norm_text(item.get("text", "")) for item in components}
    tokens = {item_id: set(text.split()) for item_id, text in normalized.items() if text}
    suspects: list[dict] = []
    ordered = sorted(components, key=lambda item: item["id"])
    for index, left in enumerate(ordered):
        left_tokens = tokens.get(left["id"])
        if not left_tokens:
            continue
        for right in ordered[index + 1 :]:
            right_tokens = tokens.get(right["id"])
            if not right_tokens:
                continue
            smaller = min(len(left_tokens), len(right_tokens))
            if smaller < _MIN_MERGE_TOKENS:
                continue
            containment = len(left_tokens & right_tokens) / smaller
            if containment >= 0.85:
                suspects.append(
                    {
                        "ids": [left["id"], right["id"]],
                        "containment": round(containment, 2),
                    }
                )
                if len(suspects) >= limit:
                    return suspects
    return suspects


def _components_payload(components: list[dict], texts: dict[int, str]) -> str:
    payload = []
    for component in components:
        item = dict(component)
        item["text"] = texts.get(component["id"], component.get("text", ""))
        payload.append(item)
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _cache_key(text: str, role: str, side: str, speech_type: str, motion: str) -> str:
    material = "\x1f".join([text, role, side, speech_type, motion, am.PROMPT_VERSION])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _read_cache(key: str) -> dict | None:
    path = CACHE_DIR / f"{key}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def _write_cache(key: str, result: dict) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{key}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------- 单次运行


class _Run:
    def __init__(self, text: str, role: str, side: str, speech_type: str, motion: str, model: str | None, progress: Progress):
        self.text = text
        self.role = role
        self.side = side
        self.speech_type = speech_type
        self.motion = motion
        self.model = model
        self.progress = progress
        self.raw_steps: dict[str, str] = {}
        self.errors: dict[str, str] = {}
        self.steps_ok: list[int] = []
        self.calls = 0
        self.degraded = False

    # ---- 记录

    def ok(self, step: int) -> None:
        if step not in self.steps_ok:
            self.steps_ok.append(step)

    def fail(self, step: int, label: str, exc: Exception | str) -> None:
        self.degraded = True
        self.errors[label] = str(exc)[:500]

    def call(self, label: str, prompt: str, *, max_tokens: int) -> Any:
        self.calls += 1
        data, raw = llm.chat_json_raw(
            prompt,
            model=self.model,
            temperature=0.0,
            max_tokens=max_tokens,
        )
        self.raw_steps[label] = raw
        return data

    # ---- 结果

    def result(self, structure: dict, elapsed: float) -> dict:
        failed = sorted(
            {
                int(label[4:].split(":")[0])
                for label in self.errors
                if label.startswith("step") and label[4:].split(":")[0].isdigit()
            }
        )
        failed = [step for step in failed if 1 <= step <= 12]
        result = empty_result(
            self.role,
            self.side,
            self.speech_type,
            self.motion,
            model=self.model or llm.DEFAULT_MODEL,
            prompt_version=am.PROMPT_VERSION,
            degraded=self.degraded or bool(failed),
            steps_failed=failed,
        )
        result["structure"] = structure
        result["degraded"] = self.degraded or bool(failed)
        result["meta"].update(
            {
                "steps_ok": sorted(self.steps_ok),
                "steps_failed": failed,
                "errors": self.errors,
                "llm_calls": self.calls,
                "elapsed_sec": round(elapsed, 2),
                "cache_hit": False,
                "prompt_source": str(am.SOURCE_PATH),
            }
        )
        result["raw_steps"] = self.raw_steps
        return result


def _run(text: str, role: str, side: str, speech_type: str, motion: str, model: str | None, progress: Progress) -> dict:
    run = _Run(text, role, side, speech_type, motion, model, progress)
    structure: dict = {key: [] for key in STEP_KEYS}
    structure["step4_conclusion_identification"] = {}
    structure["step6_unvisited_premises"] = {"unvisited_ids": [], "attachments": [], "merges": []}
    structure["step10_argumentative_graph"] = {"nodes": [], "edges": []}
    structure["step11_transitive_reduction"] = {"reduced_edges": [], "removed_edges": []}
    structure["step12_diagram_description"] = {"diagram_nodes": [], "diagram_edges": [], "legend": {}}
    structure["roles"] = {"position": None, "claims": [], "chains": [], "gaps": []}

    # ---------------- step1：抽组件 ----------------
    progress("s1", "抽取论证组件…")
    try:
        data = run.call("step1", am.step1_extract_components(text), max_tokens=4000)
        raw_components = _as_list(data, "arguments", "components", "items")
        components: list[dict] = []
        for old in raw_components:
            if not isinstance(old, dict):
                continue
            component_text = str(old.get("text", "")).strip()
            if not component_text:
                continue
            role_value = str(old.get("role", "other")).strip().lower()
            if role_value not in _ALLOWED_COMPONENT_ROLES:
                role_value = "other"
            components.append(
                {
                    "id": len(components) + 1,
                    "text": component_text,
                    "role": role_value,
                    "note": str(old.get("note", "")),
                    "explicit": bool(old.get("explicit", True)),
                }
            )
        if not components:
            raise llm.LLMError("step1 未抽到任何组件")
        structure["step1_argumentative_components"] = components
        run.ok(1)
    except Exception as exc:  # noqa: BLE001 - 失败隔离是本模块的职责
        run.fail(1, "step1", exc)
        structure["step1_argumentative_components"] = []
        result = run.result(structure, 0.0)
        result["meta"]["elapsed_sec"] = 0.0
        return result

    active_ids: list[int] = [component["id"] for component in components]
    by_id: dict[int, dict] = {component["id"]: component for component in components}
    alias: dict[int, int] = {}

    # 确定性预合并：一句话被抽成"父句 + 子句"时，先并掉，再交给 step2 处理改写型重复。
    pre_merges, pre_alias = _deterministic_premerge(components)
    if pre_alias:
        alias.update(pre_alias)
        active_ids = [item for item in active_ids if item not in pre_alias]
    structure["step2_merge_components"] = pre_merges

    # ---------------- step2：合并 ----------------
    progress("s2", "合并同义组件…")
    active = [by_id[item] for item in active_ids]
    try:
        data = run.call(
            "step2",
            am.step2_merge_components(_components_payload(active, {})),
            max_tokens=1600,
        )
        merges = _as_list(data, "merges", "merge_groups", "groups")
        applied: list[dict] = []
        for merge in merges:
            if not isinstance(merge, dict):
                continue
            raw_ids = merge.get("merge_ids", merge.get("ids", []))
            ids = [alias.get(_int(item), _int(item)) for item in raw_ids] if isinstance(raw_ids, list) else []
            ids = [item for item in ids if item in active_ids]
            ids = sorted(set(ids))
            if len(ids) < 2:
                continue
            keep = ids[0]
            merged_text = str(merge.get("merged_text", "")).strip() or by_id[keep]["text"]
            by_id[keep]["text"] = merged_text
            for drop in ids[1:]:
                alias[drop] = keep
                if drop in active_ids:
                    active_ids.remove(drop)
            applied.append(
                {
                    "merge_ids": ids,
                    "merged_text": merged_text,
                    "justification": str(merge.get("justification", "")),
                    "source": "model",
                }
            )
        structure["step2_merge_components"] = pre_merges + applied
        run.ok(2)
    except Exception as exc:  # noqa: BLE001
        run.fail(2, "step2", exc)

    active = [by_id[item] for item in active_ids]

    def canon(component_id: int) -> int | None:
        seen: set[int] = set()
        current = component_id
        while current in alias and current not in seen:
            seen.add(current)
            current = alias[current]
        return current if current in active_ids else None

    # ---------------- step3：改写 ----------------
    progress("s3", "改写组件…")
    texts: dict[int, str] = {item: by_id[item]["text"] for item in active_ids}
    try:
        data = run.call(
            "step3",
            am.step3_rewrite_components(text, _components_payload(active, texts)),
            max_tokens=4000,
        )
        rewrites = _as_list(data, "rewrites", "components", "items")
        applied: list[dict] = []
        for item in rewrites:
            if not isinstance(item, dict):
                continue
            component_id = canon(_int(item.get("id"))) if _int(item.get("id")) is not None else None
            if component_id is None:
                continue
            original = by_id[component_id]["text"]
            rewritten = str(item.get("rewritten", "")).strip()
            if not rewritten:
                continue
            texts[component_id] = rewritten
            applied.append(
                {
                    "id": component_id,
                    "original": original,
                    "rewritten": rewritten,
                }
            )
        structure["step3_component_rewriting"] = applied
        run.ok(3)
    except Exception as exc:  # noqa: BLE001
        run.fail(3, "step3", exc)

    # ---------------- step4：主结论 ----------------
    progress("s4", "识别主结论…")
    main_id: int | None = None
    try:
        data = run.call(
            "step4",
            am.step4_identify_conclusion(_components_payload(active, texts)),
            max_tokens=800,
        )
        candidate = _int(data.get("main_conclusion_id")) if isinstance(data, dict) else None
        candidate = canon(candidate) if candidate is not None else None
        if candidate is None:
            raise llm.LLMError("step4 未给出合法 main_conclusion_id")
        main_id = candidate
        structure["step4_conclusion_identification"] = {
            "main_conclusion_id": candidate,
            "explanation": str(data.get("explanation", "")) if isinstance(data, dict) else "",
        }
        run.ok(4)
    except Exception as exc:  # noqa: BLE001
        run.fail(4, "step4", exc)
        major = next((item for item in active if item.get("role") == "major_claim"), None)
        main_id = major["id"] if major else (active[0]["id"] if active else None)
        structure["step4_conclusion_identification"] = {
            "main_conclusion_id": main_id,
            "explanation": f"fallback: {exc}",
            "fallback": True,
        }

    if main_id is None:
        result = run.result(structure, 0.0)
        result["meta"]["duplicate_unmerged"] = _duplicate_suspects(
            [by_id[item] for item in active_ids]
        )
        return result

    # ---------------- step5：BFS 前提关系 ----------------
    progress("s5", "递归识别前提关系…")
    edges: list[dict] = []
    step5_targets: list[dict] = []
    visited: set[int] = {main_id}
    queue: deque[int] = deque([main_id])

    while queue:
        target_id = queue.popleft()
        target_text = texts.get(target_id, by_id[target_id]["text"])
        try:
            data = run.call(
                f"step5:{target_id}",
                am.step5_identify_premises(
                    _components_payload(active, texts),
                    target_id,
                    target_text,
                    sorted(visited),
                ),
                max_tokens=1600,
            )
            supports: list[int] = []
            attacks: list[int] = []
            if isinstance(data, dict):
                groups = (("support", data.get("supports")), ("attack", data.get("attacks")))
            else:
                groups = (("support", data),)
            for relation, items in groups:
                for item in items or []:
                    if isinstance(item, dict):
                        raw_id = _int(item.get("id", item.get("component_id")))
                    else:
                        raw_id = _int(item)
                    candidate = canon(raw_id) if raw_id is not None else None
                    if candidate is None or candidate == target_id:
                        continue
                    if candidate in visited:
                        continue
                    if _reachable(target_id, candidate, edges):
                        continue
                    edge = {"from": candidate, "to": target_id, "relation": relation}
                    if not _add_edge_safe(edges, edge):
                        continue
                    if relation == "support":
                        supports.append(candidate)
                    else:
                        attacks.append(candidate)
                    if candidate not in visited:
                        visited.add(candidate)
                        queue.append(candidate)
            step5_targets.append(
                {
                    "target_id": target_id,
                    "target_text": target_text,
                    "supports": supports,
                    "attacks": attacks,
                }
            )
            run.ok(5)
        except Exception as exc:  # noqa: BLE001
            run.fail(5, f"step5:{target_id}", exc)

    structure["step5_premise_relations"] = step5_targets

    # ---------------- step6：未访问组件 ----------------
    progress("s6", "挂接未访问组件…")
    unvisited = [item for item in active_ids if item not in visited]
    structure["step6_unvisited_premises"] = {
        "unvisited_ids": unvisited,
        "attachments": [],
        "merges": [],
    }
    if unvisited:
        try:
            data = run.call(
                "step6",
                am.step6_attach_unvisited(
                    am.relations_to_json(_dedupe_edges(edges)),
                    json.dumps([by_id[item] | {"text": texts.get(item, by_id[item]["text"])} for item in unvisited], ensure_ascii=False, indent=2),
                    _components_payload(active, texts),
                ),
                max_tokens=1600,
            )
            merges = _as_list(data.get("merges") if isinstance(data, dict) else None, "merges")
            applied_merges: list[dict] = []
            for merge in merges:
                if not isinstance(merge, dict):
                    continue
                raw_ids = merge.get("merge_ids", merge.get("ids", []))
                ids = [canon(_int(item)) for item in raw_ids] if isinstance(raw_ids, list) else []
                ids = sorted({item for item in ids if item is not None and item in active_ids})
                if len(ids) < 2:
                    continue
                keep = ids[0]
                by_id[keep]["text"] = str(merge.get("merged_text", "")).strip() or by_id[keep]["text"]
                texts[keep] = by_id[keep]["text"]
                for drop in ids[1:]:
                    alias[drop] = keep
                    if drop in active_ids:
                        active_ids.remove(drop)
                applied_merges.append(
                    {
                        "merge_ids": ids,
                        "merged_text": by_id[keep]["text"],
                    }
                )
            if applied_merges:
                active = [by_id[item] for item in active_ids]
                unvisited = [item for item in unvisited if item in active_ids]
                redirected: list[dict] = []
                for edge in edges:
                    source = canon(edge["from"])
                    target = canon(edge["to"])
                    if source is None or target is None or source == target:
                        continue
                    _add_edge_safe(redirected, {"from": source, "to": target, "relation": edge["relation"]})
                edges[:] = _dedupe_edges(redirected)
                visited = {item for item in visited if item in active_ids}
                visited.add(main_id)

            attachments = _as_list(data.get("attachments") if isinstance(data, dict) else None, "attachments")
            applied_attachments: list[dict] = []
            for attachment in attachments:
                if not isinstance(attachment, dict):
                    continue
                source = canon(_int(attachment.get("component_id")))
                target = canon(_int(attachment.get("target_id")))
                if source is None or target is None or source == target:
                    continue
                if source not in unvisited:
                    continue
                relation = attachment.get("relation") if attachment.get("relation") in _ALLOWED_RELATIONS else "support"
                if _add_edge_safe(edges, {"from": source, "to": target, "relation": relation}):
                    applied_attachments.append(
                        {"component_id": source, "target_id": target, "relation": relation}
                    )
                    visited.add(source)
            structure["step6_unvisited_premises"] = {
                "unvisited_ids": unvisited,
                "attachments": applied_attachments,
                "merges": applied_merges,
            }
            run.ok(6)
        except Exception as exc:  # noqa: BLE001
            run.fail(6, "step6", exc)
    else:
        run.ok(6)

    # ---------------- step7：linked / convergent ----------------
    progress("s7", "区分 linked / convergent…")
    step7_rows: list[dict] = []
    grouped: dict[int, list[int]] = {}
    for edge in edges:
        grouped.setdefault(edge["to"], []).append(edge["from"])
    for target_id, premise_ids in grouped.items():
        unique_premises = sorted(set(premise_ids))
        try:
            payload = json.dumps(
                [
                    {"id": item, "text": texts.get(item, by_id[item]["text"])}
                    for item in unique_premises
                ],
                ensure_ascii=False,
                indent=2,
            )
            data = run.call(
                f"step7:{target_id}",
                am.step7_classify_premises(
                    target_id,
                    texts.get(target_id, by_id[target_id]["text"]),
                    payload,
                ),
                max_tokens=900,
            )
            rows = _as_list(data, "groups", "classifications", "items")
            for row in rows:
                if not isinstance(row, dict):
                    continue
                ids = row.get("premise_ids", row.get("ids", []))
                ids = [canon(_int(item)) for item in ids] if isinstance(ids, list) else []
                ids = sorted({item for item in ids if item is not None and item in unique_premises})
                if not ids:
                    continue
                kind = str(row.get("type", "")).strip().lower()
                if kind not in ("linked", "convergent"):
                    kind = "convergent"
                step7_rows.append(
                    {
                        "conclusion_id": target_id,
                        "premise_ids": ids,
                        "type": kind,
                        "justification": str(row.get("justification", "")),
                    }
                )
            run.ok(7)
        except Exception as exc:  # noqa: BLE001
            run.fail(7, f"step7:{target_id}", exc)
    structure["step7_linked_convergent"] = step7_rows
    if not grouped:
        run.ok(7)

    # ---------------- step8：隐性前提 ----------------
    progress("s8", "寻找隐性前提…")
    implicit: list[dict] = []
    try:
        stated = [
            {"id": edge["from"], "text": texts.get(edge["from"], by_id[edge["from"]]["text"]), "relation": edge["relation"]}
            for edge in edges
            if edge["to"] == main_id
        ]
        data = run.call(
            "step8",
            am.step8_find_implicit_premises(
                text,
                main_id,
                texts.get(main_id, by_id[main_id]["text"]),
                json.dumps(stated, ensure_ascii=False, indent=2),
            ),
            max_tokens=1600,
        )
        for item in _as_list(data, "implicit_premises", "implicit", "premises"):
            if isinstance(item, dict):
                premise_text = str(item.get("text", "")).strip()
            else:
                premise_text = str(item).strip()
            if not premise_text:
                continue
            implicit.append(
                {
                    "text": premise_text,
                    "role": "implicit_premise",
                    "justification": str(item.get("justification", "")) if isinstance(item, dict) else "",
                }
            )
        structure["step8_implicit_premises"] = implicit
        run.ok(8)
    except Exception as exc:  # noqa: BLE001
        run.fail(8, "step8", exc)

    # ---------------- step9：攻击分类 ----------------
    progress("s9", "分类 rebuttal / undercut…")
    step9_rows: list[dict] = []
    for edge in edges:
        if edge["relation"] != "attack":
            continue
        attacker_id, attacked_id = edge["from"], edge["to"]
        incoming = [
            {"from": item["from"], "to": item["to"], "relation": item["relation"]}
            for item in edges
            if item["to"] == attacked_id or item["from"] == attacked_id
        ]
        try:
            data = run.call(
                f"step9:{attacker_id}->{attacked_id}",
                am.step9_classify_attack(
                    attacker_id,
                    texts.get(attacker_id, by_id[attacker_id]["text"]),
                    attacked_id,
                    texts.get(attacked_id, by_id[attacked_id]["text"]),
                    json.dumps(incoming, ensure_ascii=False, indent=2),
                ),
                max_tokens=800,
            )
            kind = str(data.get("type", "")).strip().lower() if isinstance(data, dict) else ""
            if kind not in ("rebuttal", "undercut"):
                raise llm.LLMError(f"step9 非法 type：{kind!r}")
            step9_rows.append(
                {
                    "attacker_id": attacker_id,
                    "attacked_id": attacked_id,
                    "type": kind,
                    "explanation": str(data.get("explanation", "")) if isinstance(data, dict) else "",
                }
            )
            run.ok(9)
        except Exception as exc:  # noqa: BLE001
            run.fail(9, f"step9:{attacker_id}->{attacked_id}", exc)
    structure["step9_rebuttal_undercut"] = step9_rows
    if not any(edge["relation"] == "attack" for edge in edges):
        run.ok(9)

    # ---------------- step10：图 ----------------
    progress("s10", "构建论证图…")
    implicit_start = max(active_ids) + 1 if active_ids else 1
    graph_nodes: list[dict] = []
    for component_id in active_ids:
        kind = "conclusion" if component_id == main_id else "premise"
        graph_nodes.append(
            {
                "id": component_id,
                "text": texts.get(component_id, by_id[component_id]["text"]),
                "type": kind,
                "explicit": True,
            }
        )
    for offset, item in enumerate(implicit):
        graph_nodes.append(
            {
                "id": implicit_start + offset,
                "text": item["text"],
                "type": "implicit_premise",
                "explicit": False,
            }
        )
    known_edges = _dedupe_edges(edges)
    for offset, _ in enumerate(implicit):
        known_edges.append({"from": implicit_start + offset, "to": main_id, "relation": "support"})
    known_edges = _dedupe_edges(known_edges)

    node_ids = {node["id"] for node in graph_nodes}
    graph = {"nodes": graph_nodes, "edges": known_edges}
    try:
        data = run.call(
            "step10",
            am.step10_build_graph(
                json.dumps(graph_nodes, ensure_ascii=False, indent=2),
                am.relations_to_json(known_edges),
            ),
            max_tokens=4000,
        )
        model_nodes = _as_list(data.get("nodes") if isinstance(data, dict) else None, "nodes")
        model_edges = _as_list(data.get("edges") if isinstance(data, dict) else None, "edges")
        normalized_nodes: list[dict] = []
        seen_nodes: set[int] = set()
        for node in model_nodes:
            if not isinstance(node, dict):
                continue
            node_id = _int(node.get("id"))
            if node_id is None or node_id not in node_ids or node_id in seen_nodes:
                continue
            seen_nodes.add(node_id)
            base = next(item for item in graph_nodes if item["id"] == node_id)
            kind = node.get("type") if node.get("type") in _ALLOWED_GRAPH_TYPES else base["type"]
            normalized_nodes.append(
                {
                    "id": node_id,
                    "text": str(node.get("text") or base["text"]),
                    "type": kind,
                    "explicit": base["explicit"],
                }
            )
        # 模型漏掉的节点补回来
        for node in graph_nodes:
            if node["id"] not in seen_nodes:
                normalized_nodes.append(dict(node))

        normalized_edges: list[dict] = []
        for edge in model_edges:
            pair = _edge_pair(edge)
            if pair is None:
                continue
            if pair[0] not in node_ids or pair[1] not in node_ids:
                continue
            relation = edge.get("relation") if edge.get("relation") in _ALLOWED_RELATIONS else "support"
            _add_edge_safe(normalized_edges, {"from": pair[0], "to": pair[1], "relation": relation})
        # 模型漏掉的已知边补回来；会成环的丢弃
        for edge in known_edges:
            if not any(
                item["from"] == edge["from"] and item["to"] == edge["to"] for item in normalized_edges
            ):
                _add_edge_safe(normalized_edges, edge)
        if not is_acyclic(normalized_nodes, normalized_edges):
            raise llm.LLMError("step10 归一化后仍有环")
        graph = {"nodes": sorted(normalized_nodes, key=lambda item: item["id"]), "edges": normalized_edges}
        structure["step10_argumentative_graph"] = graph
        run.ok(10)
    except Exception as exc:  # noqa: BLE001
        run.fail(10, "step10", exc)
        structure["step10_argumentative_graph"] = graph

    graph = structure["step10_argumentative_graph"]
    final_node_ids = [node["id"] for node in graph.get("nodes", [])]

    # ---------------- step11：传递规约 ----------------
    progress("s11", "传递规约…")
    deterministic_reduced, deterministic_removed = _transitive_reduction(final_node_ids, graph.get("edges", []))
    try:
        data = run.call(
            "step11",
            am.step11_transitive_reduction(json.dumps(graph, ensure_ascii=False)),
            max_tokens=3000,
        )
        if not isinstance(data, dict):
            raise llm.LLMError("step11 输出不是对象")
        reduced_raw = _as_list(data.get("reduced_edges"), "reduced_edges")
        removed_raw = _as_list(data.get("removed_edges"), "removed_edges")
        known_pairs = {(edge["from"], edge["to"]) for edge in graph.get("edges", [])}
        reduced: list[dict] = []
        for edge in reduced_raw:
            pair = _edge_pair(edge)
            if pair is None or pair not in known_pairs:
                raise llm.LLMError(f"step11 引入了不存在的边：{pair}")
            relation = edge.get("relation") if edge.get("relation") in _ALLOWED_RELATIONS else "support"
            reduced.append({"from": pair[0], "to": pair[1], "relation": relation})
        if not is_acyclic(final_node_ids, reduced):
            raise llm.LLMError("step11 reduced_edges 有环")
        if _reachability_signature(final_node_ids, reduced) != _reachability_signature(
            final_node_ids, graph.get("edges", [])
        ):
            raise llm.LLMError("step11 改变了图的可达性")
        removed: list[dict] = []
        for edge in removed_raw:
            pair = _edge_pair(edge)
            if pair is None:  # 忽略无法解析的条目
                continue
            if pair not in known_pairs:
                raise llm.LLMError(f"step11 删除了不存在的边：{pair}")
            if any(item["from"] == pair[0] and item["to"] == pair[1] for item in reduced):
                raise llm.LLMError(f"step11 同一条边既保留又删除：{pair}")
            removed.append(
                {
                    "from": pair[0],
                    "to": pair[1],
                    "relation": edge.get("relation", "support"),
                    "reason": str(edge.get("reason", "")),
                }
            )
        structure["step11_transitive_reduction"] = {
            "reduced_edges": _dedupe_edges(reduced),
            "removed_edges": removed,
        }
        run.ok(11)
    except Exception as exc:  # noqa: BLE001
        run.fail(11, "step11", exc)
        structure["step11_transitive_reduction"] = {
            "reduced_edges": deterministic_reduced,
            "removed_edges": deterministic_removed,
        }

    # ---------------- step12：图描述 ----------------
    progress("s12", "生成图表描述…")
    reduced_graph = {
        "nodes": graph.get("nodes", []),
        "edges": structure["step11_transitive_reduction"]["reduced_edges"],
    }
    try:
        data = run.call(
            "step12",
            am.step12_generate_diagram_description(json.dumps(reduced_graph, ensure_ascii=False)),
            max_tokens=4000,
        )
        if not isinstance(data, dict):
            raise llm.LLMError("step12 输出不是对象")
        diagram_nodes = _as_list(data.get("diagram_nodes"), "diagram_nodes")
        diagram_edges = _as_list(data.get("diagram_edges"), "diagram_edges")
        node_map = {node["id"]: node for node in reduced_graph["nodes"]}
        edge_pairs = {(edge["from"], edge["to"]): edge for edge in reduced_graph["edges"]}
        normalized_nodes: list[dict] = []
        for node in diagram_nodes:
            if not isinstance(node, dict):
                continue
            node_id = _int(node.get("id"))
            if node_id is None or node_id not in node_map:
                continue
            color = str(node.get("color", "")).strip().lower()
            if color not in ("black", "gray", "blue"):
                color = "blue" if node_map[node_id]["type"] == "conclusion" else ("gray" if node_map[node_id]["type"] == "implicit_premise" else "black")
            normalized_nodes.append(
                {"id": node_id, "label": str(node.get("label") or node_map[node_id]["text"]), "color": color}
            )
        normalized_edges: list[dict] = []
        for edge in diagram_edges:
            pair = _edge_pair(edge)
            if pair is None or pair not in edge_pairs:
                continue
            base = edge_pairs[pair]
            color = str(edge.get("color", "")).strip().lower()
            if color not in ("black", "red"):
                color = "red" if base["relation"] == "attack" else "black"
            style = str(edge.get("style", "")).strip().lower()
            if style not in ("solid", "dashed"):
                style = "solid"
            normalized_edges.append({"from": pair[0], "to": pair[1], "color": color, "style": style})
        structure["step12_diagram_description"] = {
            "diagram_nodes": normalized_nodes,
            "diagram_edges": normalized_edges,
            "legend": data.get("legend") if isinstance(data.get("legend"), dict) else {},
        }
        if not normalized_nodes or len(normalized_nodes) < len(reduced_graph["nodes"]):
            raise llm.LLMError("step12 节点覆盖不全")
        run.ok(12)
    except Exception as exc:  # noqa: BLE001
        run.fail(12, "step12", exc)
        structure["step12_diagram_description"] = _deterministic_diagram(reduced_graph)

    # ---------------- B3：角色链（position / claim / mechanism / impact） ----------------
    progress("roles", "标注角色与论点链…")
    try:
        template = ROLE_PROMPT.read_text(encoding="utf-8")
        node_text = {node["id"]: node.get("text", "") for node in graph.get("nodes", [])}
        node_ids = set(node_text)
        conclusion_text = node_text.get(main_id, texts.get(main_id, ""))
        prompt = template.format(
            motion=motion,
            role=role,
            original_text=text,
            components_json=json.dumps(graph.get("nodes", []), ensure_ascii=False, indent=2),
            relations_json=json.dumps(graph.get("edges", []), ensure_ascii=False, indent=2),
            conclusion_json=json.dumps(
                {"main_conclusion_id": main_id, "text": conclusion_text},
                ensure_ascii=False,
                indent=2,
            ),
        )
        data = run.call("roles", prompt, max_tokens=4000)
        if not isinstance(data, dict):
            raise llm.LLMError("roles 输出不是对象")

        def role_rows(key: str) -> list[dict]:
            rows: list[dict] = []
            for item in data.get(key, []) or []:
                if not isinstance(item, dict):
                    continue
                component_id = _int(item.get("id"))
                if component_id is None or component_id not in node_ids:
                    continue
                row = {"id": component_id, "text": str(item.get("text") or node_text[component_id])}
                if key in ("claims", "mechanisms", "impacts"):
                    row["claim_line"] = str(item.get("claim_line", "")).strip()
                if key == "claims":
                    row["gap_note"] = str(item.get("gap_note", ""))
                if key == "impacts":
                    row["stakeholder"] = str(item.get("stakeholder", "")).strip()
                    row["evidence_from_original"] = str(item.get("evidence_from_original", ""))
                rows.append(row)
            return rows

        position_raw = data.get("position")
        position: dict | None = None
        if isinstance(position_raw, dict):
            position_id = _int(position_raw.get("id"))
            if position_id in node_ids:
                position = {
                    "id": position_id,
                    "text": str(position_raw.get("text") or node_text[position_id]),
                }
        if position is None and main_id in node_ids:
            position = {"id": main_id, "text": node_text[main_id]}

        chains: list[dict] = []
        for item in data.get("chains", []) or []:
            if not isinstance(item, dict):
                continue
            path = [_int(value) for value in item.get("path", []) or []]
            path = [value for value in path if value is not None and value in node_ids]
            if not path:
                continue
            chains.append(
                {
                    "claim_line": str(item.get("claim_line", "")).strip(),
                    "path": path,
                    "complete": bool(item.get("complete", False)),
                }
            )

        notes = [str(item) for item in (data.get("structural_notes") or []) if str(item).strip()]
        roles = {
            "position": position,
            "claims": role_rows("claims"),
            "mechanisms": role_rows("mechanisms"),
            "impacts": role_rows("impacts"),
            "chains": chains,
            "gaps": notes,
        }
        if position is None and not roles["claims"] and not roles["impacts"]:
            raise llm.LLMError("roles 没有产出任何可用角色")

        # 同一 id 被标成多个角色时，按 position > impact > claim > mechanism 取一个。
        precedence = {"position": 4, "impact": 3, "claim": 2, "mechanism": 1}
        winners: dict[int, str] = {}
        if position is not None:
            winners[int(position["id"])] = "position"
        for key, label in (("impacts", "impact"), ("claims", "claim"), ("mechanisms", "mechanism")):
            for row in roles[key]:
                current = winners.get(int(row["id"]))
                if current is None or precedence[label] > precedence[current]:
                    winners[int(row["id"])] = label
        for key, label in (("impacts", "impact"), ("claims", "claim"), ("mechanisms", "mechanism")):
            roles[key] = [row for row in roles[key] if winners.get(int(row["id"])) == label]

        structure["roles"] = roles
    except Exception as exc:  # noqa: BLE001
        run.fail(13, "roles", exc)

    result = run.result(structure, 0.0)
    if not structure["step12_diagram_description"]["diagram_nodes"]:
        structure["step12_diagram_description"] = _deterministic_diagram(reduced_graph)
        result = run.result(structure, 0.0)
    result["meta"]["duplicate_unmerged"] = _duplicate_suspects(
        [by_id[item] for item in active_ids]
    )
    return result


def _deterministic_diagram(graph: dict) -> dict:
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    diagram_nodes = []
    for node in nodes:
        if node.get("type") == "conclusion":
            color = "blue"
        elif node.get("type") == "implicit_premise":
            color = "gray"
        else:
            color = "black"
        diagram_nodes.append({"id": node["id"], "label": node.get("text", ""), "color": color})
    diagram_edges = []
    for edge in edges:
        diagram_edges.append(
            {
                "from": edge["from"],
                "to": edge["to"],
                "color": "red" if edge.get("relation") == "attack" else "black",
                "style": "solid",
            }
        )
    return {
        "diagram_nodes": diagram_nodes,
        "diagram_edges": diagram_edges,
        "legend": {
            "black_node": "explicit premise",
            "gray_node": "implicit premise",
            "blue_node": "main conclusion",
            "black_edge": "support",
            "red_edge": "attack",
        },
    }


# ---------------------------------------------------------------- 对外入口


def analyze_speech(
    text: str,
    role: str,
    side: str,
    speech_type: str,
    motion: str,
    *,
    progress: Progress | None = None,
    model: str | None = None,
    use_cache: bool = True,
) -> dict:
    """一段发言 → 12 步结构化论证分析。

    `side` 与 `speech_type` 必须显式传入，函数不会从 role 前缀猜。
    """
    raw_text = (text or "").strip()
    text, corrections = clean_text(raw_text)
    role = (role or "").strip().upper()
    motion = (motion or "").strip()
    speech_type = (speech_type or "").strip()
    side = _norm_side(side)

    if not text:
        raise ValueError("发言为空")
    if not role:
        raise ValueError("role 为空")
    if not speech_type:
        raise ValueError("speech_type 为空；必须由调用方传入，不能从 role 推断")
    if len(text.split()) < 20:
        raise ValueError("发言太短（<20 词），无法做论证分析")

    p = progress or _noop
    started = time.time()
    key = _cache_key(text, role, side, speech_type, motion)

    if use_cache:
        cached = _read_cache(key)
        if cached is not None:
            cached.setdefault("meta", {})
            cached["meta"]["cache_hit"] = True
            p("cache", "命中缓存")
            return cached

    with _SEMAPHORE:
        if use_cache:
            cached = _read_cache(key)
            if cached is not None:
                cached.setdefault("meta", {})
                cached["meta"]["cache_hit"] = True
                p("cache", "命中缓存")
                return cached
        result = _run(text, role, side, speech_type, motion, model, p)

    result["meta"]["elapsed_sec"] = round(time.time() - started, 2)
    result["meta"]["asr_corrections"] = corrections
    result["meta"]["raw_text_sha256"] = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()[:12]

    errors = validate_result(result, source_text=text)
    if errors:
        result["meta"]["validation_errors"] = errors
        result["degraded"] = True

    if use_cache and not result["degraded"]:
        _write_cache(key, result)

    return result


__all__ = ["analyze_speech"]
