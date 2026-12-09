/* 评委打分页：复用 debate judge 的 16 项 ScoringRubric。
 * 只保存每项分数 + 理由；不计算总分、不排名、不判断胜负。 */

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

let state = null;
let criteria = [];
let seats = [];
let drafts = {};          // seat -> {scores: {维度: 分数}, reason, comment}
let savedAt = {};         // seat -> epoch 秒
let dirty = {};           // seat -> bool
let active = null;

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  const text = await res.text();
  let body;
  try { body = text ? JSON.parse(text) : {}; } catch { body = { detail: text }; }
  if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
  return body;
}

function fmtTime(ts) {
  if (!ts) return "";
  const d = new Date(Number(ts) * 1000);
  if (Number.isNaN(d.getTime())) return "";
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getMonth() + 1}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function filledCount(seat) {
  const scores = (drafts[seat] || {}).scores || {};
  return criteria.filter((c) => scores[c.name] != null).length;
}

/* ---------------------------------------------------------------- 初始化 */

function initSeat(seat) {
  const entry = (state.entries && state.entries[seat]) || {};
  const scores = {};
  const raw = entry.scores || {};
  for (const c of criteria) {
    const v = raw[c.name];
    if (typeof v === "number" && c.levels.some((l) => l.score === v)) scores[c.name] = v;
  }
  drafts[seat] = {
    scores,
    reason: entry.reason || "",
    comment: entry.comment || "",
  };
  savedAt[seat] = entry.updated_at || null;
  dirty[seat] = false;
}

function renderHeader() {
  $("jMotion").textContent = state.motion || state.saved_motion || "未命名辩题";
  $("jMeta").textContent =
    `${criteria.length} 项评分维度 · ${seats.length} 个席位 · 来源：judge-debate ScoringRubric`;
  const warn = $("jMismatch");
  if (state.motion_mismatch) {
    warn.hidden = false;
    warn.textContent =
      `评分文件里还有另一场（${state.saved_motion}）的记录；本页只显示当前辩题的评分，不会混在一起。`;
  } else {
    warn.hidden = true;
  }
}

function renderSeats() {
  const nav = $("jSeats");
  if (!seats.length) { nav.innerHTML = ""; return; }
  nav.innerHTML = seats.map((seat) => {
    const done = !!savedAt[seat] && !dirty[seat] && filledCount(seat) > 0;
    return `<button type="button" class="jseat${seat === active ? " active" : ""}${done ? " done" : ""}"
      data-seat="${esc(seat)}" aria-pressed="${seat === active}">
      <span class="dot"></span>${esc(seat)}
    </button>`;
  }).join("");
}

function syncText() {
  if (!active || !drafts[active]) return;
  const reason = $("jReason").value;
  const comment = $("jComment").value;
  if (reason !== drafts[active].reason || comment !== drafts[active].comment) {
    drafts[active].reason = reason;
    drafts[active].comment = comment;
    dirty[active] = true;
    updateSavedLabel();
  } else {
    drafts[active].reason = reason;
    drafts[active].comment = comment;
  }
}

function selectSeat(seat) {
  if (seat === active) return;
  syncText();
  active = seat;
  renderSeats();
  renderPanel();
}

/* ---------------------------------------------------------------- 面板 */

function updateCount() {
  const n = filledCount(active);
  $("jCount").textContent = `已打分 ${n} / ${criteria.length}（不合计总分）`;
}

function updateSavedLabel() {
  if (!active) return;
  const el = $("jSaved");
  if (dirty[active]) {
    el.textContent = "有未保存的修改";
    el.className = "jsaved";
  } else if (savedAt[active]) {
    el.textContent = `已保存 ${fmtTime(savedAt[active])}`;
    el.className = "jsaved on";
  } else {
    el.textContent = "未保存";
    el.className = "jsaved";
  }
}

function renderPanel() {
  const panel = $("jPanel");
  const empty = $("jEmpty");
  if (!active) {
    panel.hidden = true;
    empty.hidden = false;
    return;
  }
  empty.hidden = true;
  panel.hidden = false;

  $("jSeatName").textContent = active;
  const d = drafts[active];
  $("jReason").value = d.reason || "";
  $("jComment").value = d.comment || "";

  const grid = $("jGrid");
  grid.innerHTML = criteria.map((c) => {
    const picked = d.scores[c.name];
    const levels = c.levels.map((lv) => `
      <button type="button" class="jlvl${picked === lv.score ? " sel" : ""}"
              data-criterion="${esc(c.name)}" data-score="${lv.score}"
              aria-pressed="${picked === lv.score}">
        <span class="s">${lv.score}</span>
        <span class="d">${esc(lv.description)}</span>
      </button>`).join("");
    return `
      <div class="jcard">
        <div class="jcard-head">
          <div class="jcard-name">${esc(c.name)}<span class="jcard-zh">${esc(c.label_zh || "")}</span></div>
          <div class="jcard-max">满分 ${esc(c.max_score)}</div>
        </div>
        <div class="jlevels">${levels}</div>
      </div>`;
  }).join("");

  updateCount();
  updateSavedLabel();
  $("jStatus").textContent = "";
  $("jStatus").className = "jstatus";
}

/* ---------------------------------------------------------------- 交互 */

$("jGrid").addEventListener("click", (ev) => {
  const btn = ev.target.closest(".jlvl");
  if (!btn || !active) return;
  const name = btn.dataset.criterion;
  const score = Number(btn.dataset.score);
  const d = drafts[active];
  if (d.scores[name] === score) {
    delete d.scores[name];               // 再点一次取消这一项
  } else {
    d.scores[name] = score;
  }
  dirty[active] = true;

  // 只更新这一张卡片的选中态，避免整页重绘丢焦点
  const card = btn.closest(".jcard");
  card.querySelectorAll(".jlvl").forEach((el) => {
    const on = d.scores[el.dataset.criterion] === Number(el.dataset.score);
    el.classList.toggle("sel", on);
    el.setAttribute("aria-pressed", String(on));
  });
  updateCount();
  updateSavedLabel();
});

$("jSeats").addEventListener("click", (ev) => {
  const btn = ev.target.closest(".jseat");
  if (!btn) return;
  selectSeat(btn.dataset.seat);
});

for (const id of ["jReason", "jComment"]) {
  $(id).addEventListener("input", () => {
    if (!active) return;
    dirty[active] = true;
    updateSavedLabel();
  });
}

$("jSave").addEventListener("click", async () => {
  if (!active) return;
  syncText();
  const btn = $("jSave");
  const status = $("jStatus");
  const seat = active;
  const d = drafts[seat];

  btn.disabled = true;
  status.className = "jstatus";
  status.textContent = "保存中…";
  try {
    const body = await api(`/api/judge/${encodeURIComponent(seat)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scores: d.scores,
        reason: d.reason || "",
        comment: d.comment || "",
      }),
    });
    savedAt[seat] = (body.entry && body.entry.updated_at) || (body.updated_at || null);
    dirty[seat] = false;
    status.className = "jstatus ok";
    status.textContent = "已保存。分数只留在服务器，B 页与观众页都不显示。";
    updateSavedLabel();
    renderSeats();
  } catch (e) {
    status.className = "jstatus err";
    status.textContent = `保存失败：${e.message}`;
  } finally {
    btn.disabled = false;
  }
});

/* ---------------------------------------------------------------- 启动 */

async function boot() {
  try {
    state = await api("/api/judge");
  } catch (e) {
    $("jMotion").textContent = `读取失败：${e.message}`;
    $("jEmpty").hidden = false;
    return;
  }
  criteria = (state.rubric && state.rubric.criteria) || [];
  seats = state.seats || [];
  renderHeader();

  if (!seats.length) {
    renderSeats();
    $("jPanel").hidden = true;
    $("jEmpty").hidden = false;
    return;
  }

  seats.forEach(initSeat);
  active = seats[0];
  renderSeats();
  renderPanel();
}

boot();
