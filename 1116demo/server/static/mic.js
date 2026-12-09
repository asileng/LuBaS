const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const seat = params.get("seat") || "";
const role = params.get("role") || "";
const key = seat || role || "guest";
let back = params.get("back") || (role === "host" ? "/host" : (seat ? `/seat?seat=${encodeURIComponent(seat)}` : "/"));
if (!back.startsWith("/")) back = "/";

$("who").textContent = role === "host" ? "主持人 / 裁判" : (seat || role || "试音");

let stream = null;
let recorder = null;
let chunks = [];
let audioCtx = null;
let raf = 0;
let countdown = 0;
let blobUrl = "";

function status(text) { $("status").textContent = text || ""; }

function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove("show"), 2600);
}

function startMeter(s) {
  stopMeter();
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) return;
  audioCtx = new AC();
  const src = audioCtx.createMediaStreamSource(s);
  const analyser = audioCtx.createAnalyser();
  analyser.fftSize = 512;
  src.connect(analyser);
  const buf = new Uint8Array(analyser.fftSize);
  const loop = () => {
    if (!audioCtx) return;
    analyser.getByteTimeDomainData(buf);
    let peak = 0;
    for (const v of buf) peak = Math.max(peak, Math.abs(v - 128));
    $("level").style.width = `${Math.min(100, (peak / 128) * 220)}%`;
    raf = requestAnimationFrame(loop);
  };
  loop();
}

function stopMeter() {
  cancelAnimationFrame(raf);
  if (audioCtx) {
    try { audioCtx.close(); } catch { /* ignore */ }
    audioCtx = null;
  }
  $("level").style.width = "0";
}

async function enableMic() {
  try {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("当前浏览器/环境不给麦克风（微信内请用系统浏览器打开）");
    }
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    startMeter(stream);
    $("micBtn").textContent = "麦克风已启用";
    $("micBtn").disabled = true;
    $("recBtn").disabled = false;
    status("麦克风已就绪；点「录 3 秒试听」。");
  } catch (e) {
    status(`拿不到麦克风：${e.message}`);
    toast(`拿不到麦克风：${e.message}`);
  }
}

function cleanPlayback() {
  if (blobUrl) {
    URL.revokeObjectURL(blobUrl);
    blobUrl = "";
  }
  $("playback").classList.add("hidden");
  $("playback").removeAttribute("src");
  $("okBtn").classList.add("hidden");
  $("againBtn").classList.add("hidden");
}

function pickMime() {
  const list = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
  return list.find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || "";
}

function startRecord() {
  if (!stream) return enableMic();
  if (recorder) return;
  cleanPlayback();
  chunks = [];
  const mime = pickMime();
  try {
    recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  } catch (e) {
    status(`录音器不可用：${e.message}`);
    return;
  }
  recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
  recorder.onstop = () => {
    recorder = null;
    const blob = new Blob(chunks, { type: mime || "audio/webm" });
    if (!blob.size) {
      status("没有录到声音，检查麦克风权限后重试。");
      return;
    }
    blobUrl = URL.createObjectURL(blob);
    $("playback").src = blobUrl;
    $("playback").classList.remove("hidden");
    $("okBtn").classList.remove("hidden");
    $("againBtn").classList.remove("hidden");
    $("recBtn").textContent = "重录 3 秒";
    status("先回放听一下；清楚就点「听起来正常，返回」。");
  };
  recorder.start(500);
  countdown = 3;
  $("clock").textContent = `00:0${countdown}`;
  status("录音中，请说一句完整的话…");
  clearInterval($("clock")._t);
  $("clock")._t = setInterval(() => {
    countdown -= 1;
    if (countdown <= 0) {
      clearInterval($("clock")._t);
      $("clock").textContent = "00:00";
      if (recorder) recorder.stop();
    } else {
      $("clock").textContent = `00:0${countdown}`;
    }
  }, 1000);
}

$("micBtn").onclick = enableMic;
$("recBtn").onclick = startRecord;
$("againBtn").onclick = startRecord;
$("okBtn").onclick = () => {
  localStorage.setItem(`micChecked:${key}`, String(Date.now()));
  location.href = back;
};

window.addEventListener("pagehide", () => {
  if (recorder) {
    try { recorder.stop(); } catch { /* ignore */ }
  }
  if (stream) stream.getTracks().forEach((t) => t.stop());
});
