/*
 * JustStream Overlays — noyau commun (JavaScript natif, sans dépendance).
 *
 *  - lecture de la configuration (config/config.js + paramètres d'URL) ;
 *  - interrogation séquentielle de l'API (jamais deux requêtes en même temps),
 *    avec délai maximum, nouvelle tentative et conservation des dernières
 *    données valides ;
 *  - mode démonstration (?demo=1) et pilotage par preview.html (?preview=1),
 *    sans aucun accès à l'API ;
 *  - affichage sécurisé : uniquement textContent, jamais innerHTML ;
 *  - animations : rejouées seulement si le contenu affiché change réellement ;
 *  - événements OBS (obsSourceVisibleChanged).
 */
(function () {
  "use strict";

  var DEFAULTS = {
    apiUrl: "../api/overlay.php",
    pollMs: 750,
    timeoutMs: 2500,
    maxRetryMs: 5000,
    animation: { outMs: 300, replayOnObsShow: true },
    themeAccents: { red: "#DC2626", blue: "#3B82F6" },
    applyTheme: true,
    intervenant: { uppercase: true, role: "" },
    sujet: { mode: "auto", label: "Sujet" },
    media: { label: "Média" },
    direct: { text: "Direct" },
    horloge: { seconds: false, blink: false },
    logo: { src: "../assets/logo.png" }
  };

  function merge(base, extra) {
    var out = {};
    var k;
    for (k in base) { if (Object.prototype.hasOwnProperty.call(base, k)) out[k] = base[k]; }
    if (!extra || typeof extra !== "object") return out;
    for (k in extra) {
      if (!Object.prototype.hasOwnProperty.call(extra, k)) continue;
      var v = extra[k];
      if (v && typeof v === "object" && !Array.isArray(v) && base[k] && typeof base[k] === "object") {
        out[k] = merge(base[k], v);
      } else {
        out[k] = v;
      }
    }
    return out;
  }

  var cfg = merge(DEFAULTS, window.JUSTSTREAM_OVERLAY_CONFIG);
  var params = new URLSearchParams(window.location.search);

  /* ------------------------------------------------------------------ outils */
  function param(name, def) {
    return params.has(name) ? params.get(name) : def;
  }
  function flag(name, def) {
    if (!params.has(name)) return def;
    var v = String(params.get(name)).toLowerCase();
    return !(v === "0" || v === "false" || v === "non" || v === "off" || v === "no");
  }
  function num(name, def, min, max) {
    var n = Number(param(name, def));
    if (!isFinite(n)) n = def;
    return Math.min(max, Math.max(min, n));
  }
  /* Convertit n'importe quelle valeur reçue en texte sûr (affiché via textContent). */
  function str(v, max) {
    if (typeof v === "number" && isFinite(v)) v = String(v);
    if (typeof v !== "string") return "";
    v = v.replace(/[\u0000-\u001F\u007F]+/g, " ").replace(/\s+/g, " ").trim();
    var lim = max || 200;
    return v.length > lim ? v.slice(0, lim) : v;
  }
  function obj(v) { return v && typeof v === "object" && !Array.isArray(v) ? v : null; }

  /* ------------------------------------------------------------------ données */
  /* Données fictives du mode démonstration (jamais envoyées au serveur). */
  var DEMO = {
    ok: true, api: "juststream-overlay", version: 1, demo: true,
    stream: { name: "demo", source: "demo" },
    phase: { id: "p01", file: "phase_1.json", source: "demo", valid: true },
    view: { name: "intv1_media", source: "demo" },
    speaker: { name: "Momo", color: "336699", box: 1 },
    media: { selected: true, file: "pdf.pdf", name: "bouton", legend: "Bouton du Stream Deck",
             page: 3, in_phase: true, source: "demo" },
    scene: { index: 1, name: "Présentation de JustStream", view: "intv1_media", media: "bouton",
             theme: "red", source: "demo" },
    scenes: [
      { index: 1, name: "Présentation de JustStream", view: "intv1_media", media: "bouton", theme: "red" },
      { index: 2, name: "Questions du public", view: "intv1_only", media: "", theme: "blue" }
    ],
    themes: ["red", "blue"],
    theme: "red",
    warnings: []
  };

  /* Vérifie la forme générale d'une réponse de l'API overlay. */
  function isValidPayload(d) {
    return !!(obj(d) && d.api === "juststream-overlay" && d.ok !== false);
  }

  /* Texte du bandeau Sujet (voir README) : ?texte > ?scene=N > scène déduite. */
  function subjectText(d) {
    if (params.has("texte")) return str(params.get("texte"), 160);
    if (params.has("scene")) {
      var n = parseInt(params.get("scene"), 10);
      var list = d && Array.isArray(d.scenes) ? d.scenes : [];
      for (var i = 0; i < list.length; i++) {
        if (obj(list[i]) && list[i].index === n) return str(list[i].name, 160);
      }
      return "";
    }
    var mode = String(param("mode", cfg.sujet.mode));
    if (mode === "off") return "";
    var sc = d && obj(d.scene);
    return sc ? str(sc.name, 160) : "";
  }

  /* Thème courant : ?theme > scène choisie par ?scene > thème déduit. */
  function themeName(d) {
    if (params.has("theme")) return str(params.get("theme"), 40);
    if (!d) return "";
    if (params.has("scene") && Array.isArray(d.scenes)) {
      var n = parseInt(params.get("scene"), 10);
      for (var i = 0; i < d.scenes.length; i++) {
        if (obj(d.scenes[i]) && d.scenes[i].index === n) return str(d.scenes[i].theme, 40);
      }
    }
    return str(d.theme, 40);
  }

  function applyTheme(d) {
    if (!cfg.applyTheme && !params.has("theme")) return;
    var t = themeName(d);
    var map = obj(cfg.themeAccents) || {};
    var color = Object.prototype.hasOwnProperty.call(map, t) ? String(map[t]) : "";
    if (!/^#[0-9a-fA-F]{3,8}$/.test(color)) color = "";
    var root = document.documentElement;
    if (color) root.style.setProperty("--js-accent", color);
    else root.style.removeProperty("--js-accent");
    root.setAttribute("data-theme", color ? t : "");
  }

  /* ------------------------------------------------------------------ requêtes */
  var stats = { requests: 0, inflight: 0, maxInflight: 0, errors: 0, lastOk: 0 };

  function resolveApiUrl() {
    var raw = param("api", cfg.apiUrl);
    try {
      var u = new URL(raw, window.location.href);
      if (u.protocol !== "http:" && u.protocol !== "https:" && u.protocol !== "file:") return null;
      return u.href;
    } catch (e) { return null; }
  }

  /*
   * Interrogation séquentielle : la requête suivante n'est programmée qu'une
   * fois la précédente terminée. En cas d'échec, les dernières données valides
   * restent affichées et l'intervalle s'allonge progressivement (maxRetryMs).
   */
  function Poller(url, onData, onStatus) {
    var stopped = false, timer = null, fails = 0;
    var every = num("poll", cfg.pollMs, 250, 10000);
    var timeout = Math.max(500, Number(cfg.timeoutMs) || 2500);
    var maxRetry = Math.max(every, Number(cfg.maxRetryMs) || 5000);

    function schedule() {
      if (stopped) return;
      var delay = fails ? Math.min(maxRetry, every * Math.pow(2, Math.min(fails, 5))) : every;
      timer = setTimeout(tick, delay);
    }

    function tick() {
      timer = null;
      if (stopped) return;
      var ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
      var killer = setTimeout(function () { if (ctrl) ctrl.abort(); }, timeout);
      stats.requests++;
      stats.inflight++;
      stats.maxInflight = Math.max(stats.maxInflight, stats.inflight);
      var sep = url.indexOf("?") >= 0 ? "&" : "?";
      fetch(url + sep + "_=" + Date.now(), {
        method: "GET", cache: "no-store", credentials: "omit",
        signal: ctrl ? ctrl.signal : undefined
      }).then(function (r) {
        return r.text().then(function (t) {
          if (t.length > 1000000) throw new Error("Réponse trop volumineuse");
          var d;
          try { d = JSON.parse(t); } catch (e) { throw new Error("Réponse non JSON (HTTP " + r.status + ")"); }
          if (!obj(d) || d.api !== "juststream-overlay") throw new Error("Réponse inattendue (HTTP " + r.status + ")");
          if (d.ok === false) throw new Error(str(d.error) || "API indisponible");
          return d;
        });
      }).then(function (d) {
        fails = 0;
        stats.lastOk = Date.now();
        onData(d);
        onStatus("ok", "");
      }).catch(function (e) {
        fails++;
        stats.errors++;
        onStatus("error", e && e.name === "AbortError" ? "Délai dépassé" : String(e && e.message || e));
      }).then(function () {
        clearTimeout(killer);
        stats.inflight--;
        schedule();
      });
    }

    tick();
    return { stop: function () { stopped = true; if (timer) clearTimeout(timer); } };
  }

  /* ------------------------------------------------------------------ affichage */
  /*
   * Présentateur d'un élément animé : n'agit que si la « clé » du contenu
   * change. Texte différent pendant l'affichage -> sortie, mise à jour, entrée.
   */
  function Presenter(root, apply) {
    var shown = false, key = null, token = 0;
    var outMs = Math.max(0, Number(cfg.animation.outMs) || 300);

    function show() {
      if (root.classList.contains("no-anim")) root.classList.remove("no-anim");
      void root.offsetWidth;                // relance propre de la transition
      root.classList.add("is-in");
      shown = true;
    }
    function hide() {
      root.classList.remove("is-in");
      shown = false;
    }

    return {
      update: function (vm) {
        var k = JSON.stringify(vm);
        if (k === key) return false;        // contenu identique : rien ne bouge
        key = k;
        var my = ++token;
        if (!vm.visible) { hide(); return true; }
        if (shown) {
          hide();
          setTimeout(function () {
            if (my !== token) return;
            apply(vm);
            show();
          }, outMs);
        } else {
          apply(vm);
          show();
        }
        return true;
      },
      /* OBS vient de réafficher la source : rejouer l'entrée si l'élément est visible. */
      replay: function () {
        if (!shown) return;
        root.classList.add("no-anim");
        root.classList.remove("is-in");
        void root.offsetWidth;
        show();
      },
      isShown: function () { return shown; }
    };
  }

  /* Réduit la taille du texte pour qu'il tienne dans son conteneur. */
  function fitText(el, minPx) {
    el.style.fontSize = "";
    var size = parseFloat(window.getComputedStyle(el).fontSize) || 40;
    var min = minPx || Math.round(size * 0.6);
    var guard = 40;
    while (el.scrollWidth > el.clientWidth + 1 && size > min && guard-- > 0) {
      size -= 2;
      el.style.fontSize = size + "px";
    }
  }

  function setText(el, text) {
    if (el.textContent !== text) el.textContent = text;   // jamais innerHTML
  }

  /* ------------------------------------------------------------------ OBS / aperçu */
  var visibilityHandlers = [];
  function onObsShow(fn) { visibilityHandlers.push(fn); }
  function obsVisible(visible) {
    if (!visible || !cfg.animation.replayOnObsShow) return;
    visibilityHandlers.forEach(function (fn) { try { fn(); } catch (e) { /* ignoré */ } });
  }
  window.addEventListener("obsSourceVisibleChanged", function (e) { obsVisible(!!(e && e.detail)); });

  var debugEl = null;
  function status(kind, msg) {
    document.documentElement.setAttribute("data-js-status", kind);
    if (!flag("debug", false)) return;
    if (!debugEl) {
      debugEl = document.createElement("div");
      debugEl.className = "js-debug";
      document.body.appendChild(debugEl);
    }
    debugEl.setAttribute("data-status", kind);
    var label = kind === "ok" ? "API connectée" : kind === "demo" ? "Mode démonstration"
      : kind === "preview" ? "Aperçu" : "API injoignable : " + msg + " — dernières données conservées";
    setText(debugEl, label);
  }

  /*
   * Démarre un overlay.
   *   render(data) : appelé avec des données valides (API, démo ou aperçu).
   *   needsData    : false pour les overlays sans données (Direct, Horloge, Logo).
   */
  /* Attend la police locale (pour mesurer correctement les textes), 1,5 s maximum. */
  var fontsReady = (function () {
    if (!document.fonts || !document.fonts.load) return Promise.resolve();
    var loads = ["600", "700", "800"].map(function (w) {
      return document.fonts.load(w + ' 40px "JS Condensed"').catch(function () {});
    });
    return Promise.race([
      Promise.all(loads),
      new Promise(function (res) { setTimeout(res, 1500); })
    ]);
  })();

  function start(opts) {
    fontsReady.then(function () { startNow(opts); });
  }

  function startNow(opts) {
    var render = opts.render;
    var last = null;

    function handle(d) {
      last = d;
      applyTheme(d);
      try { render(d); } catch (e) { if (window.console) console.error(e); }
    }

    var inPreview = flag("preview", false) && window.parent !== window;
    if (inPreview) {
      status("preview", "");
      if (opts.needsData === false) handle(null);
      window.addEventListener("message", function (ev) {
        if (ev.source !== window.parent) return;          // seul preview.html parent est écouté
        var m = obj(ev.data);
        if (!m || m.channel !== "juststream-overlay") return;
        if (m.type === "data" && isValidPayload(m.data)) handle(m.data);
        if (m.type === "visible") obsVisible(!!m.visible);
      });
      try { window.parent.postMessage({ channel: "juststream-overlay", type: "ready" }, "*"); } catch (e) { /* ignoré */ }
      return;
    }

    if (opts.needsData === false) { handle(null); status("ok", ""); return; }

    if (flag("demo", false)) {
      status("demo", "");
      handle(DEMO);
      return;
    }

    var url = resolveApiUrl();
    if (!url) { status("error", "adresse d'API invalide"); return; }
    Poller(url, handle, status);
  }

  window.JustStreamOverlay = {
    config: cfg, param: param, flag: flag, num: num, str: str, obj: obj,
    DEMO: DEMO, isValidPayload: isValidPayload, subjectText: subjectText, themeName: themeName,
    Poller: Poller, Presenter: Presenter, fitText: fitText, setText: setText,
    onObsShow: onObsShow, start: start, stats: stats, resolveApiUrl: resolveApiUrl
  };
})();
