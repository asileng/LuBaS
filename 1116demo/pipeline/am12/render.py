"""把 am12 结果渲染成可交互的论证图（深色，单文件）。

    python -m pipeline.am12.render --json /tmp/og1.json --out docs/results/og1.html
    python -m pipeline.am12.render --json a.json --json b.json --out docs/results/index.html

视觉语言对齐 argument-mining/OG1_argument_graph.html 与 argument_interactions.html：
- position / claim = 菱形；mechanism = 圆角矩形；impact = 六边形
- 颜色 = claim_line；隐性前提 = 虚线、半透明
- impact 下方红字 = stakeholder
- support 灰线；attack 红线
节点可点、可拖动画布、滚轮缩放。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _payload(result: dict) -> dict:
    structure = result.get("structure", {})
    meta = result.get("meta", {})
    roles = structure.get("roles", {}) or {}
    graph = structure.get("step10_argumentative_graph", {}) or {}

    role_of: dict[int, dict] = {}
    for key, label in (("claims", "claim"), ("mechanisms", "mechanism"), ("impacts", "impact")):
        for item in roles.get(key, []) or []:
            role_of[int(item["id"])] = {
                "role": label,
                "claim_line": item.get("claim_line", ""),
                "stakeholder": item.get("stakeholder", ""),
                "gap_note": item.get("gap_note", ""),
            }
    position = roles.get("position")
    if isinstance(position, dict) and position.get("id") is not None:
        role_of[int(position["id"])] = {
            "role": "position",
            "claim_line": "",
            "stakeholder": "",
            "gap_note": "",
        }

    nodes = []
    for node in graph.get("nodes", []) or []:
        node_id = int(node["id"])
        extra = role_of.get(node_id, {})
        role = extra.get("role")
        if not role:
            if node.get("type") == "conclusion":
                role = "position"
            elif node.get("type") == "implicit_premise":
                role = "implicit"
            else:
                role = "unclassified"
        nodes.append(
            {
                "id": node_id,
                "text": node.get("text", ""),
                "type": node.get("type", ""),
                "explicit": bool(node.get("explicit", True)),
                "role": role,
                "claim_line": extra.get("claim_line", ""),
                "stakeholder": extra.get("stakeholder", ""),
                "gap_note": extra.get("gap_note", ""),
            }
        )

    alias: dict[int, int] = {}
    merges = []
    for merge in structure.get("step2_merge_components", []) or []:
        ids = [int(item) for item in merge.get("merge_ids", [])]
        if len(ids) < 2:
            continue
        representative = min(ids)
        for item in ids:
            if item != representative:
                alias[item] = representative
        merges.append(
            {
                "ids": ids,
                "representative": representative,
                "source": merge.get("source", "model"),
                "text": merge.get("merged_text", ""),
            }
        )

    components = []
    for item in structure.get("step1_argumentative_components", []) or []:
        component_id = int(item["id"])
        components.append(
            {
                "id": component_id,
                "role": item.get("role", ""),
                "text": item.get("text", ""),
                "merged_into": alias.get(component_id),
            }
        )

    return {
        "speaker": result.get("speaker", ""),
        "side": result.get("side", ""),
        "speech_type": result.get("speech_type", ""),
        "motion": result.get("motion", ""),
        "degraded": bool(result.get("degraded")),
        "nodes": nodes,
        "edges": [
            {"from": int(edge["from"]), "to": int(edge["to"]), "relation": edge.get("relation", "support")}
            for edge in graph.get("edges", []) or []
        ],
        "components": components,
        "merges": merges,
        "implicit": structure.get("step8_implicit_premises", []) or [],
        "chains": roles.get("chains", []) or [],
        "gaps": roles.get("gaps", []) or [],
        "meta": {
            "prompt_version": meta.get("prompt_version", ""),
            "llm_calls": meta.get("llm_calls"),
            "elapsed_sec": meta.get("elapsed_sec"),
            "steps_ok": meta.get("steps_ok", []),
            "steps_failed": meta.get("steps_failed", []),
            "errors": meta.get("errors", {}),
            "asr_corrections": meta.get("asr_corrections", []),
            "duplicate_unmerged": meta.get("duplicate_unmerged", []),
        },
    }


PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:Arial,"Noto Sans SC",sans-serif;background:#1a1a2e;color:#eee;height:100vh;overflow:hidden}
#top{display:flex;align-items:center;background:#16213e;border-bottom:2px solid #333;padding:0 16px;height:46px;gap:8px;flex-shrink:0}
#top h1{color:#e94560;font-size:15px;white-space:nowrap;margin-right:8px}
.tab,.btn{padding:6px 12px;cursor:pointer;font-size:12px;color:#aaa;border:1px solid transparent;background:none;border-radius:4px}
.tab:hover,.btn:hover{color:#eee;background:#0f3460}
.tab.active,.btn.active{color:#fff;background:#0f3460;border-color:#e94560}
#wrap{display:flex;height:calc(100vh - 46px)}
#stage{flex:1;position:relative;overflow:hidden;background:radial-gradient(circle at 30% 20%,#1f2947,#14182b 70%)}
#svg{position:absolute;inset:0;width:100%;height:100%;cursor:grab}
#svg.dragging{cursor:grabbing}
#side{width:320px;background:#16213e;border-left:1px solid #333;padding:12px;overflow-y:auto;flex-shrink:0;font-size:12px}
#side h2{color:#e94560;font-size:12px;letter-spacing:.08em;margin:14px 0 6px}
#side h2:first-child{margin-top:0}
.cardrow{display:flex;flex-wrap:wrap;gap:6px}
.card{background:#0f3460;border-radius:6px;padding:6px 9px;min-width:72px}
.card b{display:block;font-size:15px;color:#fff}
.card span{font-size:10px;color:#8fa3c8}
.legend{display:flex;align-items:center;margin:4px 0;color:#b9c7e2;font-size:11px}
.legend .sw{width:20px;height:10px;margin-right:7px;border-radius:2px;flex-shrink:0}
.legend .ln{width:24px;height:3px;margin-right:7px;flex-shrink:0}
#detail{background:#0f1b36;border:1px solid #26395f;border-radius:6px;padding:9px;line-height:1.5;min-height:70px}
#detail .k{color:#8fa3c8}
.chip{display:inline-block;padding:1px 6px;border-radius:9px;font-size:10px;margin:0 3px 3px 0;background:#0f3460;color:#cfd9ee}
#merges div.m{border-bottom:1px solid #22304d;padding:5px 0;color:#b9c7e2}
#merges .src{font-size:10px;color:#6d7fa3}
.tooltip{position:fixed;background:#0f3460;border:1px solid #e94560;padding:9px 11px;border-radius:6px;font-size:12px;max-width:400px;display:none;pointer-events:none;z-index:200;line-height:1.5;color:#eee;box-shadow:0 8px 24px rgba(0,0,0,.4)}
.muted{color:#6d7fa3}
.warn{color:#fbbf24}
.bad{color:#f87171}
.good{color:#34d399}
.node-label{fill:#cfd9ee;font-size:10px;pointer-events:none;text-anchor:middle}
.node-sub{fill:#ff6b6b;font-size:9px;font-weight:bold;pointer-events:none;text-anchor:middle}

</style></head><body>
<div id="top">
  <h1>am12 · Argument Graph</h1>
  <span id="tabs"></span>
  <a class="btn" href="index.html">总览</a>
  <a class="btn" href="quadrants.html">四象限</a>
  <span style="flex:1"></span>
  <button class="btn active" data-filter="all" onclick="setFilter('all')">全部</button>
  <button class="btn" data-filter="support" onclick="setFilter('support')">只看支持</button>
  <button class="btn" data-filter="attack" onclick="setFilter('attack')">只看攻击</button>
  <button class="btn" id="toggle-implicit" onclick="toggleImplicit()">隐藏隐性</button>
  <button class="btn" id="toggle-labels" onclick="toggleLabels()">隐藏文字</button>
</div>
<div id="wrap">
  <div id="stage">
    <svg id="svg"><g id="viewport"></g></svg>
    <div class="tooltip" id="tip"></div>
  </div>
  <div id="side">
    <h2>概览</h2>
    <div class="cardrow" id="cards"></div>
    <div id="degraded" style="margin-top:6px"></div>
    <h2>图例</h2>
    <div id="legend"></div>
    <h2>选中的节点</h2>
    <div id="detail"><span class="muted">点图上的节点</span></div>
    <h2>论点链</h2>
    <div id="chains"></div>
    <h2>结构缺口</h2>
    <div id="gaps"></div>
    <h2>合并组</h2>
    <div id="merges"></div>
    <h2>全部组件</h2>
    <div id="components"></div>
  </div>
</div>
<script>
const DATA = __DATA__;
const PALETTE = ["#2ecc71","#9b59b6","#e67e22","#38bdf8","#f472b6","#a3e635","#fbbf24","#22d3ee","#fb923c","#c084fc"];
const ROLE_COLOR = {position:"#4a90d9", implicit:"#6b7280", unclassified:"#94a3b8"};
const ROLE_LABEL = {position:"POSITION", claim:"CLAIM", mechanism:"MECHANISM", impact:"IMPACT", implicit:"IMPLICIT", unclassified:"COMPONENT"};
let current = 0, filter = "all", hideImplicit = false, hideLabels = false, selected = null, chainHighlight = null;
let scale = 1, tx = 0, ty = 0;
const svg = document.getElementById("svg");
const viewport = document.getElementById("viewport");
const tip = document.getElementById("tip");

function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));}
function wrap(text,n){const words=String(text||"").split(/\s+/);const lines=[];let line="";for(const w of words){if((line+" "+w).trim().length>n&&line){lines.push(line);line=w;}else{line=(line+" "+w).trim();}}if(line)lines.push(line);if(lines.length>4){lines.length=4;lines[3]=lines[3].slice(0,Math.max(0,n-1))+"…";}return lines;}

function claimColors(ds){
  const map={};let i=0;
  for(const n of ds.nodes){if(n.claim_line&&!(n.claim_line in map)){map[n.claim_line]=PALETTE[i++%PALETTE.length];}}
  return map;
}
function colorOf(n,colors){
  if(n.role==="position")return ROLE_COLOR.position;
  if(n.role==="implicit")return ROLE_COLOR.implicit;
  if(n.claim_line&&colors[n.claim_line])return colors[n.claim_line];
  return ROLE_COLOR.unclassified;
}
function levels(ds){
  const incoming={};for(const e of ds.edges){(incoming[e.to]=incoming[e.to]||[]).push(e.from);}
  const lv={};const main=(ds.nodes.find(n=>n.role==="position")||ds.nodes.find(n=>n.type==="conclusion")||{}).id;
  if(main==null)return lv;
  lv[main]=0;const q=[main];
  while(q.length){const t=q.shift();for(const s of (incoming[t]||[])){const cand=lv[t]+1;if(lv[s]===undefined||cand>lv[s]){lv[s]=cand;q.push(s);}}}
  for(const n of ds.nodes){if(lv[n.id]===undefined)lv[n.id]=Math.max(1,...Object.values(lv),1);}
  return lv;
}
function shapeFor(n,x,y,color,ds){
  const g=document.createElementNS("http://www.w3.org/2000/svg","g");
  const shape=document.createElementNS("http://www.w3.org/2000/svg","g");
  shape.style.cursor="pointer";
  shape.addEventListener("click",ev=>{ev.stopPropagation();selectNode(n.id);});
  shape.addEventListener("mouseenter",ev=>showTip(ev,n));
  shape.addEventListener("mousemove",ev=>moveTip(ev));
  shape.addEventListener("mouseleave",hideTip);
  const half=24;
  if(n.role==="position"||n.role==="claim"){
    const r=n.role==="position"?30:23;
    const p=document.createElementNS("http://www.w3.org/2000/svg","polygon");
    p.setAttribute("points",`${x},${y-r} ${x+r},${y} ${x},${y+r} ${x-r},${y}`);
    p.setAttribute("fill",color);p.setAttribute("stroke",selected===n.id?"#fff":"rgba(255,255,255,.55)");
    p.setAttribute("stroke-width",selected===n.id?"3":"1.6");
    shape.appendChild(p);
  } else if(n.role==="impact"){
    const r=26,pts=[];
    for(let i=0;i<6;i++){const a=Math.PI/3*i-Math.PI/2;pts.push(`${x+r*Math.cos(a)},${y+r*Math.sin(a)}`);}
    const p=document.createElementNS("http://www.w3.org/2000/svg","polygon");
    p.setAttribute("points",pts.join(" "));p.setAttribute("fill",color);
    p.setAttribute("stroke",selected===n.id?"#fff":"rgba(255,255,255,.55)");p.setAttribute("stroke-width",selected===n.id?"3":"1.6");
    shape.appendChild(p);
  } else {
    const w=n.role==="mechanism"?118:126,h=44;
    const r=document.createElementNS("http://www.w3.org/2000/svg","rect");
    r.setAttribute("x",x-w/2);r.setAttribute("y",y-h/2);r.setAttribute("width",w);r.setAttribute("height",h);r.setAttribute("rx",8);
    const implicit=n.role==="implicit"||!n.explicit;
    r.setAttribute("fill",implicit?"rgba(107,114,128,.35)":color);
    r.setAttribute("stroke",selected===n.id?"#fff":(implicit?"#9ca3af":"rgba(255,255,255,.45)"));
    r.setAttribute("stroke-width",selected===n.id?"3":"1.5");
    if(implicit)r.setAttribute("stroke-dasharray","6 4");
    shape.appendChild(r);
  }
  g.appendChild(shape);
  if(!hideLabels){
    const lines=wrap(n.text,20);
    const top=y+(n.role==="position"||n.role==="claim"?34:28);
    lines.forEach((line,i)=>{
      const t=document.createElementNS("http://www.w3.org/2000/svg","text");
      t.setAttribute("x",x);t.setAttribute("y",top+i*12);t.setAttribute("class","node-label");
      if(i===0){
        const badge=document.createElementNS("http://www.w3.org/2000/svg","tspan");
        badge.setAttribute("fill","#8fa3c8");badge.setAttribute("font-size","8.5");badge.textContent="#" + n.id + " ";
        t.appendChild(badge);
      }
      t.appendChild(document.createTextNode(line));
      g.appendChild(t);
    });
    if(n.stakeholder){
      const t=document.createElementNS("http://www.w3.org/2000/svg","text");
      t.setAttribute("x",x);t.setAttribute("y",top+lines.length*12+3);t.setAttribute("class","node-sub");t.textContent="SH: "+n.stakeholder;g.appendChild(t);
    }
  }
  return g;
}
function render(){
  const ds=DATA[current];const colors=claimColors(ds);const lv=levels(ds);
  const byLevel={};for(const n of ds.nodes){(byLevel[lv[n.id]]=byLevel[lv[n.id]]||[]).push(n);}
  const maxLevel=Math.max(0,...Object.keys(byLevel).map(Number));
  const maxRow=Math.max(1,...Object.values(byLevel).map(a=>a.length));
  const W=Math.max(1180,maxRow*200),HH=140+(maxLevel+1)*160;
  const pos={};
  for(const key of Object.keys(byLevel)){
    const level=Number(key);const arr=byLevel[level].sort((a,b)=>a.id-b.id);
    arr.forEach((n,i)=>{pos[n.id]={x:(i+.5)*W/arr.length,y:80+(maxLevel-level)*160};});
  }
  viewport.innerHTML="";
  const defs=document.createElementNS("http://www.w3.org/2000/svg","defs");
  defs.innerHTML='<marker id="arr" markerWidth="9" markerHeight="9" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L8,3 z" fill="#8fa3c8"/></marker><marker id="arr-red" markerWidth="9" markerHeight="9" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L8,3 z" fill="#e74c3c"/></marker>';
  viewport.appendChild(defs);
  const nodes={};for(const n of ds.nodes)nodes[n.id]=n;
  for(const e of ds.edges){
    if(filter!=="all"&&e.relation!==filter)continue;
    const a=pos[e.from],b=pos[e.to];if(!a||!b)continue;
    const na=nodes[e.from],nb=nodes[e.to];
    if(hideImplicit&&(na.role==="implicit"||nb.role==="implicit"))continue;
    const attack=e.relation==="attack";
    const path=document.createElementNS("http://www.w3.org/2000/svg","path");
    const x1=a.x,y1=a.y-30,x2=b.x,y2=b.y+30,my=(y1+y2)/2;
    path.setAttribute("d",`M${x1},${y1} C${x1},${my} ${x2},${my} ${x2},${y2}`);
    path.setAttribute("fill","none");path.setAttribute("stroke",attack?"#e74c3c":"#8fa3c8");
    path.setAttribute("stroke-width",attack?"2.4":"1.8");path.setAttribute("opacity",attack?".95":".65");
    if(attack)path.setAttribute("stroke-dasharray","7 5");
    path.setAttribute("marker-end",attack?"url(#arr-red)":"url(#arr)");
    viewport.appendChild(path);
  }
  for(const n of ds.nodes){
    if(hideImplicit&&n.role==="implicit")continue;
    const p=pos[n.id];if(!p)continue;
    if(chainHighlight&&!chainHighlight.includes(n.id))continue;
    viewport.appendChild(shapeFor(n,p.x,p.y,colorOf(n,colors),ds));
  }
  viewport.setAttribute("transform",`translate(${tx},${ty}) scale(${scale})`);
  renderSide(ds,colors);
  document.getElementById("tabs").innerHTML=DATA.map((d,i)=>`<button class="tab ${i===current?"active":""}" onclick="setTab(${i})">${esc(d.speaker)} · ${esc(d.speech_type)}</button>`).join("");
}
function renderSide(ds,colors){
  document.getElementById("cards").innerHTML=[
    ["组件",ds.components.length],["合并",ds.merges.length],["节点",ds.nodes.length],
    ["边",ds.edges.length],["隐性",ds.implicit.length],["调用",ds.meta.llm_calls]
  ].map(([k,v])=>`<div class="card"><b>${v}</b><span>${k}</span></div>`).join("");
  const dg=document.getElementById("degraded");
  if(ds.degraded){
    const fails=(ds.meta.steps_failed||[]).join(", ")||"—";
    dg.innerHTML=`<div class="warn">degraded=true · 失败步骤 ${esc(fails)}</div><div class="muted">有步骤失败或模型结果被拒绝后回退；不是分数。原因在结果 JSON 的 meta.errors 里。</div>`;
  } else {
    dg.innerHTML=`<div class="good">全部 12 步完成，无回退</div>`;
  }
  const roleLegend=[["position","POSITION / 总论点","#4a90d9"],["claim","CLAIM / 链条起点","#2ecc71"],["mechanism","MECHANISM / 中间环节","#9b59b6"],["impact","IMPACT / 链条终点","#e67e22"],["implicit","IMPLICIT / 隐性前提","#6b7280"]];
  const lines=ds.edges.some(e=>e.relation==="attack")?[["support","support","#8fa3c8"],["attack","attack","#e74c3c"]]:[["support","support","#8fa3c8"]];
  document.getElementById("legend").innerHTML=
    roleLegend.map(([r,l,c])=>`<div class="legend"><span class="sw" style="background:${c}"></span>${l}</div>`).join("")+
    lines.map(([r,l,c])=>`<div class="legend"><span class="ln" style="background:${c}"></span>${l}</div>`).join("")+
    Object.entries(colors).map(([k,c])=>`<div class="legend"><span class="sw" style="background:${c}"></span>${esc(k)}</div>`).join("");
  document.getElementById("chains").innerHTML=ds.chains.length?ds.chains.map((c,i)=>
    `<div class="legend" style="cursor:pointer" onclick="highlightChain(${i})"><span class="sw" style="background:${colors[c.claim_line]||"#888"}"></span>${esc(c.claim_line)} · ${c.path.map(x=>"#"+x).join(" → ")} ${c.complete?'<span class="good">✓</span>':'<span class="warn">断</span>'}</div>`
  ).join(""):'<span class="muted">未标注</span>';
  document.getElementById("gaps").innerHTML=ds.gaps.length?ds.gaps.map(g=>`<div class="muted" style="margin:4px 0">· ${esc(g)}</div>`).join(""):'<span class="muted">无</span>';
  document.getElementById("merges").innerHTML=ds.merges.map(m=>
    `<div class="m"><b>${m.ids.map(x=>"#"+x).join(", ")}</b> → #${m.representative}<br>${esc(m.text.slice(0,150))}<div class="src">${esc(m.source)}</div></div>`
  ).join("")||'<span class="muted">无</span>';
  document.getElementById("components").innerHTML=ds.components.map(c=>
    `<div style="margin:3px 0;color:${c.merged_into?"#6d7fa3":"#cfd9ee"}">#${c.id} ${c.merged_into?"→ #"+c.merged_into:""} <span class="chip">${esc(c.role)}</span>${esc(c.text.slice(0,70))}</div>`
  ).join("");
  if(selected!=null)selectNode(selected,true);
}
function selectNode(id,keep){
  const ds=DATA[current];const n=ds.nodes.find(x=>x.id===id);if(!n)return;
  selected=id;
  const ins=ds.edges.filter(e=>e.to===id),outs=ds.edges.filter(e=>e.from===id);
  const rel=(e,dir)=>`${dir==="in"?"←":"→"} #${dir==="in"?e.from:e.to} <span class="muted">${e.relation}</span>`;
  document.getElementById("detail").innerHTML=
    `<div><b>#${n.id}</b> <span class="chip" style="background:${ROLE_COLOR[n.role]||"#0f3460"};color:#0b1220">${ROLE_LABEL[n.role]||n.role}</span>${n.claim_line?`<span class="chip">${esc(n.claim_line)}</span>`:""}</div>
     <div style="margin-top:6px;line-height:1.45">${esc(n.text)}</div>
     ${n.stakeholder?`<div class="node-sub" style="text-align:left;margin-top:5px">Stakeholder: ${esc(n.stakeholder)}</div>`:""}
     ${n.gap_note?`<div class="warn" style="margin-top:5px">缺口：${esc(n.gap_note)}</div>`:""}
     <div class="muted" style="margin-top:6px">${ins.map(e=>rel(e,"in")).join(" · ")||"无入边"}</div>
     <div class="muted">${outs.map(e=>rel(e,"out")).join(" · ")||"无出边"}</div>`;
  if(!keep)render();
}
function highlightChain(i){
  const c=DATA[current].chains[i];chainHighlight=chainHighlight?null:c.path;selected=null;render();
  if(chainHighlight){document.getElementById("detail").innerHTML=`<b>链条：${esc(c.claim_line)}</b><div class="muted" style="margin-top:5px">${c.path.map(x=>"#"+x).join(" → ")}</div><div style="margin-top:5px">${c.complete?'<span class="good">完整</span>':'<span class="warn">未落到 impact</span>'}</div>`;}
}
function showTip(ev,n){
  tip.innerHTML=`<b>[${ROLE_LABEL[n.role]||n.role}] #${n.id}</b><br>${esc(n.text)}`+
    (n.claim_line?`<br><span style="color:#8fa3c8">claim_line: ${esc(n.claim_line)}</span>`:"")+
    (n.stakeholder?`<br><span style="color:#ff6b6b;font-weight:bold">Stakeholder: ${esc(n.stakeholder)}</span>`:"");
  tip.style.display="block";moveTip(ev);
}
function moveTip(ev){tip.style.left=(ev.clientX+15)+"px";tip.style.top=(ev.clientY-10)+"px";}
function hideTip(){tip.style.display="none";}
function setTab(i){current=i;selected=null;chainHighlight=null;scale=1;tx=0;ty=0;render();}
function setFilter(f){filter=f;document.querySelectorAll("[data-filter]").forEach(b=>b.classList.toggle("active",b.dataset.filter===f));render();}
function toggleImplicit(){hideImplicit=!hideImplicit;document.getElementById("toggle-implicit").classList.toggle("active",hideImplicit);render();}
function toggleLabels(){hideLabels=!hideLabels;document.getElementById("toggle-labels").classList.toggle("active",hideLabels);render();}

// pan / zoom
let dragging=false,lastX=0,lastY=0;
svg.addEventListener("pointerdown",e=>{dragging=true;lastX=e.clientX;lastY=e.clientY;svg.classList.add("dragging");});
svg.addEventListener("pointermove",e=>{if(!dragging)return;tx+=e.clientX-lastX;ty+=e.clientY-lastY;lastX=e.clientX;lastY=e.clientY;viewport.setAttribute("transform",`translate(${tx},${ty}) scale(${scale})`);});
window.addEventListener("pointerup",()=>{dragging=false;svg.classList.remove("dragging");});
svg.addEventListener("wheel",e=>{e.preventDefault();const f=e.deltaY<0?1.1:.9;const ns=Math.min(3,Math.max(.35,scale*f));const r=svg.getBoundingClientRect();const mx=e.clientX-r.left,my=e.clientY-r.top;tx=mx-(mx-tx)*(ns/scale);ty=my-(my-ty)*(ns/scale);scale=ns;viewport.setAttribute("transform",`translate(${tx},${ty}) scale(${scale})`);},{passive:false});
window.addEventListener("resize",()=>render());
render();
</script></body></html>
"""


def render_page(datasets: list[dict], title: str) -> str:
    data = json.dumps(datasets, ensure_ascii=False).replace("</", "<\\/")
    return PAGE.replace("__TITLE__", title).replace("__DATA__", data)


def render_result(result: dict, title: str | None = None) -> str:
    """一份 am12 结果 → 单文件 HTML。服务器进程内可直接调用。"""
    payload = _payload(result)
    return render_page([payload], title or f"{payload.get('speaker', '')} · am12")


def render_results(results: list[dict], title: str = "am12 · Argument Graph") -> str:
    """多份结果 → 带 tab 的单文件 HTML。"""
    return render_page([_payload(item) for item in results], title)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="渲染 am12 结果为交互式论证图")
    parser.add_argument("--json", action="append", required=True, help="可重复传入多个结果 JSON")
    parser.add_argument("--out", required=True)
    parser.add_argument("--title", default="am12 · Argument Graph")
    args = parser.parse_args(argv)

    datasets = []
    for path in args.json:
        payload = _payload(json.loads(Path(path).read_text(encoding="utf-8")))
        datasets.append(payload)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_page(datasets, args.title), encoding="utf-8")
    print(f"已写入 {out}（{len(datasets)} 份结果）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
