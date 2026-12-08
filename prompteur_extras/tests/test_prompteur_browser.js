/*
 * Tests navigateur du prompteur (Chromium + Playwright), sur une copie temporaire.
 *
 * Lancement :  node tests/test_prompteur_browser.js
 * Prérequis :  Node.js 18+, Playwright (npm install playwright), PHP >= 8.1.
 *
 * Le module est copié dans un dossier temporaire (le vrai data/prompteur_state.json
 * n'est jamais touché) et servi par le serveur PHP intégré, avec un dossier
 * « Stream » temporaire.
 */
"use strict";
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const net = require("net");
const crypto = require("crypto");
const assert = require("assert");

const MODULE = path.resolve(__dirname, "..", "..", "prompteur");
const FIX = path.join(__dirname, "fixtures");
const SHOTS = process.env.SHOTS_DIR || null;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function freePort() {
  return new Promise((res) => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); }); });
}
function copyDir(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  for (const e of fs.readdirSync(src, { withFileTypes: true })) {
    if (e.name === "tests" || e.name === "node_modules") continue;
    const a = path.join(src, e.name), b = path.join(dst, e.name);
    if (e.isDirectory()) copyDir(a, b); else fs.copyFileSync(a, b);
  }
}
const sha = (p) => crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");

const results = [];
let afterEach = null;
async function test(name, fn) {
  try { await fn(); results.push(true); console.log("  ok   " + name); }
  catch (e) { results.push(false); console.log("  FAIL " + name + "\n       " + (e && e.stack || e)); }
  finally { if (afterEach) await afterEach(); }
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "prompteur-"));
  const mod = path.join(tmp, "prompteur");
  copyDir(MODULE, mod);
  const root = path.join(tmp, "Stream");
  const s1 = path.join(root, "stream1");
  fs.mkdirSync(path.join(s1, "phases", "p01"), { recursive: true });
  fs.mkdirSync(path.join(s1, "prompteur"));
  fs.copyFileSync(path.join(FIX, "phase_1_reference.json"), path.join(s1, "phases", "p01", "phase_1.json"));
  const txt = path.join(s1, "prompteur", "test.txt");
  const ORIGINAL = fs.readFileSync(path.join(FIX, "test.txt"));
  fs.writeFileSync(txt, ORIGINAL);
  const stateFile = path.join(mod, "prompteur_state.json");
  const INITIAL_STATE = JSON.stringify({ visible: true, playing: true, speed: 120 });
  fs.writeFileSync(stateFile, INITIAL_STATE);

  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const php = spawn("php", ["-S", `127.0.0.1:${port}`, "-t", mod], {
    env: Object.assign({}, process.env, { JUSTSTREAM_PROMPTEUR_ROOT: root, PHP_CLI_SERVER_WORKERS: "4" }), stdio: "ignore"
  });
  for (let i = 0; i < 50; i++) {
    try { if ((await fetch(base + "/prompteur_api.php?action=prompteur_get_state")).ok) break; } catch (e) { /* attente */ }
    await sleep(100);
  }
  const action = async (a, extra) => {
    const r = await fetch(`${base}/prompteur_api.php?action=${a}${extra || ""}`, { method: "POST" });
    const d = await r.json();
    assert.ok(d.ok, JSON.stringify(d));
    return d.state;
  };
  afterEach = async () => {
    fs.writeFileSync(stateFile, INITIAL_STATE);
    fs.writeFileSync(txt, ORIGINAL);
  };

  const browser = await chromium.launch();
  async function open(url, viewport) {
    const page = await browser.newPage({ viewport: viewport || { width: 1920, height: 60 } });
    page.errors = [];
    page.api = [];
    page.on("pageerror", (e) => page.errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") page.errors.push(m.text()); });
    page.on("request", (r) => { if (r.url().includes("/prompteur_api.php")) page.api.push(r); });
    await page.goto(base + url);
    return page;
  }
  const X = (page) => page.evaluate(() => window.Prompteur.getX());
  const ready = (page) => page.waitForFunction(() => window.Prompteur && window.Prompteur.isShown() && window.Prompteur.getTextWidth() > 0, null, { timeout: 8000 });
  /* Vitesse mesurée (px/s) sur une durée donnée, par échantillonnage à chaque image. */
  const sample = (page, ms) => page.evaluate((ms) => new Promise((res) => {
    const pts = [];
    const t0 = performance.now();
    (function f(t) {
      pts.push([t, window.Prompteur.getX()]);
      if (t - t0 < ms) requestAnimationFrame(f); else res(pts);
    })(t0);
  }), ms);
  function speedOf(pts) {
    // ignore un éventuel retour à droite (boucle)
    let dist = 0, time = 0;
    for (let i = 1; i < pts.length; i++) {
      const dx = pts[i - 1][1] - pts[i][1];
      if (dx >= 0) { dist += dx; time += pts[i][0] - pts[i - 1][0]; }
    }
    return dist / (time / 1000);
  }

  console.log("Tests navigateur du prompteur");

  await test("apparence par défaut : 60 px, texte blanc 28 px, fond noir 60 %, une ligne", async () => {
    const page = await open("/index.html");
    await ready(page);
    const s = await page.evaluate(() => {
      const b = document.getElementById("band"), t = document.getElementById("text");
      const cb = getComputedStyle(b), ct = getComputedStyle(t);
      return { h: b.getBoundingClientRect().height, w: b.getBoundingClientRect().width, bg: cb.backgroundColor,
               fs: ct.fontSize, color: ct.color, th: t.getBoundingClientRect().height, ws: ct.whiteSpace,
               body: getComputedStyle(document.body).backgroundColor, n: document.body.querySelectorAll("button, h1, h2, input").length };
    });
    assert.deepStrictEqual([Math.round(s.h * 100) / 100, Math.round(s.w * 100) / 100], [60, 1920]);  // arrondi sous-pixel de Chromium
    assert.strictEqual(s.bg, "rgba(0, 0, 0, 0.6)");
    assert.strictEqual(s.fs, "28px");
    assert.strictEqual(s.color, "rgb(255, 255, 255)");
    assert.strictEqual(Math.round(s.th * 100) / 100, 60);
    assert.strictEqual(s.ws, "pre");
    assert.strictEqual(s.body, "rgba(0, 0, 0, 0)");
    assert.strictEqual(s.n, 0, "contrôle visible dans la page OBS");
    assert.deepStrictEqual(page.errors, []);
    await page.close();
  });

  await test("fond transparent en dehors du bandeau (source plus haute que 60 px)", async () => {
    const page = await open("/index.html", { width: 1920, height: 200 });
    await ready(page);
    await sleep(500);
    const buf = await page.screenshot({ omitBackground: true });
    if (SHOTS) fs.writeFileSync(path.join(SHOTS, "prompteur-200px.png"), buf);
    const a = await page.evaluate(async (b64) => {
      const img = new Image(); img.src = "data:image/png;base64," + b64; await img.decode();
      const c = document.createElement("canvas"); c.width = img.width; c.height = img.height;
      const g = c.getContext("2d"); g.drawImage(img, 0, 0);
      return [g.getImageData(10, 10, 1, 1).data[3], g.getImageData(960, 120, 1, 1).data[3], g.getImageData(5, 170, 1, 1).data[3]];
    }, buf.toString("base64"));
    assert.strictEqual(a[0], 0);
    assert.strictEqual(a[1], 0);
    assert.ok(Math.abs(a[2] - 153) <= 2, "opacité du fond : " + a[2]);
    await page.close();
  });

  await test("défilement droite → gauche à vitesse constante, quelle que soit la longueur", async () => {
    const page = await open("/index.html");
    await ready(page);
    const x0 = await X(page);
    assert.ok(x0 > 1500, "le texte doit entrer par la droite : " + x0);
    const v1 = speedOf(await sample(page, 2000));
    fs.writeFileSync(txt, "Un texte beaucoup plus long. ".repeat(60));
    await page.waitForFunction(() => window.Prompteur.getTextWidth() > 10000, null, { timeout: 5000 });
    await sleep(300);
    const v2 = speedOf(await sample(page, 2000));
    assert.ok(Math.abs(v1 - 120) < 6, "vitesse texte court : " + v1);
    assert.ok(Math.abs(v2 - 120) < 6, "vitesse texte long : " + v2);
    await page.close();
  });

  await test("actualisations de l'API : aucun redémarrage du défilement", async () => {
    const page = await open("/index.html");
    await ready(page);
    const n0 = page.api.length;
    const pts = await sample(page, 3000);
    assert.ok(page.api.length - n0 >= 5, "pas d'actualisation : " + (page.api.length - n0));
    for (let i = 1; i < pts.length; i++) assert.ok(pts[i][1] <= pts[i - 1][1] + 0.01, "saut en arrière à " + i);
    // le texte n'est renvoyé qu'une fois : les réponses suivantes n'ont que son empreinte
    const known = page.api.filter((r) => r.url().includes("known=")).length;
    assert.ok(known >= 4);
    await page.close();
  });

  await test("pause : position exacte conservée ; reprise depuis cette position", async () => {
    const page = await open("/index.html");
    await ready(page);
    await sleep(800);
    await action("prompteur_pause");
    await page.waitForFunction(() => !window.Prompteur.isPlaying(), null, { timeout: 3000 });
    const xp = await X(page);
    await sleep(1500);
    assert.strictEqual(await X(page), xp, "le texte a bougé pendant la pause");
    await action("prompteur_play");
    await page.waitForFunction(() => window.Prompteur.isPlaying(), null, { timeout: 3000 });
    const pts = await sample(page, 500);
    assert.ok(Math.abs(pts[0][1] - xp) < 6, `reprise depuis ${pts[0][1]} au lieu de ${xp}`);
    assert.ok(pts[pts.length - 1][1] < xp - 30, "pas de reprise");
    await page.close();
  });

  await test("changement de vitesse sans saut (accélérer, ralentir, valeur directe)", async () => {
    const page = await open("/index.html");
    await ready(page);
    const pr = sample(page, 3500);
    await sleep(500);
    await action("prompteur_set_speed", "&value=600");
    await sleep(1200);
    await action("prompteur_speed_down");
    await sleep(800);
    await action("prompteur_set_speed", "&value=40");
    const pts = await pr;
    let maxRate = 0;
    for (let i = 1; i < pts.length; i++) {
      const dt = (pts[i][0] - pts[i - 1][0]) / 1000, dx = pts[i - 1][1] - pts[i][1];
      if (dx < -100) continue;                          // retour à droite (boucle)
      assert.ok(dx >= 0, "recul du texte");
      if (dt > 0.008) maxRate = Math.max(maxRate, dx / dt);
    }
    assert.ok(maxRate < 640, "saut détecté : " + maxRate.toFixed(0) + " px/s");
    const v = speedOf(await sample(page, 1000));
    assert.ok(Math.abs(v - 40) < 4, "vitesse finale " + v);
    await page.close();
  });

  await test("changement réel de texte : redémarrage propre depuis la droite", async () => {
    const page = await open("/index.html");
    await ready(page);
    await sleep(2000);
    assert.ok((await X(page)) < 1700);
    fs.writeFileSync(txt, "Nouveau texte du prompteur");
    await page.waitForFunction(() => document.getElementById("text").textContent === "Nouveau texte du prompteur", null, { timeout: 4000 });
    const x = await X(page);
    assert.ok(x > 1850, "ne repart pas de la droite : " + x);
    await page.close();
  });

  await test("le texte recommence après avoir entièrement quitté l'écran", async () => {
    fs.writeFileSync(txt, "Court");
    await action("prompteur_set_speed", "&value=600");
    const page = await open("/index.html");
    await ready(page);
    const w = await page.evaluate(() => window.Prompteur.getTextWidth());
    const pts = await sample(page, 4500);
    let wrap = -1;
    for (let i = 1; i < pts.length; i++) if (pts[i][1] > pts[i - 1][1] + 100) { wrap = i; break; }
    assert.ok(wrap > 0, "pas de boucle");
    assert.ok(pts[wrap - 1][1] + w < 12, "le texte n'était pas sorti : " + pts[wrap - 1][1]);
    assert.ok(pts[wrap][1] >= 1900, "ne repart pas du bord droit : " + pts[wrap][1]);
    await page.close();
  });

  await test("restart et reload : retour au début ; show / hide / toggle", async () => {
    const page = await open("/index.html");
    await ready(page);
    await sleep(1500);
    await action("prompteur_restart");
    await page.waitForFunction(() => window.Prompteur.getX() > 1880, null, { timeout: 3000 });
    await sleep(1500);
    await action("prompteur_reload");
    await page.waitForFunction(() => window.Prompteur.getX() > 1880, null, { timeout: 3000 });
    await action("prompteur_hide");
    await page.waitForFunction(() => !window.Prompteur.isShown(), null, { timeout: 3000 });
    assert.ok(!(await page.evaluate(() => document.getElementById("band").classList.contains("is-shown"))));
    const xh = await X(page);
    await sleep(800);
    assert.strictEqual(await X(page), xh, "défile alors que le bandeau est masqué");
    await action("prompteur_toggle");
    await page.waitForFunction(() => window.Prompteur.isShown(), null, { timeout: 3000 });
    await page.close();
  });

  await test("aucun texte configuré : bandeau masqué automatiquement", async () => {
    fs.writeFileSync(txt, "\n  \n");
    const page = await open("/index.html");
    await sleep(1500);
    assert.ok(!(await page.evaluate(() => window.Prompteur.isShown())));
    fs.writeFileSync(txt, "Le texte revient");
    await page.waitForFunction(() => window.Prompteur.isShown(), null, { timeout: 4000 });
    await page.close();
  });

  await test("injection HTML : texte affiché tel quel", async () => {
    const evil = '<img src=x onerror="window.__xss=1"><b>gras</b>';
    fs.writeFileSync(txt, evil);
    const page = await open("/index.html");
    await ready(page);
    assert.strictEqual(await page.textContent("#text"), evil);
    assert.strictEqual(await page.locator("#text img, #text b").count(), 0);
    assert.strictEqual(await page.evaluate(() => window.__xss), undefined);
    await page.close();
  });

  await test("coupure réseau : dernier texte conservé, défilement continu, reprise", async () => {
    const page = await open("/index.html?debug=1");
    await ready(page);
    await page.route("**/prompteur_api.php*", (r) => r.abort("connectionrefused"));
    await page.waitForFunction(() => document.documentElement.getAttribute("data-status") === "error", null, { timeout: 5000 });
    const x1 = await X(page);
    await sleep(1500);
    assert.ok((await X(page)) < x1 - 100, "le défilement s'est arrêté");
    assert.ok(await page.evaluate(() => window.Prompteur.isShown()));
    assert.match(await page.textContent(".pr-debug"), /dernier texte conservé/);
    fs.writeFileSync(txt, "Après la coupure");
    await page.unroute("**/prompteur_api.php*");
    await page.waitForFunction(() => document.getElementById("text").textContent === "Après la coupure", null, { timeout: 12000 });
    await page.close();
  });

  await test("une seule requête à la fois, même avec une API lente", async () => {
    const page = await browser.newPage({ viewport: { width: 1920, height: 60 } });
    let inflight = 0, max = 0, n = 0;
    await page.route("**/prompteur_api.php*", async (route) => {
      inflight++; n++; max = Math.max(max, inflight);
      await sleep(1000);
      try { await route.continue(); } finally { inflight--; }
    });
    await page.goto(base + "/index.html");
    await sleep(4500);
    assert.strictEqual(max, 1);
    assert.ok(n >= 2 && n <= 4, "requêtes : " + n);
    await page.close();
  });

  await test("paramètres d'URL : taille, couleur, opacité, hauteur", async () => {
    const page = await open("/index.html?taille=40&couleur=FFD400&opacite=0.3&hauteur=80&fond=08278B", { width: 1920, height: 80 });
    await ready(page);
    const s = await page.evaluate(() => {
      const b = document.getElementById("band"), t = document.getElementById("text");
      return [getComputedStyle(t).fontSize, getComputedStyle(t).color, getComputedStyle(b).backgroundColor, b.getBoundingClientRect().height];
    });
    assert.deepStrictEqual(s, ["40px", "rgb(255, 212, 0)", "rgba(8, 39, 139, 0.3)", 80]);
    await page.close();
  });

  await test("index.html?demo=1 : aucune requête réseau", async () => {
    const page = await open("/index.html?demo=1");
    await ready(page);
    await sleep(1000);
    assert.strictEqual(page.api.length, 0);
    await page.close();
  });

  await test("preview : commandes de démonstration sans requête ni écriture", async () => {
    const before = sha(stateFile);
    const page = await open("/preview.html", { width: 1500, height: 850 });
    const frame = () => page.frames().find((f) => f.url().includes("index.html"));
    await page.waitForFunction(() => {
      const f = document.getElementById("frame").contentWindow;
      return f.Prompteur && f.Prompteur.isShown() && f.Prompteur.getTextWidth() > 0;
    }, null, { timeout: 8000 });
    const fx = () => frame().evaluate(() => window.Prompteur.getX());
    await page.click("#b-play");                                   // pause
    await sleep(300);
    const xp = await fx();
    await sleep(800);
    assert.strictEqual(await fx(), xp);
    await page.click("#b-play");                                   // lecture
    await page.click("#b-faster"); await page.click("#b-faster");
    assert.strictEqual(await page.textContent("#speedOut"), "160 px/s");
    await page.fill("#text", "Texte de test\nDeuxième ligne");
    await frame().waitForFunction(() => document.getElementById("text").textContent === "Texte de test   •   Deuxième ligne", null, { timeout: 4000 });
    await page.click("#b-visible");
    await frame().waitForFunction(() => !window.Prompteur.isShown(), null, { timeout: 2000 });
    await page.click("#b-visible");
    await page.click("#b-restart");
    await frame().waitForFunction(() => window.Prompteur.getX() > 1880, null, { timeout: 2000 });
    await page.fill("#text", "");
    await sleep(800);
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, "preview-demo.png") });
    assert.strictEqual(page.api.length, 0, "requête réseau en démonstration");
    assert.strictEqual(sha(stateFile), before, "l'état de production a été modifié");
    // production : uniquement des GET
    await page.click('button[data-mode="live"]');
    await sleep(2000);
    assert.ok(page.api.length >= 2);
    assert.ok(page.api.every((r) => r.method() === "GET" && r.url().includes("prompteur_get_state")));
    assert.ok(page.api.every((r) => r.frame() === page.mainFrame()), "l'iframe interroge l'API elle-même");
    assert.strictEqual(sha(stateFile), before);
    assert.deepStrictEqual(page.errors, []);
    await page.close();
  });

  if (SHOTS) {
    const page = await open("/preview.html?mode=live", { width: 1500, height: 850 });
    await sleep(3000);
    await page.screenshot({ path: path.join(SHOTS, "preview-live.png") });
    await page.close();
  }

  await browser.close();
  php.kill();
  fs.rmSync(tmp, { recursive: true, force: true });
  const failed = results.filter((r) => !r).length;
  console.log(`\n${results.length - failed} réussi(s), ${failed} échec(s)`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
