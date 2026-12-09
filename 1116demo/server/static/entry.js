const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

const ROLE_DESC = {
  host: "控制赛制、按顺序开始/暂停/结束；主持人/裁判能看到实时转写。",
  audience: "只看 8 或 4 个席位是否到齐；不显示姓名、转写或计时。",
};

let room = null;
let lastSig = "";
let deviceId = localStorage.getItem("debateDeviceId") || "";
if (!deviceId) {
  deviceId = (crypto.randomUUID && crypto.randomUUID())
    || `dev-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  localStorage.setItem("debateDeviceId", deviceId);
}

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

function render() {
  const noCheckin = !!room?.no_checkin;
  $("claimBox").classList.toggle("hidden", noCheckin);
  $("directBox").classList.toggle("hidden", !noCheckin);

  const sel = $("roleSelect");
  const prev = sel.value;
  const seats = room?.seats || [];
  const sig = `${room ? room.motion : ""}|${noCheckin ? "N" : "C"}|${seats.map((s) => `${s.seat}:${s.entered ? 1 : 0}`).join("|")}`;

  if (noCheckin) {
    $("directSeats").innerHTML = seats.length
      ? seats.map((s) => `
        <a href="/seat?seat=${encodeURIComponent(s.seat)}"
           style="display:inline-block;margin:6px 8px 0 0;padding:6px 10px;border:1px solid #ccc;border-radius:6px;text-decoration:none">
          ${esc(s.seat)} →
        </a>`).join("")
      : '<p class="hint">主持人还没填轮次表，暂时没有席位直链。</p>';
  }

  if (sig !== lastSig) {
    const opts = ['<option value="host">主持人 / 裁判</option>'];
    if (seats.length) {
      opts.push('<optgroup label="辩手席位">');
      for (const s of seats) {
        opts.push(`<option value="seat:${esc(s.seat)}">${esc(s.seat)}${s.entered ? " · 已进入" : " · 空闲"}</option>`);
      }
      opts.push("</optgroup>");
    }
    opts.push('<option value="audience">观众</option>');
    sel.innerHTML = opts.join("");

    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
    else {
      const saved = localStorage.getItem("debateRole");
      if (saved && seats.some((s) => s.seat === saved)) sel.value = `seat:${saved}`;
    }
    lastSig = sig;
  }

  $("motion").textContent = room ? room.motion : "主持人还没开房";
  const entered = seats.filter((s) => s.entered).length;
  $("roomSummary").textContent = room
    ? (noCheckin ? `${seats.length} 个席位 · 免进入` : `${seats.length} 个席位 · ${entered} 人已进入`)
    : "";
  $("hint").textContent = noCheckin
    ? "免学生进入模式：点席位直链即可录音；主持人可在 /host 关掉开关恢复签到。"
    : (room
      ? "选一个身份进入；席位显示“已进入”表示已有设备绑定。"
      : "主持人还没开房；可以先以主持人身份进去开房。");
  updateDesc();
}

function updateDesc() {
  const value = $("roleSelect").value;
  if (value === "host" || value === "audience") {
    $("roleDesc").textContent = ROLE_DESC[value];
    $("enterBtn").textContent = value === "host" ? "进入主持人 / 裁判页" : "进入观众页";
  } else {
    const seat = value.slice(5);
    $("roleDesc").textContent = `你将以 ${seat} 进入辩手页：只录自己这一段，看不到任何转写文本。`;
    $("enterBtn").textContent = `以 ${seat} 进入辩手页`;
  }
}

async function refresh() {
  try {
    room = (await api("/api/current?view=audience")).room;
  } catch (e) {
    room = null;
    $("hint").textContent = `读取失败：${e.message}`;
  }
  render();
}

async function claimSeat(seat, takeover = false) {
  await api(`/api/roles/${encodeURIComponent(seat)}/claim`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ device_id: deviceId, name: "", takeover }),
  });
  localStorage.setItem("debateRole", seat);
  location.href = `/seat?seat=${encodeURIComponent(seat)}`;
}

async function enter() {
  const value = $("roleSelect").value;
  if (value === "host") {
    location.href = "/host";
    return;
  }
  if (value === "audience") {
    location.href = "/watch";
    return;
  }
  if (!value.startsWith("seat:")) return;
  const seat = value.slice(5);
  try {
    await claimSeat(seat);
  } catch (e) {
    if (String(e.message).includes("占用")) {
      if (confirm(`${seat} 已有设备进入，是否接管？`)) {
        try { await claimSeat(seat, true); } catch (err) { toast(err.message); }
      }
    } else {
      toast(e.message);
    }
  }
}

$("roleSelect").addEventListener("change", updateDesc);
$("enterBtn").onclick = enter;
$("roleSelect").addEventListener("keydown", (e) => {
  if (e.key === "Enter") enter();
});

refresh();
setInterval(refresh, 2000);
