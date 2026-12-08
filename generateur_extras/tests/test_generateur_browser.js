/*
 * Tests du générateur web (Chromium + Playwright). Aucun serveur PHP : la page est
 * servie telle quelle, comme sur GitHub Pages ou ouverte depuis le PC.
 *
 * Lancement :  node tests/test_generateur_browser.js
 * Prérequis :  Node.js 18+, Playwright ; PHP (facultatif) pour relire l'export avec votre api.php.
 *
 * Le dossier « Stream » est simulé dans le stockage privé du navigateur (même API que
 * le dossier choisi par l'utilisateur) : aucun dossier réel n'est touché.
 */
"use strict";
const { chromium } = require("playwright");
const { execFileSync } = require("child_process");
const http = require("http");
const fs = require("fs");
const os = require("os");
const path = require("path");
const crypto = require("crypto");
const assert = require("assert");

const MODULE = path.resolve(__dirname, "..", "..", "generateur");
const EXAMPLE = path.resolve(__dirname, "..", "..", "JustStreamGenerator", "examples", "Stream");
const USER_API = path.resolve(__dirname, "..", "..", "JustStreamGenerator", "tests", "php_fixture");
const API_V2 = path.resolve(__dirname, "..", "..", "tout");
// Migration V1 -> V2 de référence : sortie du générateur Windows (Python).
const CASES = JSON.parse(execFileSync("python3", [path.join(__dirname, "migration_cases.py")], { maxBuffer: 1 << 26 }).toString());
const SHOTS = process.env.SHOTS_DIR || null;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sha = (b) => crypto.createHash("sha256").update(b).digest("hex");

function readTree(root) {
  const out = {};
  const walk = (d) => { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else out[path.relative(root, p).split(path.sep).join("/")] = fs.readFileSync(p).toString("base64"); } };
  walk(root);
  return out;
}
function writeTree(root, tree) {
  for (const [rel, b64] of Object.entries(tree)) { const p = path.join(root, rel); fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, Buffer.from(b64, "base64")); }
}

const results = [];
async function test(name, fn) {
  try { await fn(); results.push(true); console.log("  ok   " + name); }
  catch (e) { results.push(false); console.log("  FAIL " + name + "\n       " + (e && e.stack || e)); }
}

/* Fonctions exécutées dans la page : dossier simulé (stockage privé du navigateur). */
const OPFS = {
  async reset(tree) {
    const root = await navigator.storage.getDirectory();
    for await (const [n] of root.entries()) await root.removeEntry(n, { recursive: true });
    const stream = await root.getDirectoryHandle("Stream", { create: true });
    for (const [rel, b64] of Object.entries(tree)) {
      const parts = rel.split("/");
      let d = stream;
      for (const p of parts.slice(0, -1)) d = await d.getDirectoryHandle(p, { create: true });
      const w = await (await d.getFileHandle(parts.at(-1), { create: true })).createWritable();
      await w.write(Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)));
      await w.close();
    }
    await Generateur.useFolder(stream);
  },
  async dump() {
    const out = {};
    const walk = async (d, pre) => {
      for await (const [n, hd] of d.entries()) {
        if (hd.kind === "directory") await walk(hd, pre + n + "/");
        else { const b = new Uint8Array(await (await hd.getFile()).arrayBuffer()); let s = ""; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000)); out[pre + n] = btoa(s); }
      }
    };
    await walk(await (await navigator.storage.getDirectory()).getDirectoryHandle("Stream"), "");
    return out;
  },
};

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "generateur-"));
  // Serveur statique minimal (équivalent de GitHub Pages).
  const server = http.createServer((req, res) => {
    const f = path.join(MODULE, decodeURIComponent(req.url.split("?")[0]).replace(/^\/+/, "") || "index.html");
    if (!f.startsWith(MODULE) || !fs.existsSync(f)) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    fs.createReadStream(f).pipe(res);
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;

  const initial = readTree(EXAMPLE);
  const STATE = { "state.json": '{"current_stream":"stream1"}', "stream1/state.json": '{"current_phase":"p01"}',
    "stream1/phases/p01/state_view.json": '{"current_view":"intv1_only"}', "stream1/command.txt": "next", "stream1/state_media.json": '{"current_media":0}' };
  for (const [k, v] of Object.entries(STATE)) initial[k] = Buffer.from(v).toString("base64");

  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  const shot = async (n) => { if (SHOTS) { await sleep(300); await page.screenshot({ path: path.join(SHOTS, n + ".png") }); } };
  const clickDlg = (label) => page.locator("dialog[open] button", { hasText: label }).click();
  const dump = () => page.evaluate(OPFS.dump);
  const text = (tree, rel) => Buffer.from(tree[rel], "base64").toString("utf8");
  const checkState = (tree) => { for (const [k, v] of Object.entries(STATE)) assert.strictEqual(text(tree, k), v, "fichier d'état modifié : " + k); };

  await page.goto(base + "/index.html");
  await page.evaluate(`window.__opfs = ${JSON.stringify(Object.fromEntries(Object.entries(OPFS).map(([k, f]) => [k, f.toString()])))}`);

  await test("page autonome : aucun appel réseau, aucun PHP", async () => {
    const requests = [];
    page.on("request", (r) => requests.push(r.url()));
    await page.reload();
    await page.getByText("Choisir le dossier Stream…").waitFor();
    await sleep(300);
    assert.deepStrictEqual(requests.filter((u) => !u.endsWith("/index.html")), []);
    await shot("01_accueil");
  });

  await test("dossier connecté : streams listés", async () => {
    await page.evaluate(OPFS.reset, initial);
    await page.locator(".item", { hasText: "stream1" }).waitFor();
    assert.strictEqual(await page.locator(".dot.ok").count(), 1);
    assert.ok((await page.locator(".item", { hasText: "stream1" }).innerText()).includes("2 phase(s)"));
  });

  await test("migration V1 -> V2 identique au générateur Windows (octet pour octet)", async () => {
    assert.ok(Object.keys(CASES).length >= 6);
    for (const [name, c] of Object.entries(CASES)) {
      const got = await page.evaluate((t) => { const n = []; return Generateur.dumps(Generateur.migratePhase(JSON.parse(t), n)); }, c.input);
      assert.strictEqual(got, c.expected, name);
      // idempotente : une phase déjà migrée ne change plus
      const again = await page.evaluate((t) => Generateur.dumps(Generateur.migratePhase(JSON.parse(t), [])), c.expected);
      assert.strictEqual(again, c.expected, name + " (2e passage)");
    }
    const limites = JSON.parse(CASES.cas_limites.expected);
    assert.deepStrictEqual(limites.scenes.map((x) => x.id), ["scene_01", "scene_02", "scene_03", "scene_04", "scene_05"]);
  });

  await test("ouvrir stream1 : V1 migrée en V2 comme le générateur Windows, aucune erreur", async () => {
    await page.locator(".item", { hasText: "stream1" }).getByRole("button", { name: "Ouvrir" }).click();
    await page.getByRole("heading", { name: "Phases" }).waitFor();
    for (const [i, c] of [[0, "exemple_p01_v1"], [1, "exemple_p02_v1"]]) {
      const txt = await page.evaluate((i) => Generateur.dumps(Generateur.project.phases[i]), i);
      assert.strictEqual(txt, CASES[c].expected, c);
    }
    const p = await page.evaluate(() => Generateur.project.phases[0]);
    assert.strictEqual(p.version, "2.0");
    assert.strictEqual(p.intv1.function, "");
    assert.ok(p.scenes.every((x) => /^scene_\d\d$/.test(x.id) && Object.keys(x.overlays).length === 6));
    assert.ok((await page.evaluate(() => Generateur.project.notes.map((n) => n[2]).join("\n"))).includes("migration automatique en V2.0"));
    assert.deepStrictEqual(await page.evaluate(() => Generateur.validate().filter((x) => x.sev === "error")), []);
    assert.deepStrictEqual(Object.keys(await page.evaluate(() => Generateur.project.prompteurs)).sort(), ["ouverture.txt", "test.txt"]);
    await shot("02_phases");
  });

  await test("analyse sans modification : rien n'est écrit", async () => {
    await page.keyboard.press("Control+e");
    await page.getByRole("button", { name: "Analyser (simulation)" }).click();
    await page.getByText("Analyse (rien n'a été écrit)").waitFor();
    // les deux phases V1 seraient réécrites en V2 ; rien n'est touché pendant l'analyse
    assert.ok(/2 fichier\(s\) seraient écrit\(s\)/.test(await page.locator("main").innerText()), await page.locator("main").innerText());
    assert.deepStrictEqual(await dump(), initial);
  });

  await test("modifier l'intervenant, une box à la souris (annuler / rétablir) et un texte", async () => {
    await page.keyboard.press("Control+3");
    await page.locator("label.field", { hasText: "Nom (name)" }).locator("input").fill("Camille");
    await page.locator("label.field", { hasText: "Couleur" }).locator("input.mono").fill("AA3355");
    await page.locator("[data-field=function]").fill("Présentatrice");

    await page.keyboard.press("Control+5");
    await page.locator(".ss-wrap").waitFor();
    await shot("03_supersource");
    const bb = await page.locator(".ss-box", { hasText: "Box 2" }).boundingBox();
    const wrap = await page.locator(".ss-wrap").boundingBox();
    const sx = Math.max(bb.x, wrap.x) + 20, sy = Math.max(bb.y, wrap.y) + 20;
    await page.mouse.move(sx, sy);
    await page.mouse.down();
    await page.mouse.move(sx + wrap.width / 32 * 4, sy - wrap.height / 18 * 2, { steps: 5 });
    await page.mouse.up();
    const box = () => page.evaluate(() => { const v = Generateur.project.phases[0].views.intv1_only.boxes[1]; return [v.x, v.y]; });
    assert.deepStrictEqual(await box(), [-12, 2]);
    await page.keyboard.press("Control+z");
    assert.deepStrictEqual(await box(), [-16, 0], "annuler");
    await page.keyboard.press("Control+y");
    assert.deepStrictEqual(await box(), [-12, 2], "rétablir");

    await page.keyboard.press("Control+8");
    await page.getByRole("button", { name: "Nouveau" }).click();
    await page.locator("dialog[open] input").fill("annonce");
    await clickDlg("Valider");
    await page.locator("textarea").fill("Bienvenue\nDeuxième ligne é");
    await page.locator("select").last().selectOption({ label: "explication des boutons" });
    assert.strictEqual(await page.evaluate(() => Generateur.project.phases[0].scenes[0].prompteur), "annonce.txt");
    await shot("04_prompteur");
  });

  await test("scènes V2 : identifiant, cases d'overlays, ajout et duplication", async () => {
    await page.keyboard.press("Control+6");
    await page.locator("[data-field=scene-id]").first().waitFor();
    const ids = () => page.evaluate(() => Generateur.project.phases[0].scenes.map((x) => x.id));
    const before = await ids();
    const row = page.locator("tr").filter({ has: page.locator("[data-field=scene-id]") }).first();
    await row.locator("[data-overlay=horloge]").uncheck();
    assert.strictEqual(await page.evaluate(() => Generateur.project.phases[0].scenes[0].overlays.horloge), false);
    await row.locator("[data-field=scene-id]").fill("intro");
    await row.locator("[data-field=scene-id]").press("Tab");
    assert.strictEqual((await ids())[0], "intro");
    await row.getByRole("button", { name: "Dupliquer" }).click();
    assert.strictEqual((await ids())[1], "intro_copie");
    await page.getByRole("button", { name: "Ajouter une scène" }).click();
    const after = await ids();
    assert.strictEqual(after.length, before.length + 2);
    assert.strictEqual(new Set(after).size, after.length, "identifiants uniques");
    // un identifiant en double est une erreur bloquante
    await page.evaluate(() => { const s = Generateur.project.phases[0].scenes; s[1].id = s[0].id; });
    assert.ok((await page.evaluate(() => Generateur.validate())).some((x) => x.sev === "error" && /en double/.test(x.msg || x.message || JSON.stringify(x))));
    await page.evaluate(() => { const s = Generateur.project.phases[0].scenes; s.splice(1, 1); s.pop(); });
    await page.keyboard.press("Control+1");
    await page.keyboard.press("Control+6");
    assert.deepStrictEqual(await ids(), ["intro", ...before.slice(1)]);
    await shot("04b_scenes");
  });

  await test("import d'un média (nom accentué) puis aperçu", async () => {
    await page.keyboard.press("Control+4");
    await page.locator("input[type=file][multiple]").setInputFiles({ name: "Logo été.png", mimeType: "image/png",
      buffer: Buffer.from(initial["stream1/medias/titre.png"], "base64") });
    await page.getByText("Logo_ete.png").first().waitFor();
    const m = await page.evaluate(() => Generateur.project.phases[0].media.at(-1));
    assert.strictEqual(m.path, "\\\\10.1.1.94\\Stream\\stream1\\medias\\Logo_ete.png");
    await page.locator(".preview img").waitFor();
    await page.waitForFunction(() => { const i = document.querySelector(".preview img"); return i && i.complete && i.naturalWidth > 0; });
    await shot("05_medias");
  });

  await test("aperçu d'un média déjà présent dans le stream (PDF)", async () => {
    await page.locator(".item", { hasText: "bouton" }).click();
    await page.locator(".preview iframe").waitFor();
    assert.ok((await page.locator(".preview iframe").getAttribute("src")).startsWith("blob:"));
  });

  await test("validation : une erreur bloque l'export", async () => {
    await page.keyboard.press("Control+3");
    const hex = page.locator("label.field", { hasText: "Couleur" }).locator("input.mono");
    await hex.fill("#12");
    await page.keyboard.press("Control+e");
    assert.ok(await page.locator("main").getByRole("button", { name: "Exporter", exact: true }).isDisabled());
    await page.keyboard.press("Control+9");
    await page.getByText("bgccolor « 12 »").waitFor();
    await shot("06_validation");
    await page.keyboard.press("Control+3");
    await hex.fill("AA3355");
  });

  let exported;
  await test("export dans le dossier : fichiers écrits, sauvegarde, fichiers d'état intacts", async () => {
    await page.keyboard.press("Control+e");
    await page.locator("main").getByRole("button", { name: "Exporter", exact: true }).click();
    await clickDlg("Exporter");
    await page.locator("main h2", { hasText: "Export terminé" }).waitFor();
    await shot("07_export");
    exported = await dump();
    const p1 = JSON.parse(text(exported, "stream1/phases/p01/phase_1.json"));
    assert.strictEqual(p1.intv1.name, "Camille");
    assert.strictEqual(p1.intv1.bgccolor, "AA3355");
    assert.strictEqual(p1.intv1.function, "Présentatrice");
    assert.strictEqual(p1.version, "2.0");
    assert.strictEqual(p1.scenes[0].id, "intro");
    assert.strictEqual(p1.scenes[0].overlays.horloge, false);
    assert.strictEqual(p1.views.intv1_only.boxes[1].x, -12);
    assert.strictEqual(p1.scenes[0].prompteur, "annonce.txt");
    assert.strictEqual(text(exported, "stream1/prompteur/annonce.txt"), "Bienvenue\nDeuxième ligne é");
    assert.strictEqual(exported["stream1/medias/Logo_ete.png"], initial["stream1/medias/titre.png"]);
    assert.strictEqual(text(exported, "stream1/phases/p02/phase_2.json"), CASES.exemple_p02_v1.expected, "p02 migrée en V2 comme sous Windows");
    const backups = Object.keys(exported).filter((k) => k.startsWith("stream1/_backups/")).sort();
    assert.strictEqual(backups.length, 2, backups.join(", "));
    assert.ok(backups[0].endsWith("/phases/p01/phase_1.json") && backups[1].endsWith("/phases/p02/phase_2.json"));
    assert.strictEqual(exported[backups[0]], initial["stream1/phases/p01/phase_1.json"]);
    assert.strictEqual(exported[backups[1]], initial["stream1/phases/p02/phase_2.json"], "V1 d'origine sauvegardée");
    checkState(exported);
    assert.deepStrictEqual([...new Set(Object.keys(exported).map((k) => k.split("/")[0]))].sort(), ["state.json", "stream1"]);
    assert.ok(!Object.keys(exported).some((k) => /\.crswap$|\.jsg_/.test(k)), "aucun fichier temporaire");
  });

  await test("l'export est relu par votre vrai api.php", async () => {
    try { execFileSync("php", ["-v"], { stdio: "ignore" }); } catch (e) { console.log("       (PHP absent : test ignoré)"); return; }
    const root = path.join(tmp, "Stream");
    writeTree(root, exported);
    const work = path.join(tmp, "userapi");
    fs.mkdirSync(work);
    for (const f of ["api.php", "functions.php"]) fs.copyFileSync(path.join(USER_API, f), path.join(work, f));
    fs.writeFileSync(path.join(work, "config.php"), fs.readFileSync(path.join(USER_API, "config_original.php"), "utf8").replace("'/home/juststream/Stream'", "'" + root + "'"));
    const out = JSON.parse(execFileSync("php", ["-r", `$_GET=['action'=>'streams'];include '${work}/api.php';`]).toString());
    const s1 = out.streams.find((s) => s.name === "stream1");
    assert.deepStrictEqual(s1.phases.map((p) => p.id), ["p01", "p02"]);
    assert.ok(s1.phases.every((p) => p.valid), JSON.stringify(s1.phases));
  });

  await test("l'export V2 est validé et servi par l'API V2 (tout/)", async () => {
    try { execFileSync("php", ["-v"], { stdio: "ignore" }); } catch (e) { console.log("       (PHP absent : test ignoré)"); return; }
    const root = path.join(tmp, "Stream");
    const work = path.join(tmp, "apiv2");
    fs.mkdirSync(work);
    for (const f of ["api.php", "functions.php", "juststream_state.php"]) fs.copyFileSync(path.join(API_V2, f), path.join(work, f));
    fs.writeFileSync(path.join(work, "config.php"), fs.readFileSync(path.join(API_V2, "config.php"), "utf8").replaceAll("'/home/juststream/Stream'", "'" + root + "'"));
    const call = (q) => execFileSync("php", ["-r", `$_GET=${q};include '${work}/api.php';`]).toString();
    const v = JSON.parse(call("['action'=>'phase_validate','stream'=>'stream1','phase'=>'p01']"));
    assert.strictEqual(v.valid, true, JSON.stringify(v));
    // état repris des anciens fichiers (vue intv1_only + média courant) : scène déduite
    assert.match(call("['action'=>'scene_get_current']"), /^(intro|scene_\d\d)$/);
    call("['action'=>'scene_set','scene'=>'intro']");
    assert.strictEqual(call("['action'=>'scene_get_current']"), "intro");
    assert.strictEqual(call("['action'=>'state_get_current','format'=>'text','field'=>'speaker_function']"), "Présentatrice");
    assert.strictEqual(call("['action'=>'state_get_current','format'=>'text','field'=>'overlay_horloge']"), "false");
  });

  await test("phase supprimée : JSON sauvegardé puis retiré, state_view.json conservé", async () => {
    await page.keyboard.press("Control+2");
    await page.locator("tr", { hasText: "p02" }).getByRole("button", { name: "Supprimer" }).click();
    await clickDlg("Supprimer");
    await page.keyboard.press("Control+e");
    await page.locator("main").getByRole("button", { name: "Exporter", exact: true }).click();
    await clickDlg("Exporter");
    await page.getByText("1 retiré(s)").waitFor();
    const t = await dump();
    assert.ok(!("stream1/phases/p02/phase_2.json" in t));
    assert.ok(Object.keys(t).some((k) => /^stream1\/_backups\/[^/]+\/phases\/p02\/phase_2\.json$/.test(k)));
    checkState(t);
    await page.locator("main").click({ position: { x: 5, y: 5 } });
    await page.keyboard.press("Control+z");
    assert.strictEqual(await page.evaluate(() => Generateur.project.phases.length), 2, "annuler la suppression");
  });

  await test("dupliquer en stream2 : médias copiés depuis stream1", async () => {
    await page.keyboard.press("Control+1");
    await page.getByRole("button", { name: "Dupliquer sous un autre nom…" }).click();
    await page.locator("dialog[open] input").fill("stream2");
    await clickDlg("Valider");
    await page.keyboard.press("Control+e");
    await page.locator("main").getByRole("button", { name: "Exporter", exact: true }).click();
    await clickDlg("Exporter");
    await page.locator("main h2", { hasText: "Export terminé" }).waitFor();
    const t = await dump();
    const p1 = JSON.parse(text(t, "stream2/phases/p01/phase_1.json"));
    assert.ok(p1.media.every((m) => m.path.startsWith("\\\\10.1.1.94\\Stream\\stream2\\medias\\")), JSON.stringify(p1.media));
    for (const k of Object.keys(t).filter((k) => k.startsWith("stream2/medias/"))) assert.strictEqual(t[k], t[k.replace("stream2", "stream1")], k);
    assert.ok("stream2/prompteur/annonce.txt" in t);
    checkState(t);
  });

  await test("export .zip : archive lisible et identique à l'export dossier", async () => {
    const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Télécharger stream2.zip" }).click()]);
    const zip = path.join(tmp, "stream2.zip");
    await dl.saveAs(zip);
    const out = path.join(tmp, "unzip");
    execFileSync("python3", ["-I", "-m", "zipfile", "-e", zip, out]);
    const t = await dump();
    for (const rel of Object.keys(readTree(path.join(out, "stream2")))) {
      assert.strictEqual(fs.readFileSync(path.join(out, "stream2", rel)).toString("base64"), t["stream2/" + rel], rel);
    }
    assert.ok(fs.existsSync(path.join(out, "stream2/phases/p01/phase_1.json")));
    assert.ok(fs.existsSync(path.join(out, "stream2/medias/Logo_ete.png")));
  });

  await test("brouillon conservé après rechargement (médias compris)", async () => {
    await page.reload();
    await page.getByRole("button", { name: "Reprendre" }).click();
    assert.strictEqual(await page.evaluate(() => Generateur.project.name), "stream2");
  });

  await test("ouverture directe du fichier (file://) sans erreur", async () => {
    const p2 = await ctx.newPage();
    const errs = [];
    p2.on("pageerror", (e) => errs.push(e.message));
    await p2.goto("file://" + path.join(MODULE, "index.html"));
    await p2.getByRole("heading", { name: "JustStream Generator" }).waitFor();
    await p2.getByRole("button", { name: "Créer" }).waitFor();
    await p2.locator("input[placeholder='ex. stream2']").fill("essai");
    await p2.getByRole("button", { name: "Créer" }).click();
    await p2.getByRole("heading", { name: "Phases" }).waitFor();
    assert.deepStrictEqual(errs, []);
    await p2.close();
  });

  await test("aucune erreur JavaScript", async () => { assert.deepStrictEqual(errors, []); });

  await browser.close();
  server.close();
  fs.rmSync(tmp, { recursive: true, force: true });
  const ok = results.filter(Boolean).length;
  console.log(`\n${ok}/${results.length} tests réussis`);
  process.exit(ok === results.length ? 0 : 1);
})();
