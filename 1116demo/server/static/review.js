/* 复盘页（/static/review.html）：只读全场 + 审阅 / 发布。
 *
 * 数据只有一个来源：GET /api/current?view=host（房间 + 全部轮次 + 转写 +
 * structure + analysis_meta + items）。不新增后端路由。
 * 审阅动作都调现有接口，返回值是 rooms.snapshot()（未包在 {room:...} 里）。
 */

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

const STATUS_LABEL = {
  idle: "待开始", recording: "计时中", uploading: "已结束",
  transcribing: "转写中", analyzing: "分析中", ready: "就绪",
  reviewed: "已审阅", published: "已发布", error: "出错", interrupted: "已中断",
};
const TAKE_LABEL = {
  pending: "等待", stored: "已落盘", transcribing: "转写中",
  transcribed: "已转写", too_short: "太短", error: "失败",
};
const SIDE_LABEL = { gov: "gov 正方", opp: "opp 反方" };
const SOURCE_LABEL = { console: "本机", phone: "手机", trim: "裁切" };

let room = null;
let sig = "";
let busy = false;

function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove("show"), 2600);
}

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  const text = await res.text();
  let body;
  try { body = text ? JSON.parse(text) : {}; } catch { body = { detail: text }; }
  if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
  return body;
}

function fmt(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

function getTurn(id) {
  return room?.plan.find((t) => t.id === Number(id)) || null;
}

/* 与后端 rooms.start_analysis 一致：按空白分词，<20 词不做 B 线。 */
function wordCount(turn) {
  return String(turn?.transcript || "").trim().split(/\s+/).filter(Boolean).length;
}

function canAnalyze(turn) {
  return !!turn?.transcript && wordCount(turn) >= 20;
}

function staleBanner(t) {
  if (!t.analysis_stale) return "";
  return `
    <div class="rv-stale">
      <span class="badge error">转写已变</span>
      <span>转写已变，请重新分析。</span>
      ${canAnalyze(t)
        ? `<button class="tiny primary" data-analyze="${t.id}">重新分析</button>`
        : '<span class="hint">发言太短（&lt;20 词），B 线不做分析</span>'}
    </div>`;
}

// ---------------------------------------------------------------- 渲染

function renderHeader() {
  const plan = room?.plan || [];
  $("rvMotion").textContent = room ? (room.motion || "未命名辩题") : "还没有当前房间";

  const started = plan.filter((t) => t.started_at != null).length;
  const transcribed = plan.filter((t) => t.transcript).length;
  const published = plan.filter((t) => t.status === "published").length;
  const reviewed = plan.filter((t) => t.status === "reviewed").length;
  $("rvStats").innerHTML = plan.length
    ? `<span>总段数 <b>${plan.length}</b></span>
       <span>已开始 <b>${started}</b></span>
       <span>已转写 <b>${transcribed}</b></span>
       <span>已发布 <b>${published}</b></span>
       ${reviewed ? `<span>待发布 <b>${reviewed}</b></span>` : ""}`
    : "";
}

function durationLine(t) {
  if (t.started_at == null) return `计划时长 ${fmt(t.duration_sec)} · 未开始`;
  if (t.status === "recording") {
    return `计划时长 ${fmt(t.duration_sec)} · 已用 ${fmt(t.elapsed_sec)}`;
  }
  return `计划时长 ${fmt(t.duration_sec)} · 实际 ${fmt(t.elapsed_sec ?? t.duration_sec)}`;
}

function conclusionOf(s) {
  const step4 = s.step4_conclusion_identification || {};
  let concl = step4.main_conclusion_text || step4.conclusion || "";
  if (!concl && step4.main_conclusion_id) {
    const comp = (s.step1_argumentative_components || []).find(
      (x) => String(x.id) === String(step4.main_conclusion_id)
    );
    concl = comp?.text || "";
  }
  return concl;
}

function structureBox(t) {
  const s = t.structure || {};
  const meta = t.analysis_meta || {};
  const ok = meta.steps_ok || [];
  const failed = meta.steps_failed || [];
  const comps = (s.step1_argumentative_components || []).length;
  const implicit = (s.step8_implicit_premises || []).length;
  const gaps = ((s.roles || {}).gaps) || [];
  const concl = conclusionOf(s);
  const gapText = gaps.slice(0, 4).map((g) => (
    typeof g === "string" ? g : (g.text || g.reason || JSON.stringify(g))
  ));
  return `
    <div class="rv-structure">
      <div class="rv-kv">
        steps_ok <b>${ok.length}/12</b> · 组件 <b>${comps}</b>
        · 隐性前提 <b>${implicit}</b> · 缺口 <b>${gaps.length}</b>
        ${meta.elapsed_sec ? `· ${Math.round(meta.elapsed_sec)}s` : ""}
      </div>
      <div class="rv-kv">
        ${failed.length
          ? `失败步骤：${failed.map((n) => `step${n}`).join("、")}`
          : "12 步全部完成"}
      </div>
      ${concl ? `<div class="rv-concl">主结论：${esc(concl)}</div>` : ""}
      ${gapText.length ? `<ul class="rv-gaps">${gapText.map((g) => `<li>${esc(g)}</li>`).join("")}</ul>` : ""}
    </div>`;
}

function takesBox(t) {
  const takes = t.takes || [];
  const primary = takes.find((k) => k.take_id === t.primary_take_id) || takes[takes.length - 1];
  return `
    <div class="rv-section">
      <h4>录音（${takes.length}）</h4>
      <div class="takes rv-takes">
        ${takes.length ? takes.map((k) => `
          <div class="take">
            <span class="badge ${k.status}">${TAKE_LABEL[k.status] || k.status}</span>
            <span>${esc(SOURCE_LABEL[k.source] || k.source)}</span>
            <span class="hint">${k.duration_sec ? `${Math.round(k.duration_sec)}s` : ""}</span>
            ${k.take_id === t.primary_take_id ? '<span class="main-tag">主用</span>' : ""}
            ${k.status === "transcribed" && k.take_id !== t.primary_take_id
              ? `<button class="tiny" data-primary="${esc(k.take_id)}" data-turn="${t.id}">设为主用</button>` : ""}
            ${k.status === "error"
              ? `<button class="tiny" data-retry="${esc(k.take_id)}" data-turn="${t.id}">重试转写</button>` : ""}
            ${k.error ? `<span class="err">${esc(k.error)}</span>` : ""}
          </div>`).join("") : '<div class="rv-empty">还没有录音。网络断了就用下面的「导入手机录音」。</div>'}
      </div>
      <div class="rv-fix">
        ${primary ? `<button class="tiny" data-trim="${t.id}" data-take="${esc(primary.take_id)}">裁掉开头/结尾并重转…</button>` : ""}
        <button class="tiny" data-import="${t.id}">导入手机录音…</button>
        <input type="file" accept="audio/*,video/*" data-file="${t.id}" hidden>
      </div>
      <p class="hint rv-tiphint">单麦录整场时，上一段的收尾可能落进下一段开头：裁掉开头几秒再转写即可。原音频保留，裁切结果成为“主用”。</p>
    </div>`;
}

function itemsBox(t) {
  const items = t.items || [];
  const analyzing = t.status === "analyzing";
  const stale = !!t.analysis_stale;
  const okLen = canAnalyze(t);
  const head = `<div class="rv-section"><h4>反馈条目${items.length ? `（${items.length}）` : ""}</h4>`;

  if (analyzing) {
    return `${head}<div class="rv-empty"><span class="badge analyzing">分析中</span> B 线正在跑 12 步…</div></div>`;
  }

  if (!items.length) {
    if (!t.transcript) {
      return `${head}<div class="rv-empty">这一段还没有转写文本，暂时不能分析。</div></div>`;
    }
    if (!okLen) {
      return `${head}<div class="rv-empty">发言太短（&lt;20 词），B 线不做分析。</div></div>`;
    }
    if (t.structure) {
      return `${head}
        <div class="rv-empty">${stale ? "B 线结果已过期，请用上面的「重新分析」。"
          : `B 线没有返回条目。
          <button class="tiny" data-analyze="${t.id}">重新分析</button>`}
        </div></div>`;
    }
    return `${head}
      <div class="rv-empty">还没有 B 线反馈。
        <button class="tiny primary" data-analyze="${t.id}">生成分析（B 线）</button>
      </div></div>`;
  }

  const rows = items.map((i) => `
    <div class="rv-item">
      <div class="rv-item-head">
        <span class="badge ${i.review === "edit" ? "uploading" : "ready"}">${esc(i.kind || "note")}</span>
        <span class="hint">${esc(i.review || "unreviewed")}</span>
      </div>
      ${i.quote ? `<div class="quote">“${esc(i.quote)}”</div>` : ""}
      ${i.issue ? `<div class="issue">${esc(i.issue)}</div>` : ""}
      ${i.fix ? `<div class="fix">改：${esc(i.fix)}</div>` : ""}
      <div class="rv-actions">
        <button class="tiny" data-review="keep" data-item="${esc(i.id)}" data-turn="${t.id}">保留</button>
        <button class="tiny" data-review="edit" data-item="${esc(i.id)}" data-turn="${t.id}">修改</button>
        <button class="tiny danger" data-review="delete" data-item="${esc(i.id)}" data-turn="${t.id}">删除</button>
      </div>
    </div>`).join("");

  const pub = stale
    ? '<span class="hint">转写已变，重新分析后才能发布。</span>'
    : (t.status === "published"
      ? '<span class="badge published">已发布</span>'
      : (t.status === "reviewed"
        ? `<button class="tiny primary" data-publish="${t.id}">发布给本席</button>`
        : '<span class="hint">逐条保留 / 修改 / 删除后可发布</span>'));

  return `${head}<div class="rv-items">${rows}</div>
    <div class="rv-pub">${pub}</div></div>`;
}

function turnCard(t) {
  const live = t.status === "recording";
  const idle = t.started_at == null && !t.transcript && !(t.takes || []).length;
  const body = idle
    ? `<div class="rv-empty">这段还没开始。
         <button class="tiny" data-import="${t.id}">导入手机录音…</button>
         <input type="file" accept="audio/*,video/*" data-file="${t.id}" hidden>
       </div>`
    : `${staleBanner(t)}
       ${takesBox(t)}
       ${t.transcript
         ? `<div class="rv-section"><h4>英文全文</h4><div class="rv-transcript">${esc(t.transcript)}</div></div>`
         : '<div class="rv-section"><h4>英文全文</h4><div class="rv-empty">还没有转写文本。</div></div>'}
       ${t.structure
         ? `<div class="rv-section"><h4>B 线结构 ${t.analysis_stale ? '<span class="badge error">已过期</span>' : ""}</h4>${structureBox(t)}</div>`
         : ""}
       ${itemsBox(t)}
       ${t.error ? `<div class="err">${esc(t.error)}</div>` : ""}`;

  return `
    <article class="rv-card ${live ? "live" : ""} ${idle ? "idle" : ""}" data-turn-card="${t.id}">
      <div class="rv-card-top">
        <span class="rv-num">#${t.id}</span>
        <h3>${esc(t.seat)}</h3>
        <span class="rv-type">${esc(t.speech_type)} · ${SIDE_LABEL[t.side] || esc(t.side)}</span>
        <span class="rv-meta">
          ${t.transcript_manual ? '<span class="badge reviewed">手工修订</span>' : ""}
          <span class="badge ${t.status}">${STATUS_LABEL[t.status] || t.status}</span>
          <span class="hint">${durationLine(t)}</span>
        </span>
      </div>
      ${body}
    </article>`;
}

/* 轮询签名：不包含 server_now / 倒计时这类每秒都变的字段，
   否则每 3 秒会把整个列表重建一次，点和选中的按钮会被换掉。 */
function roomSig() {
  if (!room) return "";
  return JSON.stringify({
    motion: room.motion,
    phase: room.phase,
    plan: room.plan.map((t) => ({
      id: t.id, seat: t.seat, side: t.side, speech_type: t.speech_type,
      duration_sec: t.duration_sec, status: t.status, started_at: t.started_at,
      transcript: t.transcript, structure: t.structure, items: t.items,
      analysis_meta: t.analysis_meta, error: t.error,
      primary_take_id: t.primary_take_id, takes: t.takes,
      analysis_stale: !!t.analysis_stale,
      elapsed_sec: t.status === "recording" ? t.elapsed_sec : null,
    })),
  });
}

function render(force = false) {
  renderHeader();
  $("savePanel").classList.toggle("hidden", !room || !room.plan.length);
  const next = roomSig();
  if (!force && next === sig) return;
  sig = next;

  if (!room) {
    $("rvList").innerHTML = `<div class="rv-empty-box">
      还没有当前房间。回 <a href="/host">比赛界面</a> 开房并填轮次表。
    </div>`;
    return;
  }
  if (!room.plan.length) {
    $("rvList").innerHTML = `<div class="rv-empty-box">
      轮次表还是空的。回 <a href="/host">比赛界面</a> 填好并保存后再来复盘。
    </div>`;
    return;
  }
  $("rvList").innerHTML = room.plan.map(turnCard).join("");
}

async function refresh() {
  try {
    const body = await api("/api/current?view=host");
    room = body.room || null;
    $("rvConn").classList.add("hidden");
    render();
  } catch (e) {
    $("rvConn").textContent = `读取失败：${e.message}（每 3 秒重试）`;
    $("rvConn").classList.remove("hidden");
  }
}

// ---------------------------------------------------------------- 交互

async function callTurn(turnId, action, body) {
  if (busy) return;
  busy = true;
  try {
    const opts = { method: "POST" };
    if (body !== undefined) {
      opts.headers = { "Content-Type": "application/json" };
      opts.body = JSON.stringify(body);
    }
    room = await api(`/api/turns/${turnId}/${action}`, opts);
    render(true);
  } catch (e) {
    toast(e.message);
  } finally {
    busy = false;
  }
}

$("rvList").addEventListener("click", async (e) => {
  const analyze = e.target.closest("[data-analyze]");
  if (analyze) {
    const turn = getTurn(analyze.dataset.analyze);
    if (turn && !canAnalyze(turn)) {
      toast("发言太短（<20 词），B 线不做分析");
      return;
    }
    analyze.disabled = true;
    try {
      await api(`/api/turns/${analyze.dataset.analyze}/analyze`, { method: "POST" });
      toast("已排队分析（B 线）");
      await refresh();
    } catch (err) {
      toast(err.message);
    }
    return;
  }

  const review = e.target.closest("[data-review]");
  if (review) {
    const turn = getTurn(review.dataset.turn);
    const item = (turn?.items || []).find((x) => String(x.id) === review.dataset.item);
    if (!item) return;
    const action = review.dataset.review;
    const body = { action };
    if (action === "edit") {
      const issue = prompt("问题（取消=不改）", item.issue || "");
      const fix = prompt("改法（取消=不改）", item.fix || "");
      if (issue === null && fix === null) return;
      if (issue !== null) body.issue = issue;
      if (fix !== null) body.fix = fix;
    }
    await callTurn(review.dataset.turn, `items/${encodeURIComponent(review.dataset.item)}/review`, body);
    return;
  }

  const publish = e.target.closest("[data-publish]");
  if (publish) {
    const turn = getTurn(publish.dataset.publish);
    if (turn?.analysis_stale) {
      toast("转写已变，请重新分析后再发布");
      return;
    }
    if (!confirm("发布这一段的反馈给该席本人？")) return;
    await callTurn(publish.dataset.publish, "publish");
    toast("已发布给本席");
    return;
  }

  const primary = e.target.closest("[data-primary]");
  if (primary) {
    await callTurn(primary.dataset.turn, "primary", { take_id: primary.dataset.primary });
    toast("已切换主用 take");
    return;
  }

  const trim = e.target.closest("[data-trim]");
  if (trim) {
    const start = prompt("开头从第几秒开始保留？（0 = 不裁）", "0");
    if (start === null) return;
    const end = prompt("结尾保留到第几秒？（留空 = 到结尾）", "");
    if (end === null) return;
    const body = { take_id: trim.dataset.take, start_sec: Number(start) || 0 };
    if (String(end).trim() !== "") body.end_sec = Number(end);
    trim.disabled = true;
    trim.textContent = "裁切并转写中…";
    await callTurn(trim.dataset.trim, "trim", body);
    toast("已裁切并重新转写（主用已切换）");
    return;
  }

  const imp = e.target.closest("[data-import]");
  if (imp) {
    const input = $("rvList").querySelector(`input[data-file="${imp.dataset.import}"]`);
    if (input) input.click();
    return;
  }

  const retry = e.target.closest("[data-retry]");
  if (retry) {
    retry.disabled = true;
    retry.textContent = "重转中…";
    await callTurn(retry.dataset.turn, "retranscribe", { take_id: retry.dataset.retry });
  }
});

$("rvList").addEventListener("change", async (e) => {
  const input = e.target.closest("input[data-file]");
  if (!input) return;
  const file = input.files && input.files[0];
  if (!file) return;
  const turnId = input.dataset.file;
  const fd = new FormData();
  fd.append("file", file, file.name);
  fd.append("source", "phone");
  toast(`导入 ${file.name}（${Math.round(file.size / 1024)} KB）…`);
  try {
    const r = await api(`/api/turns/${turnId}/audio`, { method: "POST", body: fd });
    if (r.transcript) toast(`已导入并转写：${String(r.transcript).slice(0, 36)}…`);
    else if (r.error) toast(`已导入，但转写失败：${r.error}`);
    else toast("已导入");
    await refresh();
  } catch (err) {
    toast(`导入失败：${err.message}`);
  } finally {
    input.value = "";
  }
});

// ---------------------------------------------------------------- 保存结果

$("saveResultBtn").onclick = async () => {
  const btn = $("saveResultBtn");
  btn.disabled = true;
  $("saveHint").textContent = "保存中…";
  try {
    const r = await api("/api/results/save", { method: "POST" });
    $("saveOut").classList.remove("hidden");
    $("saveOut").innerHTML = `
      <span class="badge ready">已保存</span>
      <span class="hint">id <code>${esc(r.id)}</code></span>
      <a class="rv-dl" href="${esc(r.download_url)}" download>下载 zip</a>
      <span class="hint">${esc(r.b_status || "")}${r.files ? ` · ${r.files.length} 个文件` : ""}</span>`;
    $("saveHint").textContent = "已存到服务器；zip 里含 transcript.json / b.json / b.html";
  } catch (e) {
    $("saveOut").classList.remove("hidden");
    $("saveOut").innerHTML = `<span class="err">保存失败：${esc(e.message)}</span>`;
    $("saveHint").textContent = "保存失败";
  } finally {
    btn.disabled = false;
  }
};

refresh();
setInterval(refresh, 3000);
