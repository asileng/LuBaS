"""泳道版论证图 v2：纵向 = 总推进，横向 = 单条论点内部的推理展开。

版式（2026-11-25 用户要求 + 二轮修订）：
- 左侧一列靠左对齐的泳道标签（沿用原标签体系的 claim_line）；
- 泳道内部推理从左往右展开（前提在左、结论在右），并列点同列上下叠；
- 「合并节点」（被 ≥2 条泳道共同支撑、又直接支撑结论的节点，如 #5）画成
  通栏汇总条，放在泳道与结论之间，避免长斜线穿过整张图；
- 跨泳道的支撑统一走右侧竖向导流条（一条线），进入目标条的右端；
- 卡片统一底色，CREI 用四种颜色；原标签（claim/mechanism/impact + claim_line）保留。

用法：
    python -m tools.lane_render --result docs/cases/oo1-s1-discourse.json \
        --labels docs/cases/oo1-s1-labels.json \
        --out server/static/cases/oo1-s1-lanes.html
"""

from __future__ import annotations

import argparse
import html
import json
from collections import Counter, defaultdict, deque
from pathlib import Path

NODE_W = 168
NODE_H = 46
COL_GAP = 54
SUB_GAP = 12
GUTTER = 194
LANE_GAP = 26
PAD = 22
BAR_GAP = 22

CREI = {
    "C": ("claim", "主张", "#5b8def"),
    "R": ("reasoning", "推理", "#2fa98c"),
    "E": ("evidence", "证据", "#d9a13b"),
    "I": ("impact", "影响", "#d4636e"),
}
ROLE_CN = {"claim": "主张", "major_claim": "主张", "mechanism": "机制",
           "impact": "影响", "premise": "前提", "other": "其他", "conclusion": "结论"}
def derive_roles(structure: dict) -> dict[int, str]:
    """原标签（claim/mechanism/impact/premise）的唯一推导口径。

    两套标注是两个维度，不是平级的两套答案：
      - step1 的 role 是**切分层**的粗标签（这句是断言还是理由）；
      - roles 是**论证层**的语义分类（claim / mechanism / impact + claim_line）。
    roles 有值就用 roles（口径见 docs/CASES.md）；roles 没有（隐含前提、结论）才退到 step1。
    """
    items = {c["id"]: (c.get("role") or "") for c in structure.get("step1_argumentative_components") or []}
    roles = structure.get("roles") or {}
    rmap: dict[int, str] = {}
    for key in ("claims", "mechanisms", "impacts"):
        for it in roles.get(key) or []:
            if it.get("id") is not None:
                rmap.setdefault(it["id"], key[:-1])
    out = {}
    for nid in set(items) | set(rmap):
        r1, r2 = items.get(nid) or "", rmap.get(nid) or ""
        if r2:                     # roles 优先：它是论证层的语义分类
            out[nid] = r2
        elif r1 in ("claim", "major_claim"):
            out[nid] = "claim"
        else:
            out[nid] = r1 or "premise"
    return out


ROLE_ABBR = {"claim": "CLM", "major_claim": "CLM", "mechanism": "MECH",
             "impact": "IMP", "premise": "PREM", "other": "OTHR", "conclusion": "CONC"}


# ---------------------------------------------------------------- 结构分析

def _parents(edges):
    radj = defaultdict(list)
    for a, b, _ in edges:
        radj[b].append(a)
    return radj


def _ancestors(root, radj, limit=None):
    seen, stack = set(), [root]
    while stack:
        u = stack.pop()
        for p in radj.get(u, []):
            if p in seen or (limit is not None and p not in limit):
                continue
            seen.add(p)
            stack.append(p)
    return seen


def build_lanes(nodes, edges, conclusion_id, claim_line):
    """返回 (lanes, bars)。

    lanes: 每条论点线一个 dict，head = 该线的收口节点。
    bars:  合并节点 id 列表（被 ≥2 条不同论点线共同支撑、又进结论 → 通栏汇总条）。
    """
    ids = {n["id"] for n in nodes}
    radj = _parents(edges)
    reach = _ancestors(conclusion_id, radj)
    supporters = [p for p in radj.get(conclusion_id, []) if p in reach]

    # 合并节点：作为结论的直接支撑者，且它的前提里有 ≥2 个各自带子树
    # （枚举型枢纽，例如「三项举证责任」；不是普通的多前提收拢）
    bars = []
    for m in supporters:
        big = [p for p in radj.get(m, [])
               if p in reach and len(_ancestors(p, radj, reach)) >= 1]
        if len(radj.get(m, [])) >= 2 and len(big) >= 2:
            bars.append(m)

    seeds = []
    for m in bars:
        seeds.extend(sorted(radj.get(m, [])))
    seeds.extend(s for s in sorted(supporters) if s not in bars)

    blocked = set(seeds) | set(bars) | {conclusion_id}
    lanes = []
    for s in seeds:
        members, stack = {s}, [s]
        while stack:
            u = stack.pop()
            for p in radj.get(u, []):
                if p in members or p in blocked or p not in reach:
                    continue
                members.add(p)
                stack.append(p)
        lanes.append({"head": s, "nodes": members, "kind": "branch"})

    # 单点泳道（只直连结论、无自己子树）并进同名论点线，避免三条一样的窄带
    merged = []
    for L in lanes:
        if len(L["nodes"]) > 1:
            merged.append(L)
            continue
        line = claim_line.get(L["head"], "")
        target = next((T for T in lanes if T is not L and len(T["nodes"]) > 1
                       and claim_line.get(T["head"]) == line), None)
        if line and target is not None:
            target["nodes"] |= L["nodes"]
        else:
            merged.append(L)
    lanes = merged

    assigned = {conclusion_id} | set(bars)
    for L in lanes:
        assigned |= L["nodes"]
    rest = ids - assigned - reach
    if rest:
        lanes.append({"head": min(rest), "nodes": set(rest), "kind": "side"})

    # 单独成泳道的隐含前提：并成一条「隐含前提」，否则底部会排出一串单点窄带
    ntype = {n["id"]: (n.get("type") or "") for n in nodes}
    solo_imp = [L for L in lanes
                if len(L["nodes"]) == 1 and ntype.get(L["head"], "").startswith("implicit")]
    if len(solo_imp) >= 2:
        lanes = [L for L in lanes if L not in solo_imp]
        lanes.append({
            "head": solo_imp[0]["head"],
            "nodes": {n for L in solo_imp for n in L["nodes"]},
            "kind": "branch",
            "title": "隐含前提",
            "title_en": "Implicit premises",
        })

    for L in lanes:
        L["nodes"] = L["nodes"] - set(bars) - {conclusion_id}
        rest_ids = L["nodes"] - {L["head"]}
        L["order"] = min(rest_ids) if rest_ids else L["head"]
    lanes.sort(key=lambda L: (L["kind"] == "side", L["order"]))
    return [L for L in lanes if L["nodes"]], bars


def lane_title(lane, claim_line, label):
    if lane.get("title"):
        return lane["title"]
    if lane["kind"] == "side":
        return "旁支"
    lines = [claim_line[n] for n in lane["nodes"] if claim_line.get(n)]
    title = Counter(lines).most_common(1)[0][0] if lines else ""
    return title or (label.get(str(lane["head"])) or {}).get("label", f'#{lane["head"]}')


def lane_columns(lane, edges):
    """泳道内按最长路径分列：前提在左、结论在右。"""
    members = lane["nodes"]
    inner = [(a, b) for a, b, _ in edges if a in members and b in members]
    radj = defaultdict(list)
    for a, b in inner:
        radj[b].append(a)
    indeg = {n: len(radj.get(n, [])) for n in members}
    q = deque(sorted(n for n in members if indeg[n] == 0))
    order = []
    while q:
        u = q.popleft()
        order.append(u)
        for a, b in inner:
            if a == u:
                indeg[b] -= 1
                if indeg[b] == 0:
                    q.append(b)
    order += [n for n in sorted(members) if n not in order]
    col = {n: 0 for n in members}
    for u in order:
        for a, b in inner:
            if a == u:
                col[b] = max(col[b], col[u] + 1)
    return col


# ---------------------------------------------------------------- 渲染

def _wrap(label, per_line=11):
    label = (label or "").strip()
    if len(label) <= per_line:
        return [label]
    half = (len(label) + 1) // 2
    return [label[:half], label[half:]]


def _clip(text, n):
    """按词边界截断，不把英文单词劈开。"""
    text = text or ""
    if len(text) <= n:
        return text
    cut = text[:n]
    if " " in cut.rstrip():
        cut = cut[:cut.rstrip().rfind(" ")]
    return cut.rstrip(" ,.;:") + "…"


def _wrap_en(label, per_line=20):
    """英文按词折行（不能按字符切，否则会把单词劈开）。最多两行。"""
    words = (label or "").split()
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if len(cand) <= per_line or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > 2:
        lines = [lines[0], " ".join(lines[1:])]
    return lines


def _lines(label, per_line, single_y, pair_y):
    ls = _wrap(label, per_line)
    ys = [single_y] if len(ls) == 1 else [pair_y[0] + i * (pair_y[1] - pair_y[0]) for i in range(len(ls))]
    return list(zip(ls, ys))


def _card_svg(nid, meta, role, x, y, color, dim=False):
    zh = "".join(
        f'<text class="lbl" x="34" y="{ty}">{html.escape(t)}</text>'
        for t, ty in _lines(meta["label"], 11, 29, (21, 37))
    )
    en_lines = _wrap_en(meta.get("label_en") or meta["label"], 21)
    en_ys = [28] if len(en_lines) == 1 else [21, 36]
    en = "".join(
        f'<text class="lbl en" x="34" y="{en_ys[i]}">{html.escape(t)}</text>'
        for i, t in enumerate(en_lines[:2])
    )
    op = ' opacity=".74"' if dim else ""
    return (
        f'<g class="card{" dim" if dim else ""}" data-id="{nid}" data-crei="{meta["crei"]}" '
        f'data-role="{role}" transform="translate({x:.1f},{y:.1f})"{op}>'
        f'<rect class="bg" width="{NODE_W}" height="{NODE_H}"/>'
        f'<rect class="acc" x="0" y="0" width="3" height="{NODE_H}" fill="{color}"/>'
        f'<rect class="chip" x="11" y="15" width="16" height="16" rx="3" fill="{color}"/>'
        f'<text class="chipT" x="19" y="27">{meta["crei"]}</text>'
        f'<g class="lz">{zh}</g><g class="le">{en}</g>'
        f'<text class="nid" x="{NODE_W - 7}" y="{NODE_H - 5}">#{nid}</text>'
        f'</g>'
    )


def render(dataset, labels, title, subtitle, max_rows=0):
    nodes = dataset["nodes"]
    edges = dataset["edges"]
    cid = dataset["conclusion_id"]
    by_id = {n["id"]: n for n in nodes}
    lab = labels["nodes"]
    claim_line = dataset["claim_line"]
    orig_role = dataset["orig_role"]

    def meta_of(nid):
        return lab.get(str(nid)) or {"label": (by_id[nid]["text"] or "")[:11], "crei": "R"}

    line_en = labels.get("line_en") or {}

    lanes, bars = build_lanes(nodes, edges, cid, claim_line)
    radj = _parents(edges)

    # ---------------- 位置
    pos = {}
    lane_box = []
    fold_boxes = []          # (x, y, w, h, n) 折叠组的浅框
    y = PAD
    max_x = GUTTER + NODE_W
    max_slots = 1
    side_lane = next((L for L in lanes if L["kind"] == "side"), None)

    def place(members, col, top, max_rows):
        """把一条泳道的节点摆开；某列超过 max_rows 就折成多子列（纵向折叠）。"""
        groups = defaultdict(list)
        for n in sorted(members):
            groups[col[n]].append(n)
        out, boxes, slot, rows = {}, [], 0, 1
        for c in sorted(groups):
            mem = groups[c]
            nsub = 1 if not max_rows or len(mem) <= max_rows else -(-len(mem) // max_rows)
            per = -(-len(mem) // nsub)
            chunk_rows = 0
            for si in range(nsub):
                chunk = mem[si * per:(si + 1) * per]
                chunk_rows = max(chunk_rows, len(chunk))
                for i, n in enumerate(chunk):
                    out[n] = (GUTTER + (slot + si) * (NODE_W + COL_GAP),
                              top + i * (NODE_H + SUB_GAP))
            rows = max(rows, chunk_rows)
            if nsub > 1:
                boxes.append((
                    GUTTER + slot * (NODE_W + COL_GAP) - 7,
                    top - 7,
                    nsub * (NODE_W + COL_GAP) - COL_GAP + 14,
                    chunk_rows * (NODE_H + SUB_GAP) - SUB_GAP + 14,
                    len(mem),
                ))
            slot += nsub
        return out, rows, slot, boxes

    # 顺序 = 发言顺序：00 开场 → 路线图条 → 01.. 论点线 → 主结论
    lane_nums = {}
    num = 0

    def put_lane(lane, no):
        nonlocal y, max_x, max_slots
        col = lane_columns(lane, edges)
        # 只直连结论、和本泳道没有任何内部连线的点 → 单独一列「出口」
        # （比如学生压力线里的 #20/#30/#31），避免看着像 #16 的下游
        if lane["kind"] != "side" and len(lane["nodes"]) > 1:
            top_col = max(col.values()) if col else 0
            for n in lane["nodes"]:
                inner = any((a == n or b == n) for a, b, _ in edges
                            if a in lane["nodes"] and b in lane["nodes"])
                if not inner and any(b == cid for a, b, _ in edges if a == n):
                    col[n] = top_col + 1
        placed, rows, slots, boxes = place(lane["nodes"], col, y, max_rows)
        for n, (x, yy) in placed.items():
            pos[n] = (x, yy)
            max_x = max(max_x, x + NODE_W)
        max_slots = max(max_slots, slots)
        h = rows * (NODE_H + SUB_GAP) - SUB_GAP
        lane_box.append({"lane": lane, "y": y, "h": h, "no": no, "num": num})
        fold_boxes.extend(boxes)
        y += h + LANE_GAP

    if side_lane is not None:
        put_lane(side_lane, "00")

    # 「宣布结构」的节点（如 #5 反方须证三项举证责任）：按发言位置放在开头，
    # 不放到末尾当汇总 —— 否则读者读到它时，整段论证已经讲完了
    bar_boxes = []
    for bid in bars:
        bar_boxes.append({"id": bid, "y": y, "h": 44})
        y += 44 + 24

    for lane in lanes:
        if lane is side_lane:
            continue
        num += 1
        lane_nums[id(lane)] = num
        put_lane(lane, f"{num:02d}")

    card_right = max_x
    concl_y, concl_h = y, 54
    height = concl_y + concl_h + PAD

    rail_up = card_right + 30      # 论点线 → 路线图条（向上）
    rail_down = card_right + 56    # 侧支 → 主结论（向下）
    rail_outer = card_right + 84   # 路线图条 → 主结论（一路到底）
    width = rail_outer + 34

    def right_of(n):
        return pos[n][0] + NODE_W

    # ---------------- 边
    edge_svg = []
    to_top = defaultdict(list)     # 论点线 → 路线图条
    to_concl = []                  # 侧支 → 主结论
    bar_to_concl = []              # 路线图条 → 主结论
    for a, b, rel in edges:
        if b in bars:
            if a in pos:
                to_top[b].append((a, rel))
            continue
        if b == cid:
            if a in pos:
                to_concl.append((a, rel))
            elif a in bars:
                bar_to_concl.append(a)
            continue
        if a in pos and b in pos:
            ax, ay = pos[a]
            bx, by = pos[b]
            x1, y1 = ax + NODE_W, ay + NODE_H / 2
            x2, y2 = bx, by + NODE_H / 2
            dx = max(20, (x2 - x1) / 2)
            dash = ' stroke-dasharray="6 5"' if rel == "attack" else ""
            edge_svg.append(
                f'<path class="edge{" attack" if rel == "attack" else ""}" '
                f'd="M{x1:.1f},{y1:.1f} C{x1 + dx:.1f},{y1:.1f} {x2 - dx:.1f},{y2:.1f} {x2 - 7:.1f},{y2:.1f}"'
                f'{dash} marker-end="url(#arw{"-a" if rel == "attack" else ""})"/>'
            )

    def stub(a, rail):
        yy = pos[a][1] + NODE_H / 2
        edge_svg.append(
            f'<path class="edge stub" d="M{right_of(a):.1f},{yy:.1f} H{rail}"/>'
        )
        edge_svg.append(f'<circle class="junction" cx="{rail}" cy="{yy:.1f}" r="2.4"/>')
        return yy

    # 论点线 → 路线图条：导流条向上，箭头落在条子下边缘
    for target, sources in to_top.items():
        box = next(b for b in bar_boxes if b["id"] == target)
        ys = [stub(a, rail_up) for a, _ in sources]
        if not ys:
            continue
        edge_svg.append(
            f'<path class="edge stub" d="M{rail_up},{max(ys)} V{box["y"] + box["h"] + 1}" '
            f'marker-end="url(#arw)"/>'
        )

    # 侧支 → 主结论：导流条向下
    if to_concl:
        ys = [stub(a, rail_down) for a, _ in to_concl]
        edge_svg.append(
            f'<path class="edge stub" d="M{rail_down},{min(ys)} V{concl_y - 1}" '
            f'marker-end="url(#arw)"/>'
        )

    # 路线图条 → 主结论：最外侧一条到底
    for i, bid in enumerate(bar_to_concl):
        box = next(b for b in bar_boxes if b["id"] == bid)
        rx = rail_outer + i * 14
        edge_svg.append(
            f'<path class="edge down" d="M{rx},{box["y"] + box["h"]} V{concl_y - 1}" '
            f'marker-end="url(#arw)"/>'
        )

    # ---------------- 泳道标签（元标签）
    lane_svg = []
    for box in lane_box:
        lane = box["lane"]
        is_side = lane["kind"] == "side"
        n = len(lane["nodes"])
        if is_side:
            name, name_en = "开场 · 程序性话语", "Opening"
            sub, sub_en = f"与主结论无连接 · {n}", f"off the main chain · {n}"
        else:
            name = lane_title(lane, claim_line, lab)
            name_en = lane.get("title_en") or line_en.get(name, name)
            if len(name) > 10:
                name = name[:9] + "…"
            name_en = _clip(name_en, 22)
            head = lane["head"]
            hl = (lab.get(str(head)) or {}).get("label", "")
            hl_en = (lab.get(str(head)) or {}).get("label_en", "")
            if n == 1:                       # 单组件泳道：名字就是它，不必重复
                sub = f"#{head} · 1 个组件"
                sub_en = f"#{head} · 1 component"
            else:
                sub = f"#{head} {hl if len(hl) <= 10 else hl[:9] + '…'} · {n}"
                sub_en = f"#{head} {_clip(hl_en, 24)} · {n}"
        y0 = box["y"]
        lane_svg.append(
            f'<g class="lanehdr">'
            f'<text class="idx" x="{PAD}" y="{y0 + 16}">{box["no"]}</text>'
            f'<g class="lz"><text class="name" x="{PAD + 34}" y="{y0 + 16}">{html.escape(name)}</text>'
            f'<text class="sub" x="{PAD + 34}" y="{y0 + 32}">{html.escape(sub)}</text></g>'
            f'<g class="le"><text class="name" x="{PAD + 34}" y="{y0 + 16}">{html.escape(name_en)}</text>'
            f'<text class="sub" x="{PAD + 34}" y="{y0 + 32}">{html.escape(sub_en)}</text></g>'
            f'</g>'
        )
        lane_svg.append(
            f'<line class="laneline{" side" if is_side else ""}" x1="{PAD}" y1="{y0 - 10}" '
            f'x2="{width - 18}" y2="{y0 - 10}"/>'
        )
        lane_svg.append(
            f'<line class="gutter" x1="{GUTTER - 16}" y1="{y0 - 4}" '
            f'x2="{GUTTER - 16}" y2="{y0 + box["h"] + 4}"/>'
        )

    # ---------------- 折叠组浅框
    fold_svg = []
    for (fx, fy, fw, fh, fn) in fold_boxes:
        fold_svg.append(
            f'<g class="foldbox"><rect x="{fx:.1f}" y="{fy:.1f}" width="{fw:.1f}" height="{fh:.1f}" rx="5"/>'
            f'<text x="{fx + fw - 5:.1f}" y="{fy + fh - 5:.1f}" text-anchor="end">并列 {fn}</text></g>'
        )

    # ---------------- 卡片
    card_svg = []
    for n in nodes:
        nid = n["id"]
        if nid not in pos:
            continue
        x, yy = pos[nid]
        m = meta_of(nid)
        dim = bool(side_lane is not None and nid in side_lane["nodes"])
        card_svg.append(_card_svg(nid, m, orig_role.get(nid, "premise"), x, yy,
                                  CREI.get(m["crei"], CREI["R"])[2], dim))

    # ---------------- 汇总条 / 结论条
    def bar_svg(bid, by, bh, kind, note="", note_en="", left=None, right=None):
        m = meta_of(bid)
        c = CREI.get(m["crei"], CREI["C"])[2]
        lx = PAD if left is None else left
        rx = right or width - PAD
        bw = rx - lx
        my = by + bh / 2
        return (
            f'<g class="card bar {kind}" data-id="{bid}" data-lx="{lx}" '
            f'data-crei="{m["crei"]}" data-role="{orig_role.get(bid, "claim")}">'
            f'<rect class="bg" x="{lx}" y="{by}" width="{bw}" height="{bh}"/>'
            f'<rect class="acc" x="{lx}" y="{by}" width="4" height="{bh}" fill="{c}"/>'
            f'<rect class="chip" x="{lx + 16}" y="{my - 9}" width="18" height="18" rx="3" fill="{c}"/>'
            f'<text class="chipT" x="{lx + 25}" y="{my + 4}">{m["crei"]}{"*" if kind == "concl" else ""}</text>'
            f'<g class="lz"><text class="barlbl" x="{lx + 46}" y="{my + 5}">{html.escape(m["label"])}</text>'
            f'<text class="barhint" x="{lx + bw - 12}" y="{my + 4}" text-anchor="end">{html.escape(note)}</text></g>'
            f'<g class="le"><text class="barlbl" x="{lx + 46}" y="{my + 5}">'
            f'{html.escape(m.get("label_en") or m["label"])}</text>'
            f'<text class="barhint" x="{lx + bw - 12}" y="{my + 4}" text-anchor="end">{html.escape(note_en)}</text></g>'
            f'</g>'
        )

    lane_no = {}
    for box in lane_box:
        if box["num"] == 0:
            continue
        for n in box["lane"]["nodes"]:
            lane_no[n] = box["num"]
    upstream = defaultdict(set)
    for a, b, _ in edges:
        if a in lane_no:
            upstream[b].add(lane_no[a])

    bar_svg_list = []
    for b in bar_boxes:
        srcs = " / ".join(f"{i:02d}" for i in sorted(upstream.get(b["id"], [])))
        bar_svg_list.append(
            bar_svg(b["id"], b["y"], b["h"], "roadmap",
                    f'路线图 · 泳道 {srcs} 支撑 · #{b["id"]}' if srcs else "",
                    f'roadmap · lanes {srcs} argue for this · #{b["id"]}' if srcs else "",
                    right=width - PAD)
        )
    bar_svg_list.append(bar_svg(cid, concl_y, concl_h, "concl",
                                f'主结论 · #{cid}', f'main conclusion · #{cid}',
                                right=width - PAD))

    counts = {k: sum(1 for v in lab.values() if v["crei"] == k) for k in "CREI"}
    legend = "".join(
        f'<span class="lg"><i style="background:{CREI[k][2]}">{k}</i>'
        f'<span class="lz">{CREI[k][1]}</span>'
        f'<span class="le">{CREI[k][0]}</span> <b>{counts[k]}</b></span>'
        for k in "CREI"
    )

    payload = {
        "nodes": [
            {
                "id": n["id"],
                "label": meta_of(n["id"])["label"],
                "label_en": meta_of(n["id"]).get("label_en") or meta_of(n["id"])["label"],
                "crei": meta_of(n["id"])["crei"],
                "role": orig_role.get(n["id"], "premise"),
                "line": claim_line.get(n["id"], ""),
                "text": n["text"],
                "in": [a for a, b, _ in edges if b == n["id"]],
                "out": [b for a, b, _ in edges if a == n["id"]],
                "is_conclusion": n["id"] == cid,
            }
            for n in nodes
        ],
        "creiName": {k: CREI[k][1] for k in CREI},
        "roleName": ROLE_CN,
        "roleAbbr": ROLE_ABBR,
    }

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
  :root{{--bg:#0e131e;--panel:#131a27;--line:#242e42;--text:#e8eef8;--dim:#8494ae;--edge:#4a5a78;}}
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{background:var(--bg);color:var(--text);font-family:-apple-system,"Noto Sans SC","PingFang SC",Arial,sans-serif}}
  header{{padding:12px 20px 10px;border-bottom:1px solid var(--line);display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end}}
  .ttl{{flex:1 1 360px}}
  .brand{{font-size:10px;letter-spacing:.2em;color:var(--dim);text-transform:uppercase}}
  h1{{font-size:17px;margin-top:3px}}
  .sub{{color:var(--dim);font-size:11.5px;margin-top:3px;line-height:1.5}}
  .legend{{display:flex;gap:12px;flex-wrap:wrap;font-size:11.5px;color:var(--dim)}}
  .lg i{{display:inline-block;width:15px;height:15px;border-radius:3px;color:#08101c;font-style:normal;
        font-size:10px;text-align:center;line-height:15px;margin-right:4px;font-weight:700}}
  .lg b{{color:var(--text)}}
  .toggle{{border:1px solid var(--line);background:#161e2d;color:var(--dim);font-size:11.5px;
          padding:5px 9px;cursor:pointer;font-family:inherit}}
  .toggle:hover{{color:var(--text);border-color:#3a4a68}}
  #stage{{display:flex;align-items:flex-start}}
  #canvas{{flex:1;min-width:0;overflow-x:auto;position:relative}}
  svg{{width:100%;height:auto;display:block}}
  #stage.fit{{height:calc(100vh - 108px)}}
  #stage.fit #canvas{{height:100%;overflow:hidden}}
  #stage.fit svg{{height:100%}}
  .edge{{fill:none;stroke:var(--edge);stroke-width:1.3;opacity:.55}}
  .edge.stub{{opacity:.46;stroke-width:1;stroke-dasharray:3 4}}
  .edge.down{{opacity:.26;stroke-width:1;stroke-dasharray:2 6}}
  .junction{{fill:#4a5a78;opacity:.6}}
  .edge.attack{{stroke:#9d8282;stroke-width:1.4;opacity:.8}}
  .card .bg{{fill:#19202f;stroke:#2f3b52;stroke-width:1}}
  .card.dim .bg{{fill:#141a26;stroke:#26303f}}
  .card.dim .lbl{{fill:#93a2b8}}
  .card{{cursor:pointer}}
  .card:hover .bg{{stroke:#5b8def}}
  .card.sel .bg{{stroke:#6aa9ff;stroke-width:2}}
  .card.sel .lbl{{fill:#fff}}
  .chipT{{fill:#08101c;font-size:10px;font-weight:700;text-anchor:middle;font-family:inherit}}
  .lbl{{fill:#dde6f4;font-size:12px;font-family:inherit}}
  .nid{{fill:#4d5d78;font-size:8.5px;text-anchor:end;font-family:inherit}}
  .idx{{fill:#47566f;font-size:9.5px;letter-spacing:.08em;font-family:inherit;
        font-variant-numeric:tabular-nums}}
  .name{{fill:#ccd8ea;font-size:13px;font-weight:600;font-family:inherit;letter-spacing:.01em}}
  .sub{{fill:#5a6a85;font-size:9.5px;font-family:inherit;letter-spacing:.01em}}
  .gutter{{stroke:#1a2333;stroke-width:1}}
  .le{{display:none}}
  body.en .le{{display:inline}}
  body.en .lz{{display:none}}
  .lbl.en{{font-size:10.5px}}
  body.en .name{{font-size:11.5px;letter-spacing:0}}
  body.en .sub{{font-size:9px}}
  body.en .barlbl{{font-size:12px}}
  .laneline{{stroke:#1e2839;stroke-width:1}}
  .foldbox rect{{fill:#121924;fill-opacity:.55;stroke:#26314a;stroke-width:1;stroke-dasharray:4 5}}
  .foldbox text{{fill:#5d6d89;font-size:9px;font-family:inherit}}
  .laneline.side{{stroke-dasharray:5 6;stroke:#1a2333}}
  .bar .bg{{fill:#1a2334;stroke:#35486b;stroke-width:1.2}}
  .bar.roadmap .bg{{fill:#161d2a;stroke:#2b3a54;stroke-width:1}}
  .bar.roadmap .barlbl{{font-size:12.5px;color:#cfdbef}}
  .barlbl{{fill:#fff;font-size:13px;font-weight:700;font-family:inherit}}
  .barhint{{fill:#78899f;font-size:10.5px;font-family:inherit}}
  #pop{{position:absolute;display:none;z-index:6;max-width:330px;min-width:220px;
        background:#101722;border:1px solid #33425e;border-radius:4px;padding:11px 13px;
        font-size:12px;line-height:1.6;color:#d7e2f2;box-shadow:0 10px 28px rgba(0,0,0,.5)}}
  #pop .ph{{font-size:10px;letter-spacing:.06em;color:#7d8ea6;margin-bottom:6px;padding-right:14px}}
  #pop .pt{{color:#c6d3e6}}
  #pop .px{{position:absolute;top:6px;right:8px;cursor:pointer;color:#5f7090;font-size:11px;line-height:1}}
  #pop .px:hover{{color:#9fb0c8}}
  #side{{width:306px;flex-shrink:0;border-left:1px solid var(--line);background:var(--panel);
         padding:12px 14px;overflow-y:auto;font-size:12px;position:sticky;top:0;max-height:100vh}}
  #side h2{{font-size:10.5px;color:var(--dim);letter-spacing:.08em;margin:11px 0 4px;font-weight:600}}
  #side h2:first-child{{margin-top:0}}
  #side .full{{line-height:1.6;color:#dbe5f4}}
  #side .kv{{color:var(--dim);line-height:1.7}}
  #side .kv b{{color:var(--text)}}
  #side .links div{{padding:3px 0;color:#b8c6de;cursor:pointer;border-bottom:1px dashed #222c40}}
  #side .links div:hover{{color:#6aa9ff}}
  .muted{{color:var(--dim)}}
  @media (max-width:820px){{
    header{{padding:10px 14px 8px}}
    h1{{font-size:15px}}
    #stage{{flex-direction:column}}
    #canvas{{width:100%}}
    #canvas svg{{min-width:900px}}
    #side{{width:auto;border-left:0;border-top:1px solid var(--line);position:static;max-height:none}}
  }}
</style>
</head>
<body>
<header>
  <div class="ttl">
    <div class="brand">AMdebate · 论证图</div>
    <h1>{html.escape(title)}</h1>
    <div class="sub">{subtitle}</div>
  </div>
  <div class="legend">{legend}</div>
  <button class="toggle" id="fit">全图</button>
  <button class="toggle" id="tg">显示：CREI</button>
  <button class="toggle" id="lang">中文</button>
</header>
<div id="stage">
  <div id="canvas">
    <div id="pop"></div>
    <svg id="svg" viewBox="0 0 {int(width)} {int(height)}" preserveAspectRatio="xMidYMin meet">
      <defs>
        <marker id="arw" markerWidth="7" markerHeight="7" refX="6.2" refY="2.5" orient="auto">
          <path d="M0,0 L0,5 L6.5,2.5 z" fill="#6b7c9b"/>
        </marker>
        <marker id="arw-a" markerWidth="7" markerHeight="7" refX="6.2" refY="2.5" orient="auto">
          <path d="M0,0 L0,5 L6.5,2.5 z" fill="#9d8282"/>
        </marker>
      </defs>
      <g id="lanes">{"".join(lane_svg)}</g>
      <g id="folds">{"".join(fold_svg)}</g>
      <g id="edges">{"".join(edge_svg)}</g>
      <g id="cards">{"".join(card_svg)}</g>
      {"".join(bar_svg_list)}
    </svg>
  </div>
  <aside id="side">
    <h2>节点</h2>
    <div id="detail" class="muted">点一个卡片</div>
  </aside>
</div>
<script>
const DATA = {json.dumps(payload, ensure_ascii=False)};
const byId = Object.fromEntries(DATA.nodes.map(n => [n.id, n]));
const detail = document.getElementById("detail");
const CREI = DATA.creiName, ROLE = DATA.roleName, ABBR = DATA.roleAbbr;
const COLORS = {json.dumps({k: CREI[k][2] for k in CREI}, ensure_ascii=False)};

document.getElementById("lang").addEventListener("click", () => {{
  document.body.classList.toggle("en");
  const on = document.body.classList.contains("en");
  document.getElementById("lang").textContent = on ? "EN" : "中文";
  if (mode === "role") document.getElementById("tg").click(), document.getElementById("tg").click();
  if (selId !== null) select(selId);
}});

document.getElementById("fit").addEventListener("click", () => {{
  const stage = document.getElementById("stage");
  stage.classList.toggle("fit");
  document.getElementById("fit").textContent = stage.classList.contains("fit") ? "原大" : "全图";
}});

let mode = "crei";
document.getElementById("tg").addEventListener("click", () => {{
  mode = mode === "crei" ? "role" : "crei";
  document.getElementById("tg").textContent = "显示：" + (mode === "crei" ? "CREI" : "原标签");
  document.querySelectorAll(".card").forEach(g => {{
    const n = byId[+g.dataset.id];
    if (!n) return;
    const chip = g.querySelector(".chipT"), box = g.querySelector(".chip"), acc = g.querySelector(".acc");
    const bar = g.classList.contains("bar");
    const lx = bar ? +g.dataset.lx : 0;
    if (mode === "crei") {{
      chip.textContent = n.is_conclusion ? "C*" : n.crei;
      chip.removeAttribute("style");
      box.setAttribute("fill", COLORS[n.crei]);
      box.setAttribute("x", bar ? lx + 16 : 11);
      box.setAttribute("width", bar ? 18 : 16);
      box.setAttribute("rx", 3);
      chip.setAttribute("x", bar ? lx + 25 : 19);
      acc.setAttribute("fill", COLORS[n.crei]);
    }} else {{
      const zh = n.is_conclusion ? "结论" : (ROLE[n.role] || n.role);
      const en = n.is_conclusion ? "CONC" : (ABBR[n.role] || "OTHR");
      chip.textContent = langEn() ? en : zh;
      chip.style.fontSize = langEn() ? "6.4px" : "9px";
      chip.style.letterSpacing = langEn() ? ".04em" : "0";
      box.setAttribute("fill", "#2b3750");
      box.setAttribute("x", bar ? lx + 13 : 8);
      box.setAttribute("width", bar ? 26 : 22);
      box.setAttribute("rx", 3);
      chip.setAttribute("x", bar ? lx + 26 : 19);
      acc.setAttribute("fill", "#46587a");
    }}
  }});
}});

function esc(s) {{ return String(s ?? "").replace(/[&<>\"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c])); }}
function chip(n) {{ return `<span class="muted">#${{n.id}}</span> ${{esc(langEn() ? n.label_en : n.label)}}`; }}

function langEn() {{ return document.body.classList.contains("en"); }}
let selId = null;
const pop = document.getElementById("pop");
const canvas = document.getElementById("canvas");
function hidePop() {{ pop.style.display = "none"; }}
function showPop(el, n) {{
  pop.innerHTML = `<div class="px" id="popx">✕</div>
    <div class="ph">#${{n.id}} · ${{n.crei}} · ${{esc(ROLE[n.role] || n.role)}}</div>
    <div class="pt">${{esc(n.text)}}</div>`;
  pop.style.display = "block";
  const cr = el.getBoundingClientRect(), br = canvas.getBoundingClientRect();
  const w = pop.offsetWidth, h = pop.offsetHeight;
  let left = cr.right - br.left + canvas.scrollLeft + 14;
  if (left + w > br.width + canvas.scrollLeft - 6) {{
    left = cr.left - br.left + canvas.scrollLeft - w - 14;
  }}
  let top = cr.top - br.top + canvas.scrollTop + cr.height / 2 - h / 2;
  top = Math.max(6, Math.min(top, br.height + canvas.scrollTop - h - 6));
  pop.style.left = Math.max(4, left) + "px";
  pop.style.top = top + "px";
  pop.querySelector("#popx").addEventListener("click", hidePop);
}}

function select(id) {{
  selId = id;
  document.querySelectorAll(".card").forEach(g => g.classList.toggle("sel", +g.dataset.id === id));
  const n = byId[id];
  if (!n) return;
  showPop(document.querySelector(`.card[data-id="${{id}}"]`), n);
  const ins = n.in.map(i => byId[i]).filter(Boolean);
  const outs = n.out.map(i => byId[i]).filter(Boolean);
  const seen = new Set(), stack = [...n.in];
  while (stack.length) {{
    const x = stack.pop();
    if (seen.has(x)) continue;
    seen.add(x);
    for (const y of (byId[x]?.in || [])) if (!seen.has(y)) stack.push(y);
  }}
  const c = {{C:0,R:0,E:0,I:0}};
  for (const x of seen) c[byId[x].crei]++;
  detail.innerHTML = `
    <div class="kv"><b>${{n.crei}} · ${{CREI[n.crei]}}</b> · #${{n.id}}${{n.is_conclusion ? " · 主结论" : ""}}</div>
    <div class="kv">原标签：<b>${{ROLE[n.role] || n.role}}</b>${{n.line ? " · 论点线：" + esc(n.line) : ""}}</div>
    ${{seen.size ? `<div class="kv">上游 ${{seen.size}} 个：C ${{c.C}} · R ${{c.R}} · E ${{c.E}} · I ${{c.I}}</div>` : ""}}
    <h2>概括</h2><div class="full">${{esc(langEn() ? n.label_en : n.label)}}</div>
    <h2>原文</h2><div class="full">${{esc(n.text)}}</div>
    <h2>支持它的（${{ins.length}}）</h2>
    <div class="links">${{ins.map(x => `<div data-go="${{x.id}}">${{chip(x)}}</div>`).join("") || '<span class="muted">无</span>'}}</div>
    <h2>它支持的（${{outs.length}}）</h2>
    <div class="links">${{outs.map(x => `<div data-go="${{x.id}}">${{chip(x)}}</div>`).join("") || '<span class="muted">无</span>'}}</div>
  `;
  detail.querySelectorAll("[data-go]").forEach(el => el.addEventListener("click", () => select(+el.dataset.go)));
}}
document.querySelectorAll(".card").forEach(g => {{
  g.addEventListener("click", e => {{ e.stopPropagation(); select(+g.dataset.id); }});
}});
canvas.addEventListener("click", e => {{
  if (e.target.closest(".card") || e.target.closest("#pop")) return;
  hidePop();
}});
</script>
</body>
</html>
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="docs/cases/oo1-s1-discourse.json")
    ap.add_argument("--labels", default="docs/cases/oo1-s1-labels.json")
    ap.add_argument("--out", default="server/static/cases/oo1-s1-lanes.html")
    ap.add_argument("--max-rows", type=int, default=0,
                    help="同一列超过 N 个就折成多子列（0 = 不折）")
    ap.add_argument("--title", default="OO1 · 反方一辩 · 论证推进图")
    ap.add_argument(
        "--subtitle",
        default="纵向 = 发言顺序，自上而下读到主结论；横向 = 单条论点内部的推理展开（前提在左、结论在右）。"
        "「路线图」条放在它被说出的位置，三条论点线从右侧向上汇入；跨泳道支撑一律走右侧导流条。"
        "卡片统一底色，CREI 四色区分；点卡片右侧浮出原文；右上角 中文/EN 只切标签，原文不译。",
    )
    args = ap.parse_args()

    structure = json.loads(Path(args.result).read_text(encoding="utf-8"))["result"]["structure"]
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

    dataset = {
        "nodes": graph["nodes"],
        "edges": [(e["from"], e["to"], e.get("relation", "support")) for e in graph["edges"]],
        "conclusion_id": conclusion_id,
        "claim_line": claim_line,
        "orig_role": orig_role,
    }
    labels = json.loads(Path(args.labels).read_text(encoding="utf-8"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(dataset, labels, args.title, args.subtitle, args.max_rows),
                   encoding="utf-8")
    print("wrote", out, out.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
