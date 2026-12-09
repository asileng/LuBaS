"""生成 docs/results/index.html（八席总览页）。

    python -m pipeline.am12.landing \
        --json /tmp/OG1.json ... --json /tmp/CO2.json \
        --interactions /tmp/interactions.json \
        --out results/index.html
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .format import Format, load_format


def _role_count(result: dict) -> int:
    roles = (result.get("structure") or {}).get("roles") or {}
    return 1 + sum(len(roles.get(key, []) or []) for key in ("claims", "mechanisms", "impacts"))


def render(
    analyses: list[dict],
    interactions: dict,
    format: Format | str | dict | None = None,
) -> str:
    fmt = load_format(format)
    bench_of = {seat.role: seat.bench for seat in fmt.seats}
    label_of = {seat.role: seat.label for seat in fmt.seats}
    by_speaker = {item["speaker"]: item for item in analyses}
    order = interactions.get("meta", {}).get("speaker_order") or list(fmt.order)
    counts = {"clash": 0, "rebuttal": 0, "extension": 0, "cross_extension": 0}
    for relation in interactions.get("relations", []):
        counts[relation["type"]] = counts.get(relation["type"], 0) + 1
    nodes = sum(_role_count(item) for item in analyses)
    degraded = [role for role in order if by_speaker.get(role, {}).get("degraded")]
    motion = next(iter(by_speaker.values())).get("motion", "") if by_speaker else ""

    seat_rows = []
    for index, role in enumerate(order):
        item = by_speaker.get(role)
        if not item:
            continue
        state = (
            "<span style='color:#fbbf24'>degraded</span>"
            if item.get("degraded")
            else "<span style='color:#34d399'>正常</span>"
        )
        seat_rows.append(
            f"<tr><td>{index + 1}</td><td><b>{role}</b></td><td>{label_of.get(role, '')}</td>"
            f"<td>{item.get('speech_type', '')}</td><td>{bench_of.get(role, '')}</td>"
            f"<td>{item.get('side', '')}</td><td>{_role_count(item)}</td><td>{state}</td></tr>"
        )

    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>am12 · ABP 2023 标注总览</title>
<style>
body{{margin:0;background:#1a1a2e;color:#eee;font:15px/1.65 Arial,"Noto Sans SC",sans-serif}}
main{{max-width:1000px;margin:0 auto;padding:40px 24px 80px}}
h1{{color:#e94560;font-size:26px;margin:0 0 6px}} h2{{font-size:16px;margin:34px 0 10px;color:#e94560}}
.muted{{color:#8fa3c8;font-size:13px}}
.cards{{display:flex;flex-wrap:wrap;gap:10px;margin:20px 0}}
.card{{background:#16213e;border:1px solid #26395f;border-radius:9px;padding:10px 14px;min-width:110px}}
.card b{{display:block;font-size:22px}} .card span{{color:#8fa3c8;font-size:12px}}
a.link{{display:block;background:#16213e;border:1px solid #26395f;border-radius:10px;padding:14px 18px;margin:10px 0;color:#eee;text-decoration:none}}
a.link:hover{{border-color:#e94560;background:#1b2b4f}}
a.link b{{color:#e94560;font-size:16px}} a.link span{{display:block;color:#8fa3c8;font-size:12.5px;margin-top:3px}}
table{{width:100%;border-collapse:collapse;background:#16213e;border:1px solid #26395f;border-radius:9px;overflow:hidden;font-size:13px}}
th,td{{text-align:left;padding:7px 10px;border-bottom:1px solid #22304d}} th{{color:#8fa3c8;font-size:11px;background:#0f1b36}}
.dot{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}}
</style></head><body><main>
<h1>am12 · ABP 2023 标注总览</h1>
<div class="muted">{motion}</div>
<div class="muted">素材：report-writing/experiments/transcription-result.txt（Whisper base，真实转写）· temperature=0</div>

<div class="cards">
  <div class="card"><b>{len(order)}</b><span>席位</span></div>
  <div class="card"><b>{nodes}</b><span>角色节点</span></div>
  <div class="card"><b>{len(interactions.get('relations', []))}</b><span>跨辩手关系</span></div>
  <div class="card"><b>{counts['clash']}</b><span>clash</span></div>
  <div class="card"><b>{counts['rebuttal']}</b><span>rebuttal</span></div>
  <div class="card"><b>{counts['extension']}</b><span>extension</span></div>
  <div class="card"><b>{counts['cross_extension']}</b><span>cross-extension</span></div>
</div>

<h2>看什么</h2>
<a class="link" href="quadrants.html"><b>四象限交锋图 →</b><span>8 个席位、28 条席位对关系；实线 = 明确指向对方观点，虚线 = 隐含回应；点线展开组件级理由。</span></a>
<a class="link" href="speakers.html"><b>八席单席论证图 →</b><span>每席的 position / claim / mechanism / impact、claim_line、stakeholder、隐性前提。</span></a>
<a class="link" href="interactions.json"><b>关系原始数据 →</b><span>B6 的完整 JSON：类型、明确/隐含、bench、理由。</span></a>

<h2>关系类型</h2>
<table><tr><th>类型</th><th>方向</th><th>规则</th></tr>
<tr><td><span class="dot" style="background:#f1c40f"></span>clash</td><td>后 → 前</td><td>不同 side，对同一命题给出相反判断</td></tr>
<tr><td><span class="dot" style="background:#e74c3c"></span>rebuttal</td><td>后 → 前</td><td>不同 side，后者直接否认前者的 claim / mechanism</td></tr>
<tr><td><span class="dot" style="background:#3498db"></span>extension</td><td>后 → 前</td><td>同 side、同 bench，后者补强同一论证线</td></tr>
<tr><td><span class="dot" style="background:#22d3ee"></span>cross-extension</td><td>后 → 前</td><td>同 side，closing（CG/CO）→ opening（OG/OO）</td></tr>
</table>

<h2>席位与发言顺序</h2>
<table><tr><th>序</th><th>席位</th><th>角色</th><th>轮次</th><th>bench</th><th>side</th><th>节点</th><th>状态</th></tr>
{''.join(seat_rows)}
</table>
<div class="muted" style="margin-top:14px">degraded = 有步骤失败或模型结果被拒绝后回退，不是分数。本次：{', '.join(degraded) if degraded else '无'}。</div>
</main></body></html>"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成八席总览页")
    parser.add_argument("--json", action="append", required=True)
    parser.add_argument("--interactions", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--format", default="bp8", help="bp8 / bp4 / 自定义 format JSON 路径")
    args = parser.parse_args(argv)

    analyses = [json.loads(Path(path).read_text(encoding="utf-8")) for path in args.json]
    interactions = json.loads(Path(args.interactions).read_text(encoding="utf-8"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(analyses, interactions, args.format), encoding="utf-8")
    print(f"已写入 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
