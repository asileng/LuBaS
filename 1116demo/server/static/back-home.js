/* 每个界面左下角的「← 首页」浮動按鈕；首页本身不显示。 */
(function () {
  if (location.pathname === "/") return;
  if (document.querySelector(".am-home-link")) return;

  var style = document.createElement("style");
  style.textContent = [
    ".am-home-link{position:fixed;left:14px;bottom:calc(14px + env(safe-area-inset-bottom));",
    "z-index:9998;display:inline-flex;align-items:center;gap:5px;padding:8px 13px;",
    "border:1px solid rgba(255,255,255,.18);border-radius:999px;",
    "background:rgba(10,10,26,.82);color:#e8e8f0;text-decoration:none;",
    "font-size:13px;line-height:1;backdrop-filter:blur(6px);",
    "box-shadow:0 4px 18px rgba(0,0,0,.28)}",
    ".am-home-link:hover{border-color:#00cec9;color:#00cec9}",
    "@media print{.am-home-link{display:none}}",
  ].join("");
  document.head.appendChild(style);

  var a = document.createElement("a");
  a.className = "am-home-link";
  a.href = "/";
  a.textContent = "← 首页";
  a.setAttribute("aria-label", "回到首页");
  document.body.appendChild(a);
})();
