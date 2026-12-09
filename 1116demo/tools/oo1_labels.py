"""给 OO1 的 31 个节点生成 ≤15 字中文概括 + CREI 标注（一次性，结果落盘）。

    python -m tools.oo1_labels --in docs/cases/oo1-s1-discourse.json \
        --out docs/cases/oo1-s1-labels.json

落盘后渲染只读这个文件，不再调模型。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import llm  # noqa: E402

# 人工复核后的修正（LLM 首次标注有偏差时放这里，重跑不会丢）
OVERRIDES: dict[str, dict] = {
    "12": {"crei": "R", "why": "机制步骤：多层级主体都要相应改变，属于推理不是外部证据"},
}

PROMPT = """你在为一个辩论论证图做标注。下面是同一段发言被切成的组件（编号 + 英文原文）。

任务一：给每个组件起一个**中文短语概括**。
- 不超过 15 个汉字；不要标点；不要编号。
- 必须说清这个组件**独有的内容**，不要用"可行性""不平等"这种分支名重复套用；
- 保留关键对象或机制，例如"自上而下协调成本高""富校请家教适应快"；
- 概括必须忠于原文，不得添加原文没有的因果或数字。

任务二：给每个组件标一个 CREI 类型：
- "C" = claim 主张：作者要你接受、可被反驳的结论或分论点；
- "R" = reasoning 推理：因为/所以/意味着 这类中间推理步骤，解释机制；
- "E" = evidence 证据：外部可核查的事实、数据、例子、制度对比；
- "I" = impact 影响：落到具体主体（学生、穷人、学校）的后果，用来做利弊权衡。
只能选一个；拿不准时选 "R"。全篇没有外部数据时，E 可以为 0 个。

已给出每个组件所属的论点线（claim_line）作为参考，不要照抄成概括。

组件：
{components}

只输出 JSON：
{{"nodes": [{{"id": 1, "label": "…", "crei": "C", "why": "≤20字，说明为什么是这个类型"}}]}}"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", default="docs/cases/oo1-s1-discourse.json")
    ap.add_argument("--out", default="docs/cases/oo1-s1-labels.json")
    args = ap.parse_args()

    data = json.loads(Path(args.src).read_text(encoding="utf-8"))
    st = data["result"]["structure"]
    graph = st["step10_argumentative_graph"]
    roles = st.get("roles") or {}
    line_of: dict[int, str] = {}
    for key in ("claims", "mechanisms", "impacts"):
        for item in roles.get(key) or []:
            if item.get("claim_line"):
                line_of.setdefault(item["id"], item["claim_line"])
    conclusion_id = next((n["id"] for n in graph["nodes"] if n.get("type") == "conclusion"), None)
    if conclusion_id is not None:
        line_of[conclusion_id] = "主结论"

    payload = [
        {
            "id": n["id"],
            "text": n["text"],
            "line": line_of.get(n["id"], ""),
            "is_conclusion": n["id"] == conclusion_id,
        }
        for n in graph["nodes"]
    ]
    raw = llm.chat(
        PROMPT.format(components=json.dumps(payload, ensure_ascii=False, indent=2)),
        json_mode=True,
        temperature=0.1,
        max_tokens=4000,
        timeout=180,
    )
    parsed = json.loads(raw)
    nodes = parsed.get("nodes") or parsed.get("items") or []

    by_id = {n["id"]: n for n in graph["nodes"]}
    out: dict[str, dict] = {}
    problems: list[str] = []
    for item in nodes:
        try:
            nid = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        if nid not in by_id:
            continue
        label = str(item.get("label", "")).strip()
        crei = str(item.get("crei", "R")).strip().upper()[:1]
        if crei not in {"C", "R", "E", "I"}:
            crei = "R"
        if len(label) > 15:
            problems.append(f"#{nid} label {len(label)} 字：{label}")
        out[str(nid)] = {"label": label, "crei": crei, "why": str(item.get("why", ""))}

    for nid, fix in OVERRIDES.items():
        if nid in out:
            out[nid].update(fix)

    missing = [nid for nid in by_id if str(nid) not in out]
    if missing:
        problems.append(f"缺标注：{missing}")

    Path(args.out).write_text(
        json.dumps(
            {
                "source": args.src,
                "prompt_version": "labels-v1",
                "conclusion_id": conclusion_id,
                "nodes": out,
                "problems": problems,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    counts = {k: sum(1 for v in out.values() if v["crei"] == k) for k in "CREI"}
    print("wrote", args.out, "| CREI", counts)
    for nid in sorted(out, key=int):
        v = out[nid]
        print(f'  {nid:>2} {v["crei"]} {v["label"]}')
    if problems:
        print("PROBLEMS:", *problems, sep="\n  ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
