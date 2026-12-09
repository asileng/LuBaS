"""B7：八席四象限交锋图（席位级聚合 + 组件级下钻）。

默认视图只画 8 个席位、28 条席位对关系，先回答“谁对谁做了什么”。
点一条席位对边，右侧才展开组件级理由。

    python -m pipeline.am12.quadrants \
        --json /tmp/OG1_final.json ... --json /tmp/CO2_final.json \
        --interactions /tmp/interactions.json \
        --out docs/results/quadrants.html
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .format import BP8, Format, load_format

SPEAKERS = [
    ("OG1", "Prime Minister", "og", "gov"),
    ("OG2", "Deputy Prime Minister", "og", "gov"),
    ("OO1", "Leader of Opposition", "oo", "opp"),
    ("OO2", "Deputy Leader of Opposition", "oo", "opp"),
    ("CG1", "Government Member", "cg", "gov"),
    ("CG2", "Government Whip", "cg", "gov"),
    ("CO1", "Opposition Member", "co", "opp"),
    ("CO2", "Opposition Whip", "co", "opp"),
]


def _speaker(result: dict, role: str, label: str, bench: str, side: str) -> dict:
    structure = result.get("structure", {})
    roles = structure.get("roles", {}) or {}
    graph = structure.get("step10_argumentative_graph", {}) or {}
    texts = {int(node["id"]): node.get("text", "") for node in graph.get("nodes", [])}

    nodes: list[dict] = []
    position = roles.get("position")
    if isinstance(position, dict) and position.get("id") is not None:
        node_id = int(position["id"])
        nodes.append(
            {
                "id": f"{role}:{node_id}",
                "role": "position",
                "text": texts.get(node_id, position.get("text", "")),
                "claim_line": "",
                "stakeholder": "",
            }
        )
    for key, kind in (("claims", "claim"), ("mechanisms", "mechanism"), ("impacts", "impact")):
        for item in roles.get(key, []) or []:
            node_id = int(item["id"])
            nodes.append(
                {
                    "id": f"{role}:{node_id}",
                    "role": kind,
                    "text": texts.get(node_id, item.get("text", "")),
                    "claim_line": item.get("claim_line", ""),
                    "stakeholder": item.get("stakeholder", ""),
                }
            )

    return {
        "role": role,
        "label": label,
        "bench": bench,
        "side": side,
        "speech_type": result.get("speech_type", ""),
        "degraded": bool(result.get("degraded")),
        "nodes": nodes,
    }


PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:Arial,"Noto Sans SC",sans-serif;background:#1a1a2e;color:#eee;height:100vh;overflow:hidden}
#top{display:flex;align-items:center;gap:7px;background:#16213e;border-bottom:2px solid #333;padding:0 14px;height:44px}
#top h1{color:#e94560;font-size:14px;white-space:nowrap;margin-right:6px}
.btn{padding:5px 10px;cursor:pointer;font-size:11.5px;color:#aaa;border:1px solid transparent;background:none;border-radius:4px;white-space:nowrap;text-decoration:none}
.btn:hover{color:#eee;background:#0f3460}
.btn.active{color:#fff;background:#0f3460;border-color:#e94560}
#timeline{display:flex;align-items:center;gap:5px;height:30px;background:#14182b;border-bottom:1px solid #26395f;padding:0 14px;overflow-x:auto;font-size:11px;white-space:nowrap}
#timeline .step{display:inline-flex;align-items:center;gap:4px;color:#b9c7e2}
#timeline .num{display:inline-flex;width:16px;height:16px;border-radius:50%;align-items:center;justify-content:center;background:#0f3460;font-size:9px;font-weight:bold}
#timeline .arrow{color:#3b4b6b;margin:0 1px}
#wrap{display:flex;height:calc(100vh - 74px)}
#stage{flex:1;position:relative;overflow:hidden;background:radial-gradient(circle at 30% 20%,#1f2947,#14182b 70%)}
#svg{position:absolute;inset:0;width:100%;height:100%;cursor:grab}
#svg.dragging{cursor:grabbing}
#side{width:340px;background:#16213e;border-left:1px solid #333;padding:11px;overflow-y:auto;font-size:11.5px;flex-shrink:0}
#side h2{color:#e94560;font-size:11px;letter-spacing:.08em;margin:13px 0 5px}
#side h2:first-child{margin-top:0}
.legend{display:flex;align-items:center;margin:4px 0;color:#b9c7e2;font-size:11px}
.legend .ln{width:24px;height:3px;margin-right:7px;flex-shrink:0}
#detail{background:#0f1b36;border:1px solid #26395f;border-radius:5px;padding:8px;line-height:1.45;min-height:56px;color:#cfd9ee;transition:border-color .15s,box-shadow .15s}
#detail.active{border-color:#e94560;box-shadow:0 0 0 1px #e94560 inset}
#pairs div.row{margin:3px 0;padding:5px 6px;background:#0f1b36;border-radius:4px;cursor:pointer;line-height:1.35}
#pairs div.row:hover{background:#17305a}
#pairs .hi{color:#fff;font-weight:bold}
.chip{display:inline-block;padding:0 5px;border-radius:8px;font-size:9.5px;background:#0f3460;color:#cfd9ee;margin-right:4px}
.tooltip{position:fixed;background:#0f3460;border:1px solid #e94560;padding:8px 10px;border-radius:5px;font-size:11.5px;max-width:380px;display:none;pointer-events:none;z-index:200;line-height:1.45;box-shadow:0 8px 24px rgba(0,0,0,.45)}
.muted{color:#6d7fa3}.warn{color:#fbbf24}
.seat-role{font-size:15px;font-weight:bold}
.seat-name{font-size:9px;fill:#cfd9ee}
.seat-sub{font-size:8.5px;fill:#8fa3c8}
.seat-count{font-size:8.5px;font-weight:bold}
.q-title{font-size:13px;font-weight:bold;opacity:.65}
.rel-row{display:flex;align-items:center;margin:3px 0;font-size:10.5px}
.rel-row .bar{height:7px;border-radius:2px;margin-right:3px}
</style></head><body>
<div id="top">
  <h1>am12 · 四象限交锋</h1>
  <a class="btn" href="index.html">总览</a>
  <a class="btn" href="speakers.html">单席图</a>
  <button class="btn active" data-f="all" onclick="setFilter('all')">全部</button>
  <button class="btn" data-f="clash" onclick="setFilter('clash')">Clash</button>
  <button class="btn" data-f="rebuttal" onclick="setFilter('rebuttal')">Rebuttal</button>
  <button class="btn" data-f="extension" onclick="setFilter('extension')">Extension</button>
  <button class="btn" data-f="cross_extension" onclick="setFilter('cross_extension')">Cross-extension</button>
  <span style="flex:1"></span>
  <button class="btn active" id="btn-counts" onclick="toggleCounts()">显示数量</button>
  <button class="btn" onclick="clearFocus()">清除聚焦</button>
</div>
<div id="timeline"></div>
<div id="wrap">
  <div id="stage">
    <svg id="svg"><g id="viewport"></g></svg>
    <div class="tooltip" id="tip"></div>
  </div>
  <div id="side">
    <h2>谁对谁做了什么</h2>
    <div id="summary" class="muted"></div>
    <h2>点开的细节</h2>
    <div id="detail"><span class="muted">点连线或下方席位对，展开组件级理由</span></div>
    <h2>席位对（按总关系数）</h2>
    <div id="pairs"></div>
    <h2>图例</h2>
    <div id="legend"></div>
    <h2>说明</h2>
    <div class="muted" style="line-height:1.5">
      默认只显示席位级聚合：每条线 = 一对席位。<br>
      方向一律 <b>后发言者 → 先发言者</b>。<br>
      点线后，右侧才展开“哪个节点反驳了哪个节点”。
    </div>
  </div>
</div>
<script>
const DATA = __DATA__;
const RELS = DATA.relations;
const SPEAKERS = DATA.speakers;
const COLORS = {clash:"#f1c40f", rebuttal:"#e74c3c", extension:"#3498db", cross_extension:"#22d3ee"};
const FMT = DATA.format || {name:"custom", bench_order:[...new Set(SPEAKERS.map(s=>s.bench))], order:SPEAKERS.map(s=>s.role)};
const ORDER = (DATA.meta && DATA.meta.speaker_order) || FMT.order || SPEAKERS.map(s=>s.role);
const CARD = {w:214,h:92};
const BENCH_FULL = {og:"OG · Opening Government",oo:"OO · Opening Opposition",cg:"CG · Closing Government",co:"CO · Closing Opposition"};
const BENCH_PALETTE = ["#2ecc71","#e67e22","#9b59b6","#e74c3c","#38bdf8","#f472b6","#fbbf24","#22d3ee"];
const BENCH_COLOR = {}, BENCH_TEXT = {};
FMT.bench_order.forEach((b,i)=>{BENCH_COLOR[b]=BENCH_PALETTE[i%BENCH_PALETTE.length];BENCH_TEXT[b]=BENCH_FULL[b]||b.toUpperCase();});

function buildLayout(){
  const benchSeats={};
  for(const sp of SPEAKERS)(benchSeats[sp.bench]=benchSeats[sp.bench]||[]).push(sp);
  const benches=FMT.bench_order.filter(b=>benchSeats[b]);
  const cols=benches.length<=2?Math.max(1,benches.length):2;
  const rows=Math.ceil(benches.length/cols);
  const margin=20, pad=24, headerH=44, seatGap=18, benchGap=18, rowGap=40, perRow=2;
  const maxSeats=Math.max(1,...benches.map(b=>benchSeats[b].length));
  const seatRows=Math.ceil(maxSeats/perRow);
  const benchW=pad*2 + Math.min(perRow,maxSeats)*CARD.w + (Math.min(perRow,maxSeats)-1)*seatGap;
  const benchH=headerH + pad + seatRows*(CARD.h+seatGap) + 10;
  const W=margin*2 + cols*benchW + (cols-1)*benchGap;
  const H=margin*2 + rows*benchH + (rows-1)*rowGap;
  const quad={}, pos={};
  benches.forEach((b,idx)=>{
    const c=idx%cols, r=Math.floor(idx/cols);
    const bx=margin+c*(benchW+benchGap);
    const by=margin+r*(benchH+rowGap);
    quad[b]={x:bx,y:by,w:benchW,h:benchH};
    benchSeats[b].forEach((sp,i)=>{
      const rr=Math.floor(i/perRow), cc=i%perRow;
      pos[sp.role]={x:bx+pad+cc*(CARD.w+seatGap), y:by+headerH+rr*(CARD.h+seatGap)};
    });
  });
  return {W,H,quad,pos};
}
let filter="all", focus=null, selectedPair=null, showCounts=true;
let scale=1,tx=0,ty=0;
const svg=document.getElementById("svg"), vp=document.getElementById("viewport"), tip=document.getElementById("tip");

function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));}
function short(t,n){t=String(t||"");return t.length>n?t.slice(0,n-1)+"…":t;}

// ---- 聚合 ----
const PAIRS = {};
for(const r of RELS){
  const key=r.from_speaker+"|"+r.to_speaker;
  if(!PAIRS[key])PAIRS[key]={from:r.from_speaker,to:r.to_speaker,counts:{},explicitCounts:{},total:0,explicit:0,implicit:0,items:[]};
  const p=PAIRS[key];
  p.counts[r.type]=(p.counts[r.type]||0)+1;
  if(r.explicit){p.explicit++;p.explicitCounts[r.type]=(p.explicitCounts[r.type]||0)+1;}
  else p.implicit++;
  p.total++;
  p.items.push(r);
}
const PAIR_LIST=Object.values(PAIRS);
function dominant(p){let best=null,n=-1;for(const [k,v] of Object.entries(p.counts)){if(v>n){best=k;n=v;}}return best;}
function pairCount(p){return filter==="all"?p.total:(p.counts[filter]||0);}
function pairExplicit(p){return filter==="all"?p.explicit:(p.explicitCounts[filter]||0);}

// ---- 绘制 ----
function render(){
  const L=buildLayout(), POS=L.pos, QUAD=L.quad;
  vp.innerHTML="";
  const defs=document.createElementNS("http://www.w3.org/2000/svg","defs");
  for(const [k,c] of Object.entries(COLORS)){
    defs.innerHTML+=`<marker id="a-${k}" markerWidth="9" markerHeight="9" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L8,3 z" fill="${c}"/></marker>`;
  }
  vp.appendChild(defs);

  for(const q of Object.keys(QUAD)){
    const r=QUAD[q];
    const rect=document.createElementNS("http://www.w3.org/2000/svg","rect");
    rect.setAttribute("x",r.x);rect.setAttribute("y",r.y);rect.setAttribute("width",r.w);rect.setAttribute("height",r.h);
    rect.setAttribute("rx",12);rect.setAttribute("fill","rgba(255,255,255,.018)");
    rect.setAttribute("stroke",BENCH_COLOR[q]+"55");rect.setAttribute("stroke-width","1.5");
    vp.appendChild(rect);
    const t=document.createElementNS("http://www.w3.org/2000/svg","text");
    t.setAttribute("x",r.x+14);t.setAttribute("y",r.y+22);t.setAttribute("class","q-title");t.setAttribute("fill",BENCH_COLOR[q]);
    const benchRank=FMT.bench_order.indexOf(q)+1;
    t.textContent=`${benchRank} · ${BENCH_TEXT[q]}`;vp.appendChild(t);
  }

  // edges first (under cards)
  for(const p of PAIR_LIST){
    const count=pairCount(p); if(!count)continue;
    if(focus&&p.from!==focus&&p.to!==focus)continue;
    const a=POS[p.from], b=POS[p.to];
    if(!a||!b)continue;
    const type=filter==="all"?dominant(p):filter;
    const color=COLORS[type]||"#8fa3c8";
    const x1=a.x+CARD.w/2, y1=a.y+CARD.h/2, x2=b.x+CARD.w/2, y2=b.y+CARD.h/2;
    const dx=x2-x1, dy=y2-y1, len=Math.hypot(dx,dy)||1;
    const sx=x1+dx/len*74, sy=y1+dy/len*46;
    const ex=x2-dx/len*78, ey=y2-dy/len*48;
    const mx=(sx+ex)/2, my=(sy+ey)/2;
    const off=(((p.from.charCodeAt(1)+p.to.charCodeAt(1))%5)-2)*16;
    const cx=mx+(-dy/len)*off, cy=my+(dx/len)*off;
    const path=document.createElementNS("http://www.w3.org/2000/svg","path");
    path.setAttribute("d",`M${sx},${sy} Q${cx},${cy} ${ex},${ey}`);
    path.setAttribute("fill","none");path.setAttribute("stroke",color);
    path.setAttribute("stroke-width",Math.min(5,1.4+Math.log2(count+1)*1.1));
    path.setAttribute("opacity",focus?".95":".55");
    if(pairExplicit(p)===0)path.setAttribute("stroke-dasharray","6 4");
    path.setAttribute("marker-end",`url(#a-${type})`);
    path.style.cursor="pointer";
    path.addEventListener("mouseenter",ev=>{
      path.setAttribute("opacity","1");path.setAttribute("stroke-width",Math.min(6,2+Math.log2(count+1)*1.2));
      tip.innerHTML=`<b>${esc(p.from)} → ${esc(p.to)}</b><br>${breakdown(p)}<br><span class="muted">明确 ${p.explicit} · 隐含 ${p.implicit} · 点开看组件级理由</span>`;
      tip.style.display="block";moveTip(ev);
    });
    path.addEventListener("mousemove",moveTip);
    path.addEventListener("mouseleave",()=>{path.setAttribute("opacity",focus?".95":".55");path.setAttribute("stroke-width",Math.min(5,1.4+Math.log2(count+1)*1.1));tip.style.display="none";});
    path.addEventListener("click",ev=>{ev.stopPropagation();showPair(p);});
    vp.appendChild(path);
    // 透明加宽命中区：细线也能点中
    const hit=path.cloneNode(false);
    hit.setAttribute("stroke","transparent");hit.setAttribute("stroke-width","18");
    hit.removeAttribute("marker-end");hit.style.pointerEvents="stroke";
    hit.addEventListener("mouseenter",ev=>{tip.innerHTML=`<b>${esc(p.from)} → ${esc(p.to)}</b><br>${breakdown(p)}<br><span class="muted">明确 ${p.explicit} · 隐含 ${p.implicit} · 点开看组件级理由</span>`;tip.style.display="block";moveTip(ev);});
    hit.addEventListener("mousemove",moveTip);
    hit.addEventListener("mouseleave",()=>tip.style.display="none");
    hit.addEventListener("click",ev=>{ev.stopPropagation();showPair(p);});
    vp.appendChild(hit);
    if(showCounts){
      const qx=(sx+2*cx+ex)/4, qy=(sy+2*cy+ey)/4;
      const t=document.createElementNS("http://www.w3.org/2000/svg","text");
      t.setAttribute("x",qx);t.setAttribute("y",qy-5);t.setAttribute("text-anchor","middle");
      t.setAttribute("fill",color);t.setAttribute("font-size","10.5");t.setAttribute("font-weight","bold");t.textContent=count;
      vp.appendChild(t);
    }
  }

  // seat cards
  for(const sp of SPEAKERS){
    const p=POS[sp.role], g=document.createElementNS("http://www.w3.org/2000/svg","g");
    g.style.cursor="pointer";
    g.addEventListener("click",ev=>{ev.stopPropagation();focus=(focus===sp.role?null:sp.role);render();showSpeaker(sp);});
    g.addEventListener("mouseenter",ev=>{
      tip.innerHTML=`<b>${esc(sp.role)} · ${esc(sp.label)}</b><br>${esc(sp.speech_type)} · ${esc(sp.side)} · ${sp.nodes.length} 节点${sp.degraded?' · <span class="warn">degraded</span>':''}`;
      tip.style.display="block";moveTip(ev);
    });
    g.addEventListener("mousemove",moveTip);
    g.addEventListener("mouseleave",()=>tip.style.display="none");
    const rect=document.createElementNS("http://www.w3.org/2000/svg","rect");
    rect.setAttribute("x",p.x);rect.setAttribute("y",p.y);rect.setAttribute("width",CARD.w);rect.setAttribute("height",CARD.h);
    rect.setAttribute("rx",9);rect.setAttribute("fill",focus===sp.role?"#17305a":"#0f1b36");
    rect.setAttribute("stroke",focus===sp.role?"#e94560":BENCH_COLOR[sp.bench]);rect.setAttribute("stroke-width",focus===sp.role?"2.4":"1.4");
    g.appendChild(rect);
    const role=document.createElementNS("http://www.w3.org/2000/svg","text");
    role.setAttribute("x",p.x+12);role.setAttribute("y",p.y+24);role.setAttribute("class","seat-role");role.setAttribute("fill",BENCH_COLOR[sp.bench]);
    role.textContent=sp.role;g.appendChild(role);
    const seq=ORDER.indexOf(sp.role)+1;
    const badge=document.createElementNS("http://www.w3.org/2000/svg","circle");
    badge.setAttribute("cx",p.x+CARD.w-16);badge.setAttribute("cy",p.y+15);badge.setAttribute("r","9");
    badge.setAttribute("fill","#0f3460");badge.setAttribute("stroke",BENCH_COLOR[sp.bench]);badge.setAttribute("stroke-width","1.2");
    g.appendChild(badge);
    const seqText=document.createElementNS("http://www.w3.org/2000/svg","text");
    seqText.setAttribute("x",p.x+CARD.w-16);seqText.setAttribute("y",p.y+18);seqText.setAttribute("text-anchor","middle");
    seqText.setAttribute("font-size","9.5");seqText.setAttribute("font-weight","bold");seqText.setAttribute("fill","#fff");
    seqText.textContent=seq;g.appendChild(seqText);
    const name=document.createElementNS("http://www.w3.org/2000/svg","text");
    name.setAttribute("x",p.x+70);name.setAttribute("y",p.y+22);name.setAttribute("class","seat-name");name.textContent=short(sp.label,24);g.appendChild(name);
    const sub=document.createElementNS("http://www.w3.org/2000/svg","text");
    sub.setAttribute("x",p.x+12);sub.setAttribute("y",p.y+40);sub.setAttribute("class","seat-sub");
    sub.textContent=`${sp.speech_type} · ${sp.nodes.length} 节点${sp.degraded?" · degraded":""}`;g.appendChild(sub);
    // outgoing counts as colored dots+bars
    const outgoing=PAIR_LIST.filter(x=>x.from===sp.role);
    const incoming=PAIR_LIST.filter(x=>x.to===sp.role);
    const outTotal=outgoing.reduce((s,x)=>s+x.total,0), inTotal=incoming.reduce((s,x)=>s+x.total,0);
    const counts=document.createElementNS("http://www.w3.org/2000/svg","text");
    counts.setAttribute("x",p.x+12);counts.setAttribute("y",p.y+56);counts.setAttribute("class","seat-count");counts.setAttribute("fill","#8fa3c8");
    counts.textContent=`出 ${outTotal} · 入 ${inTotal}`;g.appendChild(counts);
    let cx=p.x+12;
    for(const [k,c] of Object.entries(COLORS)){
      const n=outgoing.reduce((s,x)=>s+(x.counts[k]||0),0);
      if(!n)continue;
      const d=document.createElementNS("http://www.w3.org/2000/svg","circle");
      d.setAttribute("cx",cx);d.setAttribute("cy",p.y+68);d.setAttribute("r","4");d.setAttribute("fill",c);g.appendChild(d);
      const tx=document.createElementNS("http://www.w3.org/2000/svg","text");
      tx.setAttribute("x",cx+7);tx.setAttribute("y",p.y+71);tx.setAttribute("class","seat-count");tx.setAttribute("fill","#b9c7e2");
      tx.textContent=n;g.appendChild(tx);cx+=26;
    }
    vp.appendChild(g);
  }

  vp.setAttribute("transform",`translate(${tx},${ty}) scale(${scale})`);
  renderTimeline();
  renderSide();
}
function renderTimeline(){
  const el=document.getElementById("timeline");
  el.innerHTML=ORDER.map((role,i)=>{
    const bench=(SPEAKERS.find(s=>s.role===role)||{}).bench||"og";
    return `<span class="step"><span class="num" style="border:1px solid ${BENCH_COLOR[bench]}">${i+1}</span><span style="color:${BENCH_COLOR[bench]};font-weight:bold">${role}</span></span>`;
  }).join('<span class="arrow">→</span>');
}
function breakdown(p){
  return Object.entries(p.counts).sort((a,b)=>b[1]-a[1]).map(([k,v])=>`<span style="color:${COLORS[k]}">${k} ${v}</span>`).join(" · ");
}
function explicitLabel(r){return r.explicit?'<span class="chip" style="color:#34d399">明确</span>':'<span class="chip">隐含</span>';}
function renderSide(){
  const totals={};for(const r of RELS)totals[r.type]=(totals[r.type]||0)+1;
  document.getElementById("summary").innerHTML=
    `共 <b>${RELS.length}</b> 条组件级关系，聚合为 <b>${PAIR_LIST.length}</b> 条席位对关系。<br>`+
    Object.entries(totals).map(([k,v])=>`<span class="chip" style="color:${COLORS[k]}">${k} ${v}</span>`).join("");
  const list=[...PAIR_LIST].sort((a,b)=>b.total-a.total);
  document.getElementById("pairs").innerHTML=list.map((p,i)=>{
    const bars=Object.entries(p.counts).sort((a,b)=>b[1]-a[1]).map(([k,v])=>
      `<span class="rel-row"><span class="bar" style="width:${Math.min(36,v*3)}px;background:${COLORS[k]}"></span><span style="color:${COLORS[k]}">${v}</span></span>`).join("");
    return `<div class="row" onclick="showPairByKey('${p.from}|${p.to}')"><span class="hi">${p.from} → ${p.to}</span> <span class="muted">(${p.total})</span><br>${bars}<div class="muted">明确 ${p.explicit} · 隐含 ${p.implicit}</div></div>`;
  }).join("");
  document.getElementById("legend").innerHTML=
    Object.entries(COLORS).map(([k,c])=>`<div class="legend"><span class="ln" style="background:${c}"></span>${k}</div>`).join("")+
    `<div class="legend"><span class="ln" style="background:#8fa3c8"></span>实线 = 至少一条明确指向对方观点</div>`+
    `<div class="legend"><span class="ln" style="background:repeating-linear-gradient(90deg,#8fa3c8 0,#8fa3c8 4px,transparent 4px,transparent 7px)"></span>虚线 = 都是隐含回应</div>`+
    `<div class="legend"><span class="ln" style="background:#8fa3c8"></span>数字 = 该席位对的关系条数</div>`;
}
function showPair(p){
  selectedPair=p;
  const items=[...p.items].sort((a,b)=>(a.type===b.type?0:a.type.localeCompare(b.type)));
  const rows=items.map(r=>{
    const fromNode=nodeById(r.from), toNode=nodeById(r.to);
    return `<div style="border-top:1px solid #22304d;padding:6px 0">`+
      `<span class="chip" style="color:${COLORS[r.type]}">${r.type}</span>${explicitLabel(r)}${r.inferred?'<span class="chip">case-level 推断</span>':""}`+
      `<div style="margin-top:3px"><b>${esc(r.from)}</b> <span class="muted">${esc(short(fromNode?fromNode.text:"",80))}</span></div>`+
      `<div class="muted">↓</div>`+
      `<div><b>${esc(r.to)}</b> <span class="muted">${esc(short(toNode?toNode.text:"",80))}</span></div>`+
      `<div style="margin-top:3px;line-height:1.45">${esc(r.desc)}</div>`+
      `</div>`;
  }).join("");
  const detail=document.getElementById("detail");
  detail.classList.add("active");
  document.getElementById("side").scrollTop=0;
  detail.innerHTML=
    `<div><b>${esc(p.from)} → ${esc(p.to)}</b> <span class="muted">（${p.total} 条）</span></div>`+
    `<div style="margin:4px 0">${breakdown(p)}</div>`+
    `<div style="max-height:46vh;overflow:auto">${rows}</div>`;
}
function showPairByKey(key){const p=PAIRS[key];if(p)showPair(p);}
const NODE_MAP={};
for(const sp of SPEAKERS)for(const n of sp.nodes)NODE_MAP[n.id]=n;
function nodeById(id){return NODE_MAP[id];}
function showSpeaker(sp){
  const out=PAIR_LIST.filter(p=>p.from===sp.role).sort((a,b)=>b.total-a.total);
  const inn=PAIR_LIST.filter(p=>p.to===sp.role).sort((a,b)=>b.total-a.total);
  const row=p=>`<div class="row" onclick="showPairByKey('${p.from}|${p.to}')"><span class="hi">${p.from} → ${p.to}</span> <span class="muted">${p.total}</span> ${breakdown(p)}</div>`;
  const detail=document.getElementById("detail");
  detail.classList.add("active");
  document.getElementById("side").scrollTop=0;
  detail.innerHTML=
    `<div><b>${esc(sp.role)} · ${esc(sp.label)}</b></div>`+
    `<div class="muted" style="margin:3px 0">${esc(sp.speech_type)} · ${esc(sp.side)} · ${sp.nodes.length} 节点${sp.degraded?' · <span class="warn">degraded</span>':''}</div>`+
    `<div style="margin-top:6px"><b>它指向谁</b></div>${out.map(row).join("")||'<span class="muted">无</span>'}`+
    `<div style="margin-top:6px"><b>谁指向它</b></div>${inn.map(row).join("")||'<span class="muted">无</span>'}`;
}
function setFilter(f){filter=f;document.querySelectorAll("[data-f]").forEach(b=>b.classList.toggle("active",b.dataset.f===f));render();}
function toggleCounts(){showCounts=!showCounts;document.getElementById("btn-counts").classList.toggle("active",showCounts);render();}
function clearFocus(){focus=null;selectedPair=null;render();}
function moveTip(ev){tip.style.left=(ev.clientX+14)+"px";tip.style.top=(ev.clientY-8)+"px";}

let dragging=false,lx=0,ly=0;
svg.addEventListener("pointerdown",e=>{dragging=true;lx=e.clientX;ly=e.clientY;svg.classList.add("dragging");});
svg.addEventListener("pointermove",e=>{if(!dragging)return;tx+=e.clientX-lx;ty+=e.clientY-ly;lx=e.clientX;ly=e.clientY;vp.setAttribute("transform",`translate(${tx},${ty}) scale(${scale})`);});
window.addEventListener("pointerup",()=>{dragging=false;svg.classList.remove("dragging");});
svg.addEventListener("wheel",e=>{e.preventDefault();const f=e.deltaY<0?1.1:.9;const ns=Math.min(2.4,Math.max(.45,scale*f));const r=svg.getBoundingClientRect();const mx=e.clientX-r.left,my=e.clientY-r.top;tx=mx-(mx-tx)*(ns/scale);ty=my-(my-ty)*(ns/scale);scale=ns;vp.setAttribute("transform",`translate(${tx},${ty}) scale(${scale})`);},{passive:false});
window.addEventListener("resize",()=>render());
render();
</script></body></html>
"""


def build_payload(
    analyses: list[dict],
    interactions: dict,
    format: Format | str | dict | None = None,
) -> dict:
    fmt = load_format(format)
    by_speaker = {item["speaker"]: item for item in analyses}
    missing = [seat.role for seat in fmt.seats if seat.role not in by_speaker]
    if missing:
        raise ValueError(f"缺少发言：{missing}")
    speakers = [
        _speaker(by_speaker[seat.role], seat.role, seat.label, seat.bench, seat.side)
        for seat in fmt.seats
    ]
    return {
        "motion": next(iter(by_speaker.values())).get("motion", "") if by_speaker else "",
        "speakers": speakers,
        "relations": interactions.get("relations", []),
        "meta": interactions.get("meta", {}),
        "format": {
            "name": fmt.name,
            "bench_order": list(fmt.bench_order),
            "order": list(fmt.order),
        },
    }


def render_quadrants(payload: dict, title: str = "am12 · 四象限交锋") -> str:
    """payload 来自 build_payload；服务器进程内可直接调用。"""
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return PAGE.replace("__TITLE__", title).replace("__DATA__", data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B7 四象限交锋图（席位级）")
    parser.add_argument("--json", action="append", required=True)
    parser.add_argument("--interactions", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--title", default="am12 · 四象限交锋")
    parser.add_argument("--format", default="bp8", help="bp8 / bp4 / 自定义 format JSON 路径")
    args = parser.parse_args(argv)

    analyses = [json.loads(Path(path).read_text(encoding="utf-8")) for path in args.json]
    interactions = json.loads(Path(args.interactions).read_text(encoding="utf-8"))
    payload = build_payload(analyses, interactions, args.format)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_quadrants(payload, args.title), encoding="utf-8")
    print(f"已写入 {out}：{len(payload['speakers'])} 席，{len(payload['relations'])} 条组件级关系")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
