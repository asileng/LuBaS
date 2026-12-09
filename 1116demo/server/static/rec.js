const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

const STATUS_LABEL = {
  idle: "待录", recording: "录音中", uploading: "上传中", transcribing: "转写中",
  analyzing: "分析中", ready: "已转写", reviewed: "已审阅", published: "已发布",
  error: "出错", interrupted: "已中断",
};

const T8 = [
  ["OG1", "gov", "立论", 420], ["OO1", "opp", "立论", 420],
  ["OG2", "gov", "反驳", 420], ["OO2", "opp", "反驳", 420],
  ["CG1", "gov", "extension", 240], ["CO1", "opp", "extension", 240],
  ["CG2", "gov", "extension", 240], ["CO2", "opp", "总结", 240],
];
const T4 = [
  ["OG1", "gov", "立论", 420], ["OO1", "opp", "立论", 420],
  ["OG2", "gov", "反驳", 420], ["OO2", "opp", "反驳", 420],
];

let room = null;
let fetchedAt = 0;
let lastStopAt = -Infinity;
let deviceId = localStorage.getItem("debateDeviceId") || "";
if (!deviceId) {
  deviceId = (crypto.randomUUID && crypto.randomUUID())
    || `dev-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  localStorage.setItem("debateDeviceId", deviceId);
}

const media = {
  stream: null, recorder: null, turnId: null, takeId: null,
  chunks: [], mime: "", audioCtx: null, raf: 0, discard: false, starting: false,
};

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

function pickMime() {
  const list = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
  return list.find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || "";
}

async function ensureMic() {
  if (media.stream && media.stream.active) return media.stream;
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error("当前浏览器/环境不给麦克风（需要 HTTPS 或 localhost）");
  }
  media.stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  });
  return media.stream;
}

function startMeter(stream) {
  stopMeter();
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) return;
  media.audioCtx = new AC();
  const src = media.audioCtx.createMediaStreamSource(stream);
  const analyser = media.audioCtx.createAnalyser();
  analyser.fftSize = 512;
  src.connect(analyser);
  const buf = new Uint8Array(analyser.fftSize);
  const loop = () => {
    if (!media.audioCtx) return;
    analyser.getByteTimeDomainData(buf);
    let peak = 0;
    for (const v of buf) peak = Math.max(peak, Math.abs(v - 128));
    $("level").style.width = `${Math.min(100, (peak / 128) * 220)}%`;
    media.raf = requestAnimationFrame(loop);
  };
  loop();
}

function stopMeter() {
  cancelAnimationFrame(media.raf);
  if (media.audioCtx) {
    try { media.audioCtx.close(); } catch { /* ignore */ }
    media.audioCtx = null;
  }
  $("level").style.width = "0";
}

function stopTracks() {
  if (media.stream) {
    media.stream.getTracks().forEach((t) => t.stop());
    media.stream = null;
  }
}

async function refresh() {
  try {
    room = (await api("/api/current?view=host")).room;
    fetchedAt = performance.now();
    render();
  } catch (e) {
    if (!room) $("stateText").textContent = `读取失败：${e.message}`;
  }
}

function allStarted() {
  return !!room && room.plan.length > 0 && room.plan.every((t) => t.started_at != null);
}

function renderClock() {
  if (!room) return;
  const active = room.plan.find((t) => t.status === "recording");
  if (!active) return;
  let left = Number(active.remaining_sec ?? 0);
  if (active.paused_at == null) left = Math.max(0, left - (performance.now() - fetchedAt) / 1000);
  $("clock").textContent = fmt(left);
  $("clock").classList.toggle("warn", active.paused_at == null && left <= 60);
}

function render() {
  const has = !!room;
  $("setupBox").classList.toggle("hidden", has);
  $("matchBox").classList.toggle("hidden", !has);
  if (!has) return;

  const active = room.plan.find((t) => t.status === "recording");
  const next = room.plan.find((t) => t.id === room.next_turn_id);
  const started = room.plan.filter((t) => t.started_at != null).length;

  $("nowSeat").textContent = active ? active.seat : (next ? next.seat : "—");
  $("nowType").textContent = active ? active.speech_type : (next ? next.speech_type : "");
  if (active) {
    let left = Number(active.remaining_sec ?? 0);
    if (active.paused_at == null) left = Math.max(0, left - (performance.now() - fetchedAt) / 1000);
    $("clock").textContent = fmt(left);
    $("clock").classList.toggle("warn", active.paused_at == null && left <= 60);
  } else {
    $("clock").textContent = next ? fmt(next.duration_sec) : "--:--";
    $("clock").classList.remove("warn");
  }

  const main = $("mainBtn");
  const localTake = !!(media.recorder && media.turnId === active?.id);
  if (active && !localTake) {
    // 这一段在别的设备上录（或本页刷新过，本地已经没有录音器）；
    // 本页没有音频可上传，只能说“停止计时”。
    main.textContent = `第 ${active.id} 段在别处录 · 停止计时`;
    main.disabled = false;
  } else if (active) {
    main.textContent = `结束第 ${active.id} 段`;
    main.disabled = false;
  } else if (next) {
    main.textContent = `开始第 ${next.id} 段 · ${next.seat}`;
    main.disabled = false;
  } else {
    main.textContent = "没有待开始的轮次";
    main.disabled = true;
  }

  const pause = $("pauseBtn");
  pause.classList.toggle("hidden", !(active && localTake));
  if (active) pause.textContent = active.paused_at != null ? "继续" : "暂停";

  const end = $("endBtn");
  end.disabled = !allStarted();
  end.textContent = allStarted() ? "结束整场" : `还有 ${room.plan.length - started} 段`;

  $("stateText").textContent = active
    ? (active.paused_at != null
        ? `已暂停 · ${active.seat}`
        : (localTake ? `正在录 ${active.seat}` : `第 ${active.id} 段正在别的设备上录`))
    : (next ? `下一位 ${next.seat} · ${next.speech_type}` : "全部录完");
  $("planSummary").textContent = `已录 ${started} / ${room.plan.length} 段`;
  $("micState").textContent = media.recorder
    ? `录音中 #${media.turnId}`
    : (active && !localTake
        ? "这一段本页没有音频；停止计时不会上传"
        : (media.stream ? "麦克风已就绪" : "麦克风未启用"));

  $("turns").innerHTML = room.plan.map((t) => `
    <div class="turn-row ${t.status === "recording" ? "current" : ""}">
      <span class="idx">#${t.id}</span>
      <span class="seat">${esc(t.seat)}</span>
      <span class="type">${esc(t.speech_type)}</span>
      <span class="badge ${t.status}">${STATUS_LABEL[t.status] || t.status}</span>
    </div>`).join("");

  const done = room.plan.filter((t) => t.transcript);
  $("transcript").innerHTML = done.length
    ? done.map((t) => `
      <div class="tx-item">
        <b>#${t.id} ${esc(t.seat)}</b><span class="hint">${esc(t.speech_type)}</span>
        <div class="tx-text">${esc(t.transcript)}</div>
      </div>`).join("")
    : '<div class="empty">还没有转写。</div>';

  maybeStopStale();
}

function maybeStopStale() {
  if (!room || !media.recorder) return;
  const t = room.plan.find((x) => x.id === media.turnId);
  if (!t || t.status !== "recording") stopTake(false);
}

async function startTurn(id) {
  if (media.starting || media.recorder) return;
  media.starting = true;
  let stream;
  try {
    stream = await ensureMic();
  } catch (e) {
    toast(`拿不到麦克风：${e.message}`);
    media.starting = false;
    return;
  }
  try {
    room = await api(`/api/turns/${id}/start`, { method: "POST" });
  } catch (e) {
    toast(e.message);
    stopTracks();
    media.starting = false;
    return;
  }
  const takeId = (crypto.randomUUID && crypto.randomUUID())
    || `rec-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  const mime = pickMime();
  const chunks = [];
  let rec;
  try {
    rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  } catch (e) {
    toast(`录音器不可用：${e.message}`);
    stopTracks();
    media.starting = false;
    return;
  }
  media.discard = false;
  rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
  rec.onstop = () => { if (!media.discard) uploadTake(id, takeId, mime, chunks); };
  rec.start(1000);
  Object.assign(media, { recorder: rec, turnId: id, takeId, chunks, mime });
  startMeter(stream);
  media.starting = false;
  fetchedAt = performance.now();
  render();
}

function stopTake(discard = false) {
  const rec = media.recorder;
  if (!rec) return;
  media.discard = !!discard;
  media.recorder = null;
  try { rec.stop(); } catch { /* ignore */ }
  stopMeter();
  // 不要在这里 stopTracks：MediaRecorder 的最后一帧会被截掉；
  // 保持麦克风流给下一段复用，离开页面时再释放。
  $("micState").textContent = discard ? "已放弃录音" : "已停止，上传中…";
}

async function stopTurn(id) {
  lastStopAt = performance.now();
  try {
    room = await api(`/api/turns/${id}/stop`, { method: "POST" });
  } catch (e) {
    toast(e.message);
  }
  if (media.recorder && media.turnId === id) stopTake(false);
  fetchedAt = performance.now();
  render();
}

async function uploadTake(turnId, takeId, mime, chunks) {
  const blob = new Blob(chunks, { type: mime || "audio/webm" });
  if (!blob.size) {
    $("micState").textContent = "没有录到声音";
    return;
  }
  const ext = (blob.type || "").includes("mp4") ? "mp4" : "webm";
  const fd = new FormData();
  fd.append("file", blob, `rec.${ext}`);
  fd.append("source", "console");
  fd.append("take_id", takeId);
  $("micState").textContent = `上传第 ${turnId} 段…`;
  try {
    const r = await api(`/api/turns/${turnId}/audio`, { method: "POST", body: fd });
    $("micState").textContent = r.transcript
      ? `第 ${turnId} 段转写完成`
      : `第 ${turnId} 段已落盘，转写失败：${r.error || ""}`;
    await refresh();
  } catch (e) {
    $("micState").textContent = `上传失败：${e.message}`;
  }
}

async function openRoom() {
  const motion = $("motionInput").value.trim();
  if (!motion) return toast("先填辩题");
  const n = Number($("templateSelect").value);
  const rows = n === 4 ? T4 : T8;
  const plan = rows.map(([seat, side, speech_type, duration_sec]) => ({
    seat, side, speech_type, duration_sec,
  }));
  if (!confirm("开新场会清空当前房间，并用这台主持人设备接管全部席位；继续？")) return;
  try {
    await api("/api/current", { method: "DELETE" });
    room = await api("/api/rooms", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ motion, plan }),
    });
    for (const t of room.plan) {
      await api(`/api/roles/${encodeURIComponent(t.seat)}/claim`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ device_id: deviceId, name: "主持人代录", takeover: true }),
      });
    }
    fetchedAt = performance.now();
    render();
    toast("已开新场；不用其他人点进入");
  } catch (e) {
    toast(e.message);
  }
}

async function pauseToggle() {
  const active = room?.plan.find((t) => t.status === "recording");
  if (!active) return;
  const act = active.paused_at != null ? "resume" : "pause";
  try {
    room = await api(`/api/turns/${active.id}/${act}`, { method: "POST" });
    fetchedAt = performance.now();
    render();
  } catch (e) { toast(e.message); }
}

$("openBtn").onclick = openRoom;
$("mainBtn").onclick = async () => {
  const active = room?.plan.find((t) => t.status === "recording");
  if (active) {
    if (!(media.recorder && media.turnId === active.id)) {
      if (!confirm(`第 ${active.id} 段不是这台设备在录，停止后这段没有音频。继续？`)) return;
    }
    return stopTurn(active.id);
  }
  const next = room?.plan.find((t) => t.id === room.next_turn_id);
  if (next) {
    // 防手滑：结束/开始是同一个大按钮，刚点完结束不要立刻开下一段
    if (performance.now() - lastStopAt < 1200) {
      toast("先确认上一位讲完，再开始下一位");
      return;
    }
    return startTurn(next.id);
  }
};
$("pauseBtn").onclick = pauseToggle;
$("endBtn").onclick = () => {
  if (!allStarted()) return toast("还有轮次没录");
  location.href = "/b";
};
$("newBtn").onclick = async () => {
  if (!confirm("清空当前房间，开新一场？")) return;
  try {
    await api("/api/current", { method: "DELETE" });
    room = null;
    render();
    toast("已清空，可以开新场");
  } catch (e) { toast(e.message); }
};

$("micTestLink").textContent = localStorage.getItem("micChecked:host")
  ? "试音（已试过）" : "先试音";

window.addEventListener("pagehide", () => {
  if (media.recorder) {
    try { media.recorder.stop(); } catch { /* ignore */ }
  }
  stopTracks();
});

refresh();
setInterval(refresh, 1000);
setInterval(renderClock, 200);
