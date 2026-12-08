/*
 * JustStream Overlays — comportement de chaque overlay.
 * La page choisit son overlay avec <body data-overlay="...">.
 */
(function () {
  "use strict";
  var J = window.JustStreamOverlay;
  var cfg = J.config;
  var $ = function (sel) { return document.querySelector(sel); };

  var overlays = {
    /* 1. Intervenant : intv1.name de la phase courante. */
    intervenant: function () {
      var root = $(".lt"), name = $(".lt-name .txt"), roleBox = $(".lt-role"), role = $(".lt-role .txt");
      if (!J.flag("majuscules", cfg.intervenant.uppercase)) root.classList.add("keep-case");
      var p = J.Presenter(root, function (vm) {
        J.setText(name, vm.name);
        J.setText(role, vm.role);
        roleBox.classList.toggle("is-empty", !vm.role);
        J.fitText(name, 40);
        if (vm.role) J.fitText(role, 24);
      });
      J.onObsShow(p.replay);
      J.start({ render: function (d) {
        var sp = J.obj(d && d.speaker);
        var n = sp ? J.str(sp.name, 80) : "";
        p.update({ visible: n !== "", name: n, role: J.str(J.param("fonction", cfg.intervenant.role), 80) });
      } });
    },

    /* 2. Sujet : ?texte, ?scene=N ou scène déduite de la vue courante. */
    sujet: function () {
      var root = $(".sujet"), txt = $(".sujet-band .txt"), tag = $(".sujet-tag");
      var label = J.str(J.param("label", cfg.sujet.label), 30);
      J.setText(tag, label);
      tag.classList.toggle("is-empty", !label);
      var p = J.Presenter(root, function (vm) { J.setText(txt, vm.text); J.fitText(txt, 40); });
      J.onObsShow(p.replay);
      J.start({ render: function (d) {
        var t = J.subjectText(d);
        p.update({ visible: t !== "", text: t });
      } });
    },

    /* 3. Média : légende du média sélectionné ; masqué sans média. */
    media: function () {
      var root = $(".md"), txt = $(".md-band .txt"), tag = $(".md-tag");
      var label = J.str(J.param("label", cfg.media.label), 30);
      J.setText(tag, label);
      tag.classList.toggle("is-empty", !label);
      var p = J.Presenter(root, function (vm) { J.setText(txt, vm.legend); J.fitText(txt, 30); });
      J.onObsShow(p.replay);
      J.start({ render: function (d) {
        var m = J.obj(d && d.media);
        var legend = m && m.selected === true ? J.str(m.legend, 160) : "";
        p.update({ visible: legend !== "", legend: legend });
      } });
    },

    /* 4. Direct : boîte rouge, visibilité pilotée par OBS / Companion. */
    direct: function () {
      var root = $(".direct");
      J.setText($(".direct .txt"), J.str(J.param("texte", cfg.direct.text), 24));
      var p = J.Presenter(root, function () {});
      J.onObsShow(p.replay);
      J.start({ needsData: false, render: function () { p.update({ visible: true }); } });
    },

    /* 5. Horloge : heure locale du PC qui affiche l'overlay. */
    horloge: function () {
      var root = $(".clock"), hh = $(".clock .hh"), mm = $(".clock .mm"), ss = $(".clock .ss");
      var seps = document.querySelectorAll(".clock .sep");
      var withSec = J.flag("secondes", cfg.horloge.seconds);
      var blink = J.flag("clignote", cfg.horloge.blink);
      root.classList.toggle("blink", blink);
      document.querySelectorAll(".clock .sec").forEach(function (el) { el.hidden = !withSec; });
      var two = function (n) { return (n < 10 ? "0" : "") + n; };
      function tick() {
        var d = new Date();
        J.setText(hh, two(d.getHours()));
        J.setText(mm, two(d.getMinutes()));
        if (withSec) J.setText(ss, two(d.getSeconds()));
        if (blink) seps.forEach(function (s) { s.classList.toggle("off", d.getSeconds() % 2 === 1); });
        root.setAttribute("data-time", hh.textContent + ":" + mm.textContent);
        setTimeout(tick, 1000 - (Date.now() % 1000) + 5);   // aligné sur la seconde
      }
      var p = J.Presenter(root, function () {});
      J.onObsShow(p.replay);
      tick();
      J.start({ needsData: false, render: function () { p.update({ visible: true }); } });
    },

    /* 6. Logo : PNG transparent remplaçable (assets/logo.png ou ?src=). */
    logo: function () {
      var root = $(".logo"), img = $(".logo img");
      var src = String(J.param("src", cfg.logo.src) || "");
      // Seulement une image : chemin relatif, http(s) ou data:image
      var okSrc = /^(https?:\/\/|data:image\/(png|jpeg|gif|webp|svg\+xml);|[A-Za-z0-9_.\/-])/i.test(src)
        && !/^javascript:/i.test(src);
      var p = J.Presenter(root, function () {});
      J.onObsShow(p.replay);
      img.addEventListener("load", function () {
        J.start({ needsData: false, render: function () { p.update({ visible: true }); } });
      });
      img.addEventListener("error", function () { root.setAttribute("data-error", "logo introuvable"); });
      if (okSrc) img.src = src; else root.setAttribute("data-error", "adresse de logo refusée");
    }
  };

  var which = document.body.getAttribute("data-overlay");
  if (Object.prototype.hasOwnProperty.call(overlays, which)) overlays[which]();
})();
