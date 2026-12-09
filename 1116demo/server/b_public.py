"""全员 B 图页：把当前房间所有带 structure 的轮次渲染成 B 线交互论证图。

    GET /b  →  b_public.render_room(room)

只读房间，不改状态。渲染仍由 `pipeline.am12.render.render_results` 负责，
本模块只在返回的 HTML 上注入一条轻量工具条（下载结果 / 评委打分 / 观众页），
不改 pipeline 的样式与脚本。

观众、辩手、主持人都能打开；页面只有席位与发言类型，没有姓名、没有评分。
席位名不做格式假设（`OG1`、`LOB1`、任意字符串都可以）；四象限/BP8 需要标准
席位，本轮不接。某席 `analysis_stale` 为真时，只在侧栏加一句「转写已变，B 结果
可能过期」，仍照常显示已有图。
"""

from __future__ import annotations

import html as _html
import traceback


# ---------------------------------------------------------------- 结果重建

def collect_results(room) -> list[dict]:
    """按轮次顺序收集 B 结果，形状与 results.save_snapshot 里的 analyses 一致。"""
    out: list[dict] = []
    for turn in room.plan:
        if not getattr(turn, "structure", None):
            continue
        meta = getattr(turn, "analysis_meta", None) or {}
        out.append({
            "speaker": turn.seat,
            "side": turn.side,
            "speech_type": turn.speech_type,
            "motion": room.motion,
            "structure": turn.structure,
            "items": turn.items or [],
            "degraded": bool(meta.get("degraded")),
            "meta": meta,
        })
    return out


def analyzed_seats(room) -> list[str]:
    seats: list[str] = []
    for turn in room.plan:
        if getattr(turn, "structure", None) and turn.seat not in seats:
            seats.append(turn.seat)
    return seats


def stale_seats(room) -> list[str]:
    """转写已改、B 结果可能过期的席位；只做提示，不挡页面。"""
    seats: list[str] = []
    for turn in room.plan:
        if not getattr(turn, "structure", None) or turn.seat in seats:
            continue
        try:
            stale = bool(turn.analysis_stale())
        except Exception:  # noqa: BLE001  旧房间对象没有这个方法时不影响渲染
            stale = False
        if stale:
            seats.append(turn.seat)
    return seats


# ---------------------------------------------------------------- 工具条

_EXTRA_CSS = r"""
<style id="b-public-css">
#top h1{font-size:14px}
#top>.btn[href="index.html"],#top>.btn[href="quadrants.html"]{display:none}
#b-nav{display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-width:0}
#b-nav a,#b-nav button{font:inherit;font-size:12px;line-height:1;padding:6px 11px;border-radius:4px;
  border:1px solid #33436b;background:#0f3460;color:#cfd9ee;text-decoration:none;cursor:pointer;
  white-space:nowrap}
#b-nav a:hover,#b-nav button:hover{background:#1b4a7a;color:#fff;border-color:#e94560}
#b-nav button[disabled]{opacity:.55;cursor:progress}
#b-nav .b-brand{font-weight:800;letter-spacing:.08em;color:#e6ecf8;font-size:12px;padding:0 6px 0 0}
#b-nav .b-motion{max-width:34ch;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  color:#8fa3c8;font-size:11px;padding:0 4px}
#b-save-out{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:11px;color:#8fa3c8}
#b-save-out a{color:#34d399;text-decoration:underline;white-space:nowrap}
.b-stale{color:#fbbf24;font-size:11px;line-height:1.5;padding:7px 9px;border-radius:6px;
  border:1px solid #7a5d17;background:#3a2f12;margin:0 0 10px;overflow-wrap:anywhere}
@media (max-width:760px){
  html,body{height:auto}
  body{overflow:auto}
  #top{height:auto;min-height:46px;flex-wrap:wrap;padding:6px 10px;gap:6px}
  #top h1{margin-right:0}
  #tabs{display:flex;flex-wrap:wrap;gap:4px}
  #b-nav .b-motion{display:none}
  #wrap{flex-direction:column;height:auto}
  #stage{height:62vh;min-height:340px}
  #side{width:100%;border-left:0;border-top:1px solid #333;max-height:none;overflow-wrap:anywhere}
}
</style>
"""

_NAV = r"""
<div id="b-nav">
  <span class="b-brand">AMdebate</span>
  <span class="b-motion" title="__MOTION__">__MOTION__</span>
  <button type="button" id="b-save">下载本次结果</button>
  <span id="b-save-out"></span>
  <a href="/judge">评委打分</a>
  <a href="/review">复盘</a>
  <a href="/watch">观众页</a>
</div>
"""

_SCRIPT = r"""
<script id="b-public-js">
(function(){
  /* 手机上看整张图：给 SVG 一个 viewBox，让论证图默认缩到一屏内；
     桌面保持 B 自己的 1:1 画布与滚轮缩放。不改 B 的渲染脚本。 */
  var svg = document.getElementById('svg');
  var vp = document.getElementById('viewport');
  function fitGraph(){
    if(!svg || !vp) return;
    if(window.innerWidth > 760){
      if(svg.hasAttribute('viewBox')) svg.removeAttribute('viewBox');
      return;
    }
    try{
      var b = vp.getBBox();
      if(!b || !b.width || !b.height) return;
      var w = svg.clientWidth || window.innerWidth;
      var h = svg.clientHeight || 400;
      var scale = Math.min(1, (w - 16) / (b.width + 60));
      scale = Math.max(scale, 0.7);          // 不缩到看不清，宁可上下拖动
      var vw = w / scale;
      var vh = h / scale;
      var cx = b.x + b.width / 2;
      var cy = b.y + b.height / 2;
      svg.setAttribute('viewBox',
        (cx - vw / 2) + ' ' + (cy - vh / 2) + ' ' + vw + ' ' + vh);
      svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    }catch(e){}
  }
  setTimeout(fitGraph, 80);
  window.addEventListener('resize', function(){ setTimeout(fitGraph, 80); });
  var tabs = document.getElementById('tabs');
  if(tabs) tabs.addEventListener('click', function(){ setTimeout(fitGraph, 80); });

  var btn = document.getElementById('b-save');
  var out = document.getElementById('b-save-out');
  if(!btn || !out) return;
  btn.addEventListener('click', function(){
    var label = btn.textContent;
    btn.disabled = true;
    btn.textContent = '保存中…';
    out.textContent = '';
    fetch('/api/results/save', {method:'POST'})
      .then(function(r){
        return r.text().then(function(t){
          var body = {};
          try { body = t ? JSON.parse(t) : {}; } catch(e) { body = {detail:t}; }
          if(!r.ok) throw new Error(body.detail || ('HTTP ' + r.status));
          return body;
        });
      })
      .then(function(body){
        out.textContent = '';
        var a = document.createElement('a');
        a.href = body.download_url;
        a.textContent = '下载 zip';
        a.setAttribute('download', '');
        out.appendChild(a);
        var note = document.createElement('span');
        note.textContent = ' ' + (body.id || '') + ' · B 快照：' + (body.b_status || '—');
        out.appendChild(note);
      })
      .catch(function(e){
        out.textContent = '保存失败：' + e.message;
      })
      .then(function(){
        btn.disabled = false;
        btn.textContent = label;
      });
  });
})();
</script>
"""

_EMPTY = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="20">
<title>AMdebate · B 分析 · {title}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,"Noto Sans SC",Arial,sans-serif;background:#14182b;color:#e6ecf8;
  min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px}}
.wrap{{max-width:560px;width:100%;background:#16213e;border:1px solid #26395f;border-radius:14px;
  padding:26px 22px;box-shadow:0 18px 50px rgba(0,0,0,.35)}}
.brand{{font-size:12px;letter-spacing:.14em;color:#8fa3c8;text-transform:uppercase}}
h1{{font-size:19px;margin:8px 0 10px;line-height:1.45}}
p{{font-size:13px;line-height:1.65;color:#b9c7e2}}
.note{{margin-top:14px;padding:10px 12px;border-radius:8px;background:#0f1b36;border:1px solid #26395f;
  font-size:12px;color:#8fa3c8}}
.row{{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}}
a.btn{{font-size:13px;padding:9px 14px;border-radius:8px;border:1px solid #33436b;background:#0f3460;
  color:#cfd9ee;text-decoration:none}}
a.btn.primary{{background:#e94560;border-color:#e94560;color:#fff}}
.muted{{color:#6d7fa3;font-size:12px;margin-top:10px}}
</style></head>
<body><div class="wrap">
<div class="brand">AMdebate · B 线分析</div>
<h1>{title}</h1>
<p>{message}</p>
<div class="note">这一页每 20 秒自动刷新。主持人分析完任意一段后，这里会出现全部席位的论证图。</div>
<div class="row">
  <a class="btn primary" href="/b">立即刷新</a>
  <a class="btn" href="/watch">回观众页</a>
  <a class="btn" href="/judge">评委打分</a>
</div>
<p class="muted">页面上不会出现姓名或分数。</p>
</div></body></html>
"""


def _esc(text: str) -> str:
    return _html.escape(str(text or ""), quote=True)


def empty_html(motion: str, message: str = "还没有 B 结果，等待主持人分析。") -> str:
    title = _esc(motion) if motion else "还没有 B 结果"
    return _EMPTY.format(title=title, message=_esc(message))


def decorate(rendered: str, motion: str, stale: list[str] | None = None) -> str:
    """在 B 自己的页面上注入工具条；找不到锚点就原样返回，绝不改脚本内容。"""
    motion_html = _esc(motion) or "本次辩论"
    stale_html = "".join(
        f'<div class="b-stale">{_esc(seat)} 该席转写已变，B 结果可能过期</div>'
        for seat in (stale or [])
    )
    nav = _NAV.replace("__MOTION__", motion_html)

    out = rendered
    if "</style>" in out:
        out = out.replace("</style>", _EXTRA_CSS + "</style>", 1)
    if '<span style="flex:1"></span>' in out:
        out = out.replace('<span style="flex:1"></span>',
                          nav + '<span style="flex:1"></span>', 1)
    if stale_html and '<div id="side">' in out:
        out = out.replace('<div id="side">', '<div id="side">' + stale_html, 1)
    if '<h1>am12 · Argument Graph</h1>' in out:
        out = out.replace('<h1>am12 · Argument Graph</h1>', '<h1>B · 论证图</h1>', 1)
    if "</body>" in out:
        out = out.replace("</body>", _SCRIPT + "</body>", 1)
    return out


def render_room(room) -> str:
    """当前房间 → 完整 HTML 页面。没有 structure / 渲染失败都给可读页面。"""
    results = collect_results(room)
    if not results:
        return empty_html(room.motion, "还没有 B 结果，等待主持人分析。")
    try:
        from pipeline.am12.render import render_results

        rendered = render_results(results, title=f"AMdebate · {room.motion}" if room.motion else "AMdebate · B 分析")
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        return empty_html(
            room.motion,
            f"B 图渲染失败：{type(exc).__name__}: {exc}。"
            "转写与结构仍在服务器上，可以稍后刷新重试。",
        )
    return decorate(rendered, room.motion, stale_seats(room))
