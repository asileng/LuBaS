const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

function isCrossfire(t) {
  if (!t) return false;
  if (String(t.kind || "").toLowerCase() === "crossfire") return true;
  return /^(crossfire|交叉质询|cross-fire)$/i.test(String(t.speech_type || "").trim());
}

const params = new URLSearchParams(location.search);
let seat = params.get("seat") || localStorage.getItem("debateRole") || "";
if (!seat) location.href = "/enter";
let deviceId = localStorage.getItem("debateDeviceId") || "";
if (!deviceId) {
  deviceId = (crypto.randomUUID && crypto.randomUUID())
    || `dev-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  localStorage.setItem("debateDeviceId", deviceId);
}
localStorage.setItem("debateRole", seat);
$("seatName").textContent = seat;
$("micTestLink").href = `/mic?role=${encodeURIComponent(seat)}&back=${encodeURIComponent(location.pathname + location.search)}`;

let room = null;
let selfState = null;
let fetchedAt = 0;
let uploading = false;
let claiming = false;

const mic = {
  stream: null, recorder: null, turnId: null, takeId: null,
  chunks: [], mime: "", audioCtx: null, raf: 0, discard: false,
};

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

function fmt(sec) {
  const s = Math.max(0, Math.ceil(Number(sec) || 0));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

function pickMime() {
  const list = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
  return list.find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || "";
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
    $("level").style.width = `${Math.min(100, (peak / 128) * 220)}%`;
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
  $("level").style.width = "0";
}

function stopTracks() {
  if (mic.stream) {
    mic.stream.getTracks().forEach((t) => t.stop());
    mic.stream = null;
  }
}

async function enableMic() {
  try {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("当前浏览器/环境不给麦克风（微信内请用系统浏览器打开）");
    }
    mic.stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    $("micBtn").textContent = "麦克风已启用";
    $("micBtn").disabled = true;
    $("status").textContent = "麦克风已就绪；轮到你会自动开始录。";
    auto();
  } catch (e) {
    $("status").textContent = `拿不到麦克风：${e.message}`;
  }
}

function startTake(turnId) {
  if (!mic.stream || mic.recorder) return;
  const takeId = (crypto.randomUUID && crypto.randomUUID())
    || `p${Date.now()}-${Math.random().toString(16).slice(2)}`;
  const mime = pickMime();
  const chunks = [];
  let rec;
  try {
    rec = new MediaRecorder(mic.stream, mime ? { mimeType: mime } : undefined);
  } catch (e) {
    $("status").textContent = `录音器不可用：${e.message}`;
    return;
  }
  mic.discard = false;
  rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
  rec.onstop = () => { if (!mic.discard) uploadTake(turnId, takeId, mime, chunks); };
  rec.start(1000);
  Object.assign(mic, { recorder: rec, turnId, takeId, chunks, mime });
  startMeter(mic.stream);
  $("status").textContent = `第 ${turnId} 段录音中…`;
}

function stopTake(discard = false) {
  const rec = mic.recorder;
  if (!rec) return;
  mic.discard = !!discard;
  mic.recorder = null;
  try { rec.stop(); } catch { /* ignore */ }
  stopMeter();
  $("status").textContent = discard ? "已放弃这段录音" : "已停止，上传中…";
}

async function uploadTake(turnId, takeId, mime, chunks) {
  const blob = new Blob(chunks, { type: mime || "audio/webm" });
  if (!blob.size) {
    $("status").textContent = "没有录到音频";
    return;
  }
  const ext = (blob.type || "").includes("mp4") ? "mp4" : "webm";
  const fd = new FormData();
  fd.append("file", blob, `seat.${ext}`);
  fd.append("source", "phone");
  fd.append("take_id", takeId);
  uploading = true;
  $("status").textContent = `上传第 ${turnId} 段…`;
  try {
    const r = await api(`/api/turns/${turnId}/audio`, { method: "POST", body: fd });
    $("status").textContent = r.status === "transcribed"
      ? `第 ${turnId} 段已转写（内容仅主持人可见）`
      : `第 ${turnId} 段已落盘，转写失败：${r.error || ""}`;
  } catch (e) {
    $("status").textContent = `上传失败：${e.message}`;
  } finally {
    uploading = false;
    await refresh();
  }
}

async function tryClaim() {
  if (claiming) return false;
  claiming = true;
  try {
    await api(`/api/roles/${encodeURIComponent(seat)}/claim`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ device_id: deviceId, name: "" }),
    });
    return true;
  } catch (e) {
    return false;
  } finally {
    claiming = false;
  }
}

function blocked(msg) {
  if (mic.recorder) stopTake(true);
  $("blockedMsg").textContent = msg;
  $("blocked").classList.remove("hidden");
  $("meBox").classList.add("hidden");
}

function render() {
  if (!room) {
    $("motion").textContent = "还没有当前房间";
    $("status").textContent = "等主持人开房。";
    return;
  }
  $("motion").textContent = room.motion;
  $("seatBadge").textContent = seat;
  $("seatHint").textContent = !selfState?.in_plan
    ? "不在当前轮次表"
    : (room.no_checkin ? "免进入 · 席位直链" : "席位");

  if (!selfState?.in_plan) {
    $("clock").textContent = "--:--";
    $("phaseText").textContent = "席位不在本轮次表";
    $("status").textContent = "这个席位不在当前轮次表，请回入口重新选择。";
    $("takeState").textContent = "—";
    return;
  }

  const mine = room.plan.filter((t) => t.seat === seat);
  const active = mine.find((t) => t.status === "recording");
  const next = room.plan.find((t) => t.id === room.next_turn_id);
  const nextIsCrossfire = isCrossfire(next);
  const nextLabel = nextIsCrossfire ? `交叉质询 #${next.id}` : `#${next.id} ${next.seat}`;

  if (active) {
    $("phaseText").textContent = active.paused_at != null
      ? "主持人已暂停"
      : (mic.recorder ? "正在录你这一段" : "轮到你了");
  } else if (next && next.seat === seat) {
    $("phaseText").textContent = "你是下一段";
  } else if (next) {
    $("phaseText").textContent = `等待；下一段是 ${nextLabel}`;
  } else {
    $("phaseText").textContent = "没有待开始的轮次";
  }

  if (active) {
    let left = Number(active.remaining_sec ?? 0);
    if (active.paused_at == null) left = Math.max(0, left - (performance.now() - fetchedAt) / 1000);
    $("clock").textContent = fmt(left);
    $("status").textContent = active.paused_at != null
      ? "主持人已暂停计时"
      : (mic.recorder ? "录音中…" : "轮到你了：先点「启用麦克风」");
  } else {
    $("clock").textContent = "--:--";
    $("status").textContent = next
      ? (nextIsCrossfire
        ? `还没轮到你；下一段是交叉质询（控台录音，不用进入）。`
        : (next.seat === seat ? "主持人马上开始你这一段。" : `还没轮到你；下一段 #${next.id} ${next.seat}。`))
      : "没有待开始的轮次。";
  }

  const takes = mine.flatMap((t) => t.takes || []);
  const hasText = takes.some((k) => k.status === "transcribed");
  const transcribing = takes.some((k) => k.status === "transcribing" || k.status === "stored");
  const failed = takes.some((k) => k.status === "error" || k.status === "too_short");
  const published = mine
    .filter((t) => t.status === "published")
    .flatMap((t) => t.items || []);
  $("myFeedback").innerHTML = published.length
    ? published.map((i) => `
      <div class="feedback-item">
        ${i.issue ? `<div>${esc(i.issue)}</div>` : ""}
        ${i.fix ? `<div class="fix">改：${esc(i.fix)}</div>` : ""}
      </div>`).join("")
    : '<span class="hint">主持人还没发布我的条目。</span>';

  $("takeState").textContent = hasText
    ? "已转写（内容仅主持人/裁判可见）"
    : transcribing
      ? "转写中（内容仅主持人/裁判可见）"
      : failed
        ? "转写失败；音频已保留，主持人可重试"
        : "还没有录音。";
}

async function refresh() {
  try {
    const body = await api(
      `/api/current?view=seat&seat=${encodeURIComponent(seat)}&device_id=${encodeURIComponent(deviceId)}`
    );
    room = body.room;
    selfState = room?.self || null;

    if (room && !selfState.mine) {
      if (!selfState.occupied) {
        const ok = await tryClaim();
        if (ok) return refresh();
      }
      blocked(`这个席位（${seat}）已被另一台设备进入。请回入口重新选择。`);
      return;
    }

    $("blocked").classList.add("hidden");
    $("meBox").classList.remove("hidden");
    fetchedAt = performance.now();
    render();
    auto();
    refreshB();
  } catch (e) {
    $("status").textContent = `读取失败：${e.message}`;
  }
}

/* 辩论结束或已有 B 结构时，出现「查看 B 分析」入口；这里不拉取任何分数。 */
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
      $("bLinkWrap").hidden = !ready;
    }
  } catch {
    /* 入口失败不影响辩手页主视图 */
  }
}

function auto() {
  if (!room || !selfState?.in_plan || !selfState?.mine) return;
  const active = room.plan.find((t) => t.status === "recording" && t.seat === seat);
  if (mic.recorder && (!active || active.id !== mic.turnId)) stopTake(false);
  if (!mic.recorder && active && mic.stream && !uploading) startTake(active.id);
}

function tick() {
  if (!room || !selfState?.in_plan) return;
  const active = room.plan.find((t) => t.status === "recording" && t.seat === seat);
  if (!active) return;
  let left = Number(active.remaining_sec ?? 0);
  if (active.paused_at == null) left = Math.max(0, left - (performance.now() - fetchedAt) / 1000);
  $("clock").textContent = fmt(left);
}

const micKey = `micChecked:${seat}`;
if (localStorage.getItem(micKey)) $("micTestLink").textContent = "试音（已试过）";

$("micBtn").onclick = enableMic;

refresh();
setInterval(refresh, 1000);
setInterval(tick, 200);
