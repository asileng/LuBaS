"""B6：跨辩手关系（clash / rebuttal / extension / cross_extension）。

输入是 8 份 am12 分析结果（含 roles）。按发言顺序两两比较，
边永远从后发言者指向前发言者。

    python -m pipeline.am12.interactions \
        --json /tmp/og1.json --json /tmp/oo1.json ... \
        --out /tmp/interactions.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable

from .. import llm
from .format import BP8, Format, load_format

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "interactions.md"
CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "interactions"

# 兼容旧调用方；内部一律用 Format。
SPEAKER_ORDER = list(BP8.order)
SIDE = {seat.role: seat.side for seat in BP8.seats}
BENCH = {seat.role: seat.bench for seat in BP8.seats}
BENCH_LABEL = {"og": "Opening Government", "oo": "Opening Opposition",
               "cg": "Closing Government", "co": "Closing Opposition"}
TYPES = ("clash", "rebuttal", "extension", "cross_extension")

Progress = Callable[[str, str], None]


def _noop(step: str, msg: str) -> None:  # pragma: no cover
    pass


def _cache_key(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def _read_cache(key: str) -> dict | None:
    path = CACHE_DIR / f"{key}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _write_cache(key: str, data: dict) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{key}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _nodes_for(result: dict) -> list[dict]:
    """只取有角色的显式节点；隐性前提不参与人间交锋。"""
    structure = result.get("structure", {})
    roles = structure.get("roles", {}) or {}
    graph = structure.get("step10_argumentative_graph", {}) or {}
    texts = {int(node["id"]): node.get("text", "") for node in graph.get("nodes", [])}
    speaker = result.get("speaker", "")

    nodes: list[dict] = []
    position = roles.get("position")
    if isinstance(position, dict) and position.get("id") is not None:
        node_id = int(position["id"])
        nodes.append(
            {
                "id": f"{speaker}:{node_id}",
                "role": "position",
                "claim_line": "",
                "text": (texts.get(node_id) or position.get("text", ""))[:320],
            }
        )
    for key, label in (("claims", "claim"), ("mechanisms", "mechanism"), ("impacts", "impact")):
        for item in roles.get(key, []) or []:
            node_id = int(item["id"])
            nodes.append(
                {
                    "id": f"{speaker}:{node_id}",
                    "role": label,
                    "claim_line": item.get("claim_line", ""),
                    "stakeholder": item.get("stakeholder", ""),
                    "text": (texts.get(node_id) or item.get("text", ""))[:320],
                }
            )
    return nodes


def _bench_label(fmt: Format, bench: str) -> str:
    return BENCH_LABEL.get(bench, bench.upper())


def _normalize_type(later: str, earlier: str, claimed: str, fmt: Format) -> str | None:
    """按 side/bench 归一类型；返回 None 表示这条边不合法。"""
    later_seat = fmt.seat(later)
    earlier_seat = fmt.seat(earlier)
    if later_seat.side == earlier_seat.side:
        # 同方只允许 extension / cross_extension；模型若说成 clash/rebuttal，丢弃。
        if claimed not in ("extension", "cross_extension"):
            return None
        if (
            later_seat.bench != earlier_seat.bench
            and fmt.bench_rank(later_seat.bench) > fmt.bench_rank(earlier_seat.bench)
        ):
            return "cross_extension"
        return "extension"
    if claimed in ("clash", "rebuttal"):
        return claimed
    return None


def _prompt_for(later: str, earlier: str, nodes: dict[str, list[dict]], fmt: Format) -> str:
    template = PROMPT.read_text(encoding="utf-8")
    later_seat = fmt.seat(later)
    earlier_seat = fmt.seat(earlier)
    replacements = {
        "__LATER__": later,
        "__EARLIER__": earlier,
        "__LATER_SIDE__": later_seat.side,
        "__EARLIER_SIDE__": earlier_seat.side,
        "__LATER_BENCH__": _bench_label(fmt, later_seat.bench),
        "__EARLIER_BENCH__": _bench_label(fmt, earlier_seat.bench),
        "__LATER_NODES__": json.dumps(nodes[later], ensure_ascii=False, indent=1),
        "__EARLIER_NODES__": json.dumps(nodes[earlier], ensure_ascii=False, indent=1),
    }
    for key, value in replacements.items():
        template = template.replace(key, value)
    return template


def _expand_order(items: list[str], fmt: Format) -> list[str]:
    """接受席位排列，也接受 bench 排列（如 OO,OG,CO,CG）。"""
    cleaned = [str(item).strip().upper() for item in items if str(item).strip()]
    if len(cleaned) == len(fmt.bench_order) and all(item.lower() in fmt.bench_order for item in cleaned):
        seats: list[str] = []
        for bench in [item.lower() for item in cleaned]:
            seats.extend(seat.role for seat in fmt.seats if seat.bench == bench)
        return seats
    if sorted(cleaned) == sorted(fmt.roles):
        return cleaned
    raise ValueError(f"order 必须是 {len(fmt.roles)} 席排列或 {len(fmt.bench_order)} bench 排列：{items}")


def _resolve_order(analyses: list[dict], order: list[str] | None, fmt: Format) -> tuple[list[str], str]:
    if order:
        return _expand_order(order, fmt), "cli"
    for result in analyses:
        meta = result.get("meta", {}) or {}
        candidate = meta.get("speech_order") or meta.get("order")
        if isinstance(candidate, list):
            try:
                return _expand_order(candidate, fmt), "analysis.meta"
            except ValueError:
                continue
    if all((result.get("meta", {}) or {}).get("started_at") for result in analyses):
        ordered = sorted(analyses, key=lambda item: item["meta"]["started_at"])
        return [item["speaker"] for item in ordered], "analysis.meta.started_at"
    return list(fmt.order), "default"


_TYPE_PRIORITY = {"rebuttal": 4, "clash": 3, "cross_extension": 2, "extension": 1}


def _prune_relations(relations: list[dict], order: list[str]) -> list[dict]:
    """压掉一对多爆炸。

    规则：
    1. 同一 (from, to) 只保留一种关系，rebuttal > clash > cross_extension > extension。
    2. 同一发言人不能对同一目标节点重复开火：每个 (from_speaker, to, type) 只留一条。
    3. 同一节点不能对同一发言人的多个节点重复开火：每个 (from, to_speaker, type) 只留一条。
    4. 同一节点同类关系最多 2 条，优先保留不同 bench / 不同发言人的目标。
    """
    # 1. 同一节点对只留一种关系
    best: dict[tuple[str, str], dict] = {}
    for relation in relations:
        key = (relation["from"], relation["to"])
        current = best.get(key)
        if current is None:
            best[key] = relation
            continue
        score = (_TYPE_PRIORITY[relation["type"]], bool(relation.get("explicit")))
        current_score = (_TYPE_PRIORITY[current["type"]], bool(current.get("explicit")))
        if score > current_score:
            best[key] = relation
    stage1 = list(best.values())
    stage1.sort(key=lambda item: not bool(item.get("explicit")))

    # 2. 发言人 -> 目标节点，每类只留一条
    seen: set[tuple[str, str, str]] = set()
    stage2: list[dict] = []
    for relation in stage1:
        key = (relation["from_speaker"], relation["to"], relation["type"])
        if key in seen:
            continue
        seen.add(key)
        stage2.append(relation)

    # 3. 源节点 -> 目标发言人，每类只留一条
    seen = set()
    stage3: list[dict] = []
    for relation in stage2:
        key = (relation["from"], relation["to_speaker"], relation["type"])
        if key in seen:
            continue
        seen.add(key)
        stage3.append(relation)

    # 4. 源节点同类最多 2 条，优先不同 bench / 不同发言人
    grouped: dict[tuple[str, str], list[dict]] = {}
    for relation in stage3:
        grouped.setdefault((relation["from"], relation["type"]), []).append(relation)

    pruned: list[dict] = []
    for items in grouped.values():
        items.sort(key=lambda item: not bool(item.get("explicit")))
        if len(items) <= 2:
            pruned.extend(items)
            continue
        chosen: list[dict] = []
        benches: set[str] = set()
        speakers: set[str] = set()
        for candidate in items:
            if candidate["bench_to"] not in benches or candidate["to_speaker"] not in speakers:
                chosen.append(candidate)
                benches.add(candidate["bench_to"])
                speakers.add(candidate["to_speaker"])
            if len(chosen) == 2:
                break
        while len(chosen) < 2:
            for candidate in items:
                if candidate not in chosen:
                    chosen.append(candidate)
                    break
        pruned.extend(chosen)

    # 5. 目标节点同类入边最多 2 条，优先不同 bench / 不同发言人
    incoming: dict[tuple[str, str], list[dict]] = {}
    for relation in pruned:
        incoming.setdefault((relation["to"], relation["type"]), []).append(relation)
    final: list[dict] = []
    for items in incoming.values():
        items.sort(key=lambda item: not bool(item.get("explicit")))
        if len(items) <= 2:
            final.extend(items)
            continue
        chosen: list[dict] = []
        benches: set[str] = set()
        speakers: set[str] = set()
        for candidate in items:
            if candidate["bench_from"] not in benches or candidate["from_speaker"] not in speakers:
                chosen.append(candidate)
                benches.add(candidate["bench_from"])
                speakers.add(candidate["from_speaker"])
            if len(chosen) == 2:
                break
        while len(chosen) < 2:
            for candidate in items:
                if candidate not in chosen:
                    chosen.append(candidate)
                    break
        final.extend(chosen)

    final.sort(key=lambda item: (order.index(item["to_speaker"]), -order.index(item["from_speaker"])))
    return final


def build_interactions(
    analyses: list[dict],
    *,
    model: str | None = None,
    progress: Progress | None = None,
    use_cache: bool = True,
    order: list[str] | None = None,
    format: Format | str | dict | None = None,
) -> dict:
    p = progress or _noop
    fmt = load_format(format)
    order, order_source = _resolve_order(analyses, order, fmt)
    by_speaker = {result.get("speaker"): result for result in analyses}
    missing = [speaker for speaker in order if speaker not in by_speaker]
    if missing:
        raise ValueError(f"缺少发言：{missing}")

    nodes = {speaker: _nodes_for(by_speaker[speaker]) for speaker in order}
    relations: list[dict] = []
    errors: dict[str, str] = {}
    rejected: list[dict] = []
    calls = 0
    pairs = 0

    for later_index in range(1, len(order)):
        for earlier_index in range(later_index):
            later = order[later_index]
            earlier = order[earlier_index]
            pairs += 1
            p(later, f"{later} → {earlier}")
            prompt = _prompt_for(later, earlier, nodes, fmt)
            key = _cache_key(prompt)
            data = _read_cache(key) if use_cache else None
            if data is None:
                calls += 1
                try:
                    data, raw = llm.chat_json_raw(
                        prompt,
                        model=model,
                        temperature=0.0,
                        max_tokens=1800,
                    )
                except Exception as exc:  # noqa: BLE001
                    errors[f"{later}->{earlier}"] = str(exc)[:300]
                    continue
                if use_cache and isinstance(data, dict):
                    _write_cache(key, {"relations": data.get("relations", [])})

            rows = data.get("relations", []) if isinstance(data, dict) else data
            if not isinstance(rows, list):
                errors[f"{later}->{earlier}"] = "relations 不是列表"
                continue

            valid_ids = {item["id"] for item in nodes[later]} | {item["id"] for item in nodes[earlier]}
            seen: set[tuple[str, str, str]] = set()
            kept = 0
            for row in rows:
                if not isinstance(row, dict):
                    continue
                source = str(row.get("from", "")).strip()
                target = str(row.get("to", "")).strip()
                claimed = str(row.get("type", "")).strip().lower()
                desc = str(row.get("desc", "")).strip()
                if source not in valid_ids or target not in valid_ids:
                    rejected.append({"pair": f"{later}->{earlier}", "row": row, "why": "节点不存在"})
                    continue
                if not source.startswith(later + ":") or not target.startswith(earlier + ":"):
                    rejected.append({"pair": f"{later}->{earlier}", "row": row, "why": "方向错误"})
                    continue
                kind = _normalize_type(later, earlier, claimed, fmt)
                if kind is None:
                    rejected.append({"pair": f"{later}->{earlier}", "row": row, "why": f"类型不合法：{claimed}"})
                    continue
                explicit_raw = row.get("explicit", False)
                explicit = explicit_raw is True or str(explicit_raw).strip().lower() in ("true", "1", "yes")
                signature = (source, target, kind)
                if signature in seen:
                    continue
                seen.add(signature)
                relations.append(
                    {
                        "from": source,
                        "to": target,
                        "type": kind,
                        "from_speaker": later,
                        "to_speaker": earlier,
                        "bench_from": fmt.seat(later).bench,
                        "bench_to": fmt.seat(earlier).bench,
                        "cross_bench": fmt.seat(later).bench != fmt.seat(earlier).bench,
                        "explicit": explicit,
                        "desc": desc,
                    }
                )
                kept += 1
                if kept >= 8:
                    break

            # 同方后续发言：即使模型没给出具体节点，也按 case-level 延伸记一条。
            if kept == 0 and fmt.seat(later).side == fmt.seat(earlier).side:
                later_position = next((item["id"] for item in nodes[later] if item["role"] == "position"), None)
                earlier_position = next((item["id"] for item in nodes[earlier] if item["role"] == "position"), None)
                if later_position and earlier_position:
                    kind = _normalize_type(later, earlier, "extension", fmt)
                    if kind:
                        relations.append(
                            {
                                "from": later_position,
                                "to": earlier_position,
                                "type": kind,
                                "from_speaker": later,
                                "to_speaker": earlier,
                                "bench_from": fmt.seat(later).bench,
                                "bench_to": fmt.seat(earlier).bench,
                                "cross_bench": fmt.seat(later).bench != fmt.seat(earlier).bench,
                                "desc": "同方后续发言；模型未给出更具体的节点对应，按 case-level 延伸记一条。",
                                "inferred": True,
                                "explicit": False,
                            }
                        )

    pruned = _prune_relations(relations, order)
    return {
        "relations": pruned,
        "meta": {
            "pairs": pairs,
            "llm_calls": calls,
            "errors": errors,
            "rejected": rejected[:40],
            "speaker_order": order,
            "order_source": order_source,
            "format": fmt.name,
            "seats": [
                {"role": seat.role, "side": seat.side, "bench": seat.bench, "label": seat.label}
                for seat in fmt.seats
            ],
            "relations_before_prune": len(relations),
            "relations_after_prune": len(pruned),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B6 跨辩手关系")
    parser.add_argument("--json", action="append", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--model")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--order", help="逗号分隔的发言顺序，例如 OG1,OO1,OG2,OO2 或 OO,OG,CO,CG")
    parser.add_argument("--format", default="bp8", help="bp8 / bp4 / 自定义 format JSON 路径")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    analyses = [json.loads(Path(path).read_text(encoding="utf-8")) for path in args.json]

    def progress(step: str, msg: str) -> None:
        if not args.quiet:
            print(f"[{step}] {msg}", flush=True)

    order = [item.strip() for item in args.order.split(",")] if args.order else None
    result = build_interactions(
        analyses, model=args.model, progress=progress, use_cache=not args.no_cache,
        order=order, format=args.format,
    )
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    counts: dict[str, int] = {}
    for relation in result["relations"]:
        counts[relation["type"]] = counts.get(relation["type"], 0) + 1
    print(f"已写入 {args.out}：{len(result['relations'])} 条，{counts}", flush=True)
    if result["meta"]["errors"]:
        print(f"失败 pair：{len(result['meta']['errors'])}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
