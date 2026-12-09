"""跨辩手交锋抽取：从 8 席的论点里找出「谁回应/攻击了谁的哪一条」。

    python -m tools.clash_extract --room /tmp/opencode/room-current.json \
        --out docs/cases/clashes.json

只抽 claim 层（roles.claims），因为跨席交锋基本落在主张上。
结果落盘，渲染只读文件。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import llm  # noqa: E402

SEAT_ORDER = ["OG1", "OO1", "OG2", "OO2", "CG1", "CO1", "CG2", "CO2"]
SEAT_ZH = {
    "OG1": "首相", "OO1": "反对党领袖", "OG2": "副首相", "OO2": "副领袖",
    "CG1": "政府议员", "CO1": "反对党议员", "CG2": "政府党鞭", "CO2": "反对党党鞭",
}

PROMPT = """你在分析一场英语辩论（8 席，BP 赛制）的**跨辩手交锋**。

下面按发言顺序给出 8 位辩手的主张（claim），每条有 `seat`、`id`、`label`（中文概括）和
`text`（英文原文节选）。

任务：找出**跨席位**的回应关系——后面发言的人，针对前面某位辩手的哪一条主张做了什么。

类型只有四种，必须严格区分：
- "attack"：直接反驳该主张（说它是错的 / 不成立 / 代价更大）；
- "answer"：回应或防御（承认问题但给出解法，或补论据顶住）；
- "concede"：让步（明确接受对方这一点，然后转移战场）；
- "extend"：借用/扩展（把对方的点接过来为自己所用，或延伸到新场景）。

规则：
1. 只输出**原文里确实发生**的关系；不要根据「辩题常识」推测。找不到就不输出。
2. 每条关系必须指出依据：`note` 里用 ≤30 字说明对方凭什么这么回应。
3. 一位辩手可以回应多条；同一对主张最多一条关系。
4. 只连 claim，不要连机制/证据。
5. 最多 40 条，按重要性排序。

主张列表：
{claims}

只输出 JSON：
{{"relations": [
  {{"from_seat": "OG2", "from_id": 3, "to_seat": "OO1", "to_id": 5,
    "type": "attack", "note": "…", "quote": "支持这个判断的英文短句"}}
]}}"""


def collect(room: dict) -> tuple[list[dict], dict]:
    items, seats = [], {}
    for p in room["plan"]:
        seat = p["seat"]
        st = p.get("structure") or {}
        roles = st.get("roles") or {}
        graph = st.get("step10_argumentative_graph") or {}
        by_id = {n["id"]: n for n in graph.get("nodes") or []}
        seats[seat] = {"role": SEAT_ZH.get(seat, seat), "side": p.get("side"),
                       "speech_type": p.get("speech_type")}
        for c in roles.get("claims") or []:
            nid = c.get("id")
            node = by_id.get(nid) or {}
            items.append({
                "seat": seat,
                "id": nid,
                "label": (node.get("text") or "")[:0] or c.get("text", "")[:0] or "",
                "text": (node.get("text") or c.get("text") or "")[:420],
                "line": c.get("claim_line") or "",
            })
    return items, seats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--room", default="/tmp/opencode/room-current.json")
    ap.add_argument("--labels-dir", default="docs/cases/seats")
    ap.add_argument("--out", default="docs/cases/clashes.json")
    args = ap.parse_args()

    room = json.loads(Path(args.room).read_text(encoding="utf-8"))
    items, seats = collect(room)

    # 用已生成的中文概括当 label，省 token
    lab_dir = Path(args.labels_dir)
    out_items = []
    for it in items:
        lf = lab_dir / f"labels-{it['seat']}.json"
        label = ""
        if lf.exists():
            lab = json.loads(lf.read_text(encoding="utf-8"))["nodes"]
            label = (lab.get(str(it["id"])) or {}).get("label", "")
        out_items.append({
            "seat": it["seat"], "id": it["id"],
            "label": label or it["text"][:24],
            "text": it["text"][:300],
            "line": it["line"],
        })

    raw = llm.chat(
        PROMPT.format(claims=json.dumps(out_items, ensure_ascii=False, indent=1)),
        json_mode=True,
        temperature=0.1,
        max_tokens=7000,
        timeout=300,
    )
    parsed = json.loads(raw)
    rels = parsed.get("relations") or []

    valid = {(it["seat"], it["id"]) for it in out_items}
    clean = []
    for r in rels:
        key_f = (r.get("from_seat"), r.get("from_id"))
        key_t = (r.get("to_seat"), r.get("to_id"))
        if key_f not in valid or key_t not in valid or key_f == key_t:
            continue
        if key_f[0] == key_t[0]:
            continue
        clean.append({
            "from_seat": key_f[0], "from_id": key_f[1],
            "to_seat": key_t[0], "to_id": key_t[1],
            "type": r.get("type") if r.get("type") in {"attack", "answer", "concede", "extend"} else "attack",
            "note": (r.get("note") or "")[:60],
            "quote": (r.get("quote") or "")[:200],
        })

    order = {s: i for i, s in enumerate(SEAT_ORDER)}
    clean.sort(key=lambda r: (order.get(r["from_seat"], 9), order.get(r["to_seat"], 9)))

    Path(args.out).write_text(json.dumps({
        "motion": room.get("motion"),
        "seats": seats,
        "claims": out_items,
        "relations": clean,
        "dropped": len(rels) - len(clean),
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"wrote {args.out} | relations {len(clean)} (dropped {len(rels) - len(clean)})")
    for r in clean:
        print(f'  {r["from_seat"]}#{r["from_id"]} -> {r["to_seat"]}#{r["to_id"]} [{r["type"]}] {r["note"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
