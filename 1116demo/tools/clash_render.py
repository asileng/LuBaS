"""跨辩手交锋图：8 席按发言顺序排成 8 列，箭头从后发言者指回被回应的主张。

    python -m tools.clash_render --in docs/cases/clashes.json \
        --out server/static/cases/clashes.html

数据来源：tools/clash_extract.py（沿用 claim 层，关系落盘后不重跑模型）。
"""

from __future__ import annotations

import argparse
import html
import json
from collections import defaultdict
from pathlib import Path

COL_W = 176
COL_GAP = 46
CARD_H = 46
ROW_GAP = 12
TOP = 118
PAD = 30

TYPES = {
    "attack": ("攻击", "attack", "#d4636e"),
    "answer": ("回应", "answer", "#5b8def"),
    "concede": ("让步", "concede", "#9aa7bd"),
    "extend": ("延伸", "extend", "#2fa98c"),
}
ORDER = ["OG1", "OO1", "OG2", "OO2", "CG1", "CO1", "CG2", "CO2"]
SIDE = {"OG1": "gov", "OG2": "gov", "CG1": "gov", "CG2": "gov",
        "OO1": "opp", "OO2": "opp", "CO1": "opp", "CO2": "opp"}


def _wrap(label, per_line=9):
    label = (label or "").strip()
    if len(label) <= per_line:
        return [label]
    half = (len(label) + 1) // 2
    return [label[:half], label[half:]]


def render(data: dict, title: str) -> str:
    claims = data["claims"]
    rels = data["relations"]
    seats = data["seats"]

    by_seat = defaultdict(list)
    for c in claims:
        by_seat[c["seat"]].append(c)
    for s in by_seat:
        by_seat[s].sort(key=lambda c: c["id"])

    pos = {}
    col_x = {}
    for i, seat in enumerate(ORDER):
        x = PAD + i * (COL_W + COL_GAP)
        col_x[seat] = x
        for j, c in enumerate(by_seat.get(seat, [])):
            pos[(seat, c["id"])] = (x, TOP + 34 + j * (CARD_H + ROW_GAP))

    rows = max((len(v) for v in by_seat.values()), default=1)
    height = TOP + 34 + rows * (CARD_H + ROW_GAP) + 46
    width = PAD * 2 + len(ORDER) * (COL_W + COL_GAP) - COL_GAP

    edge_svg = []
    for k, r in enumerate(rels):
        a, b = (r["from_seat"], r["from_id"]), (r["to_seat"], r["to_id"])
        if a not in pos or b not in pos:
            continue
        x1, y1 = pos[a][0], pos[a][1] + CARD_H / 2
        x2, y2 = pos[b][0] + COL_W, pos[b][1] + CARD_H / 2
        d = x1 - x2
        c1x, c2x = x1 - d * 0.42, x2 + d * 0.42
        dy = ((k % 5) - 2) * 5
        d1, d2 = y1 + dy, y2 + dy
        color = TYPES[r["type"]][2]
        dash = ' stroke-dasharray="5 4"' if r["type"] == "attack" else ""
        edge_svg.append(
            f'<path class="rel t-{r["type"]}" data-a="{a[0]}-{a[1]}" data-b="{b[0]}-{b[1]}" '
            f'd="M{x1:.1f},{d1:.1f} C{c1x:.1f},{d1:.1f} {c2x:.1f},{d2:.1f} {x2 + 6:.1f},{d2:.1f}" '
            f'stroke="{color}"{dash} marker-end="url(#ar-{r["type"]})"/>'
        )

    head_svg = []
    for i, seat in enumerate(ORDER):
        x = col_x[seat]
        meta = seats.get(seat) or {}
        side_gov = SIDE.get(seat) == "gov"
        color = "#5b8def" if side_gov else "#d4636e"
        head_svg.append(
            f'<g class="colhead">'
            f'<rect x="{x}" y="{TOP - 30}" width="{COL_W}" height="24" fill="{color}" opacity=".14"/>'
            f'<text class="cid" x="{x + 10}" y="{TOP - 13}">{seat}</text>'
            f'<text class="crole" x="{x + COL_W - 10}" y="{TOP - 13}" text-anchor="end">'
            f'{html.escape(str(meta.get("role", "")))}</text>'
            f'<text class="ctype" x="{x}" y="{TOP + 6}">'
            f'{html.escape(str(meta.get("speech_type", "")))}</text>'
            f'</g>'
        )

    card_svg = []
    for seat in ORDER:
        for c in by_seat.get(seat, []):
            x, y = pos[(seat, c["id"])]
            lines = _wrap(c["label"])
            ys = [29] if len(lines) == 1 else [21, 37]
            txt = "".join(
                f'<text class="lbl" x="12" y="{ys[i]}">{html.escape(t)}</text>'
                for i, t in enumerate(lines)
            )
            card_svg.append(
                f'<g class="cl" data-key="{seat}-{c["id"]}" data-seat="{seat}" '
                f'transform="translate({x},{y})">'
                f'<rect class="bg" width="{COL_W}" height="{CARD_H}"/>'
                f'<text class="nid" x="{COL_W - 8}" y="{CARD_H - 5}">#{c["id"]}</text>'
                f'{txt}</g>'
            )

    counts = defaultdict(int)
    for r in rels:
        counts[r["type"]] += 1
    legend = "".join(
        f'<span class="lg"><i style="background:{TYPES[k][2]}"></i>'
        f'<span class="lz">{TYPES[k][0]}</span><span class="le">{TYPES[k][1]}</span>'
        f' <b>{counts[k]}</b></span>'
        for k in ("attack", "answer", "concede", "extend")
    )

    payload = {
        "claims": [{"seat": c["seat"], "id": c["id"], "label": c["label"], "text": c["text"]}
                   for c in claims],
        "rels": rels,
        "seats": seats,
    }

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
  :root{{--bg:#0e131e;--panel:#131a27;--line:#242e42;--text:#e8eef8;--dim:#8494ae;}}
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{background:var(--bg);color:var(--text);font-family:-apple-system,"Noto Sans SC","PingFang SC",Arial,sans-serif}}
  header{{padding:12px 22px 10px;border-bottom:1px solid var(--line);display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end}}
  .ttl{{flex:1 1 380px}}
  .brand{{font-size:10px;letter-spacing:.2em;color:var(--dim);text-transform:uppercase}}
  h1{{font-size:17px;margin-top:3px}}
  .sub{{color:var(--dim);font-size:11.5px;margin-top:3px;line-height:1.5}}
  .legend{{display:flex;gap:14px;flex-wrap:wrap;font-size:11.5px;color:var(--dim)}}
  .lg i{{display:inline-block;width:16px;height:3px;vertical-align:middle;margin-right:5px}}
  .lg b{{color:var(--text)}}
  .toggle{{border:1px solid var(--line);background:#161e2d;color:var(--dim);font-size:11.5px;
          padding:5px 9px;cursor:pointer;font-family:inherit}}
  .toggle:hover{{color:var(--text);border-color:#3a4a68}}
  #wrap{{position:relative;overflow-x:auto;padding:0 0 12px}}
  svg{{display:block;width:100%;height:auto}}
  .rel{{fill:none;stroke-width:1.3;opacity:.44}}
  .rel.hot{{opacity:.95;stroke-width:2}}
  .cl .bg{{fill:#19202f;stroke:#2f3b52}}
  .cl{{cursor:pointer}}
  .cl:hover .bg{{stroke:#6aa9ff}}
  .cl.sel .bg{{stroke:#6aa9ff;stroke-width:2}}
  .cl.dim{{opacity:.35}}
  .lbl{{fill:#dde6f4;font-size:11.5px;font-family:inherit}}
  .nid{{fill:#4d5d78;font-size:8.5px;text-anchor:end;font-family:inherit}}
  .cid{{fill:#dfe8f6;font-size:12px;font-weight:700;font-family:inherit}}
  .crole{{fill:#7d8ca4;font-size:10px;font-family:inherit}}
  .ctype{{fill:#5a6a85;font-size:10px;font-family:inherit}}
  .le{{display:none}}
  body.en .le{{display:inline}}
  body.en .lz{{display:none}}
  #pop{{position:fixed;display:none;z-index:60;max-width:320px;background:#101722;
        border:1px solid #33425e;border-radius:4px;padding:11px 13px;font-size:12px;
        line-height:1.6;color:#d7e2f2;box-shadow:0 10px 28px rgba(0,0,0,.5)}}
  #pop .ph{{font-size:10px;color:#7d8ea6;margin-bottom:5px}}
  #pop .pt{{color:#c6d3e6}}
  .focusbadge{{display:inline-block;margin-left:10px;padding:2px 8px;border:1px solid #3a4a68;
    color:#8fb3f0;font-size:11px;border-radius:3px;vertical-align:2px}}
  @media (max-width:820px){{ svg{{min-width:1500px;width:1500px}} }}
</style></head>
<body>
<header>
  <div class="ttl">
    <div class="brand">AMdebate · 跨辩手交锋</div>
    <h1>{html.escape(title)}</h1>
    <div class="sub">8 席按发言顺序从左到右；箭头从后发言者指回被回应的主张。
      线条颜色 = 关系类型，虚线 = 直接攻击。点卡片看原文，悬停看整条交锋。</div>
  </div>
  <div class="legend">{legend}</div>
  <button class="toggle" id="filt">只看攻击</button>
  <button class="toggle" id="lang">中文</button>
</header>
<div id="wrap">
  <div id="pop"></div>
  <svg id="svg" viewBox="0 0 {int(width)} {int(height)}">
    <defs>
      {"".join(f'<marker id="ar-{k}" markerWidth="7" markerHeight="7" refX="6.2" refY="2.5" orient="auto"><path d="M0,0 L0,5 L6.5,2.5 z" fill="{TYPES[k][2]}"/></marker>' for k in TYPES)}
    </defs>
    <g id="heads">{"".join(head_svg)}</g>
    <g id="rels">{"".join(edge_svg)}</g>
    <g id="cards">{"".join(card_svg)}</g>
  </svg>
</div>
<script>
const DATA = {json.dumps(payload, ensure_ascii=False)};
const wrap = document.getElementById("wrap"), pop = document.getElementById("pop");
const claims = Object.fromEntries(DATA.claims.map(c => [c.seat + "-" + c.id, c]));
function hidePop() {{ pop.style.display = "none"; }}
function showPop(el, c) {{
  pop.innerHTML = `<div class="ph">${{c.seat}} · #${{c.id}}</div><div class="pt">${{esc(c.text)}}</div>`;
  pop.style.display = "block";
  const cr = el.getBoundingClientRect();
  const w = pop.offsetWidth, h = pop.offsetHeight;
  let left = cr.left + cr.width / 2 - w / 2;
  left = Math.max(8, Math.min(left, window.innerWidth - w - 8));
  let top = cr.bottom + 8;
  if (top + h > window.innerHeight - 8) top = cr.top - h - 8;
  pop.style.left = left + "px"; pop.style.top = Math.max(8, top) + "px";
}}
function esc(s) {{ return String(s ?? "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c])); }}

document.querySelectorAll(".cl").forEach(g => {{
  const key = g.dataset.key;
  g.addEventListener("mouseenter", () => {{
    const rels = document.querySelectorAll(".rel");
    const touched = new Set([key]);
    rels.forEach(r => {{
      const a = r.dataset.a, b = r.dataset.b;
      if (a === key || b === key) {{ r.classList.add("hot"); touched.add(a); touched.add(b); }}
      else r.classList.remove("hot");
    }});
    document.querySelectorAll(".cl").forEach(c => c.classList.toggle("dim", !touched.has(c.dataset.key)));
  }});
  g.addEventListener("mouseleave", () => {{
    document.querySelectorAll(".rel").forEach(r => r.classList.remove("hot"));
    document.querySelectorAll(".cl").forEach(c => c.classList.remove("dim"));
  }});
  g.addEventListener("click", e => {{ e.stopPropagation(); showPop(g, claims[key]); }});
}});
window.addEventListener("scroll", hidePop, true);
document.getElementById("wrap").addEventListener("click", e => {{
  if (e.target.closest(".cl") || e.target.closest("#pop")) return;
  hidePop();
}});
let onlyAttack = false;
document.getElementById("filt").addEventListener("click", () => {{
  onlyAttack = !onlyAttack;
  document.getElementById("filt").textContent = onlyAttack ? "显示全部" : "只看攻击";
  document.querySelectorAll(".rel").forEach(r => {{
    r.style.display = (onlyAttack && !r.classList.contains("t-attack")) ? "none" : "";
  }});
}});
const focus = new URLSearchParams(location.search).get("focus");
if (focus && DATA.seats[focus]) {{
  const keep = new Set([focus]);
  document.querySelectorAll(".rel").forEach(r => {{
    const hit = r.dataset.a.startsWith(focus + "-") || r.dataset.b.startsWith(focus + "-");
    if (!hit) r.style.display = "none";
    if (hit) {{ keep.add(r.dataset.a.split("-")[0]); keep.add(r.dataset.b.split("-")[0]); }}
  }});
  document.querySelectorAll(".cl").forEach(c => {{
    if (!keep.has(c.dataset.seat)) {{ c.classList.add("dim"); c.style.pointerEvents = "none"; }}
  }});
  const badge = document.createElement("span");
  badge.className = "focusbadge";
  badge.textContent = "聚焦 " + focus;
  document.querySelector("header .ttl").appendChild(badge);
}}

document.getElementById("lang").addEventListener("click", () => {{
  const on = document.body.classList.toggle("en");
  document.getElementById("lang").textContent = on ? "EN" : "中文";
}});
</script>
</body></html>"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", default="docs/cases/clashes.json")
    ap.add_argument("--out", default="server/static/cases/clashes.html")
    ap.add_argument("--title", default="The house would reform Gaokao · 跨辩手交锋")
    args = ap.parse_args()
    data = json.loads(Path(args.src).read_text(encoding="utf-8"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data, args.title), encoding="utf-8")
    print("wrote", out, out.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
