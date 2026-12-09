"""Build an interactive PDF for the OO1 argument graph.

The PDF page is A4 landscape: the B-version lane graph on the left, a detail
panel on the right. Each graph card has an invisible AcroForm button; clicking
it copies a hidden Chinese text field into the detail panel via PDF JavaScript.

Works in Chromium's PDFium viewer and Adobe Acrobat. Other PDF viewers may
ignore the JavaScript but still show the static vector graph.

Run:
    python3 build_interactive_pdf.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent
GRAPH_SVG = ROOT / "assets" / "oo1-graph.svg"
GRAPH_PDF = ROOT / "graph-only.pdf"
LABELS = Path("/home/lulu444/LuBP/1116demo/docs/cases/oo1-s1-labels.json")
DISCOURSE = Path("/home/lulu444/LuBP/1116demo/docs/cases/oo1-s1-discourse.json")
OUT = ROOT / "interactive-graph-oo1.pdf"

PAGE_W, PAGE_H = 842, 595
GRAPH_RECT = pymupdf.Rect(16, 42, 626, 542)
SIDEBAR_X = 640
DETAIL_RECT = pymupdf.Rect(640, 56, 826, 432)
SCALE = min(GRAPH_RECT.width / 1368, GRAPH_RECT.height / 1120)


def load_data():
    labels = json.loads(LABELS.read_text())["nodes"]
    disc = json.loads(DISCOURSE.read_text())
    graph = disc["result"]["structure"]["step10_argumentative_graph"]
    roles = disc["result"]["structure"]["roles"]

    line_of = {}
    for key in ("claims", "mechanisms", "impacts"):
        for item in roles.get(key) or []:
            nid = item.get("id")
            if nid is not None and item.get("claim_line"):
                line_of[str(nid)] = item["claim_line"]
    if roles.get("position"):
        line_of[str(roles["position"]["id"])] = "主结论"

    text_of = {str(n["id"]): n.get("text", "") for n in graph["nodes"]}
    return labels, text_of, line_of


def parse_cards(svg: str):
    """Return {id: (x, y, w, h)} in SVG coordinates."""
    cards = {}
    # Normal cards: data-id before transform.
    for m in re.finditer(
        r'<g class="card[^"]*"[^>]*data-id="(\d+)"[^>]*transform="translate\(([-\d.]+),([-\d.]+)\)"',
        svg,
    ):
        nid, x, y = m.group(1), float(m.group(2)), float(m.group(3))
        cards[nid] = (x, y, 168.0, 46.0)
    # Roadmap / conclusion bars have a rect instead of a transform.
    for nid, m in {
        "5": re.search(r'data-id="5".*?<rect class="bg" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', svg, re.S),
        "29": re.search(r'data-id="29".*?<rect class="bg" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', svg, re.S),
    }.items():
        if m:
            cards[nid] = tuple(float(m.group(i)) for i in range(1, 5))
    return cards


def pdf_rect(sx: float, sy: float, sw: float, sh: float) -> pymupdf.Rect:
    x0 = GRAPH_RECT.x0 + sx * SCALE
    y0 = GRAPH_RECT.y0 + (1120 - (sy + sh)) * SCALE
    return pymupdf.Rect(x0, y0, x0 + sw * SCALE, y0 + sh * SCALE)


def clip(text: str, n: int = 230) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


LANES = {
    "all": "全部 · 31 节点 / 29 边 / 6 条论点线 + 开场\n\n点图上的任意节点，或点下面的泳道按钮。图是 B 版泳道图：纵向 = 发言顺序，横向 = 单条论点内部的推理展开。",
    "stress": "02 学生压力 · 9 节点 / 33% 篇幅\n\n#14/#15/#17/#18/#19 → #16 → #29；#31 → #29。\n\n这是唯一一条既有多个 impact、又直接进主结论的线。 #19 说首批学生像实验室老鼠，有具体的人、机制和后果。",
    "feas": "01 可行性 · 6 节点 / 12% 篇幅\n\n#9 → #10 → #11 → #12 → #13 → #6（burden）。\n\n#13 讲了时间、钱、人力、资源，但成本落在谁身上、多大、多久没有说；所以它接到 #6，而不是 impact。",
    "ineq": "03 不平等 · 6 节点 / 21% 篇幅\n\n#22/#23/#24/#25 → #21 → #8（burden）。\n\n#24 已经是 impact（“最缺资源的学生被排除高考”），但图上它被接回 #21 → #8，所以链条显示为“断”。这是结构连接问题，不是内容缺失。",
    "weigh": "05 利弊权衡 · 1 节点 / 2.4% 篇幅\n\n#28 → #29；22 个词，一句。\n\n没有 magnitude / probability / timeframe / reversibility 任何一条轴。句式是对的（even if … not enough to outweigh …），缺的是“在哪个轴上比较”。",
    "status": "04 现状可取 · 3 节点 / 9.5% 篇幅\n\n#27 → #26 → #7（burden）。\n\n#27 是一个可核查的制度对比（高考不需要额外补课），#26 是“现状虽不完美却最不坏”的主张；终点是 #7。",
}

LANE_BUTTONS = [
    ("all", "全部"),
    ("stress", "学生压力"),
    ("feas", "可行性"),
    ("ineq", "不平等"),
    ("weigh", "利弊权衡"),
    ("status", "现状可取"),
]


def add_hidden(doc, page, name: str, value: str):
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = name
    w.rect = pymupdf.Rect(0, 0, 1, 1)
    w.field_value = value
    w.field_display = 1  # hidden
    page.add_widget(w)


def add_transparent_button(page, name: str, rect: pymupdf.Rect, script: str):
    b = pymupdf.Widget()
    b.field_type = pymupdf.PDF_WIDGET_TYPE_BUTTON
    b.field_name = name
    b.rect = rect
    b.button_caption = ""
    b.border_width = 0
    b.fill_color = None
    b.text_color = None
    b.script = script
    page.add_widget(b)


def main():
    labels, text_of, line_of = load_data()
    svg = GRAPH_SVG.read_text()
    cards = parse_cards(svg)

    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)

    # Vector graph from the Chromium-rendered SVG page.
    gpdf = pymupdf.open(GRAPH_PDF)
    page.show_pdf_page(GRAPH_RECT, gpdf, 0, keep_proportion=True)

    # Header.
    page.insert_text((16, 24), "OO1", fontsize=11.5, fontname="helv")
    page.insert_text((38, 24), "· 点一个节点，看它在这条论证里的位置", fontsize=11.5, fontname="china-s")
    page.insert_text((16, 36), "B 版论证推进图 · 31 节点 / 29 边 · 在 Chrome 或 Acrobat 中点击", fontsize=6.8, fontname="china-s", color=(0.42, 0.45, 0.49))

    # Sidebar title + default detail.
    page.insert_text((SIDEBAR_X, 34), "节点详情", fontsize=11, fontname="china-s")
    page.insert_text((SIDEBAR_X, 46), "点图上的卡片，或点下面的泳道按钮", fontsize=6.6, fontname="china-s", color=(0.42, 0.45, 0.49))

    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "detail"
    w.rect = DETAIL_RECT
    w.field_value = LANES["all"]
    w.text_fontsize = 7.8
    w.field_flags = pymupdf.PDF_TX_FIELD_IS_MULTILINE
    w.text_font = "china-s"
    w.fill_color = (0.985, 0.975, 0.945)
    w.border_color = (0.85, 0.82, 0.76)
    w.border_width = 0.8
    page.add_widget(w)

    # Hidden data fields + node buttons.
    for nid, (sx, sy, sw, sh) in cards.items():
        label = labels.get(nid, {})
        crei = label.get("crei", "?")
        zh = label.get("label", f"#{nid}")
        line = line_of.get(nid, "")
        quote = clip(text_of.get(nid, ""))
        parts = [f"#{nid} · {crei}" + (f" · {line}" if line else ""), zh, f"原文：{quote}"]
        if label.get("why"):
            parts.append(f"标注：{label['why']}")
        value = "\n".join(parts)
        add_hidden(doc, page, f"d{nid}", value)
        script = f'this.getField("detail").value = this.getField("d{nid}").value;'
        add_transparent_button(page, f"n{nid}", pdf_rect(sx, sy, sw, sh), script)

    # Lane buttons + hidden data.
    y = 438
    page.draw_line((SIDEBAR_X, y - 4), (826, y - 4), color=(0.87, 0.84, 0.78), width=0.6)
    for key, zh in LANE_BUTTONS:
        add_hidden(doc, page, f"dl_{key}", LANES[key])
        rect = pymupdf.Rect(SIDEBAR_X, y, 826, y + 16)
        page.draw_rect(rect, color=(0.88, 0.85, 0.79), fill=(0.97, 0.96, 0.93), width=0.4)
        page.insert_text((SIDEBAR_X + 4, y + 11), zh, fontsize=8.2, fontname="china-s", color=(0.15, 0.18, 0.22))
        script = f'this.getField("detail").value = this.getField("dl_{key}").value;'
        b = pymupdf.Widget()
        b.field_type = pymupdf.PDF_WIDGET_TYPE_BUTTON
        b.field_name = f"lane_{key}"
        b.rect = rect
        b.button_caption = ""
        b.border_width = 0
        b.fill_color = None
        b.text_color = None
        b.script = script
        page.add_widget(b)
        page.draw_line((SIDEBAR_X, y + 16), (826, y + 16), color=(0.90, 0.88, 0.83), width=0.4)
        y += 17

    # Legend and footer.
    page.insert_text((16, 558), "C 主张 · R 推理 · E 证据 · I 影响；虚线 = 攻击；灰色 = 旁支或与主结论无连接。", fontsize=6.5, fontname="china-s", color=(0.42, 0.45, 0.49))
    page.insert_text((SIDEBAR_X, 552), "交互需 Chrome / Acrobat；静态图仍可缩放。", fontsize=6.2, fontname="china-s", color=(0.52, 0.55, 0.59))

    doc.save(OUT, garbage=4, deflate=True)
    print(f"saved {OUT} ({OUT.stat().st_size/1024/1024:.1f} MB)")
    print(f"cards={len(cards)} widgets={sum(1 for _ in page.widgets())}")


if __name__ == "__main__":
    main()
