/* 主持人 / 裁判页：设置界面 ↔ 比赛界面。
 *
 * 「开放」只由轮次表决定：plan 里有席位（phase 不是 configuring）才算开放。
 * 设置界面负责辩题 + 轮次表；比赛界面只负责计时、顺序和本段转写状态。
 * 完整转写 / B 线结构 / items 审阅在 /static/review.html（复盘页）。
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
const PHASE_LABEL = {
  configuring: "配置中", ready: "待开始", running: "进行中",
  paused: "已暂停", completed: "全部结束",
};
/* 席位 / 类型 / 时长都是自由输入；常用提示放在 room.html 的 datalist 里。 */
const SIDE_LABEL = { gov: "gov 正方", opp: "opp 反方" };

function isCrossfire(t) {
  if (!t) return false;
  if (String(t.kind || "").toLowerCase() === "crossfire") return true;
  return /^(crossfire|交叉质询|cross-fire)$/i.test(String(t.speech_type || "").trim());
}

const SPEECH = (seat, side, speech_type, duration_sec) =>
  ({ seat, side, speech_type, duration_sec, kind: "speech" });
const CROSSFIRE = (seat, side, duration_sec) =>
  ({ seat, side, speech_type: "crossfire", duration_sec, kind: "crossfire" });

const TEMPLATES = {
  "8": [
    SPEECH("OG1", "gov", "立论", 420), SPEECH("OO1", "opp", "立论", 420),
    SPEECH("OG2", "gov", "反驳", 420), SPEECH("OO2", "opp", "反驳", 420),
    SPEECH("CG1", "gov", "extension", 240), SPEECH("CO1", "opp", "extension", 240),
    SPEECH("CG2", "gov", "extension", 240), SPEECH("CO2", "opp", "总结", 240),
  ],
  "4": [
    SPEECH("OG1", "gov", "立论", 420), SPEECH("OO1", "opp", "立论", 420),
    SPEECH("OG2", "gov", "反驳", 420), SPEECH("OO2", "opp", "反驳", 420),
  ],
  /* PF：同一辩手多次发言；crossfire 只计时 + 控台录音，全部时长可改。 */
  "pf": [
    SPEECH("PRO1", "gov", "立论", 240),
    SPEECH("CON1", "opp", "立论", 240),
    CROSSFIRE("PRO1 × CON1", "gov", 180),
    SPEECH("PRO2", "gov", "反驳", 240),
    SPEECH("CON2", "opp", "反驳", 240),
    CROSSFIRE("PRO2 × CON2", "opp", 120),
    SPEECH("PRO1", "gov", "总结", 120),
    SPEECH("CON1", "opp", "总结", 120),
    CROSSFIRE("PRO1+PRO2 × CON1+CON2", "gov", 180),
    SPEECH("PRO2", "gov", "final focus", 120),
    SPEECH("CON2", "opp", "final focus", 120),
  ],
};

let room = null;
let draft = [];
let dirty = false;
let settingsDirty = false;
let tableSig = "";
let orderSig = "";
let seatSig = "";
let statusSig = "";
let fetchedAt = 0;
const qs = new URLSearchParams(location.search);
let view = qs.get("edit") === "1" ? "edit" : "auto";  // 从档案载入后可直接进设置页重排
let busy = false;

const mic = {
  stream: null, recorder: null, take: null,
  chunks: [], mime: "", audioCtx: null, raf: 0,
  starting: false,
};

// ---------------------------------------------------------------- 基础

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
  const s = Math.max(0, Math.ceil(Number(sec) || 0));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

/* 开放 = 轮次表里已经有席位。没有 plan 的房间只是「设置中」，
   entry 页不会出现席位，watch 页也拿不到 seats。 */
function isOpen(r) {
  return !!r && r.plan.length > 0 && r.phase !== "configuring";
}

function locked() {
  return !!room && room.plan.some((t) => t.started_at != null);
}

function allStarted() {
  return !!room && room.plan.length > 0 && room.plan.every((t) => t.started_at != null);
}

function canEndDebate() {
  // 无固定时间线：有轮次就能随时结束 / 去看 B 图。
  return !!room && room.plan.length > 0;
}

function activeTurn() {
  return room?.plan.find((t) => t.status === "recording") || null;
}

function nextTurn() {
  return room?.plan.find((t) => t.id === room.next_turn_id) || null;
}

/* 席位进入情况：只看 plan 里的席位（不显示姓名）。 */
function planSeats() {
  // crossfire 是双方同时发言，不占席位，也不该出现在「进入」统计里。
  return room ? [...new Set(room.plan.filter((t) => !isCrossfire(t)).map((t) => t.seat))] : [];
}

function seatEntered(seat) {
  // 免进入模式：所有席位都视为「已就位」，不再提示未进入。
  if (room && room.no_checkin) return true;
  return !!(room && room.occupants && room.occupants[seat]);
}

function enteredSeatCount() {
  return planSeats().filter((s) => seatEntered(s)).length;
}

function fromTurn(t) {
  return { id: t.id, seat: t.seat, side: t.side, speech_type: t.speech_type,
    duration_sec: t.duration_sec, kind: t.kind || (isCrossfire(t) ? "crossfire" : "speech") };
}

// ---------------------------------------------------------------- 麦克风

function pickMime() {
  const list = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
  return list.find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || "";
}

async function ensureMic() {
  if (mic.stream && mic.stream.active) return mic.stream;
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error("当前浏览器/环境不给麦克风（需要 HTTPS 或 localhost）");
  }
  mic.stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  });
  return mic.stream;
}

function startMeter(stream) {
  stopMeter();
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) return;
  mic.audioCtx = new AC();
  const src = mic.audioCtx.createMediaStreamSource(stream);
  const analyser = mic.audioCtx.createAnalyser();
  analyser.fftSize = 512;
  src.connect(analyser);
  const buf = new Uint8Array(analyser.fftSize);
  const loop = () => {
    if (!mic.audioCtx) return;
    analyser.getByteTimeDomainData(buf);
    let peak = 0;
    for (const v of buf) peak = Math.max(peak, Math.abs(v - 128));
    const el = $("micLevel");
    if (el) el.style.width = `${Math.min(100, (peak / 128) * 220)}%`;
    mic.raf = requestAnimationFrame(loop);
  };
  loop();
}

function stopMeter() {
  cancelAnimationFrame(mic.raf);
  if (mic.audioCtx) {
    try { mic.audioCtx.close(); } catch { /* ignore */ }
    mic.audioCtx = null;
  }
  const el = $("micLevel");
  if (el) el.style.width = "0";
}

function stopTracks() {
  if (mic.stream) {
    mic.stream.getTracks().forEach((t) => t.stop());
    mic.stream = null;
  }
}

async function beginTake(turnId) {
  let stream;
  try {
    stream = await ensureMic();
  } catch (e) {
    $("micState").textContent = `控制台未录音：${e.message}`;
    return false;
  }
  const takeId = (crypto.randomUUID && crypto.randomUUID())
    || `t${Date.now()}-${Math.random().toString(16).slice(2)}`;
  const mime = pickMime();
  const chunks = [];
  const take = { turnId, takeId, discard: false };
  let rec;
  try {
    rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  } catch (e) {
    stopTracks();
    $("micState").textContent = `控制台未录音：${e.message}`;
    return false;
  }
  rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
  rec.onstop = () => { if (!take.discard) uploadTake(turnId, takeId, mime, chunks); };
  rec.start(1000);
  Object.assign(mic, { recorder: rec, take, chunks, mime });
  startMeter(stream);
  $("micState").textContent = `录音中 #${turnId} · ${takeId.slice(0, 8)}`;
  return true;
}

function stopTake(discard = false) {
  const rec = mic.recorder;
  if (!rec) return;
  if (mic.take) mic.take.discard = !!discard;
  mic.recorder = null;
  try { rec.stop(); } catch { /* ignore */ }
  stopMeter();
  stopTracks();
  $("micState").textContent = discard ? "已放弃这段录音" : "已停止，上传中…";
}

async function uploadTake(turnId, takeId, mime, chunks) {
  const blob = new Blob(chunks, { type: mime || "audio/webm" });
  if (!blob.size) {
    $("micState").textContent = "没有录到音频";
    return;
  }
  const ext = (blob.type || "").includes("mp4") ? "mp4" : "webm";
  const fd = new FormData();
  fd.append("file", blob, `take.${ext}`);
  fd.append("source", "console");
  fd.append("take_id", takeId);
  $("micState").textContent = `上传中 #${turnId}…`;
  try {
    const r = await api(`/api/turns/${turnId}/audio`, { method: "POST", body: fd });
    $("micState").textContent = r.transcript
      ? `转写完成 #${turnId}`
      : `已落盘，转写失败：${r.error || "未知原因"}`;
    await refresh();
  } catch (e) {
    $("micState").textContent = `上传失败：${e.message}`;
    toast(e.message);
  }
}

// ---------------------------------------------------------------- 轮次操作

async function startTurnById(id) {
  if (mic.starting) return false;
  // 任意段可开始：先收掉当前录音 / 计时，再开目标段。
  if (mic.recorder) stopTake(false);
  const active = activeTurn();
  if (active && active.id !== id && !(await stopTurnById(active.id))) return false;
  mic.starting = true;
  // 交叉质询是双方同时说话，按约定用控台麦克风录音；即使没勾选也录。
  const needConsole = isCrossfire(room?.plan.find((t) => t.id === id));
  const wantConsole = $("consoleRec").checked || needConsole;
  const micOk = wantConsole ? await beginTake(id) : false;
  try {
    room = await api(`/api/turns/${id}/start`, { method: "POST" });
    fetchedAt = performance.now();
    mic.starting = false;
    if (!micOk) $("micState").textContent = "仅控场：控制台未录音";
    render();
    return true;
  } catch (e) {
    mic.starting = false;
    if (micOk) stopTake(true);
    toast(e.message);
    await refresh();   // 409：席位被释放/接管或轮次已变，立刻对齐服务端
    return false;
  }
}

async function stopTurnById(id) {
  try {
    room = await api(`/api/turns/${id}/stop`, { method: "POST" });
    fetchedAt = performance.now();
  } catch (e) {
    toast(e.message);
    render();
    return false;
  }
  if (mic.recorder && mic.take?.turnId === id) stopTake(false);
  render();
  return true;
}

async function togglePause() {
  const active = activeTurn();
  if (!active) return;
  const act = active.paused_at != null ? "resume" : "pause";
  try {
    room = await api(`/api/turns/${active.id}/${act}`, { method: "POST" });
    fetchedAt = performance.now();
    render();
  } catch (e) { toast(e.message); }
}

/* 主按钮：没有在计时 → 开始下一条；在计时 → 结束本条并立刻开始下一条。 */
async function advance() {
  if (busy) return;
  const active = activeTurn();
  const next = nextTurn();
  if (!active && !next) return;
  busy = true;
  try {
    if (active && !(await stopTurnById(active.id))) return;
    const after = nextTurn();
    if (after) await startTurnById(after.id);
    else toast("没有下一段了；可以结束辩论");
  } finally {
    busy = false;
    if (room) renderControls();
  }
}

function maybeStopStale() {
  if (!room || !mic.recorder || mic.starting) return;
  const tid = mic.take?.turnId;
  const t = room.plan.find((x) => x.id === tid);
  if (!t || t.status !== "recording") stopTake(false);
}

// ---------------------------------------------------------------- 数据

async function refresh() {
  try {
    const body = await api("/api/current?view=host");
    room = body.room || null;
    fetchedAt = performance.now();
    render();
  } catch (e) {
    if (!room) $("micState").textContent = `读取失败：${e.message}`;
  }
}

// ---------------------------------------------------------------- 渲染

function render() {
  const has = !!room;
  $("openBox").classList.toggle("hidden", has);
  $("roomBox").classList.toggle("hidden", !has);

  if (!has) {
    $("motionView").textContent = "还没有当前房间";
    $("phaseBadge").textContent = "—";
    $("phaseBadge").className = "badge idle";
    $("openBadge").textContent = "未开放";
    $("openBadge").className = "badge closed";
    $("reviewLink").classList.add("hidden");
    $("closeBtn").classList.add("hidden");
    $("setupBox").classList.add("hidden");
    $("matchBox").classList.add("hidden");
    draft = [];
    dirty = false;
    tableSig = "";
    orderSig = "";
    seatSig = "";
    statusSig = "";
    $("planBody").innerHTML = "";
    $("planSummary").textContent = "";
    return;
  }

  maybeStopStale();

  const open = isOpen(room);
  const showSetup = !open || view === "edit";

  $("motionView").textContent = room.motion || "未命名辩题";
  $("phaseBadge").textContent = PHASE_LABEL[room.phase] || room.phase;
  $("phaseBadge").className = `badge ${
    room.phase === "running" ? "recording"
      : room.phase === "paused" ? "uploading"
        : room.phase === "completed" ? "ready" : "idle"}`;
  $("openBadge").textContent = open ? "已开放" : "未开放";
  $("openBadge").className = `badge ${open ? "open" : "closed"}`;
  $("reviewLink").classList.toggle("hidden", !open);
  $("closeBtn").classList.remove("hidden");
  $("roomIdBadge").textContent = room.id || "—";
  if (document.activeElement !== $("nameInput")) $("nameInput").value = room.name || "";
  if (document.activeElement !== $("noCheckinBtn")) {
    $("noCheckinBtn").checked = !!room.no_checkin;
  }

  $("setupBox").classList.toggle("hidden", !showSetup);
  $("matchBox").classList.toggle("hidden", showSetup);
  $("backToMatchBtn").classList.toggle("hidden", !(open && showSetup));
  // 无固定时间线：任何时候都能回设置页增删行 / 改辩题，数据由后端按 id 保留。
  $("editBtn").classList.toggle("hidden", !open);
  $("addRowBtn").disabled = false;
  $("templateBtn").disabled = false;

  // ------------------------------------------------ 设置界面
  $("settingsHint").textContent = "可随时增删行 / 改席位 / 改时长；已有录音、转写和分析会按段落保留。";
  if (!settingsDirty && document.activeElement !== $("motionInput")) {
    $("motionInput").value = room.motion;
  }
  $("motionInput").disabled = false;
  $("saveSettingsBtn").disabled = false;

  const sig = room.plan.map((t) => t.id).join(",");
  if (!dirty && (sig !== tableSig || draft.length !== room.plan.length)) {
    draft = room.plan.map(fromTurn);
    tableSig = sig;
    drawTable();
  }
  updatePlanSummary();
  if (!dirty) updateRows();

  if (showSetup) return;

  // ------------------------------------------------ 比赛界面
  renderStage();
  renderOrder();
  renderSeats();
  renderTurnStatus();
  renderControls();
  tickClock();
}

function updatePlanSummary() {
  if (!room) return;
  $("planSummary").textContent = `${draft.length} 段 · ${isOpen(room) ? "已开放" : "未开放"}`;
}

function typeLabel(t) {
  if (!isCrossfire(t)) return String(t.speech_type || "");
  return String(t.speech_type || "").toLowerCase() === "crossfire"
    ? "交叉质询" : `交叉质询 · ${t.speech_type}`;
}

function textInput(field, value, placeholder) {
  return `<input type="text" list="${field}Choices" data-f="${field}" value="${esc(value ?? "")}" placeholder="${esc(placeholder || "")}">`;
}

function selectHtml(field, values, current, placeholder, disabled, labels) {
  const cur = current === null || current === undefined ? "" : String(current);
  const vals = values.map((v) => String(v));
  const legacy = cur !== "" && !vals.includes(cur);
  const out = [];
  if (placeholder) {
    out.push(`<option value="" ${cur === "" ? "selected" : ""}>${placeholder}</option>`);
  }
  if (legacy) {
    out.push(`<option value="${esc(cur)}" selected>${esc(cur)}（现有）</option>`);
  }
  for (const v of vals) {
    const text = labels && labels[v] ? labels[v] : v;
    out.push(`<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(text)}</option>`);
  }
  return `<select data-f="${field}" ${disabled ? "disabled" : ""}>${out.join("")}</select>`;
}

function drawTable() {
  $("planBody").innerHTML = draft.map((r, i) => `
    <tr data-idx="${i}" class="${isCrossfire(r) ? "crossfire-row" : ""}">
      <td class="idx">${i + 1}<button class="tiny del" data-del="${i}" title="删除本行">×</button></td>
      <td>${textInput("seat", r.seat, "席位")}</td>
      <td>${selectHtml("side", ["gov", "opp"], r.side, "", false, SIDE_LABEL)}</td>
      <td>${textInput("speech_type", r.speech_type, "类型")}</td>
      <td class="cross-cell"><input type="checkbox" data-f="crossfire" ${isCrossfire(r) ? "checked" : ""} title="交叉质询：计时 + 控台录音"></td>
      <td><input type="number" min="1" step="1" list="durationChoices" data-f="duration_sec" value="${esc(r.duration_sec)}" placeholder="秒"></td>
      <td><span class="badge idle" data-status>—</span></td>
      <td class="cell-remaining" data-remaining>—</td>
    </tr>`).join("");
  updatePlanSummary();
}

function updateRows() {
  if (!room) return;
  $("planBody").querySelectorAll("tr[data-idx]").forEach((tr, i) => {
    const t = room.plan[i];
    if (!t) return;
    const badge = tr.querySelector("[data-status]");
    if (badge) {
      badge.textContent = STATUS_LABEL[t.status] || t.status;
      badge.className = `badge ${t.status}`;
    }
    tr.classList.toggle("recording-row", t.status === "recording");
    const rem = tr.querySelector("[data-remaining]");
    if (rem) {
      rem.textContent = t.status === "recording"
        ? fmt(t.remaining_sec ?? 0)
        : (t.started_at != null ? "—" : fmt(t.duration_sec));
    }
  });
}

// ---------------------------------------------------------------- 比赛界面

function renderStage() {
  const active = activeTurn();
  const next = nextTurn();
  const stage = $("stage");
  stage.classList.remove("live", "paused", "done");

  let seat = "—";
  let type = "";
  let label = "未开始";
  let runLabel = "待开始";
  let runCls = "idle";
  let baseSec = null;

  if (active) {
    const paused = active.paused_at != null;
    stage.classList.add("live");
    if (paused) stage.classList.add("paused");
    seat = active.seat;
    type = typeLabel(active);
    label = paused
      ? `已暂停 · 剩余 ${fmt(active.remaining_sec ?? 0)}`
      : `第 ${active.id} 段 · 共 ${fmt(active.duration_sec)}`;
    runLabel = paused ? "已暂停" : "进行中";
    runCls = paused ? "uploading" : "recording";
    baseSec = Number(active.remaining_sec ?? 0);
  } else if (next) {
    seat = next.seat;
    type = typeLabel(next);
    label = `第 ${next.id} 段 · 未开始`;
    runLabel = "待开始";
    runCls = "idle";
    baseSec = Number(next.duration_sec ?? 0);
  } else if (room.plan.length) {
    stage.classList.add("done");
    seat = "本场结束";
    type = "";
    label = `${room.plan.length} 段全部走完`;
    runLabel = "全部结束";
    runCls = "ready";
    baseSec = 0;
  }

  $("nowSeat").textContent = seat;
  $("nowType").textContent = type || "";
  $("nowLabel").textContent = active
    ? (isCrossfire(active) ? "当前交叉质询" : "当前发言")
    : (next ? (isCrossfire(next) ? "下一段 · 交叉质询" : "下一段") : "本场");
  $("runBadge").textContent = runLabel;
  $("runBadge").className = `badge ${runCls}`;
  $("bigTimerLabel").textContent = label;
  $("turnProgress").style.width = "0%";

  const big = $("bigTimer");
  big.textContent = active && active.paused_at != null
    ? "已暂停"
    : (baseSec == null ? "--:--" : fmt(baseSec));
  big.className = "h-clock";
  if (active && active.paused_at != null) big.classList.add("frozen");
  else if (active && baseSec != null && baseSec <= 60) big.classList.add("danger");
}

function renderOrder() {
  const plan = room.plan;
  const active = activeTurn();
  const nextId = room.next_turn_id;
  const sig = plan.map((t) => `${t.id}:${t.seat}:${t.speech_type}:${isCrossfire(t) ? "X" : "S"}:${t.status}:${t.started_at != null ? 1 : 0}:${seatEntered(t.seat) ? 1 : 0}`).join("|")
    + `|${active ? active.id : ""}|${nextId}`;
  $("orderSummary").textContent = `${plan.length} 段`;
  if (sig === orderSig) return;
  orderSig = sig;

  $("orderList").innerHTML = plan.map((t, i) => {
    const isActive = active && t.id === active.id;
    const isNext = !active && t.id === nextId;
    const done = t.started_at != null && !isActive;
    const waiting = t.started_at == null && !isCrossfire(t) && !seatEntered(t.seat);
    const remain = isActive
      ? (t.paused_at != null ? "已暂停" : fmt(t.remaining_sec ?? 0))
      : (t.started_at != null
        ? fmt(t.elapsed_sec ?? t.duration_sec)
        : (waiting ? "未进入" : fmt(t.duration_sec)));
    return `
      <li class="h-order-row ${isActive ? "on" : ""} ${isNext ? "next" : ""} ${done ? "done" : ""} ${waiting ? "waiting" : ""} ${isCrossfire(t) ? "crossfire" : ""}" data-turn="${t.id}">
        <span class="h-order-idx">${i + 1}</span>
        <span class="h-order-seat">${esc(t.seat)}</span>
        <span class="h-order-type" title="${esc(t.speech_type)}">${esc(typeLabel(t))}</span>
        <span class="h-order-remain">${remain}</span>
      </li>`;
  }).join("");
}

function renderSeats() {
  const seats = planSeats();
  const noCheckin = !!(room && room.no_checkin);
  const occ = room?.occupants || {};
  const entered = seats.filter((s) => seatEntered(s));
  const missing = seats.filter((s) => !seatEntered(s));
  const sig = `${noCheckin ? "N" : "C"}|${seats.map((s) => `${s}:${occ[s] ? occ[s].source : "off"}`).join("|")}`;
  $("seatCount").textContent = noCheckin
    ? `免进入 · ${seats.length} 个席位直链`
    : `${entered.length} / ${seats.length} 已进入`;
  $("seatMissing").textContent = noCheckin
    ? "免学生进入已开启：点 ↗ 直链即可录音；主持人仍可手动切换上方席位状态。"
    : (seats.length
      ? (missing.length ? `还没进入：${missing.join("、")}` : "全部席位都已进入")
      : "");
  if (sig === seatSig) return;
  seatSig = sig;
  $("seatChips").innerHTML = seats.map((s) => {
    const o = occ[s];
    const label = o ? (o.source === "host" ? "主持" : "学生") : "离线";
    const chip = `<button class="h-seat-chip ${o ? "on" : ""}" data-presence="${esc(s)}"
        title="点击切换 ${esc(s)} 的在线状态（当前 ${label}）">
        <span class="dot"></span>${esc(s)} · ${label}
      </button>`;
    return noCheckin
      ? `${chip}<a class="h-seat-chip" href="/seat?seat=${encodeURIComponent(s)}" target="_blank" title="席位直链">↗</a>`
      : chip;
  }).join("");
}

function takeState(t) {
  const takes = t.takes || [];
  if (takes.some((k) => k.status === "transcribed")) {
    return { label: "已转写", cls: "ready" };
  }
  if (takes.some((k) => ["pending", "stored", "transcribing"].includes(k.status))) {
    return { label: "转写中", cls: "transcribing" };
  }
  const bad = takes.find((k) => k.status === "error" || k.status === "too_short");
  if (bad) {
    return {
      label: bad.status === "too_short" ? "音频太短" : "转写失败",
      cls: "error",
      detail: bad.error || "",
    };
  }
  if (t.status === "recording") return { label: "计时中，未上传", cls: "recording" };
  return { label: "没有音频", cls: "idle" };
}

function renderTurnStatus() {
  const plan = room.plan;
  const active = activeTurn();
  const started = plan.filter((t) => t.started_at != null);
  const target = active || started[started.length - 1] || null;
  const box = $("turnStatus");
  const sig = target
    ? `${target.id}:${target.status}:${target.paused_at != null ? 1 : 0}:${(target.takes || []).length}:${(target.items || []).length}:${target.analysis_stale ? 1 : 0}:${(target.takes || []).map((k) => k.status).join(",")}`
    : "none";
  if (sig === statusSig) return;
  statusSig = sig;

  if (!target) {
    box.innerHTML = `还没有开始。点「开始」进入第 ${room.next_turn_id ?? 1} 段。`;
    return;
  }

  const st = takeState(target);
  const takes = target.takes || [];
  const items = (target.items || []).length;
  const extra = [];
  if (takes.length) extra.push(`${takes.length} 段录音`);
  if (items) extra.push(`B 线 ${items} 条反馈`);

  box.innerHTML = `
    <div class="h-status-line">
      <b>#${target.id} ${esc(target.seat)}</b>
      <span class="badge ${st.cls}">${esc(st.label)}</span>
      ${extra.length ? `<span class="hint">${esc(extra.join(" · "))}</span>` : ""}
      ${st.detail ? `<div class="err">${esc(st.detail)}</div>` : ""}
      ${target.analysis_stale
        ? `<div class="hint"><span class="badge error">转写已变</span> 转写已变，请重新分析（去复盘页）。</div>`
        : ""}
      <span class="hint">全文与 B 线审阅在 <a href="/static/review.html">复盘页</a>。</span>
    </div>`;
}

function renderControls() {
  const active = activeTurn();
  const next = nextTurn();
  // 席位进入只作提示，不是门禁：主持人点错手滑时也能继续。
  const notEntered = !!next && !isCrossfire(next) && !seatEntered(next.seat);
  const btn = $("nextBtn");
  const pause = $("pauseBtn");
  const end = $("endDebateBtn");
  const hint = $("endHint");
  const gate = $("seatGate");

  if (active) {
    if (next) {
      btn.textContent = notEntered ? `下一个 · ${next.seat}（未进入）` : "下一个";
      btn.disabled = busy;
    } else {
      btn.textContent = "下一个";
      btn.disabled = true;
    }
    pause.textContent = active.paused_at != null ? "继续" : "暂停";
    pause.disabled = busy;
  } else if (next) {
    btn.textContent = notEntered
      ? `开始第 ${next.id} 段 · ${next.seat}（未进入）`
      : `开始第 ${next.id} 段 · ${next.seat}`;
    btn.disabled = busy;
    pause.textContent = "暂停";
    pause.disabled = true;
  } else {
    btn.textContent = "开始";
    btn.disabled = true;
    pause.textContent = "暂停";
    pause.disabled = true;
  }

  if (notEntered) {
    gate.classList.remove("hidden");
    gate.innerHTML = `
      <span class="badge closed">${esc(next.seat)} 还没进入</span>
      <span class="hint">仍可开始（容错，点错了也能继续）；已进入 ${enteredSeatCount()} / ${planSeats().length} 个席位。</span>`;
  } else if (next && isCrossfire(next)) {
    gate.classList.remove("hidden");
    gate.innerHTML = `
      <span class="badge open">交叉质询段</span>
      <span class="hint">不需要席位进入；开始时控台自动录音，结束后自动转写。</span>`;
  } else {
    gate.classList.add("hidden");
    gate.innerHTML = "";
  }

  end.disabled = !canEndDebate();
  if (!room.plan.length) {
    hint.textContent = "轮次表还是空的。";
  } else if (canEndDebate()) {
    hint.textContent = `全部 ${room.plan.length} 段都开始了；点「结束辩论」进入全员 B 图。`;
  } else {
    const missing = room.plan.filter((t) => t.started_at == null).length;
    hint.textContent = `还有 ${missing} 段没开始，走完才能结束辩论。`;
  }
}

// ---------------------------------------------------------------- 本地插值

function tickClock() {
  if (!room) return;
  const active = activeTurn();
  if (!active) return;
  const paused = active.paused_at != null;
  let left = Number(active.remaining_sec ?? 0);
  if (!paused) left = Math.max(0, left - (performance.now() - fetchedAt) / 1000);
  const text = paused ? "已暂停" : fmt(left);
  const big = $("bigTimer");
  if (big.textContent !== text) big.textContent = text;
  big.classList.toggle("frozen", paused);
  big.classList.toggle("danger", !paused && left <= 60);
  $("bigTimerLabel").textContent = paused
    ? `已暂停 · 剩余 ${fmt(left)}`
    : `第 ${active.id} 段 · 剩余 ${fmt(left)} / ${fmt(active.duration_sec)}`;
  const dur = Number(active.duration_sec) || 0;
  $("turnProgress").style.width = dur > 0
    ? `${Math.min(100, Math.max(0, ((dur - left) / dur) * 100)).toFixed(1)}%`
    : "0%";

  const row = $("orderList").querySelector(`[data-turn="${active.id}"] .h-order-remain`);
  if (row) row.textContent = paused ? "已暂停" : fmt(left);
}

// ---------------------------------------------------------------- 交互

$("openBtn").onclick = async () => {
  const motion = $("openMotion").value.trim();
  if (!motion) return toast("先填辩题");
  try {
    room = await api("/api/rooms", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ motion }),
    });
    fetchedAt = performance.now();
    dirty = false;
    settingsDirty = false;
    tableSig = "";
    orderSig = "";
    view = "auto";
    draft = [];
    render();
    toast("房间已开；填好轮次表并保存后才会开放");
  } catch (e) { toast(e.message); }
};

$("saveSettingsBtn").onclick = async () => {
  try {
    room = await api("/api/current", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        motion: $("motionInput").value.trim(),
        name: $("nameInput").value.trim(),
      }),
    });
    settingsDirty = false;
    fetchedAt = performance.now();
    render();
    toast("名称已保存");
  } catch (e) { toast(e.message); }
};

function validatePlan(plan) {
  if (!plan.length) return "";
  if (plan.some((r) => !r.seat)) return "每一行都要填席位（同一席位可重复出现）";
  if (plan.some((r) => !r.speech_type)) return "每一行都要填类型（例如 立论 / 反驳 / crossfire）";
  if (plan.some((r) => !Number.isInteger(r.duration_sec) || r.duration_sec < 1)) {
    return "时长必须是 ≥1 秒的整数";
  }
  return "";
}

$("savePlanBtn").onclick = async () => {
  const plan = draft.map((r) => ({
    id: r.id,                       // 带着 id，后端按 id 保留转写 / 分析
    seat: String(r.seat || "").trim(),
    side: r.side,
    speech_type: String(r.speech_type || "").trim(),
    duration_sec: Number(r.duration_sec),
    kind: isCrossfire(r) ? "crossfire" : "speech",
  }));
  const bad = validatePlan(plan);
  if (bad) {
    $("planHint").textContent = bad;
    toast(bad);
    return;
  }
  try {
    // 任何时候都能重排：后端按 id 复用原段，不丢录音 / 转写 / 分析。
    room = await api("/api/plan", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan }),
    });
    dirty = false;
    tableSig = "";
    orderSig = "";
    fetchedAt = performance.now();
    view = "auto";
    render();
    if (isOpen(room)) {
      $("planHint").textContent = "已保存：已开放，辩手 / 观众现在可以进入";
      toast("已开放；辩手 / 观众现在可以进入");
    } else {
      $("planHint").textContent = "轮次表不能为空，仍是未开放";
    }
  } catch (e) { toast(e.message); }
};

$("addRowBtn").onclick = () => {
  const last = draft[draft.length - 1];
  draft.push({
    seat: "", side: last ? last.side : "gov",
    speech_type: "", duration_sec: last ? last.duration_sec : 420,
    kind: "speech",
  });
  dirty = true;
  drawTable();
  $("planHint").textContent = "有未保存的改动";
};

$("templateBtn").onclick = () => {
  const key = $("templateSelect").value;
  const tpl = TEMPLATES[key] || TEMPLATES["8"];
  draft = tpl.map((r) => ({ ...r, kind: r.kind || "speech" }));
  dirty = true;
  drawTable();
  $("planHint").textContent = `已填入 ${draft.length} 席模板，可逐格改，记得保存`;
};

$("closeBtn").onclick = async () => {
  if (!confirm("删除当前房间？轮次表与状态都会删掉，辩手 / 观众会立刻退出。")) return;
  if (mic.recorder) stopTake(true);
  try {
    await api("/api/current", { method: "DELETE" });
    room = null;
    draft = [];
    dirty = false;
    settingsDirty = false;
    tableSig = "";
    orderSig = "";
    view = "auto";
    render();
    toast("当前房间已删除");
  } catch (e) { toast(e.message); }
};

$("backToMatchBtn").onclick = () => {
  view = "auto";
  render();
};

$("editBtn").onclick = () => {
  view = "edit";
  render();
};

$("nextBtn").onclick = () => advance();
$("pauseBtn").onclick = togglePause;

$("endDebateBtn").onclick = () => {
  if (!canEndDebate()) return;
  if (!confirm("结束辩论并进入全员 B 图？")) return;
  location.href = "/b";
};

$("planBody").addEventListener("click", (e) => {
  const del = e.target.closest("[data-del]");
  if (del) {
    draft.splice(Number(del.dataset.del), 1);
    dirty = true;
    drawTable();
    $("planHint").textContent = "有未保存的改动";
  }
});

function onEdit(e) {
  const f = e.target.dataset.f;
  if (!f) return;
  const tr = e.target.closest("tr[data-idx]");
  if (!tr) return;
  const i = Number(tr.dataset.idx);
  if (!draft[i]) return;
  if (f === "crossfire") {
    draft[i].kind = e.target.checked ? "crossfire" : "speech";
    draft[i].speech_type = e.target.checked
      ? "crossfire"
      : (/^(crossfire|交叉质询|cross-fire)$/i.test(draft[i].speech_type || "")
        ? "发言" : draft[i].speech_type);
    const typeEl = tr.querySelector('input[data-f="speech_type"]');
    if (typeEl) typeEl.value = draft[i].speech_type;
    tr.classList.toggle("crossfire-row", e.target.checked);
  } else if (f === "duration_sec") {
    draft[i].duration_sec = Number(e.target.value);
  } else {
    draft[i][f] = e.target.value;
  }
  dirty = true;
  $("planHint").textContent = "有未保存的改动";
}
$("planBody").addEventListener("input", onEdit);
$("planBody").addEventListener("change", onEdit);
$("motionInput").addEventListener("input", () => { settingsDirty = true; });

/* 免学生进入 / 注册开关：只改房间标志，不碰轮次表，比赛中也能切。 */
$("noCheckinBtn").addEventListener("change", async () => {
  const want = $("noCheckinBtn").checked;
  try {
    room = await api("/api/current", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ no_checkin: want }),
    });
    seatSig = "";
    orderSig = "";
    fetchedAt = performance.now();
    render();
    toast(want ? "已开启免进入：席位直链即可录音" : "已恢复席位进入 / 设备绑定模式");
  } catch (e) {
    $("noCheckinBtn").checked = !want;
    toast(e.message);
  }
});

/* 主持人手动管理出席：单席切换 / 一键全体出席；学生仍可正常注册接管。 */
async function setPresence(seat, present) {
  try {
    await api(`/api/roles/${encodeURIComponent(seat)}/presence`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ present }),
    });
    seatSig = "";
    orderSig = "";
    await refresh();          // 出席接口只回 roles，这里重新拿完整房间
  } catch (e) { toast(e.message); }
}

$("seatChips").addEventListener("click", (e) => {
  const chip = e.target.closest("[data-presence]");
  if (!chip) return;
  const seat = chip.dataset.presence;
  const on = !!(room?.occupants || {})[seat];
  setPresence(seat, !on);
});

async function allPresence(present) {
  try {
    await api("/api/current/present-all", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ present }),
    });
    seatSig = "";
    orderSig = "";
    await refresh();          // 同理：接口只回 roles
    toast(present ? "已全体出席" : "已全部离线（学生真实注册未动）");
  } catch (e) { toast(e.message); }
}
$("presentAllBtn").onclick = () => allPresence(true);
$("presentNoneBtn").onclick = () => allPresence(false);

const savedConsoleRec = localStorage.getItem("consoleRec");
if (savedConsoleRec !== null) $("consoleRec").checked = savedConsoleRec === "1";
$("consoleRec").addEventListener("change", () => {
  localStorage.setItem("consoleRec", $("consoleRec").checked ? "1" : "0");
  if (!$("consoleRec").checked && mic.recorder) stopTake(true);
});

const micKey = "micChecked:host";
$("micTestLink").textContent = localStorage.getItem(micKey) ? "试音（已试过）" : "试音";

refresh();
setInterval(refresh, 1000);
setInterval(tickClock, 200);
