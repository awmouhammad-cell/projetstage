/*
 * JustStream — page d'aperçu des overlays (preview.html).
 *
 * Les overlays sont chargés dans des iframes avec ?preview=1 : ils n'interrogent
 * pas l'API eux-mêmes et reçoivent leurs données de cette page par postMessage.
 *  - Mode démonstration : données fictives, AUCUNE requête réseau.
 *  - Mode données réelles : une seule interrogation séquentielle de l'API
 *    overlay (lecture seule), partagée par tous les overlays.
 */
(function () {
  "use strict";
  var J = window.JustStreamOverlay;
  var $ = function (id) { return document.getElementById(id); };

  var OVERLAYS = [
    { id: "intervenant", label: "Intervenant" },
    { id: "sujet", label: "Sujet" },
    { id: "media", label: "Média" },
    { id: "direct", label: "Direct" },
    { id: "horloge", label: "Horloge" },
    { id: "logo", label: "Logo" }
  ];

  var stage = $("stage"), wrap = $("stageWrap");
  var frames = {};
  var mode = "demo";
  var current = null;          // dernières données diffusées
  var poller = null;

  /* ---------------------------------------------------------------- scène 16:9 */
  function fit() { stage.style.transform = "scale(" + (wrap.clientWidth / 1920) + ")"; }
  window.addEventListener("resize", fit);
  if (window.ResizeObserver) new ResizeObserver(fit).observe(wrap);
  fit();

  /* ---------------------------------------------------------------- iframes */
  OVERLAYS.forEach(function (o) {
    var f = document.createElement("iframe");
    f.src = "overlays/" + o.id + ".html?preview=1";
    f.title = o.label;
    f.setAttribute("data-overlay", o.id);
    f.setAttribute("allowtransparency", "true");
    stage.appendChild(f);
    frames[o.id] = f;

    var lab = document.createElement("label");
    lab.className = "row";
    var cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = true;
    cb.id = "t-" + o.id;
    cb.addEventListener("change", function () {
      f.classList.toggle("off", !cb.checked);
      post(f, { type: "visible", visible: cb.checked });   // comme obsSourceVisibleChanged
    });
    lab.appendChild(cb);
    lab.appendChild(document.createTextNode(" " + o.label));
    $("toggles").appendChild(lab);
  });

  function post(frame, msg) {
    msg.channel = "juststream-overlay";
    try { frame.contentWindow.postMessage(msg, "*"); } catch (e) { /* iframe pas prête */ }
  }
  function broadcast(data) {
    current = data;
    Object.keys(frames).forEach(function (k) { post(frames[k], { type: "data", data: data }); });
  }
  window.addEventListener("message", function (ev) {
    var m = J.obj(ev.data);
    if (!m || m.channel !== "juststream-overlay" || m.type !== "ready") return;
    Object.keys(frames).forEach(function (k) {
      if (frames[k].contentWindow === ev.source && current) post(frames[k], { type: "data", data: current });
    });
  });

  $("replay").addEventListener("click", function () {
    Object.keys(frames).forEach(function (k) { post(frames[k], { type: "visible", visible: true }); });
  });
  $("bgSel").addEventListener("change", function () { $("bg").setAttribute("data-bg", this.value); });

  /* ---------------------------------------------------------------- démonstration */
  function demoData() {
    var d = JSON.parse(JSON.stringify(J.DEMO));       // copie : les données d'origine ne changent pas
    var theme = $("d-theme").value;
    d.speaker.name = J.str($("d-name").value, 80);
    d.scene.name = J.str($("d-sujet").value, 160);
    d.scene.theme = theme;
    d.scenes[0].name = d.scene.name;
    d.theme = theme || null;
    d.media.legend = J.str($("d-legend").value, 160);
    d.media.selected = $("d-media").checked;
    d.view.name = d.media.selected ? "intv1_media" : "intv1_only";
    return d;
  }
  ["d-name", "d-sujet", "d-legend", "d-theme", "d-media"].forEach(function (id) {
    $(id).addEventListener("input", function () { if (mode === "demo") broadcast(demoData()); });
    $(id).addEventListener("change", function () { if (mode === "demo") broadcast(demoData()); });
  });
  // La fonction (2e ligne) est un paramètre d'URL de l'overlay : on recharge l'iframe.
  var roleTimer = null;
  $("d-role").addEventListener("input", function () {
    clearTimeout(roleTimer);
    roleTimer = setTimeout(function () {
      var v = J.str($("d-role").value, 80);
      frames.intervenant.src = "overlays/intervenant.html?preview=1" + (v ? "&fonction=" + encodeURIComponent(v) : "");
    }, 400);
  });

  /* ---------------------------------------------------------------- données réelles */
  function defaultApi() {
    var raw = J.param("api", J.config.apiUrl);
    try { return new URL(raw, new URL("overlays/", window.location.href)).href; } catch (e) { return ""; }
  }
  $("apiUrl").value = defaultApi();

  function setStatus(s, text) {
    $("status").setAttribute("data-s", s);
    $("statusText").textContent = text;
  }

  function row(label, value, source) {
    var tr = document.createElement("tr");
    var a = document.createElement("td"), b = document.createElement("td");
    a.textContent = label;
    b.textContent = value === null || value === undefined || value === "" ? "—" : String(value);
    if (source) {
      var s = document.createElement("span");
      s.className = "src " + source;
      s.textContent = "(" + ({ state: "état", fallback: "par défaut", inferred: "déduite", demo: "démo" }[source] || source) + ")";
      b.appendChild(s);
    }
    tr.appendChild(a); tr.appendChild(b);
    return tr;
  }

  function showLive(d) {
    var t = $("liveTable");
    t.textContent = "";
    var o = J.obj;
    t.appendChild(row("Stream", o(d.stream) && d.stream.name, o(d.stream) && d.stream.source));
    t.appendChild(row("Phase", o(d.phase) && (d.phase.id + (d.phase.file ? " · " + d.phase.file : "")), o(d.phase) && d.phase.source));
    t.appendChild(row("Vue", o(d.view) && d.view.name, o(d.view) && d.view.source));
    t.appendChild(row("Intervenant", o(d.speaker) && d.speaker.name));
    t.appendChild(row("Média", o(d.media) && (d.media.selected ? (d.media.name || d.media.file) + " — « " + (d.media.legend || "") + " »" : "non affiché (" + (d.media.reason || "") + ")")));
    t.appendChild(row("Scène", o(d.scene) && d.scene.name, o(d.scene) && d.scene.source));
    t.appendChild(row("Thème", d.theme));
    t.appendChild(row("Requêtes", J.stats.requests + " (en parallèle max : " + J.stats.maxInflight + ")"));
    var w = $("liveWarn");
    w.textContent = "";
    (Array.isArray(d.warnings) ? d.warnings : []).forEach(function (x) {
      var li = document.createElement("li");
      li.textContent = J.str(x, 300);
      w.appendChild(li);
    });
  }

  function startLive() {
    stopLive();
    var url = $("apiUrl").value.trim();
    try {
      var u = new URL(url, window.location.href);
      if (!/^https?:$|^file:$/.test(u.protocol)) throw new Error();
      url = u.href;
    } catch (e) { setStatus("error", "Adresse d'API invalide"); return; }
    setStatus("", "Connexion…");
    poller = J.Poller(url, function (d) {
      broadcast(d);
      showLive(d);
    }, function (s, msg) {
      if (s === "ok") setStatus("ok", "API connectée — actualisation toutes les " + J.num("poll", J.config.pollMs, 250, 10000) + " ms");
      else setStatus("error", "API injoignable (" + msg + ") — dernières données conservées, nouvelle tentative…");
    });
  }
  function stopLive() { if (poller) { poller.stop(); poller = null; } }
  $("apiApply").addEventListener("click", function () { if (mode === "live") startLive(); });

  /* ---------------------------------------------------------------- mode */
  function setMode(m) {
    mode = m;
    document.querySelectorAll("#mode button").forEach(function (b) {
      b.classList.toggle("on", b.getAttribute("data-mode") === m);
    });
    $("demoPanel").classList.toggle("hidden", m !== "demo");
    $("livePanel").classList.toggle("hidden", m !== "live");
    if (m === "demo") {
      stopLive();
      setStatus("demo", "Mode démonstration — aucune requête réseau");
      broadcast(demoData());
    } else {
      startLive();
    }
  }
  document.querySelectorAll("#mode button").forEach(function (b) {
    b.addEventListener("click", function () { setMode(b.getAttribute("data-mode")); });
  });

  /* ---------------------------------------------------------------- adresses OBS */
  (function urls() {
    var base = new URL("overlays/", window.location.href);
    var box = $("urls");
    OVERLAYS.forEach(function (o) {
      var href = new URL(o.id + ".html", base).href;
      var div = document.createElement("div");
      var code = document.createElement("code");
      code.textContent = href;
      code.title = href;
      var btn = document.createElement("button");
      btn.type = "button"; btn.className = "btn"; btn.textContent = "Copier";
      btn.addEventListener("click", function () {
        if (navigator.clipboard) navigator.clipboard.writeText(href).then(function () { btn.textContent = "Copié"; });
      });
      div.appendChild(code); div.appendChild(btn);
      box.appendChild(div);
    });
    if (window.location.protocol === "file:") {
      $("urlNote").textContent = "Page ouverte depuis un fichier local : pour les données réelles, indiquez l'adresse complète de l'API (http://…/api/overlay.php).";
    }
  })();

  setMode(J.param("mode", "demo") === "live" ? "live" : "demo");
})();
