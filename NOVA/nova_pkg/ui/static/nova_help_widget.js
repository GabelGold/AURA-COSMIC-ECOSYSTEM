/**
 * NOVA Hilfe — einfach. F1 / Strg+K / Button unten rechts.
 */
(function () {
  if (window.__NOVA_HELP_WIDGET__) return;
  window.__NOVA_HELP_WIDGET__ = true;

  var CSS = [
    "#nova-help-fab{position:fixed;right:16px;bottom:16px;z-index:2147483000;",
    "background:#7eb0ff;color:#0a0c14;border:none;border-radius:999px;",
    "padding:12px 18px;font:600 14px/1 system-ui,Segoe UI,sans-serif;",
    "cursor:pointer;box-shadow:0 6px 24px rgba(0,0,0,.4)}",
    "#nova-help-fab:hover{filter:brightness(1.08)}",
    "#nova-help-panel{position:fixed;right:16px;bottom:68px;width:min(380px,calc(100vw - 20px));",
    "max-height:min(65vh,520px);z-index:2147483001;display:none;flex-direction:column;",
    "background:#12162a;border:1px solid rgba(255,255,255,.12);border-radius:16px;",
    "box-shadow:0 12px 40px rgba(0,0,0,.5);color:#e8eaf0;",
    "font:14px/1.4 system-ui,Segoe UI,sans-serif;overflow:hidden}",
    "#nova-help-panel.open{display:flex}",
    "#nova-help-panel header{display:flex;align-items:center;padding:12px 14px;",
    "border-bottom:1px solid rgba(255,255,255,.08)}",
    "#nova-help-panel header strong{flex:1;font-size:15px}",
    "#nova-help-panel header button{background:0;border:0;color:#9aa3b5;font-size:22px;cursor:pointer;line-height:1}",
    "#nova-help-q{width:100%;box-sizing:border-box;padding:12px 14px;border:0;",
    "border-bottom:1px solid rgba(255,255,255,.08);background:#0a0c14;color:#fff;font-size:15px;outline:0}",
    "#nova-help-results{overflow:auto;padding:8px;flex:1}",
    ".nova-help-item{padding:12px;border-radius:12px;cursor:pointer;margin-bottom:6px;background:rgba(255,255,255,.03)}",
    ".nova-help-item:hover{background:rgba(126,176,255,.12)}",
    ".nova-help-item h4{margin:0 0 6px;font-size:14px;color:#7eb0ff}",
    ".nova-help-item p{margin:0;font-size:13px;color:#9aa3b5}",
    "#nova-help-foot{padding:10px 12px;border-top:1px solid rgba(255,255,255,.08);font-size:12px;color:#9aa3b5}",
    "#nova-help-foot a{color:#7eb0ff;margin-right:12px;text-decoration:none}",
    "#nova-help-empty{padding:24px 16px;color:#9aa3b5;text-align:center;font-size:14px}"
  ].join("");

  function el(tag, attrs) {
    var n = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === "text") n.textContent = attrs[k];
      else n.setAttribute(k, attrs[k]);
    });
    return n;
  }

  var st = el("style", { id: "nova-help-css" });
  st.textContent = CSS;
  (document.head || document.documentElement).appendChild(st);

  var fab = el("button", { id: "nova-help-fab", type: "button", title: "Hilfe (F1)" });
  fab.textContent = "Hilfe";
  var panel = el("div", { id: "nova-help-panel" });
  panel.innerHTML =
    "<header><strong>Hilfe</strong><button type='button' id='nova-help-x' aria-label='Schließen'>×</button></header>" +
    "<input id='nova-help-q' type='search' placeholder='z. B. start, chat, neustart…' />" +
    "<div id='nova-help-results'><div id='nova-help-empty'>Tipp: <b>start</b> · <b>chat</b> · <b>neustart</b></div></div>" +
    "<div id='nova-help-foot'><a href='/bedienungsanleitung'>Anleitung</a><a href='/'>Chat</a><a href='/home'>Home</a></div>";

  function mount() {
    if (!document.body) return;
    document.body.appendChild(fab);
    document.body.appendChild(panel);
  }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount);

  var timer = null;
  function openP() {
    panel.classList.add("open");
    var q = panel.querySelector("#nova-help-q");
    setTimeout(function () { if (q) q.focus(); }, 20);
  }
  function closeP() { panel.classList.remove("open"); }
  function toggle() {
    if (panel.classList.contains("open")) closeP(); else openP();
  }

  fab.addEventListener("click", function (e) { e.preventDefault(); toggle(); });
  panel.addEventListener("click", function (e) {
    if (e.target && e.target.id === "nova-help-x") closeP();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "F1") { e.preventDefault(); openP(); }
    if ((e.ctrlKey || e.metaKey) && (e.key === "k" || e.key === "K")) {
      e.preventDefault(); openP();
    }
    if (e.key === "Escape" && panel.classList.contains("open")) {
      e.preventDefault(); closeP();
    }
  });
  panel.addEventListener("input", function (e) {
    if (!e.target || e.target.id !== "nova-help-q") return;
    clearTimeout(timer);
    var v = e.target.value.trim();
    timer = setTimeout(function () { search(v); }, 150);
  });

  function esc(s) {
    return String(s || "").replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }

  function render(items, query) {
    var box = panel.querySelector("#nova-help-results");
    if (!box) return;
    if (!query) {
      box.innerHTML = "<div id='nova-help-empty'>Tipp: <b>start</b> · <b>chat</b> · <b>neustart</b></div>";
      return;
    }
    if (!items.length) {
      box.innerHTML = "<div id='nova-help-empty'>Nichts gefunden. <a href='/bedienungsanleitung' style='color:#7eb0ff'>Anleitung öffnen</a></div>";
      return;
    }
    box.innerHTML = items.map(function (it) {
      return "<div class='nova-help-item' data-id='" + esc(it.id) + "'>" +
        "<h4>" + esc(it.title) + "</h4><p>" + esc(it.snippet) + "</p></div>";
    }).join("");
    Array.prototype.forEach.call(box.querySelectorAll(".nova-help-item"), function (node) {
      node.addEventListener("click", function () {
        var id = node.getAttribute("data-id") || "";
        window.location.href = "/bedienungsanleitung#" + encodeURIComponent(id);
      });
    });
  }

  function search(query) {
    if (!query) { render([], ""); return; }
    fetch("/api/v1/help/search?q=" + encodeURIComponent(query) + "&limit=8", { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (data) { render((data && data.results) || [], query); })
      .catch(function () {
        var box = panel.querySelector("#nova-help-results");
        if (box) box.innerHTML = "<div id='nova-help-empty'><a href='/bedienungsanleitung' style='color:#7eb0ff'>Anleitung öffnen</a></div>";
      });
  }

  // Beim Öffnen: Tageskarten zeigen
  var _open = openP;
  openP = function () {
    _open();
    fetch("/api/v1/help/search?q=&limit=5", { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data && data.results && data.results.length) render(data.results, " ");
      })
      .catch(function () {});
  };
  fab.onclick = function (e) { e.preventDefault(); if (panel.classList.contains("open")) closeP(); else openP(); };

  window.NovaHelp = { open: openP, close: closeP };
})();
