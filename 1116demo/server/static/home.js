/* 首页：只读房间状态 + 给免进入房间列出席位直链。 */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

const PHASE = {
  configuring: "配置中", ready: "已开放", running: "进行中",
  paused: "已暂停", completed: "已结束",
};

async function refresh() {
  try {
    const res = await fetch("/api/current?view=audience");
    const body = await res.json();
    const room = body.room;
    if (!room) {
      $("homeMotion").textContent = "还没有开房。主持人可以先进去开一个。";
      $("homeRoomId").textContent = "—";
      $("homePhase").textContent = "未开房";
      $("seatPanel").classList.add("hidden");
      return;
    }
    $("homeMotion").textContent = room.motion || "未命名辩题";
    $("homeRoomId").textContent = room.id || "—";
    $("homePhase").textContent = PHASE[room.phase] || room.phase || "";
    const seats = room.seats || [];
    $("seatPanel").classList.toggle("hidden", !room.no_checkin || !seats.length);
    if (room.no_checkin && seats.length) {
      $("homeSeatLinks").innerHTML = seats.map((s) => `
        <a class="home-seat" href="/seat?seat=${encodeURIComponent(s.seat)}">
          ${esc(s.seat)} →
        </a>`).join("");
    }
  } catch (e) {
    $("homeMotion").textContent = "读取房间失败；稍后会自动重试。";
  }
}

refresh();
setInterval(refresh, 3000);
