"""矩形 + 文字 + 箭头的论证图渲染器（预览用，不改 pipeline/am12/render.py）。

设计约束（2026-11-25 用户要求）：
- 所有节点都是同样的矩形，不用颜色/形状区分角色；
- 区分只靠文字：CREI 字母 + ≤15 字中文概括；
- 边一律带箭头，支持实线 / 虚线（attack）；
- 附一个很小的 CREI 说明条。

用法：
    python -m tools.rect_render --result docs/cases/oo1-s1-discourse.json \
        --labels docs/cases/oo1-s1-labels.json \
        --out server/static/cases/oo1-s1-rect.html
"""

from __future__ import annotations

import argparse
import html
import json
from collections import defaultdict
from pathlib import Path

NODE_W = 156
NODE_H = 50
GAP_X = 18
ROW_GAP = 88
MARGIN = 44
BRANCH_GAP = 62

CREI = {
    "C": ("claim", "主张：要你接受、可被反驳的结论"),
    "R": ("reasoning", "推理：因为/所以/意味着 的中间步骤"),
    "E": ("evidence", "证据：外部可核查的事实、数据、例子"),
    "I": ("impact", "影响：落到具体主体的后果，用来权衡"),
}


def _levels(nodes: list[dict], edges: list[tuple[int, int, str]], conclusion_id: int) -> dict[int, int]:
    incoming: dict[int, list[int]] = defaultdict(list)
    for a, b, _ in edges:
        incoming[b].append(a)
    level: dict[int, int] = {conclusion_id: 0}
    stack = [conclusion_id]
    while stack:
        cur = stack.pop()
        for pre in incoming.get(cur, []):
            cand = level[cur] + 1
            if level.get(pre, -1) < cand:
                level[pre] = cand
                stack.append(pre)
    return level


def _order_row(ids: list[int], children: dict[int, list[int]], placed_x: dict[int, float]) -> list[int]:
    def key(nid: int) -> tuple[float, int]:
        xs = [placed_x[c] for c in children.get(nid, []) if c in placed_x]
        return (sum(xs) / len(xs) if xs else float("inf"), nid)

    return sorted(ids, key=key)


def layout(nodes: list[dict], edges: list[tuple[int, int, str]], conclusion_id: int) -> dict:
    ids = [n["id"] for n in nodes]
    level = _levels(nodes, edges, conclusion_id)
    main = [i for i in ids if i in level]
    side = [i for i in ids if i not in level]

    children: dict[int, list[int]] = defaultdict(list)
    for a, b, _ in edges:
        children[a].append(b)

    rows: dict[int, list[int]] = defaultdict(list)
    for nid in main:
        rows[level[nid]].append(nid)

    pos: dict[int, tuple[float, float]] = {}
    max_level = max(rows) if rows else 0
    # 先按 id 排，再自顶向下用子节点的 x 做重心排序
    for lv in range(max_level + 1):
        row = _order_row(sorted(rows[lv]), children, {k: v[0] for k, v in pos.items()})
        width = len(row) * NODE_W + max(0, len(row) - 1) * GAP_X
        x0 = MARGIN + (max(1, len(row)) * 0)  # 先占位，最后统一居中
        for idx, nid in enumerate(row):
            pos[nid] = (x0 + idx * (NODE_W + GAP_X), MARGIN + lv * ROW_GAP)
        rows[lv] = row

    main_w = max(
        (len(r) * NODE_W + max(0, len(r) - 1) * GAP_X for r in rows.values()), default=NODE_W
    )
    width = main_w + 2 * MARGIN
    for lv, row in rows.items():
        row_w = len(row) * NODE_W + max(0, len(row) - 1) * GAP_X
        offset = (width - row_w) / 2
        for idx, nid in enumerate(row):
            pos[nid] = (offset + idx * (NODE_W + GAP_X), MARGIN + lv * ROW_GAP)

    height = MARGIN * 2 + (max_level + 1) * ROW_GAP - (ROW_GAP - NODE_H)
    band = None
    if side:
        band_y = height + BRANCH_GAP
        row_w = len(side) * NODE_W + (len(side) - 1) * GAP_X
        offset = (width - row_w) / 2
        for idx, nid in enumerate(side):
            pos[nid] = (offset + idx * (NODE_W + GAP_X), band_y)
        height = band_y + NODE_H + MARGIN
        band = band_y - 34

    return {
        "pos": pos,
        "width": int(width),
        "height": int(height),
        "level": level,
        "rows": {str(k): v for k, v in rows.items()},
        "side": side,
        "band_y": band,
        "max_level": max_level,
    }


def _wrap(label: str, per_line: int = 10) -> list[str]:
    """≤15 字的概括：≤8 字一行；更长就均分成两行，避免把词拆成 7+1。"""
    label = label.strip()
    if len(label) <= per_line:
        return [label]
    half = (len(label) + 1) // 2
    return [label[:half], label[half:]]


def _line_y(count: int) -> list[float]:
    """单行居中；两行上 20 / 下 35。"""
    return [30.0] if count == 1 else [20.0 + i * 15 for i in range(count)]


def render(dataset: dict, labels: dict, title: str, subtitle: str) -> str:
    nodes = dataset["nodes"]
    edges = [(e["from"], e["to"], e.get("relation", "support")) for e in dataset["edges"]]
    conclusion_id = dataset["conclusion_id"]
    lay = layout(nodes, edges, conclusion_id)
    pos = lay["pos"]
    by_id = {n["id"]: n for n in nodes}
    lab = labels["nodes"]

    def cx(nid: int) -> float:
        return pos[nid][0] + NODE_W / 2

    def top(nid: int) -> float:
        return pos[nid][1]

    def bottom(nid: int) -> float:
        return pos[nid][1] + NODE_H

    edge_svg = []
    for a, b, rel in edges:
        if a not in pos or b not in pos:
            continue
        x1, y1, x2, y2 = cx(a), top(a), cx(b), bottom(b)
        if abs(y1 - y2) < NODE_H:  # 同一行（旁支）或非常近：横向绕
            y1 = pos[a][1] + NODE_H / 2
            y2 = pos[b][1] + NODE_H / 2
            dirn = 1 if x2 > x1 else -1
            x1 += dirn * (NODE_W / 2)
            x2 -= dirn * (NODE_W / 2)
            c1, c2 = x1 + dirn * 46, x2 - dirn * 46
            d = f"M{x1:.1f},{y1:.1f} C{c1:.1f},{y1:.1f} {c2:.1f},{y2:.1f} {x2:.1f},{y2:.1f}"
        else:
            span = max(28, (y1 - y2) * 0.45)
            d = f"M{x1:.1f},{y1:.1f} C{x1:.1f},{y1 - span:.1f} {x2:.1f},{y2 + span:.1f} {x2:.1f},{y2:.1f}"
        dash = ' stroke-dasharray="6 5"' if rel == "attack" else ""
        edge_svg.append(
            f'<path d="{d}" class="edge{" attack" if rel == "attack" else ""}"{dash} '
            f'marker-end="url(#arrow{"-attack" if rel == "attack" else ""})"/>'
        )

    node_svg = []
    for n in nodes:
        nid = n["id"]
        if nid not in pos:
            continue
        x, y = pos[nid]
        meta = lab.get(str(nid)) or {"label": n["text"][:14], "crei": "R"}
        lines = _wrap(meta["label"])
        tag = meta["crei"]
        lines_svg = "".join(
            f'<text class="lbl" x="26" y="{_line_y(len(lines))[i]}">{html.escape(line)}</text>'
            for i, line in enumerate(lines)
        )
        node_svg.append(
            f'<g class="node{" is-conclusion" if nid == conclusion_id else ""}" '
            f'data-id="{nid}" transform="translate({x:.1f},{y:.1f})">'
            f'<rect width="{NODE_W}" height="{NODE_H}"/>'
            f'<text class="tag" x="9" y="20">{tag}</text>'
            f'{lines_svg}'
            f'</g>'
        )

    if lay["band_y"] is not None:
        y = lay["band_y"]
        node_svg.insert(
            0,
            f'<g class="band"><line x1="{MARGIN}" y1="{y}" x2="{lay["width"] - MARGIN}" y2="{y}"/>'
            f'<text x="{MARGIN}" y="{y - 10}">旁支 · 与主结论无连接（程序性开场）</text></g>',
        )

    counts = {k: sum(1 for v in lab.values() if v["crei"] == k) for k in "CREI"}
    crei_cards = []
    for key, (name, desc) in CREI.items():
        example = next((v["label"] for v in lab.values() if v["crei"] == key), "—")
        crei_cards.append(
            f'<div class="crei"><div class="ch"><b>{key}</b><span>{name}</span><em>{counts[key]}</em></div>'
            f'<div class="cd">{desc}</div><div class="ce">例：{html.escape(example)}</div></div>'
        )

    payload = {
        "title": title,
        "nodes": [
            {
                "id": n["id"],
                "text": n["text"],
                "label": (lab.get(str(n["id"])) or {}).get("label", ""),
                "crei": (lab.get(str(n["id"])) or {}).get("crei", "R"),
                "type": n.get("type"),
                "is_conclusion": n["id"] == conclusion_id,
                "in": [a for a, b, _ in edges if b == n["id"]],
                "out": [b for a, b, _ in edges if a == n["id"]],
                "attacks": [a for a, b, r in edges if b == n["id"] and r == "attack"],
            }
            for n in nodes
        ],
    }

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
  :root{{
    --bg:#0f1420; --panel:#151c2b; --line:#2b3752; --text:#e9eff9; --dim:#8b9ab5;
    --edge:#5a6a88; --accent:#6aa9ff;
  }}
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{background:var(--bg);color:var(--text);font-family:-apple-system,"Noto Sans SC","PingFang SC",Arial,sans-serif}}
  header{{padding:14px 20px 10px;border-bottom:1px solid var(--line)}}
  .brand{{font-size:10px;letter-spacing:.2em;color:var(--dim);text-transform:uppercase}}
  h1{{font-size:17px;margin-top:4px;font-weight:700}}
  .sub{{color:var(--dim);font-size:12px;margin-top:4px;line-height:1.6}}
  .creis{{display:flex;flex-wrap:wrap;gap:8px;padding:10px 20px;border-bottom:1px solid var(--line);background:#121927}}
  .crei{{flex:1 1 190px;min-width:170px;border:1px solid var(--line);background:var(--panel);padding:7px 9px}}
  .crei .ch{{display:flex;align-items:baseline;gap:6px;font-size:12px}}
  .crei .ch b{{font-size:15px;color:var(--accent);font-weight:700;width:13px}}
  .crei .ch span{{color:var(--text)}}
  .crei .ch em{{margin-left:auto;font-style:normal;color:var(--dim);font-size:11px}}
  .crei .cd{{color:var(--dim);font-size:10.5px;margin-top:2px;line-height:1.45}}
  .crei .ce{{color:#b8c6de;font-size:11px;margin-top:3px}}
  #stage{{display:flex;height:calc(100vh - 168px);min-height:420px}}
  #canvas{{flex:1;position:relative;overflow:hidden;cursor:grab}}
  #canvas.dragging{{cursor:grabbing}}
  svg{{width:100%;height:100%;display:block}}
  .edge{{fill:none;stroke:var(--edge);stroke-width:1.5;opacity:.7}}
  .edge.attack{{stroke:#8a7a7a;stroke-width:1.6;opacity:.8}}
  .node rect{{fill:#1a2233;stroke:#3a4761;stroke-width:1}}
  .node{{cursor:pointer}}
  .node:hover rect{{stroke:var(--accent)}}
  .node.sel rect{{stroke:var(--accent);stroke-width:2}}
  .tag{{fill:var(--dim);font-size:10px;font-family:inherit}}
  .lbl{{fill:var(--text);font-size:12px;font-family:inherit}}
  .band line{{stroke:#2b3752;stroke-dasharray:4 6}}
  .band text{{fill:var(--dim);font-size:11px;font-family:inherit}}
  #side{{width:318px;flex-shrink:0;border-left:1px solid var(--line);background:var(--panel);
         padding:12px 14px;overflow-y:auto;font-size:12px}}
  #side h2{{font-size:11px;color:var(--dim);letter-spacing:.08em;margin:12px 0 5px;font-weight:600}}
  #side h2:first-child{{margin-top:0}}
  #side .full{{line-height:1.65;color:#dbe5f4}}
  #side .kv{{color:var(--dim);line-height:1.8}}
  #side .kv b{{color:var(--text);font-weight:600}}
  #side .links div{{padding:3px 0;color:#b8c6de;cursor:pointer;border-bottom:1px dashed #24304a}}
  #side .links div:hover{{color:var(--accent)}}
  .muted{{color:var(--dim)}}
  .hint{{position:absolute;right:10px;bottom:8px;font-size:10.5px;color:#5f6f8c;pointer-events:none}}
  @media (max-width:760px){{
    header{{padding:12px 14px 8px}}
    h1{{font-size:15px}}
    .creis{{display:grid;grid-template-columns:1fr 1fr;gap:6px;padding:8px 12px}}
    .crei{{min-width:0;padding:6px 8px}}
    .crei .cd{{display:none}}
    .crei .ce{{font-size:10px}}
    #stage{{flex-direction:column;height:auto}}
    #canvas{{height:68vh}}
    #side{{width:auto;border-left:0;border-top:1px solid var(--line);max-height:40vh}}
  }}
</style>
</head>
<body>
<header>
  <div class="brand">AMdebate · 论证图（矩形版预览）</div>
  <h1>{html.escape(title)}</h1>
  <div class="sub">{subtitle}</div>
</header>
<div class="creis">{"".join(crei_cards)}</div>
<div id="stage">
  <div id="canvas">
    <div class="hint">拖动平移 · 滚轮/双指缩放</div>
    <svg id="svg" viewBox="0 0 {lay["width"]} {lay["height"]}" preserveAspectRatio="xMidYMid meet">
      <defs>
        <marker id="arrow" markerWidth="7" markerHeight="7" refX="6.2" refY="2.5" orient="auto">
          <path d="M0,0 L0,5 L6.5,2.5 z" fill="#7c8cab"/>
        </marker>
        <marker id="arrow-attack" markerWidth="7" markerHeight="7" refX="6.2" refY="2.5" orient="auto">
          <path d="M0,0 L0,5 L6.5,2.5 z" fill="#a08a8a"/>
        </marker>
      </defs>
      <g id="edges">{"".join(edge_svg)}</g>
      <g id="nodes">{"".join(node_svg)}</g>
    </svg>
  </div>
  <aside id="side">
    <h2>节点</h2>
    <div id="detail" class="muted">点一个矩形</div>
  </aside>
</div>
<script>
const DATA = {json.dumps(payload, ensure_ascii=False)};
const byId = Object.fromEntries(DATA.nodes.map(n => [n.id, n]));
const svg = document.getElementById("svg");
const canvas = document.getElementById("canvas");
const detail = document.getElementById("detail");
const CREI = {json.dumps({k: v[0] for k, v in CREI.items()}, ensure_ascii=False)};

let vb = svg.viewBox.baseVal;
let view = {{x: 0, y: 0, w: vb.width, h: vb.height}};
function apply() {{ svg.setAttribute("viewBox", `${{view.x}} ${{view.y}} ${{view.w}} ${{view.h}}`); }}
const isNarrow = window.innerWidth < 760;
if (isNarrow) {{
  const c = DATA.nodes.find(n => n.is_conclusion) || DATA.nodes[0];
  const g = document.querySelector(`.node[data-id="${{c.id}}"]`);
  if (g) {{
    const nums = (g.getAttribute("transform") || "").replace(/[^0-9.,-]/g, "").split(",").map(Number);
    if (nums.length === 2) {{
      const cx = nums[0] + 78, cy = nums[1] + 25;
      view.w = vb.width * 0.36; view.h = vb.height * 0.36;
      view.x = cx - view.w / 2; view.y = cy - view.h / 2;
      apply();
    }}
  }}
}}
let drag = null;
canvas.addEventListener("pointerdown", e => {{
  if (e.target.closest(".node")) return;
  drag = {{x: e.clientX, y: e.clientY, vx: view.x, vy: view.y}};
  canvas.classList.add("dragging"); canvas.setPointerCapture(e.pointerId);
}});
canvas.addEventListener("pointermove", e => {{
  if (!drag) return;
  const r = canvas.getBoundingClientRect();
  const sx = view.w / r.width, sy = view.h / r.height;
  view.x = drag.vx - (e.clientX - drag.x) * sx;
  view.y = drag.vy - (e.clientY - drag.y) * sy;
  apply();
}});
canvas.addEventListener("pointerup", () => {{ drag = null; canvas.classList.remove("dragging"); }});
canvas.addEventListener("wheel", e => {{
  e.preventDefault();
  const r = canvas.getBoundingClientRect();
  const mx = view.x + (e.clientX - r.left) / r.width * view.w;
  const my = view.y + (e.clientY - r.top) / r.height * view.h;
  const k = e.deltaY > 0 ? 1.12 : 0.89;
  view.w *= k; view.h *= k;
  view.x = mx - (mx - view.x) * k; view.y = my - (my - view.y) * k;
  apply();
}}, {{passive: false}});

function esc(s) {{ return String(s ?? "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c])); }}
function chip(n) {{ return `<span class="muted">#${{n.id}}</span> ${{esc(n.label)}}`; }}
function upstream(id) {{
  const seen = new Set(), stack = [...(byId[id]?.in || [])];
  while (stack.length) {{
    const x = stack.pop();
    if (seen.has(x)) continue;
    seen.add(x);
    for (const y of (byId[x]?.in || [])) if (!seen.has(y)) stack.push(y);
  }}
  const c = {{C:0, R:0, E:0, I:0}};
  for (const x of seen) c[byId[x].crei] = (c[byId[x].crei] || 0) + 1;
  return {{n: seen.size, c}};
}}
function select(id) {{
  document.querySelectorAll(".node").forEach(g => g.classList.toggle("sel", +g.dataset.id === id));
  const n = byId[id];
  if (!n) return;
  const ins = n.in.map(i => byId[i]).filter(Boolean);
  const outs = n.out.map(i => byId[i]).filter(Boolean);
  const up = upstream(id);
  const upLine = up.n
    ? `<div class="kv" style="margin-top:6px">上游 ${{up.n}} 个：<b>C ${{up.c.C||0}}</b> · R ${{up.c.R||0}} · E ${{up.c.E||0}} · I ${{up.c.I||0}}</div>`
    : "";
  detail.innerHTML = `
    <div class="kv"><b>${{n.crei}} · ${{CREI[n.crei]}}</b> · #${{n.id}}${{n.is_conclusion ? " · 主结论" : ""}}</div>
    ${{upLine}}
    <h2>概括</h2><div class="full">${{esc(n.label)}}</div>
    <h2>原文</h2><div class="full">${{esc(n.text)}}</div>
    <h2>支持它的（${{ins.length}}）</h2><div class="links">${{ins.map(x => `<div data-go="${{x.id}}">${{chip(x)}}</div>`).join("") || '<span class="muted">无</span>'}}</div>
    <h2>它支持的（${{outs.length}}）</h2><div class="links">${{outs.map(x => `<div data-go="${{x.id}}">${{chip(x)}}</div>`).join("") || '<span class="muted">无</span>'}}</div>
    ${{n.attacks.length ? `<h2>被攻击</h2><div class="links">${{n.attacks.map(i => `<div data-go="${{i}}">${{chip(byId[i])}}</div>`).join("")}}</div>` : ""}}
  `;
  detail.querySelectorAll("[data-go]").forEach(el => el.addEventListener("click", () => select(+el.dataset.go)));
}}
document.querySelectorAll(".node").forEach(g => {{
  g.addEventListener("click", e => {{ e.stopPropagation(); select(+g.dataset.id); }});
}});
</script>
</body>
</html>
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="docs/cases/oo1-s1-discourse.json")
    ap.add_argument("--labels", default="docs/cases/oo1-s1-labels.json")
    ap.add_argument("--out", default="server/static/cases/oo1-s1-rect.html")
    ap.add_argument("--title", default="OO1 · 反方一辩 · 矩形图预览")
    ap.add_argument(
        "--subtitle",
        default="同一段发言（S1 话语顺序版）。全部矩形，只靠文字区分：C 主张 / R 推理 / E 证据 / I 影响；"
        "边带箭头，虚线为攻击；C* 为主结论。结论在上，前提向下展开。",
    )
    args = ap.parse_args()

    result = json.loads(Path(args.result).read_text(encoding="utf-8"))["result"]
    structure = result["structure"]
    graph = structure["step10_argumentative_graph"]
    roles = structure.get("roles") or {}
    conclusion_id = next((n["id"] for n in graph["nodes"] if n.get("type") == "conclusion"), None)
    dataset = {
        "nodes": graph["nodes"],
        "edges": graph["edges"],
        "conclusion_id": conclusion_id,
        "roles": roles,
    }
    labels = json.loads(Path(args.labels).read_text(encoding="utf-8"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(dataset, labels, args.title, args.subtitle), encoding="utf-8")
    print("wrote", out, out.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
