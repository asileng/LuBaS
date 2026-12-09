/* 房间档案：列表 / 详情（只读）。不切换房间，除非点「载入为当前房间」。 */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

const match = location.pathname.match(/^\/rooms\/([0-9A-Fa-f]{6})\/?$/);
const roomId = match ? match[1].toUpperCase() : "";

function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove("show"), 2800);
}

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  const text = await res.text();
  let body;
  try { body = text ? JSON.parse(text) : {}; } catch { body = { detail: text }; }
  if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
  return body;
}

function when(ts) {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  return d.toLocaleString("zh-CN", { hour12: false });
}

/* ---------------------------------------------------------------- 列表 */
async function renderList() {
  $("listBox").classList.remove("hidden");
  $("detailBox").classList.add("hidden");
  try {
    const body = await api("/api/rooms");
    const rooms = body.rooms || [];
    $("listCount").textContent = `${rooms.length} 个`;
    if (!rooms.length) {
      $("roomList").innerHTML = '<div class="ar-empty">还没有归档房间。去主持人页开一个吧。</div>';
      return;
    }
    $("roomList").innerHTML = rooms.map((r) => `
      <div class="ar-card">
        <div class="ar-top">
          <span class="ar-id">${esc(r.id)}</span>
          <b>${esc(r.name || r.motion || "未命名房间")}</b>
          <span class="badge ${r.phase}">${esc(r.phase)}</span>
          ${r.no_checkin ? '<span class="badge ready">免进入</span>' : ""}
        </div>
        <div class="hint">${esc(r.motion)}</div>
        <div class="ar-stats">
          <span>保存 ${when(r.saved_at)}</span>
          <span>${r.turns} 段</span>
          <span>${r.transcripts} 份转写</span>
          <span>${r.analyses} 份分析</span>
        </div>
        <div class="ar-actions">
          <a class="hint" href="/rooms/${esc(r.id)}">查看转写 / 分析 →</a>
          <button class="tiny" data-load="${esc(r.id)}">载入为当前房间</button>
          <button class="tiny danger" data-del="${esc(r.id)}">删除档案</button>
        </div>
      </div>`).join("");
  } catch (e) {
    $("roomList").innerHTML = `<div class="ar-empty">读取失败：${esc(e.message)}</div>`;
  }
}

/* ---------------------------------------------------------------- 详情 */
function conclusionOf(s) {
  const step4 = s.step4_conclusion_identification || {};
  let c = step4.main_conclusion_text || step4.conclusion || "";
  if (!c && step4.main_conclusion_id) {
    const comp = (s.step1_argumentative_components || []).find(
      (x) => String(x.id) === String(step4.main_conclusion_id));
    c = comp?.text || "";
  }
  return c;
}

function turnHtml(t) {
  const meta = t.analysis_meta || {};
  const concl = t.structure ? conclusionOf(t.structure) : "";
  const items = t.items || [];
  return `
    <div class="ar-turn">
      <div class="ar-top">
        <span class="ar-id">#${t.id}</span>
        <h3>${esc(t.seat)}</h3>
        <span class="hint">${esc(t.speech_type)} · ${esc(t.side)}</span>
        <span class="badge ${t.status}">${esc(t.status)}</span>
      </div>
      <div class="ar-kv">
        ${t.structure
          ? `B 结构：${(meta.steps_ok || []).length}/12 步 · 组件 ${(t.structure.step1_argumentative_components || []).length}${concl ? ` · 主结论：${esc(concl)}` : ""}`
          : "B 结构：未分析"}
      </div>
      <div class="ar-text">${t.transcript ? esc(t.transcript) : "（没有转写文本）"}</div>
      ${items.length ? `<div>${items.map((i) => `
        <div class="ar-item">
          ${i.issue ? `<div>${esc(i.issue)}</div>` : ""}
          ${i.fix ? `<div class="ar-fix">改：${esc(i.fix)}</div>` : ""}
        </div>`).join("")}</div>` : ""}
    </div>`;
}

async function renderDetail() {
  $("listBox").classList.add("hidden");
  $("detailBox").classList.remove("hidden");
  try {
    const body = await api(`/api/rooms/${encodeURIComponent(roomId)}`);
    const r = body.room;
    $("arTitle").textContent = r.name || r.motion || "房间";
    $("arMeta").textContent = `${r.id} · ${when(r.saved_at)} · ${r.plan.length} 段`;
    const turns = r.plan || [];
    $("arTurns").innerHTML = turns.length
      ? turns.map(turnHtml).join("")
      : '<div class="ar-empty">这个房间没有轮次。</div>';
    const detached = r.detached || [];
    $("detachedBox").classList.toggle("hidden", !detached.length);
    $("arDetached").innerHTML = detached.map((d) => `
      <div class="ar-turn">
        <div class="ar-top"><span class="ar-id">#${esc(d.id)}</span><h3>${esc(d.seat)}</h3></div>
        <div class="ar-text">${esc(d.transcript || "（没有转写文本）")}</div>
      </div>`).join("");
  } catch (e) {
    $("arTurns").innerHTML = `<div class="ar-empty">读取失败：${esc(e.message)}</div>`;
  }
}

/* ---------------------------------------------------------------- 交互 */
async function loadRoom(id) {
  if (!confirm("载入为当前房间？旧房间会先自动归档，数据不会丢。")) return;
  try {
    await api(`/api/rooms/${encodeURIComponent(id)}/open`, { method: "POST" });
    location.href = "/host?edit=1";
  } catch (e) { toast(e.message); }
}

document.addEventListener("click", async (e) => {
  const load = e.target.closest("[data-load]");
  if (load) return loadRoom(load.dataset.load);
  const del = e.target.closest("[data-del]");
  if (del) {
    if (!confirm("删除这份档案？当前活动房间不受影响。")) return;
    try {
      await api(`/api/rooms/${encodeURIComponent(del.dataset.del)}`, { method: "DELETE" });
      toast("档案已删除");
      renderList();
    } catch (err) { toast(err.message); }
    return;
  }
  if (e.target === $("loadBtn")) return loadRoom(roomId);
});

$("refreshBtn").onclick = () => (roomId ? renderDetail() : renderList());
(roomId ? renderDetail() : renderList());
