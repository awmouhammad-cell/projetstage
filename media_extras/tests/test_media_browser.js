/*
 * Tests du lecteur OBS (media/index.html) dans Chromium, avec la vraie API principale
 * (copie de l'API d'origine) et media_api.php sur deux serveurs PHP temporaires.
 *
 * Lancement :  NODE_PATH=$(npm root -g) node media_extras/tests/test_media_browser.js
 *
 * Le rendu est vérifié au pixel : les PDF et images de test ont 4 quarts de couleurs
 * connues (voir fixtures.py), et la capture est prise avec un fond transparent, comme OBS.
 */
"use strict";
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const zlib = require("zlib");
const assert = require("assert");

const HERE = __dirname;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PAGE_TL = [[220, 30, 30], [30, 160, 220], [200, 30, 200]];
const TR = [30, 200, 60], BL = [40, 40, 220], BR = [240, 220, 30], BLACK = [0, 0, 0], VIDEO = [30, 155, 60];

/* ------------------------------------------------------------------ PNG (capture) -> pixels */
function decodePng(buf) {
  let p = 8, w = 0, h = 0, bpp = 4, idat = [];
  while (p < buf.length) {
    const len = buf.readUInt32BE(p), type = buf.toString("ascii", p + 4, p + 8), data = buf.subarray(p + 8, p + 8 + len);
    if (type === "IHDR") {
      w = data.readUInt32BE(0); h = data.readUInt32BE(4);
      assert.strictEqual(data[8], 8); assert.ok(data[9] === 6 || data[9] === 2, "type PNG " + data[9]);
      bpp = data[9] === 6 ? 4 : 3;                                // RGBA, ou RGB si l'image est entièrement opaque
    }
    if (type === "IDAT") idat.push(data);
    p += 12 + len;
  }
  const raw = zlib.inflateSync(Buffer.concat(idat)), stride = w * bpp, out = Buffer.alloc(h * stride);
  for (let y = 0; y < h; y++) {
    const f = raw[y * (stride + 1)], line = raw.subarray(y * (stride + 1) + 1, (y + 1) * (stride + 1));
    for (let x = 0; x < stride; x++) {
      const a = x >= bpp ? out[y * stride + x - bpp] : 0, b = y ? out[(y - 1) * stride + x] : 0, c = x >= bpp && y ? out[(y - 1) * stride + x - bpp] : 0;
      let v = line[x];
      if (f === 1) v += a; else if (f === 2) v += b; else if (f === 3) v += (a + b) >> 1;
      else if (f === 4) { const pp = a + b - c, pa = Math.abs(pp - a), pb = Math.abs(pp - b), pc = Math.abs(pp - c); v += pa <= pb && pa <= pc ? a : pb <= pc ? b : c; }
      out[y * stride + x] = v & 255;
    }
  }
  return { w, h, px: (x, y) => { const i = (y * w + x) * bpp; return [out[i], out[i + 1], out[i + 2], bpp === 4 ? out[i + 3] : 255]; },
           allTransparent: () => { if (bpp === 3) return false; for (let i = 3; i < out.length; i += 4) if (out[i] !== 0) return false; return true; } };
}

const results = [];
async function test(name, fn) {
  try { await fn(); results.push(true); console.log("  ok   " + name); }
  catch (e) { results.push(false); console.log("  FAIL " + name + "\n       " + (e && e.stack || e)); }
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "juststream-media-"));
  const proc = spawn("python3", [path.join(HERE, "stack.py"), "serve", tmp], { stdio: ["pipe", "pipe", "inherit"] });
  let out = "";
  const info = await new Promise((res, rej) => {
    proc.stdout.on("data", (d) => { out += d; const l = out.split("\n")[0]; if (out.includes("\n")) { try { res(JSON.parse(l)); } catch (e) { rej(e); } } });
    proc.on("exit", (c) => rej(new Error("stack.py : code " + c)));
  });
  const ROOT = info.root, MEDIA = info.media, API = info.api;

  const get = async (url) => { const r = await fetch(url); return { status: r.status, text: await r.text() }; };
  const api = (action) => get(API + "?action=" + action);
  const post = async (action) => { const r = await fetch(MEDIA + "media_api.php?action=" + action, { method: "POST" }); return r.status; };
  const select = async (file) => { for (let i = 0; i < 30; i++) { if ((await api("media_get_current")).text === file) return; await api("media_get_next"); } throw new Error("introuvable " + file); };

  const browser = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
  const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on("pageerror", (e) => consoleErrors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text()); });

  const M = () => page.evaluate(() => JSON.parse(JSON.stringify({ visible: __media.visible, ready: __media.ready, kind: __media.kind, page: __media.page,
    pageCount: __media.pageCount, view: __media.view, renders: __media.renders, loads: __media.loads, errors: __media.errors, video: __media.video })));
  const until = async (fn, what, ms = 8000) => {
    const t0 = Date.now();
    let last;
    while (Date.now() - t0 < ms) { last = await M(); if (fn(last)) return last; await sleep(60); }
    throw new Error("délai dépassé : " + what + " — " + JSON.stringify(last));
  };
  const shot = async () => decodePng(await page.screenshot({ omitBackground: true }));
  const near = (a, b, tol = 12) => Math.abs(a[0] - b[0]) <= tol && Math.abs(a[1] - b[1]) <= tol && Math.abs(a[2] - b[2]) <= tol && a[3] === 255;
  const expectPx = (img, pts) => { for (const [x, y, c, label] of pts) assert.ok(near(img.px(x, y), c), `${label || ""} (${x},${y}) = ${img.px(x, y)} attendu ${c}`); };
  const settle = async () => { await sleep(450); };                 // fondu (250 ms) + rendu
  const renderedSince = async (n) => until((m) => m.renders > n, "rendu PDF");
  const hidden = async () => { await until((m) => !m.visible, "masqué"); await sleep(350); const s = await shot(); assert.ok(s.allTransparent(), "fond non transparent"); };
  const noText = async () => {
    const t = await page.evaluate(() => ({ text: document.body.innerText.trim(), buttons: document.querySelectorAll("button,input,select,a,nav,menu").length,
      sw: document.documentElement.scrollWidth, sh: document.documentElement.scrollHeight }));
    assert.deepStrictEqual(t, { text: "", buttons: 0, sw: 1920, sh: 1080 });
  };

  await page.goto(MEDIA + "index.html");

  await test("au démarrage : rien d'affiché, fond transparent, aucun texte ni bouton, aucun défilement", async () => {
    await sleep(700);
    assert.ok((await shot()).allTransparent());
    await noText();
  });

  await test("Run Media : PDF courant, page et focus_top du JSON (page 2, quart haut-gauche)", async () => {
    assert.strictEqual(await post("media_run"), 200);
    const m = await until((m) => m.visible && m.renders >= 1, "PDF affiché");
    assert.strictEqual(m.kind, "pdf"); assert.strictEqual(m.page, 2); assert.strictEqual(m.pageCount, 3);
    assert.ok(Math.abs(m.view.z - 2) < 1e-6 && m.view.cx === 300 && Math.abs(m.view.cy - 200) < 1e-6, JSON.stringify(m.view));
    await settle();
    expectPx(await shot(), [[500, 540, PAGE_TL[1], "page 2 haut-gauche"], [1400, 540, TR, "haut-droite"], [60, 540, BLACK, "bord"], [1860, 540, BLACK, "bord"]]);
    await noText();
  });

  await test("pages suivante / précédente, bornées (sans accumulation au bout du document)", async () => {
    let r = (await M()).renders;
    await post("media_page_next");
    await until((m) => m.page === 3, "page 3"); await renderedSince(r); await settle();
    const m = await M();
    assert.strictEqual(m.view.z, 1, "nouvelle page : vue entière");
    expectPx(await shot(), [[700, 270, PAGE_TL[2], "page 3"], [1200, 810, BR], [300, 540, BLACK], [1620, 540, BLACK]]);
    await post("media_page_next"); await post("media_page_next");      // déjà à la dernière page
    await sleep(400);
    assert.strictEqual((await M()).page, 3);
    r = (await M()).renders;
    await post("media_page_previous");
    await until((m) => m.page === 2, "page 2 en un seul appui"); await renderedSince(r); await settle();
    expectPx(await shot(), [[700, 270, PAGE_TL[1], "page 2"]]);
  });

  await test("zoom avant / arrière et déplacements haut, bas, gauche, droite (bornés aux bords)", async () => {
    const loads = (await M()).loads;
    await post("media_zoom_in"); await post("media_zoom_in");
    let m = await until((m) => Math.abs(m.view.z - 1.5625) < 1e-6, "zoom 1,5625");
    await renderedSince(m.renders - 1); await settle();
    expectPx(await shot(), [[880, 460, PAGE_TL[1], "haut-gauche"], [1040, 620, BR, "bas-droite"]]);
    for (let i = 0; i < 3; i++) await post("media_zoom_in");
    m = await until((m) => Math.abs(m.view.z - 1.5625 * 1.953125) < 1e-6, "zoom 3,05");
    for (let i = 0; i < 12; i++) await post("media_up");
    m = await until((m) => m.view.cy < 200, "haut");
    const s = 1.35 * m.view.z, hy = 1080 / (2 * s), hx = 1920 / (2 * s);
    assert.ok(Math.abs(m.view.cy - hy) < 1e-6, "arrêté au bord haut");
    for (let i = 0; i < 12; i++) await post("media_left");
    m = await until((m) => Math.abs(m.view.cx - hx) < 1e-6, "bord gauche");
    await settle(); await renderedSince(0); await sleep(300);
    expectPx(await shot(), [[200, 200, PAGE_TL[1], "coin haut-gauche de la page"]]);
    await post("media_right");
    m = await until((m) => m.view.cx > hx + 1, "droite");
    await post("media_down");
    m = await until((m) => m.view.cy > hy + 1, "bas");
    await post("media_zoom_out");
    m = await until((m) => Math.abs(m.view.z - 1.5625 * 1.5625) < 1e-6, "zoom arrière");
    await post("media_view_reset");
    m = await until((m) => m.view.z === 1, "vue entière");
    assert.strictEqual(m.loads, loads, "aucun rechargement du PDF pour zoomer ou déplacer");
  });

  await test("source rechargée par OBS : même page, même zoom (journal rejoué)", async () => {
    await post("media_zoom_in");
    const before = await until((m) => m.view.z > 1, "zoom");
    await page.reload();
    const after = await until((m) => m.visible && m.renders >= 1, "réaffiché");
    assert.deepStrictEqual(after.view, before.view);
    assert.strictEqual(after.page, before.page);
  });

  await test("Blank masque puis réaffiche sans recharger ; Kill arrête et masque", async () => {
    const loads = (await M()).loads;
    await post("media_blank"); await hidden();
    await post("media_blank");
    await until((m) => m.visible, "réaffiché"); await settle();
    assert.strictEqual((await M()).loads, loads);
    await post("media_kill"); await hidden();
    assert.strictEqual((await M()).kind, null);
  });

  await test("image PNG plein cadre 16/9", async () => {
    await select("photo.png");
    await post("media_run");
    await until((m) => m.visible && m.kind === "image", "image"); await settle();
    expectPx(await shot(), [[5, 5, [220, 30, 30]], [1915, 5, TR], [5, 1075, BL], [1915, 1075, BR]]);
  });

  await test("image JPEG portrait : proportions respectées (bandes sur les côtés)", async () => {
    await select("portrait.jpg");
    await post("media_run");
    await until((m) => m.visible && m.kind === "image", "image"); await settle();
    const box = await page.evaluate(() => document.getElementById("img").getBoundingClientRect().toJSON());
    assert.ok(Math.abs(box.width - 540) < 1 && Math.abs(box.height - 1080) < 1 && Math.abs(box.x - 690) < 1, JSON.stringify(box));
    expectPx(await shot(), [[700, 270, [220, 30, 30]], [1220, 810, BR], [680, 540, BLACK], [1240, 540, BLACK]]);
  });

  await test("image WebP carrée", async () => {
    await select("image.webp");
    await post("media_run");
    await until((m) => m.visible && m.kind === "image", "image"); await settle();
    expectPx(await shot(), [[430, 100, [220, 30, 30]], [1480, 1000, BR], [400, 540, BLACK], [1520, 540, BLACK]]);
    await post("media_zoom_in");
    await until((m) => m.view.z > 1, "zoom image"); await sleep(400);
    expectPx(await shot(), [[400, 300, [220, 30, 30], "image agrandie"], [300, 300, [220, 30, 30], "au-delà de l'ancien bord"]]);
  });

  await test("vidéo : lecture avec son, pause, reprise, arrêt, redémarrage, Kill", async () => {
    if (!info.has_video) { console.log("       (ffmpeg absent : test ignoré)"); return; }
    await select("clip.webm");
    await post("media_run");
    await until((m) => m.visible && m.kind === "video" && m.video && !m.video.paused && m.video.time > 0.3, "lecture");
    let m = await M();
    assert.strictEqual(m.video.muted, false, "son actif (géré par OBS)");
    expectPx(await shot(), [[960, 540, VIDEO, "image vidéo"], [100, 540, VIDEO]], 20);
    await post("media_pause");
    m = await until((m) => m.video.paused, "pause");
    const t = m.video.time; await sleep(500);
    assert.ok(Math.abs((await M()).video.time - t) < 0.05, "à l'arrêt pendant la pause");
    await post("media_play");
    await until((m) => !m.video.paused && m.video.time > t + 0.3, "reprise");
    await post("media_restart");
    await until((m) => !m.video.paused && m.video.time < 0.6, "redémarrage");
    await post("media_stop");
    m = await until((m) => m.video.paused && m.video.time < 0.05, "arrêt au début");
    assert.ok(m.visible, "Stop : reste visible");
    await post("media_play");
    await until((m) => !m.video.paused, "lecture");
    await sleep(800);
    await page.reload();                                                         // OBS recharge la source
    m = await until((m) => m.visible && m.video && !m.video.paused, "relecture");
    assert.ok(m.video.time > 0.6, "reprise à la bonne position après rechargement : " + m.video.time);
    await post("media_blank");
    m = await until((m) => !m.visible && m.video.paused, "Blank : masqué et en pause");
    await post("media_blank");
    await until((m) => m.visible && !m.video.paused, "Blank retiré : reprise");
    await post("media_kill");
    await hidden();
    const v = await page.evaluate(() => { const e = document.getElementById("vid"); return { src: e.hasAttribute("src"), ready: e.readyState, paused: e.paused }; });
    assert.deepStrictEqual(v, { src: false, ready: 0, paused: true }, "décodeur libéré, son coupé");
  });

  await test("vidéo : avancer et reculer (bornés au début et à la fin)", async () => {
    if (!info.has_video) { console.log("       (ffmpeg absent : test ignoré)"); return; }
    await select("clip.webm");
    await post("media_run");
    await until((m) => m.visible && m.kind === "video" && m.video && !m.video.paused, "lecture");
    const st = async () => (await (await fetch(MEDIA + "media_api.php?action=media_get_state")).json()).video;
    const t0 = Date.now();
    while (!((await st()).duration > 5.9)) { assert.ok(Date.now() - t0 < 5000, "durée non transmise"); await sleep(100); }
    await post("media_pause");
    await until((m) => m.video.paused, "pause");
    await post("media_seek&position=1");
    await until((m) => Math.abs(m.video.time - 1) < 0.1, "position 1 s");
    await post("media_forward&seconds=3");
    await until((m) => Math.abs(m.video.time - 4) < 0.1 && m.video.paused, "avance de 3 s, toujours en pause");
    await post("media_backward&seconds=2");
    await until((m) => Math.abs(m.video.time - 2) < 0.1, "recul de 2 s");
    await post("media_backward");                                     // 10 s : borné au début
    await until((m) => m.video.time < 0.1, "début");
    await post("media_play");
    await until((m) => !m.video.paused && m.video.time > 0.3, "lecture");
    await post("media_forward");                                      // 10 s : borné à la fin
    await until((m) => m.video.time > 5.8, "fin");
    assert.ok((await M()).visible, "reste visible en fin de vidéo (hold)");
    await post("media_backward&seconds=3");
    await until((m) => !m.video.paused && m.video.time > 2.8 && m.video.time < 4, "reprend 3 s avant la fin");
    await post("media_kill");
    await hidden();
  });

  await test("changement de média : le média affiché reste jusqu'au Run, le suivant est préchargé", async () => {
    await select("doc.pdf");
    await post("media_run");
    await until((m) => m.visible && m.kind === "pdf" && m.renders > 0, "PDF");
    await api("media_get_next");                                                 // image.webp
    await sleep(1200);
    const m = await M();
    assert.ok(m.visible && m.kind === "pdf");
    const pre = await page.evaluate(() => performance.getEntriesByType("resource").some((e) => e.name.includes("image.webp")));
    assert.ok(pre, "image suivante préchargée");
    await post("media_run");
    await until((m) => m.visible && m.kind === "image", "nouveau média");
  });

  await test("changement de phase : le média disparaît et ne revient pas", async () => {
    await until((m) => m.visible, "visible");
    await api("phase_get_next");
    await hidden();
    await api("phase_get_previous");
    await sleep(1000);
    assert.ok(!(await M()).visible);
    assert.ok((await shot()).allTransparent());
  });

  await test("changement de stream : le média disparaît", async () => {
    await post("media_run");
    await until((m) => m.visible, "visible");
    await api("stream_get_next");
    await hidden();
    await post("media_run");                                                     // média du stream 2
    await until((m) => m.visible && m.kind === "image", "stream 2");
    await api("stream_get_previous");
    await hidden();
  });

  await test("fichier supprimé après Run : masqué", async () => {
    await select("photo.png");
    await post("media_run");
    await until((m) => m.visible, "visible");
    fs.unlinkSync(path.join(ROOT, "stream1/medias/photo.png"));
    await hidden();
  });

  await test("PDF illisible : rien à l'antenne, aucun message visible", async () => {
    fs.writeFileSync(path.join(ROOT, "stream1/medias/abime.pdf"), "ceci n'est pas un PDF");
    await select("abime.pdf");
    await post("media_run");
    await until((m) => m.errors.some((e) => e.includes("abime.pdf")), "erreur enregistrée");
    await sleep(400);
    assert.ok((await shot()).allTransparent());
    await noText();
  });

  await test("format non pris en charge (.txt) : rien à l'antenne", async () => {
    await select("notes.txt");
    assert.strictEqual(await post("media_run"), 415);
    await sleep(600);
    assert.ok((await shot()).allTransparent());
    await noText();
  });

  await test("nom de fichier avec espaces et caractères spéciaux", async () => {
    await select("Mon fichier (été) #1 & co+%.pdf");
    await post("media_run");
    await until((m) => m.visible && m.renders > 0 && m.pageCount === 1, "PDF spécial"); await settle();
    expectPx(await shot(), [[700, 270, PAGE_TL[2]]]);
    await post("media_kill");
  });

  await test("PDF de 1500 pages : ouvert rapidement, seules les pages affichées sont lues", async () => {
    await select("zz_manuel.pdf");
    const t0 = Date.now();
    await post("media_run");
    await until((m) => m.visible && m.renders > 0 && m.pageCount === 1500, "gros PDF affiché", 5000);
    const ms = Date.now() - t0;
    assert.ok(ms < 3000, "ouverture en " + ms + " ms");
    await settle();
    expectPx(await shot(), [[700, 270, PAGE_TL[0], "page 1"]]);
    let r = (await M()).renders;
    await post("media_page_next");
    await until((m) => m.page === 2, "page 2"); await renderedSince(r); await settle();
    expectPx(await shot(), [[700, 270, PAGE_TL[1], "page 2"]]);
    await post("media_kill");
    await hidden();
  });

  await test("aucune erreur JavaScript (hors PDF volontairement abîmé)", async () => {
    const real = consoleErrors.filter((e) => !/abime|Invalid PDF|ceci n|404|415/.test(e));
    assert.deepStrictEqual(real, []);
  });

  await browser.close();
  proc.stdin.end();
  const tail = await new Promise((r) => { let t = ""; proc.stdout.on("data", (d) => t += d); proc.on("exit", () => r(t)); });
  await test("aucun avertissement PHP", async () => { assert.ok(!tail.includes("PHP:"), tail); });
  fs.rmSync(tmp, { recursive: true, force: true });
  const ok = results.filter(Boolean).length;
  console.log(`\n${ok}/${results.length} tests réussis`);
  process.exit(ok === results.length ? 0 : 1);
})();
