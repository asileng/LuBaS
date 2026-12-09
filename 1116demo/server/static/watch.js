const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

let room = null;
let fetchedAt = 0;
let showAll = false;
let healthy = true;
let seatSig = "";
let txSig = "";
let nowSig = "";
let lastClock = "";

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  const text = await res.text();
  let body;
  try { body = text ? JSON.parse(text) : {}; } catch { body = { detail: text }; }
  if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
  return body;
}

function mmss(sec) {
  const total = Math.max(0, Math.ceil(sec - 1e-6));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function durationText(sec) {
  const n = Math.round(Number(sec) || 0);
  if (n < 60) return `共 ${n} 秒`;
  const m = n / 60;
  return `共 ${Number.isInteger(m) ? m : m.toFixed(1)} 分钟`;
}

/* ---------------------------------------------------------------- 顶部 */

function renderHeader() {
  const seats = (room && room.seats) || [];
  const entered = seats.filter((s) => s.entered).length;
  $("motion").textContent = room ? (room.motion || "未命名辩题") : "等待主持人开房";
  $("count").textContent = seats.length
    ? `${entered} / ${seats.length} 已进入`
    : "— / — 已进入";

  const sig = seats.map((s) => `${s.seat}:${s.entered ? 1 : 0}`).join("|");
  if (sig === seatSig) return;
  seatSig = sig;

  $("seatChips").innerHTML = seats.length
    ? seats.map((s) => `
      <div class="seat-chip ${s.entered ? "on" : ""}" title="${esc(s.seat)}${s.entered ? " 已进入" : " 未进入"}"
           aria-label="${esc(s.seat)}${s.entered ? " 已进入" : " 未进入"}">
        <span class="dot"></span><b>${esc(s.seat)}</b>
      </div>`).join("")
    : '<div class="empty">轮次表还没有席位。</div>';
}

/* ---------------------------------------------------------------- 中央 */

function seatEntered(seat) {
  const s = ((room && room.seats) || []).find((x) => x.seat === seat);
  return !!(s && s.entered);
}

function isCrossfire(t) {
  if (!t) return false;
  if (String(t.kind || "").toLowerCase() === "crossfire") return true;
  return /^(crossfire|交叉质询|cross-fire)$/i.test(String(t.speech_type || "").trim());
}

function typeLabel(t) {
  if (!isCrossfire(t)) return String(t.speech_type || "");
  return String(t.speech_type || "").toLowerCase() === "crossfire"
    ? "交叉质询" : `交叉质询 · ${t.speech_type}`;
}

function renderNowStatic() {
  const cur = room && room.current;
  const nxt = room && room.next;
  const phase = room && room.phase;
  // 席位未进入只作提示，不是门禁；crossfire 本来就不占席位。
  const waiting = !!nxt && !isCrossfire(nxt) && !seatEntered(nxt.seat);

  let sig;
  if (cur) sig = `cur:${cur.turn_id}:${cur.seat}:${cur.kind || ""}:${cur.speech_type}:${cur.status}:${cur.paused ? 1 : 0}`;
  else if (nxt) sig = `next:${nxt.turn_id}:${nxt.seat}:${nxt.kind || ""}:${nxt.speech_type}:${phase}:${waiting ? 0 : 1}`;
  else sig = `none:${phase}`;
  if (sig === nowSig) return;
  nowSig = sig;

  const card = $("nowCard");
  card.classList.remove("live", "paused", "done");

  if (cur) {
    card.classList.add("live");
    $("nowLabel").textContent = isCrossfire(cur) ? "当前交叉质询" : "当前发言";
    $("nowSeat").textContent = cur.seat;
    $("nowType").textContent = typeLabel(cur);
    if (cur.paused) {
      card.classList.add("paused");
      $("clockSub").textContent = cur.remaining_sec == null
        ? "已暂停"
        : `剩余 ${mmss(cur.remaining_sec)} · 计时已冻结`;
    } else if (cur.status === "recording") {
      $("clockSub").textContent = durationText(cur.duration_sec);
    } else {
      $("clockSub").textContent = "本段计时已结束";
    }
  } else if (nxt) {
    $("nowLabel").textContent = isCrossfire(nxt) ? "下一段 · 交叉质询" : "下一段";
    $("nowSeat").textContent = nxt.seat;
    $("nowType").textContent = typeLabel(nxt);
    $("clockSub").textContent = waiting
      ? `${nxt.seat} 还没进入（主持人仍可直接开始）`
      : (isCrossfire(nxt) ? "控台录音，等待主持人开始"
        : (phase === "paused" ? "已暂停，等待继续" : "等待主持人开始"));
  } else if (phase === "completed") {
    card.classList.add("done");
    $("nowLabel").textContent = "本场";
    $("nowSeat").textContent = "本场已结束";
    $("nowType").textContent = "";
    $("clockSub").textContent = "";
  } else {
    $("nowLabel").textContent = "当前发言";
    $("nowSeat").textContent = "等待开始";
    $("nowType").textContent = "";
    $("clockSub").textContent = room ? "主持人还没有开始计时" : "等待主持人开房";
  }
  lastClock = "";
  tickClock();
}

function tickClock() {
  const cur = room && room.current;
  const clock = $("bigClock");
  const prog = $("nowProgress").parentElement;
  if (!cur) {
    clock.hidden = true;
    prog.hidden = true;
    clock.classList.remove("danger", "paused");
    return;
  }
  clock.hidden = false;
  prog.hidden = false;

  let left = cur.remaining_sec;
  if (left == null) {
    clock.textContent = "--:--";
    clock.classList.remove("danger");
    return;
  }
  if (!cur.paused && cur.status === "recording" && healthy) {
    left -= (performance.now() - fetchedAt) / 1000;
  }
  left = Math.max(0, left);

  const text = cur.paused ? "已暂停" : mmss(left);
  if (text !== lastClock) {
    clock.textContent = text;
    lastClock = text;
  }
  clock.classList.toggle("danger", !cur.paused && left <= 60);
  clock.classList.toggle("paused", !!cur.paused);

  const dur = Number(cur.duration_sec) || 0;
  const pct = dur > 0 ? Math.min(100, Math.max(0, (dur - left) / dur * 100)) : 0;
  $("nowProgress").style.width = `${pct.toFixed(1)}%`;
}

/* ---------------------------------------------------------------- 转写 */

function txItem(t, clamp) {
  return `
    <article class="tx-item">
      <div class="tx-head">
        <b>${esc(t.seat)}</b>
        <span>${esc(typeLabel(t))}</span>
      </div>
      <p class="tx-text ${clamp ? "clamp" : ""}">${esc(t.text)}</p>
    </article>`;
}

function renderTranscripts(force = false) {
  const ts = (room && room.transcripts) || [];
  const sig = `${showAll ? 1 : 0}|${ts.map((t) => `${t.turn_id}:${t.seat}:${t.text}`).join("\u0001")}`;
  if (!force && sig === txSig) return;
  txSig = sig;

  const btn = $("toggleTx");
  btn.hidden = ts.length === 0;
  btn.textContent = showAll ? "收起" : "显示全文";

  if (!ts.length) {
    $("transcripts").innerHTML = '<div class="empty">还没有转写</div>';
    return;
  }

  if (showAll) {
    $("transcripts").innerHTML = ts.map((t) => txItem(t, false)).join("");
  } else {
    $("transcripts").innerHTML = txItem(ts[ts.length - 1], true);
  }
}

/* ---------------------------------------------------------------- 渲染 */

function render() {
  renderHeader();
  renderNowStatic();
  renderTranscripts();
  tickClock();
}

async function refresh() {
  try {
    const body = await api("/api/current?view=audience");
    room = body.room || null;
    fetchedAt = performance.now();
    if (!healthy) {
      healthy = true;
      $("conn").hidden = true;
      nowSig = "";
    }
    render();
  } catch (e) {
    healthy = false;
    $("conn").hidden = false;
    $("motion").textContent = `读取失败：${e.message}`;
  }
  refreshB();
}

/* 辩论结束或已有 B 结构时，给一个「查看 B 分析」入口；不拉取任何分数。 */
let bReady = false;
let bCheckedAt = -1e9;
async function refreshB() {
  const now = performance.now();
  if (now - bCheckedAt < 4000) return;
  bCheckedAt = now;
  try {
    const body = await api("/api/b/status");
    const ready = !!(body && (body.ready || body.phase === "completed"));
    if (ready !== bReady) {
      bReady = ready;
      $("bLink").hidden = !ready;
    }
  } catch {
    /* 入口失败不影响观众页主视图 */
  }
}

$("toggleTx").addEventListener("click", () => {
  showAll = !showAll;
  renderTranscripts(true);
});

async function loop() {
  await refresh();
  setTimeout(loop, 1000);
}

setInterval(tickClock, 250);
loop();
