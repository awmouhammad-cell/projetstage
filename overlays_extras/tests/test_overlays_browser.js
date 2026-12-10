/*
 * Tests navigateur des overlays (Chromium + Playwright), sur un dossier temporaire.
 *
 * Lancement :  node tests/test_overlays_browser.js
 * Prérequis :  Node.js, Playwright (npm install playwright), PHP >= 8.1.
 *
 * Le serveur PHP intégré est lancé sur un port local avec
 * JUSTSTREAM_OVERLAY_ROOT pointant vers un dossier « Stream » temporaire.
 * Les fichiers d'état y sont écrits PAR LE TEST pour simuler la régie.
 */
"use strict";
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const net = require("net");
const assert = require("assert");

const MODULE = path.resolve(__dirname, "..", "..", "overlays");
const REF = path.join(__dirname, "fixtures", "phase_1_reference.json");
const SHOTS = process.env.SHOTS_DIR || null;

function freePort() {
  return new Promise((res) => {
    const s = net.createServer();
    s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); });
  });
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function makeRoot() {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "js-overlay-"));
  const root = path.join(tmp, "Stream");
  fs.mkdirSync(path.join(root, "stream1", "phases", "p01"), { recursive: true });
  fs.mkdirSync(path.join(root, "stream1", "medias"));
  fs.copyFileSync(REF, path.join(root, "stream1", "phases", "p01", "phase_1.json"));
  fs.writeFileSync(path.join(root, "stream1", "medias", "pdf.pdf"), "%PDF-1.4");
  return { tmp, root };
}
const phaseFile = (root) => path.join(root, "stream1", "phases", "p01", "phase_1.json");
function setPhase(root, fn) {
  const d = JSON.parse(fs.readFileSync(REF, "utf8"));
  fn(d);
  fs.writeFileSync(phaseFile(root), JSON.stringify(d, null, 2));
}
function writeJson(p, data) { fs.writeFileSync(p, JSON.stringify(data)); }

const results = [];
let afterEach = null;
async function test(name, fn) {
  try { await fn(); results.push([true, name]); console.log("  ok   " + name); }
  catch (e) { results.push([false, name]); console.log("  FAIL " + name + "\n       " + (e && e.stack || e)); }
  finally { if (afterEach) afterEach(); }
}

async function waitFor(page, fn, arg, timeout = 5000) {
  await page.waitForFunction(fn, arg, { timeout });
}

(async () => {
  const { tmp, root } = makeRoot();
  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const php = spawn("php", ["-S", `127.0.0.1:${port}`, "-t", MODULE], {
    env: Object.assign({}, process.env, { JUSTSTREAM_OVERLAY_ROOT: root }), stdio: "ignore"
  });
  for (let i = 0; i < 50; i++) {
    try { const r = await fetch(base + "/overlay_api.php"); if (r.ok) break; } catch (e) { /* attente */ }
    await sleep(100);
  }

  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 } });
  // Lecteur media simulé (media_api.php?action=media_get_state)
  let player = { ok: true, api: "juststream-media", show: false, visible: false, blank: false, shown: null };
  let playerRequests = 0;
  await ctx.route("**/media/media_api.php*", (r) => {
    playerRequests++;
    r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(player) });
  });
  async function open(url) {
    const page = await ctx.newPage();
    const errors = [];
    const apiRequests = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    page.on("request", (r) => { if (r.url().includes("/overlay_api.php")) apiRequests.push(r); });
    await page.goto(base + url);
    page.errors = errors;
    page.apiRequests = apiRequests;
    return page;
  }
  const shot = async (page, name) => {
    if (!SHOTS) return;
    await sleep(900);                               // fin des animations d'entrée
    await page.screenshot({ path: path.join(SHOTS, name + ".png"), omitBackground: true });
  };

  console.log("Tests navigateur des overlays");
  afterEach = () => setPhase(root, () => {});   // phase de référence restaurée après chaque test

  // ------------------------------------------------------------------ démonstration
  for (const ov of ["intervenant", "sujet", "media", "direct", "horloge", "logo"]) {
    await test(`démo ${ov} : rendu, fond transparent, aucune requête`, async () => {
      const page = await open(`/index.html?type=${ov}&demo=1`);
      await waitFor(page, () => document.querySelector(".ov.is-in"));
      await sleep(700);
      assert.strictEqual(page.apiRequests.length, 0, "requête API en mode démo");
      const buf = await page.screenshot({ omitBackground: true });
      // coin (centre de la page) sans overlay : pixel totalement transparent
      const alpha = await page.evaluate(async (b64) => {
        const img = new Image();
        img.src = "data:image/png;base64," + b64;
        await img.decode();
        const c = document.createElement("canvas");
        c.width = img.width; c.height = img.height;
        const g = c.getContext("2d");
        g.drawImage(img, 0, 0);
        return [g.getImageData(960, 400, 1, 1).data[3], g.getImageData(5, 5, 1, 1).data[3]];
      }, buf.toString("base64"));
      assert.deepStrictEqual(alpha, [0, 0], "fond non transparent");
      const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      assert.strictEqual(bg, "rgba(0, 0, 0, 0)");
      assert.deepStrictEqual(page.errors, []);
      await shot(page, "demo-" + ov);
      await page.close();
    });
  }

  await test("démo : textes attendus", async () => {
    const page = await open("/index.html?type=intervenant&demo=1");
    await waitFor(page, () => document.querySelector(".lt.is-in"));
    assert.strictEqual(await page.textContent(".lt-name .txt"), "Momo");
    const tt = await page.evaluate(() => getComputedStyle(document.querySelector(".lt-name .txt")).textTransform);
    assert.strictEqual(tt, "uppercase");
    await page.close();
    const s = await open("/index.html?type=sujet&demo=1");
    await waitFor(s, () => document.querySelector(".sujet.is-in"));
    assert.strictEqual(await s.textContent(".sujet-band .txt"), "Présentation de JustStream");
    await s.close();
    const m = await open("/index.html?type=media&demo=1");
    await waitFor(m, () => document.querySelector(".md.is-in"));
    assert.strictEqual(await m.textContent(".md-band .txt"), "Bouton du Stream Deck");
    await m.close();
  });

  // ------------------------------------------------------------------ données réelles
  await test("intervenant : nom de intv1 lu dans la phase courante", async () => {
    const page = await open("/index.html?type=intervenant");
    await waitFor(page, () => document.querySelector(".lt.is-in"));
    assert.strictEqual(await page.textContent(".lt-name .txt"), "momo");
    assert.ok(await page.isHidden(".lt-role"), "ligne de fonction vide affichée");
    await page.close();
  });

  await test("injection HTML neutralisée (texte affiché tel quel)", async () => {
    const evil = '<img src=x onerror="window.__xss=1"><b>Momo</b>';
    setPhase(root, (d) => { d.intv1.name = evil; });
    const page = await open("/index.html?type=intervenant");
    await waitFor(page, () => document.querySelector(".lt.is-in"));
    await sleep(500);
    assert.strictEqual(await page.textContent(".lt-name .txt"), evil);
    assert.strictEqual(await page.locator(".lt img, .lt b").count(), 0);
    assert.strictEqual(await page.evaluate(() => window.__xss), undefined);
    await shot(page, "injection");
    await page.close();
    setPhase(root, () => {});
  });

  await test("une seule requête à la fois, même avec une API lente", async () => {
    const page = await ctx.newPage();
    let inflight = 0, maxInflight = 0, count = 0;
    await page.route("**/overlay_api.php*", async (route) => {
      inflight++; count++; maxInflight = Math.max(maxInflight, inflight);
      await sleep(1600);                               // plus lent que l'intervalle (750 ms)
      try { await route.continue(); } finally { inflight--; }
    });
    await page.goto(base + "/index.html?type=intervenant");
    await sleep(5500);
    const stats = await page.evaluate(() => window.JustStreamOverlay.stats);
    assert.strictEqual(maxInflight, 1);
    assert.strictEqual(stats.maxInflight, 1);
    assert.ok(count >= 2 && count <= 4, "nombre de requêtes inattendu : " + count);
    await page.close();
  });

  await test("actualisation sans relancer l'animation ; changement = une seule sortie/entrée", async () => {
    const page = await open("/index.html?type=intervenant");
    await waitFor(page, () => document.querySelector(".lt.is-in"));
    await page.evaluate(() => {
      window.__changes = [];
      new MutationObserver((ms) => ms.forEach(() => window.__changes.push(
        document.querySelector(".lt").classList.contains("is-in")))).observe(
        document.querySelector(".lt"), { attributes: true, attributeFilter: ["class"] });
    });
    const n0 = page.apiRequests.length;
    await sleep(3500);
    assert.ok(page.apiRequests.length - n0 >= 3, "pas d'actualisation");
    assert.deepStrictEqual(await page.evaluate(() => window.__changes), [], "animation relancée");
    setPhase(root, (d) => { d.intv1.name = "Nouvel intervenant"; });
    await waitFor(page, () => document.querySelector(".lt-name .txt").textContent === "Nouvel intervenant");
    await sleep(2500);
    assert.deepStrictEqual(await page.evaluate(() => window.__changes), [false, true]);
    await page.close();
    setPhase(root, () => {});
  });

  await test("serveur injoignable : dernières données conservées puis reprise", async () => {
    const page = await open("/index.html?type=intervenant&debug=1");
    await waitFor(page, () => document.querySelector(".lt.is-in"));
    await page.route("**/overlay_api.php*", (r) => r.abort("connectionrefused"));
    await waitFor(page, () => document.documentElement.getAttribute("data-js-status") === "error");
    await sleep(2500);
    assert.strictEqual(await page.textContent(".lt-name .txt"), "momo");
    assert.ok(await page.evaluate(() => document.querySelector(".lt").classList.contains("is-in")));
    assert.match(await page.textContent(".js-debug"), /dernières données conservées/);
    await shot(page, "deconnexion");
    setPhase(root, (d) => { d.intv1.name = "Après reprise"; });
    await page.unroute("**/overlay_api.php*");
    await waitFor(page, () => document.querySelector(".lt-name .txt").textContent === "Après reprise", null, 10000);
    assert.strictEqual(await page.evaluate(() => document.documentElement.getAttribute("data-js-status")), "ok");
    await page.close();
    setPhase(root, () => {});
  });

  await test("réponse invalide (HTML, JSON étranger) : données conservées", async () => {
    const page = await open("/index.html?type=intervenant");
    await waitFor(page, () => document.querySelector(".lt.is-in"));
    let k = 0;
    await page.route("**/overlay_api.php*", (r) => r.fulfill({
      status: 200, contentType: k++ % 2 ? "application/json" : "text/html",
      body: k % 2 ? "<html>erreur</html>" : JSON.stringify({ speaker: { name: "pirate" } })
    }));
    await sleep(2500);
    assert.strictEqual(await page.textContent(".lt-name .txt"), "momo");
    await page.close();
  });

  await test("média (?source=selection) : masqué sans sélection, affiché avec state_media + vue média", async () => {
    const page = await open("/index.html?type=media&source=selection");
    await sleep(1500);
    assert.ok(!(await page.evaluate(() => document.querySelector(".md").classList.contains("is-in"))));
    writeJson(path.join(root, "stream1", "state_media.json"), { current_media: "pdf.pdf" });
    writeJson(path.join(root, "stream1", "phases", "p01", "state_view.json"), { current_view: "intv1_media" });
    await waitFor(page, () => document.querySelector(".md.is-in"));
    assert.strictEqual(await page.textContent(".md-band .txt"), "Bouton du stream deck");
    await shot(page, "media-live");
    writeJson(path.join(root, "stream1", "phases", "p01", "state_view.json"), { current_view: "intv1_only" });
    await waitFor(page, () => !document.querySelector(".md").classList.contains("is-in"));
    await page.close();
  });

  await test("média (par défaut) : légende du média lancé par le lecteur, quelle que soit la vue", async () => {
    // la vue courante est intv1_only : l'ancien mode masquerait la légende
    writeJson(path.join(root, "stream1", "phases", "p01", "state_view.json"), { current_view: "intv1_only" });
    const page = await open("/index.html?type=media");
    await sleep(1200);
    assert.ok(playerRequests > 0, "lecteur non interrogé");
    assert.ok(!(await page.evaluate(() => document.querySelector(".md").classList.contains("is-in"))));
    const shown = { file: "pdf1.pdf", kind: "pdf", name: "pdf1_stream2", legend: "Données complémentaires" };
    player = { ok: true, api: "juststream-media", show: true, visible: true, blank: false, shown };       // Run
    await waitFor(page, () => document.querySelector(".md.is-in"));
    assert.strictEqual(await page.textContent(".md-band .txt"), "Données complémentaires");
    player = { ok: true, api: "juststream-media", show: false, visible: true, blank: true, shown };       // Blank
    await waitFor(page, () => !document.querySelector(".md").classList.contains("is-in"));
    player = { ok: true, api: "juststream-media", show: true, visible: true, blank: false, shown: Object.assign({}, shown, { legend: "<b>Autre</b>" }) };
    await waitFor(page, () => document.querySelector(".md.is-in") && document.querySelector(".md-band .txt").textContent === "<b>Autre</b>");
    player = { ok: true, api: "juststream-media", show: true, visible: true, blank: false, shown: Object.assign({}, shown, { legend: "" }) };
    await waitFor(page, () => !document.querySelector(".md").classList.contains("is-in"));   // légende vide : masquée
    player = { ok: true, api: "juststream-overlay", show: true, shown };                         // réponse d'une autre API : ignorée
    await sleep(800);
    assert.ok(!(await page.evaluate(() => document.querySelector(".md").classList.contains("is-in"))));
    player = { ok: true, api: "juststream-media", show: false, visible: false, blank: false, shown };     // Kill
    await sleep(600);
    assert.ok(!(await page.evaluate(() => document.querySelector(".md").classList.contains("is-in"))));
    assert.deepStrictEqual(page.errors, []);
    await page.close();
    fs.unlinkSync(path.join(root, "stream1", "phases", "p01", "state_view.json"));
  });

  await test("sujet : scène déduite, ?scene=N, ?texte=, mode=off", async () => {
    let page = await open("/index.html?type=sujet");
    await waitFor(page, () => document.querySelector(".sujet.is-in"));
    assert.strictEqual(await page.textContent(".sujet-band .txt"), "explication des boutons sans media");
    await page.close();
    page = await open("/index.html?type=sujet&scene=1");
    await waitFor(page, () => document.querySelector(".sujet.is-in"));
    assert.strictEqual(await page.textContent(".sujet-band .txt"), "explication des boutons");
    await page.close();
    page = await open("/index.html?type=sujet&texte=" + encodeURIComponent("<script>alert(1)</script>Débat"));
    await waitFor(page, () => document.querySelector(".sujet.is-in"));
    assert.strictEqual(await page.textContent(".sujet-band .txt"), "<script>alert(1)</script>Débat");
    await page.close();
    page = await open("/index.html?type=sujet&mode=off");
    await sleep(1500);
    assert.ok(!(await page.evaluate(() => document.querySelector(".sujet").classList.contains("is-in"))));
    await page.close();
  });

  await test("thème de la scène appliqué à l'accent (red / blue)", async () => {
    setPhase(root, (d) => { d.scenes[1].theme = "blue"; });
    const page = await open("/index.html?type=sujet");
    await waitFor(page, () => document.documentElement.getAttribute("data-theme") === "blue");
    const c = await page.evaluate(() => getComputedStyle(document.querySelector(".sujet-tag")).backgroundColor);
    assert.strictEqual(c, "rgb(59, 130, 246)");
    await page.close();
    setPhase(root, () => {});
  });

  await test("texte long : réduit pour tenir dans le bandeau", async () => {
    const page = await open("/index.html?type=sujet&texte=" + encodeURIComponent("Un sujet particulièrement long pour vérifier que le texte tient dans le bandeau bleu"));
    await waitFor(page, () => document.querySelector(".sujet.is-in"));
    const r = await page.evaluate(() => { const t = document.querySelector(".sujet-band .txt"); return [t.scrollWidth, t.clientWidth, parseFloat(t.style.fontSize || "70")]; });
    assert.ok(r[2] < 70, "taille non réduite");
    await shot(page, "sujet-long");
    await page.close();
  });

  await test("événement OBS : réaffichage rejoue l'entrée", async () => {
    const page = await open("/index.html?type=direct");
    await waitFor(page, () => document.querySelector(".direct.is-in"));
    const seen = await page.evaluate(async () => {
      const el = document.querySelector(".direct");
      const log = [];
      new MutationObserver((ms) => ms.forEach((m) => log.push(/\bis-in\b/.test(m.oldValue || ""))))
        .observe(el, { attributes: true, attributeOldValue: true });
      window.dispatchEvent(new CustomEvent("obsSourceVisibleChanged", { detail: false }));
      window.dispatchEvent(new CustomEvent("obsSourceVisibleChanged", { detail: true }));
      await new Promise((r) => setTimeout(r, 50));
      return log;
    });
    // au moins un état intermédiaire sans « is-in », puis de nouveau visible
    assert.ok(seen.includes(false), JSON.stringify(seen));
    assert.ok(await page.evaluate(() => document.querySelector(".direct").classList.contains("is-in")));
    await page.close();
  });

  await test("horloge : HH:MM du poste", async () => {
    const page = await open("/index.html?type=horloge");
    await waitFor(page, () => document.querySelector(".clock.is-in"));
    const [shown, now] = await page.evaluate(() => {
      const d = new Date(); const two = (n) => String(n).padStart(2, "0");
      return [document.querySelector(".clock").getAttribute("data-time"), two(d.getHours()) + ":" + two(d.getMinutes())];
    });
    assert.strictEqual(shown, now);
    assert.strictEqual(page.apiRequests.length, 0);
    await page.close();
  });

  await test("logo : ?src= refuse javascript:, image absente masquée", async () => {
    let page = await open("/index.html?type=logo&src=" + encodeURIComponent("javascript:alert(1)"));
    await sleep(800);
    assert.strictEqual(await page.getAttribute(".logo", "data-error"), "adresse de logo refusée");
    assert.ok(!(await page.evaluate(() => document.querySelector(".logo").classList.contains("is-in"))));
    await page.close();
    page = await open("/index.html?type=logo&src=" + encodeURIComponent("../assets/absent.png"));
    await sleep(800);
    assert.strictEqual(await page.getAttribute(".logo", "data-error"), "logo introuvable");
    await page.close();
  });

  await test("sans ?type : les 6 overlays dans une seule source, une seule connexion", async () => {
    const page = await open("/index.html");
    await page.waitForFunction(() => document.querySelectorAll(".ov.is-in").length === 5, null, { timeout: 6000 });
    await sleep(2500);
    // 5 visibles : le bandeau Média reste masqué (aucun média sélectionné)
    assert.strictEqual(await page.locator(".stage > .ov").count(), 6);
    assert.ok(!(await page.evaluate(() => document.querySelector(".md").classList.contains("is-in"))));
    assert.strictEqual(await page.textContent(".lt-name .txt"), "momo");
    const st = await page.evaluate(() => window.JustStreamOverlay.stats);
    assert.strictEqual(st.maxInflight, 1);
    assert.ok(st.requests >= 3 && st.requests <= 6, "requêtes : " + st.requests);
    await shot(page, "tout");
    assert.deepStrictEqual(page.errors, []);
    await page.close();
  });

  // ------------------------------------------------------------------ preview.html
  await test("preview : démo sans aucune requête, puis données réelles par une seule source", async () => {
    const page = await open("/preview.html");
    await sleep(2000);
    assert.strictEqual(page.apiRequests.length, 0, "requête en mode démo");
    const f = page.frameLocator('iframe[data-overlay="intervenant"]');
    assert.strictEqual(await f.locator(".lt-name .txt").textContent(), "Momo");
    await page.fill("#d-name", "Camille <i>test</i>");
    await sleep(900);
    assert.strictEqual(await f.locator(".lt-name .txt").textContent(), "Camille <i>test</i>");
    await page.uncheck("#d-media");
    await sleep(800);
    const mf = page.frameLocator('iframe[data-overlay="media"]');
    assert.ok(!(await mf.locator(".md").evaluate((el) => el.classList.contains("is-in"))));
    assert.strictEqual(page.apiRequests.length, 0, "le mode démo a contacté le serveur");
    await page.click('button[data-mode="live"]');
    await sleep(2500);
    assert.strictEqual(await f.locator(".lt-name .txt").textContent(), "momo");
    const fromFrames = page.apiRequests.filter((r) => r.frame() !== page.mainFrame()).length;
    assert.strictEqual(fromFrames, 0, "les iframes interrogent l'API elles-mêmes");
    assert.ok(page.apiRequests.length >= 2);
    assert.deepStrictEqual(page.errors, []);
    await page.close();
  });

  await browser.close();
  php.kill();
  fs.rmSync(tmp, { recursive: true, force: true });

  const failed = results.filter((r) => !r[0]).length;
  console.log(`\n${results.length - failed} réussi(s), ${failed} échec(s)`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
