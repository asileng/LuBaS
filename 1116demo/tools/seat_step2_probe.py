"""单席 step2 对照实验：现行 prompt vs 「只合并同义复述」新规则。

    python -m tools.seat_step2_probe --seat CO1 --variant s2fix \
        --out docs/cases/co1-step2-fix.json

只 monkeypatch `step2_merge_components`，**step4 及其它步骤一律不动**，
这样差异只来自 step2。不写缓存，不碰服务器数据。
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

STEP2_FIX = """You are an argument mining expert. Merge components ONLY when two components state the SAME proposition twice.

MERGE only if BOTH hold:
1. They are paraphrases of one another at the same level of granularity (same claim restated in different words), AND
2. Merging them removes no inferential step: following the merged text, a reader could not have drawn any
   additional conclusion that the separate components would not have supported.

DO NOT merge because components:
- elaborate, support, or explain one another;
- form a chain (A because B, B because C);
- are adjacent in the speech;
- belong to one "argument" or one "line of reasoning".

NEVER merge:
- a claim / major_claim with a premise that supports or elaborates it;
- a premise with another premise unless they are word-for-word restatements;
- components that enumerate the structure of the speech with the items they enumerate;
- more than 3 components in one group.

A chain left unmerged is NOT a loss: the graph step will connect the components with edges.
A chain merged into one node is irreversible information loss.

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


def apply_variant(variant: str) -> None:
    if variant == "baseline":
        return
    if variant != "s2fix":
        raise SystemExit(f"未知 variant: {variant}")
    am.step2_merge_components = lambda components_json: STEP2_FIX.format(components_json=components_json)
    print("[probe] patched step2 only (s2fix)", file=sys.stderr)


def metrics(structure: dict) -> dict:
    g = structure.get("step10_argumentative_graph") or {}
    nodes = g.get("nodes") or []
    edges = g.get("edges") or []
    ids = [n["id"] for n in nodes]
    adj = {i: [] for i in ids}
    radj = {i: [] for i in ids}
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
    cid = next((n["id"] for n in nodes if n.get("type") == "conclusion"), None)
    longest, stack = 0, [(cid, 0)] if cid is not None else []
    while stack:
        node, d = stack.pop()
        longest = max(longest, d)
        for p in radj.get(node, []):
            stack.append((p, d + 1))
    merges = structure.get("step2_merge_components") or []
    sizes = [len(m.get("merge_ids") or []) for m in merges] or [0]
    comps = structure.get("step1_argumentative_components") or []
    return {
        "components": len(comps),
        "merges": len(merges),
        "max_merge": max(sizes),
        "nodes": len(nodes),
        "edges": len(edges),
        "depth": max(depth.values()) if ids else 0,
        "longest_chain": longest + 1 if cid is not None else 0,
        "comp_per_node": round(len(comps) / max(1, len(nodes)), 2),
        "conclusion_id": cid,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--room", default="/tmp/opencode/room-current.json")
    ap.add_argument("--seat", default="CO1")
    ap.add_argument("--variant", default="s2fix", choices=["baseline", "s2fix"])
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    room = json.loads(Path(args.room).read_text(encoding="utf-8"))
    p = next(x for x in room["plan"] if x["seat"] == args.seat)
    text = p.get("transcript") or ""
    if not text:
        raise SystemExit(f"{args.seat} 没有 transcript")

    apply_variant(args.variant)
    result = analyze_speech(
        text,
        p.get("role") or args.seat,
        p.get("side") or "opp",
        p.get("speech_type") or "extension",
        room.get("motion") or "",
        use_cache=False,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "seat": args.seat,
        "variant": args.variant,
        "motion": room.get("motion"),
        "result": result,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics(result["structure"]), ensure_ascii=False))
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
