"""把一场 8 席的论证结构全部渲染成泳道图（每席一页 + 一个索引页）。

    python -m tools.render_seats \
        --room /tmp/opencode/room-current.json \
        --out-dir server/static/cases

标签（≤15 字中文概括 / ≤6 词英文 / CREI）生成一次后落盘缓存，
重跑只读缓存；加 `--relabel` 强制重生成。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import llm  # noqa: E402
from tools.lane_render import derive_roles, render  # noqa: E402

SEAT_ZH = {
    "OG1": ("首相", "Prime Minister"),
    "OO1": ("反对党领袖", "Leader of Opposition"),
    "OG2": ("副首相", "Deputy PM"),
    "OO2": ("副领袖", "Deputy Leader"),
    "CG1": ("政府议员", "Government Member"),
    "CO1": ("反对党议员", "Opposition Member"),
    "CG2": ("政府党鞭", "Government Whip"),
    "CO2": ("反对党党鞭", "Opposition Whip"),
}
SPEECH_ZH = {"立论": "立论", "反驳": "反驳", "延长": "延长", "extension": "延长", "总结": "总结"}

PROMPT = """你在为一场英语辩论的论证图做标注。下面是**同一位辩手**的一段发言被切成的组件
（编号 + 英文原文）。请完成三件事。

任务一：给每个组件起一个**中文短语概括**。
- 不超过 15 个汉字；不要标点；不要编号；
- 必须说清这个组件**独有的内容**，不要用「可行性」「不平等」这种分支名重复套用；
- 保留关键对象或机制，例如「自上而下协调成本高」「富校请家教适应快」；
- 忠于原文，不得添加原文没有的因果或数字。

任务二：给每个组件标一个 CREI 类型（只能选一个，拿不准选 R）：
- "C" = claim 主张：要人接受、可被反驳的结论或分论点；
- "R" = reasoning 推理：因为/所以/意味着 这类中间推理，解释机制；
- "E" = evidence 证据：外部可核查的事实、数据、例子、制度对比；
- "I" = impact 影响：落到具体主体（学生、穷人、学校）的后果，用于利弊权衡。

任务三：给每个组件起一个 **≤6 个英文单词** 的英文概括（用于英文界面，不是翻译原文，是标签）：
- 名词短语或短句，首字母大写，不要句号；
- 也要求说清独有内容，不要和别的组件重复。

另外：下面给出了每个组件所属的论点线（claim_line，中文）。请为每条论点线给一个
≤3 个英文单词的名字。

组件：
{components}

只输出 JSON：
{{
  "nodes": [{{"id": 1, "label": "…", "label_en": "…", "crei": "C", "why": "≤20字"}}],
  "lines": [{{"zh": "可行性", "en": "Feasibility"}}]
}}"""


def build_dataset(structure: dict) -> dict:
    graph = structure["step10_argumentative_graph"]
    roles = structure.get("roles") or {}
    conclusion_id = next((n["id"] for n in graph["nodes"] if n.get("type") == "conclusion"), None)

    claim_line = {}
    for key in ("claims", "mechanisms", "impacts"):
        for item in roles.get(key) or []:
            nid = item.get("id")
            if nid is not None and item.get("claim_line"):
                claim_line.setdefault(nid, item["claim_line"])
    for item in (roles.get("chains") or []):
        for nid in item.get("path") or []:
            if item.get("claim_line"):
                claim_line.setdefault(nid, item["claim_line"])
    orig_role = derive_roles(structure)

    return {
        "nodes": graph["nodes"],
        "edges": [(e["from"], e["to"], e.get("relation", "support")) for e in graph["edges"]],
        "conclusion_id": conclusion_id,
        "claim_line": claim_line,
        "orig_role": orig_role,
    }


def make_labels(dataset: dict) -> dict:
    graph_nodes = dataset["nodes"]
    lines = sorted({v for v in dataset["claim_line"].values() if v})
    payload = [
        {
            "id": n["id"],
            "text": n["text"],
            "line": dataset["claim_line"].get(n["id"], ""),
            "is_conclusion": n["id"] == dataset["conclusion_id"],
        }
        for n in graph_nodes
    ]
    raw = llm.chat(
        PROMPT.format(components=json.dumps(payload, ensure_ascii=False, indent=2)),
        json_mode=True,
        temperature=0.1,
        max_tokens=6000,
        timeout=240,
    )
    parsed = json.loads(raw)
    by_id = {n["id"]: n for n in graph_nodes}
    out, problems = {}, []
    for item in parsed.get("nodes") or []:
        try:
            nid = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        if nid not in by_id:
            continue
        label = str(item.get("label", "")).strip()
        label_en = str(item.get("label_en", "")).strip()
        crei = str(item.get("crei", "R")).strip().upper()[:1]
        if crei not in {"C", "R", "E", "I"}:
            crei = "R"
        if len(label) > 15:
            problems.append(f"#{nid} 中文 {len(label)} 字：{label}")
        if len(label_en.split()) > 6:
            problems.append(f"#{nid} 英文过长：{label_en}")
        out[str(nid)] = {"label": label, "label_en": label_en, "crei": crei,
                         "why": str(item.get("why", ""))}
    missing = [nid for nid in by_id if str(nid) not in out]
    line_en = {}
    for item in parsed.get("lines") or []:
        zh, en = str(item.get("zh", "")).strip(), str(item.get("en", "")).strip()
        if zh and en:
            line_en[zh] = en
    for ln in lines:
        line_en.setdefault(ln, ln)
    return {
        "prompt_version": "labels-v2-zh-en",
        "conclusion_id": dataset["conclusion_id"],
        "nodes": out,
        "line_en": line_en,
        "problems": problems + ([f"缺标注：{missing}"] if missing else []),
        "line_missing": [ln for ln in lines if ln not in line_en],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--room", default="/tmp/opencode/room-current.json")
    ap.add_argument("--out-dir", default="server/static/cases")
    ap.add_argument("--cache-dir", default="docs/cases/seats")
    ap.add_argument("--only", default="")
    ap.add_argument("--relabel", action="store_true")
    args = ap.parse_args()

    room = json.loads(Path(args.room).read_text(encoding="utf-8"))
    cache = Path(args.cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    only = {s for s in args.only.split(",") if s}

    cards = []
    for p in room["plan"]:
        seat = p["seat"]
        if only and seat not in only:
            continue
        structure = p.get("structure") or {}
        if not (structure.get("step10_argumentative_graph") or {}).get("nodes"):
            print(f"skip {seat}: no structure")
            continue
        dataset = build_dataset(structure)
        lf = cache / f"labels-{seat}.json"
        if lf.exists() and not args.relabel:
            labels = json.loads(lf.read_text(encoding="utf-8"))
        else:
            print(f"labeling {seat} …", flush=True)
            labels = make_labels(dataset)
            lf.write_text(json.dumps(labels, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        role_zh, role_en = SEAT_ZH.get(seat, (seat, seat))
        kind = SPEECH_ZH.get(p.get("speech_type"), "")
        side = "正方" if p.get("side") == "gov" else "反方"
        title = f"{seat} · {role_zh} · {kind}"
        subtitle = (
            f"{side} · {kind}。纵向 = 发言顺序，自上而下读到本席结论；"
            "横向 = 单条论点内部的推理展开。点卡片浮出原文；右上角可切中文/EN。"
        )
        html = render(dataset, labels, title, subtitle)
        out = out_dir / f"seat-{seat}.html"
        out.write_text(html, encoding="utf-8")
        nodes = len(dataset["nodes"])
        print(f"  {seat}: {nodes} 节点 → {out} ({out.stat().st_size} B)"
              + (f" | problems {labels['problems']}" if labels.get("problems") else ""))
        cards.append({
            "seat": seat, "role_zh": role_zh, "role_en": role_en, "kind": kind,
            "side": p.get("side"), "nodes": nodes,
            "edges": len(dataset["edges"]),
            "claims": sum(1 for v in (structure.get("roles") or {}).get("claims") or []),
        })

    idx = out_dir / "seats.html"
    rows = "".join(
        f'<a class="row" href="seat-{c["seat"]}.html"><b>{c["seat"]}</b>'
        f'<span>{c["role_zh"]}</span><span class="k">{c["kind"]}</span>'
        f'<span class="n">{c["nodes"]} 节点 · {c["edges"]} 边</span></a>'
        for c in cards
    )
    idx.write_text(f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>AMdebate · 8 席论证图</title><style>
body{{background:#0e131e;color:#e8eef8;font-family:-apple-system,"Noto Sans SC",Arial,sans-serif;padding:28px 32px}}
h1{{font-size:18px;margin-bottom:4px}} .s{{color:#8494ae;font-size:12px;margin-bottom:18px}}
a.row{{display:flex;gap:14px;align-items:baseline;padding:11px 14px;border:1px solid #242e42;
  background:#131a27;color:#dbe5f4;text-decoration:none;margin-bottom:8px;border-radius:3px}}
a.row:hover{{border-color:#3a4a68;background:#162030}}
b{{width:52px;color:#8fb3f0}}
a.clash{{border-color:#3a4a68;background:#162030;margin-bottom:14px}} .k{{color:#8494ae;font-size:12px;width:56px}} .n{{margin-left:auto;color:#6d7d99;font-size:11.5px}}
</style></head><body>
<h1>8 席论证图</h1><div class="s">同场 · 同一套渲染规则 · 每席一页</div>
<a class="row clash" href="clashes.html"><b>CLASH</b><span>跨辩手交锋图</span>
<span class="k">8 席</span><span class="n">谁回应了谁的哪一条 →</span></a>
{rows}
</body></html>""", encoding="utf-8")
    print("wrote", idx)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
