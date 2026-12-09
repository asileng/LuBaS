"""OO1 单席对照实验：时序/话语结构规则（S1）vs 现行 prompt。

用法：
    python -m tools.oo1_discourse_probe --variant baseline --out docs/cases/oo1-s1-baseline.json
    python -m tools.oo1_discourse_probe --variant s1       --out docs/cases/oo1-s1-discourse.json

只 monkeypatch `pipeline.am12.prompts` 里的两个 prompt，**不改任何 canonical 文件**，
不写缓存（--no-cache 等价），不碰服务器数据。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.am12 import analyze_speech  # noqa: E402
from pipeline.am12 import prompts as am  # noqa: E402

TRANSCRIPT = ROOT / "docs" / "transcripts-fix" / "OO1.txt"
MOTION = "The house would reform Gaokao"

# ---------------------------------------------------------------- S1 规则

STEP2_S1 = """You are an argument mining expert. Merge components ONLY when two components state the SAME proposition twice.

MERGE only if BOTH hold:
1. They are paraphrases of one another at the same level of granularity (same claim restated in different words), AND
2. Merging them removes no inferential step: following the merged text, a reader could not have drawn any additional conclusion that the separate components would not have supported.

DO NOT merge because components:
- elaborate, support, or explain one another;
- form a chain (A because B, B because C);
- are adjacent in the speech;
- belong to one "argument" or one "line of reasoning".

NEVER merge:
- a claim / major_claim with a premise that supports or elaborates it;
- components from different discourse segments. Judge segments by id order plus cues such as
  "first / second / third", "there are N burdens", "let me explain", "now", "in conclusion", "finally";
- components that enumerate the structure of the speech ("there are three burdens ...") with the items they enumerate;
- more than 3 components in one group.

A chain left unmerged is NOT a loss: the graph step will connect the components with edges. A chain merged into one node is irreversible information loss.

For each merge group, output:
- The IDs of components to merge
- The merged text (concise, preserving all logical content)
- A brief justification naming the restated proposition

If no true paraphrase exists, output an empty list.

Components:
\"\"\"
{components_json}
\"\"\"

Output format (JSON array):
[
  {{"merge_ids": [1, 3], "merged_text": "...", "justification": "..."}},
  ...
]"""

STEP4_S1 = """You are an argument mining expert. Identify the MAIN CONCLUSION of the argument — the central claim that other components ultimately support or attack.

Consider DISCOURSE POSITION, not only propositional content:
- Debaters often open with framing: "this motion is unbalanced", "our burden is lower", "let me define the motion".
  These are procedural/meta remarks. They are NOT the main conclusion unless the whole speech argues about procedure.
- A substantive conclusion is typically stated near the END, often as a weighing:
  "even if X is beneficial, it is not enough to outweigh Y", "therefore we are proud to propose/oppose", "so stability matters most".
- A component that merely announces the structure of the speech ("there are three burdens ...") is a roadmap, not a conclusion.
- When a candidate sits at the start AND is procedural, and another candidate sits at the end AND weighs harms against benefits,
  choose the END one.

Then still check:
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


def apply_variant(variant: str) -> None:
    if variant == "baseline":
        return
    if variant != "s1":
        raise SystemExit(f"未知 variant: {variant}")
    original_step2 = am.step2_merge_components
    am.step2_merge_components = lambda components_json: STEP2_S1.format(components_json=components_json)
    am.step4_identify_conclusion = lambda components_json: STEP4_S1.format(components_json=components_json)
    print("[probe] patched step2 + step4 (S1)", file=sys.stderr)
    assert original_step2  # 保留引用，避免 lint 误删


# ---------------------------------------------------------------- 指标

META_WORDS = ("motion", "burden", "unbalanced", "framing", "fairness of the debate")


def _norm(text: str) -> str:
    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in text).split())


def locate(text: str, transcript: str) -> tuple[int, int]:
    """返回 (起始词序号, 总词数)；找不到返回 (-1, 总词数)。"""
    hay = _norm(transcript).split()
    needle = _norm(text).split()[:12]
    if not needle:
        return -1, len(hay)
    for i in range(len(hay) - len(needle) + 1):
        if hay[i : i + len(needle)] == needle:
            return i, len(hay)
    return -1, len(hay)


def graph_metrics(structure: dict) -> dict:
    g = structure.get("step10_argumentative_graph") or {}
    nodes = g.get("nodes") or []
    edges = g.get("edges") or []
    ids = [n["id"] for n in nodes]
    adj: dict[int, list[int]] = {i: [] for i in ids}
    radj: dict[int, list[int]] = {i: [] for i in ids}
    for e in edges:
        a, b = e.get("from"), e.get("to")
        if a in adj and b in adj:
            adj[a].append(b)
            radj[b].append(a)
    indeg = {i: len(radj[i]) for i in ids}
    q = deque([i for i in ids if indeg[i] == 0])
    order = []
    while q:
        u = q.popleft()
        order.append(u)
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    depth = {i: 1 for i in ids}
    for u in order:
        for v in adj[u]:
            depth[v] = max(depth[v], depth[u] + 1)

    concl = [n for n in nodes if n.get("type") == "conclusion"]
    cid = concl[0]["id"] if concl else None
    # 结论到叶子的最长链（边的方向 premise -> claim，所以从结论倒着走）
    longest = 0
    stack = [(cid, 0)] if cid is not None else []
    while stack:
        node, d = stack.pop()
        longest = max(longest, d)
        for p in radj.get(node, []):
            stack.append((p, d + 1))

    dangling = [i for i in ids if i != cid and not adj[i]]

    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "depth": max(depth.values()) if ids else 0,
        "longest_chain": longest + 1 if cid is not None else 0,
        "conclusion_in": len(radj.get(cid, [])) if cid is not None else 0,
        "dangling": len(dangling),
        "conclusion_id": cid,
    }


def summarize(result: dict, transcript: str, label: str) -> dict:
    st = result["structure"]
    comps = st.get("step1_argumentative_components") or []
    merges = st.get("step2_merge_components") or []
    sizes = [len(m.get("ids") or m.get("merge_ids") or []) for m in merges] or [0]
    m = graph_metrics(st)
    roles = st.get("roles") or {}
    pos = (roles.get("position") or {}) or {}
    pos_text = pos.get("text") or ""
    # 结论的位置用 step1 的原文组件来定位（step3 改写后不再是原文子串）
    raw = next((c.get("text", "") for c in comps if c.get("id") == m["conclusion_id"]), "")
    start, total = locate(raw or pos_text, transcript)
    if start < 0:
        start, total = locate(pos_text, transcript)
    return {
        "label": label,
        "components": len(comps),
        "merges": len(merges),
        "merged_away": sum(sizes) - len([s for s in sizes if s]) if merges else 0,
        "max_merge": max(sizes),
        "comp_per_node": round(len(comps) / max(1, m["nodes"]), 2),
        **{k: m[k] for k in ("nodes", "edges", "depth", "longest_chain", "conclusion_in", "dangling")},
        "position": pos_text[:220],
        "position_word": start,
        "position_pct": round(100 * start / total, 1) if start >= 0 else None,
        "position_is_meta": any(w in pos_text.lower() for w in META_WORDS),
        "steps_ok": len((result.get("meta") or {}).get("steps_ok") or []),
        "steps_failed": (result.get("meta") or {}).get("steps_failed") or [],
        "degraded": result.get("degraded"),
        "elapsed": (result.get("meta") or {}).get("elapsed_sec"),
        "prompt_version": (result.get("meta") or {}).get("prompt_version"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=["baseline", "s1"], required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    text = TRANSCRIPT.read_text(encoding="utf-8").strip()
    apply_variant(args.variant)
    result = analyze_speech(
        text, "OO1", "opp", "立论", MOTION,
        progress=lambda s, m: print(f"[{s}] {m}", file=sys.stderr),
        use_cache=False,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {"text": text, "variant": args.variant, "result": result}
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = summarize(result, text, args.variant)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
