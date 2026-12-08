/*
 * Tests navigateur du générateur web (Chromium + Playwright), sur une copie temporaire.
 *
 * Lancement :  node tests/test_generateur_browser.js
 * Prérequis :  Node.js 18+, Playwright, PHP >= 8.1.
 *
 * Le module est servi par le serveur PHP intégré avec un dossier « Stream »
 * temporaire (copie de l'exemple stream1) : aucun dossier réel n'est touché.
 */
"use strict";
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const net = require("net");
const crypto = require("crypto");
const assert = require("assert");

const MODULE = path.resolve(__dirname, "..", "..", "generateur");
const EXAMPLE = path.resolve(__dirname, "..", "..", "JustStreamGenerator", "examples", "Stream");
const USER_API = path.resolve(__dirname, "..", "..", "JustStreamGenerator", "tests", "php_fixture");
const SHOTS = process.env.SHOTS_DIR || null;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sha = (p) => crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");

function freePort() {
  return new Promise((res) => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); }); });
}
function copyDir(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  for (const e of fs.readdirSync(src, { withFileTypes: true })) {
    const a = path.join(src, e.name), b = path.join(dst, e.name);
    if (e.isDirectory()) copyDir(a, b); else fs.copyFileSync(a, b);
  }
}
function tree(root) {
  const out = {};
  const walk = (d) => { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else out[path.relative(root, p)] = sha(p); } };
  walk(root);
  return out;
}

const results = [];
async function test(name, fn) {
  try { await fn(); results.push(true); console.log("  ok   " + name); }
  catch (e) { results.push(false); console.log("  FAIL " + name + "\n       " + (e && e.stack || e)); }
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "generateur-"));
  const mod = path.join(tmp, "generateur");
  copyDir(MODULE, mod);
  const root = path.join(tmp, "Stream");
  copyDir(EXAMPLE, root);
  // Fichiers d'état écrits par la régie : ne doivent jamais changer.
  fs.writeFileSync(path.join(root, "state.json"), '{"current_stream":"stream1"}');
  fs.writeFileSync(path.join(root, "stream1", "state.json"), '{"current_phase":"p01"}');
  fs.writeFileSync(path.join(root, "stream1", "phases", "p01", "state_view.json"), '{"current_view":"intv1_only"}');
  fs.writeFileSync(path.join(root, "stream1", "command.txt"), "next");
  const protectedFiles = ["state.json", "stream1/state.json", "stream1/phases/p01/state_view.json", "stream1/command.txt"].map((f) => [f, sha(path.join(root, f))]);
  const before = tree(root);

  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const php = spawn("php", ["-S", `127.0.0.1:${port}`, "-t", mod], {
    env: Object.assign({}, process.env, { JUSTSTREAM_GENERATEUR_ROOT: root, PHP_CLI_SERVER_WORKERS: "4" }), stdio: "ignore" });
  for (let i = 0; i < 50; i++) { try { if ((await fetch(base + "/generateur_api.php?action=info")).ok) break; } catch (e) { /* attente */ } await sleep(100); }

  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  page.on("dialog", (d) => d.accept());
  const shot = async (n) => { if (SHOTS) { await sleep(300); await page.screenshot({ path: path.join(SHOTS, n + ".png") }); } };
  const clickDlg = (label) => page.locator("dialog[open] button", { hasText: label }).click();

  await page.goto(base + "/index.html");

  await test("accueil : liste des streams du Raspberry Pi", async () => {
    await page.getByText("stream1").first().waitFor();
    assert.ok(await page.locator(".dot.ok").count() === 1, "connexion OK");
    await shot("01_accueil");
  });

  await test("ouvrir stream1 : phases détectées comme getPhases", async () => {
    await page.locator(".item", { hasText: "stream1" }).getByRole("button", { name: "Ouvrir" }).click();
    await page.getByRole("heading", { name: "Phases" }).waitFor();
    const n = await page.evaluate(() => Generateur.project.phases.length);
    assert.strictEqual(n, 2);
    await shot("02_phases");
  });

  await test("JSON généré identique octet pour octet aux fichiers d'origine", async () => {
    for (const [i, f] of [[0, "p01/phase_1.json"], [1, "p02/phase_2.json"]]) {
      const txt = await page.evaluate((i) => Generateur.dumps(Generateur.project.phases[i]), i);
      assert.strictEqual(txt, fs.readFileSync(path.join(root, "stream1", "phases", f), "utf8"), f);
    }
    const errs = await page.evaluate(() => Generateur.validate().filter((x) => x.sev === "error"));
    assert.deepStrictEqual(errs, []);
  });

  await test("analyse sans modification : tout est inchangé, rien n'est écrit", async () => {
    await page.keyboard.press("Control+e");
    await page.getByRole("button", { name: "Analyser (simulation)" }).click();
    await page.getByText("Analyse (rien n'a été écrit)").waitFor();
    const r = await page.evaluate(() => fetch("generateur_api.php?action=info").then(() => null));
    assert.deepStrictEqual(tree(root), before);
    const txt = await page.locator("main").innerText();
    assert.ok(/0 fichier\(s\) seraient écrit\(s\)/.test(txt), txt.slice(0, 400));
  });

  await test("modifier l'intervenant, une box SuperSource à la souris, une scène, un texte", async () => {
    await page.keyboard.press("Control+3");
    const name = page.locator("label.field", { hasText: "Nom (name)" }).locator("input");
    await name.fill("Camille");
    await page.locator("label.field", { hasText: "Couleur" }).locator("input.mono").fill("AA3355");

    await page.keyboard.press("Control+5");
    await page.locator(".ss-wrap").waitFor();
    await shot("03_supersource");
    const box2 = page.locator(".ss-box", { hasText: "Box 2" });
    const bb = await box2.boundingBox();
    const wrap = await page.locator(".ss-wrap").boundingBox();
    // La box 2 (x = -16) déborde à gauche : on la saisit par sa partie visible.
    const sx = Math.max(bb.x, wrap.x) + 20, sy = Math.max(bb.y, wrap.y) + 20;
    await page.mouse.move(sx, sy);
    await page.mouse.down();
    await page.mouse.move(sx + wrap.width / 32 * 4, sy - wrap.height / 18 * 2, { steps: 5 });
    await page.mouse.up();
    const b2 = await page.evaluate(() => { const v = Generateur.project.phases[0].views.intv1_only.boxes[1]; return [v.x, v.y]; });
    assert.deepStrictEqual(b2, [-12, 2]);
    await page.keyboard.press("Control+z");
    const back = await page.evaluate(() => Generateur.project.phases[0].views.intv1_only.boxes[1].x);
    assert.strictEqual(back, -16, "annuler");
    await page.keyboard.press("Control+y");
    assert.strictEqual(await page.evaluate(() => Generateur.project.phases[0].views.intv1_only.boxes[1].x), -12, "rétablir");

    await page.keyboard.press("Control+8");
    await page.getByRole("button", { name: "Nouveau" }).click();
    await page.locator("dialog[open] input").fill("annonce");
    await clickDlg("Valider");
    await page.locator("textarea").fill("Bienvenue\nDeuxième ligne é");
    await page.locator("select").last().selectOption({ label: "explication des boutons" });
    const sc = await page.evaluate(() => Generateur.project.phases[0].scenes[0].prompteur);
    assert.strictEqual(sc, "annonce.txt");
    await shot("04_prompteur");
  });

  await test("import d'un média (envoi par morceaux) puis aperçu", async () => {
    await page.keyboard.press("Control+4");
    // Nom accentué avec espace : transmis en mémoire (Playwright ignore les chemins accentués).
    await page.locator('input[type=file][multiple]').setInputFiles({ name: "Logo été.png", mimeType: "image/png",
      buffer: fs.readFileSync(path.join(root, "stream1", "medias", "titre.png")) });
    await page.getByText("Logo_ete.png").first().waitFor();
    const m = await page.evaluate(() => Generateur.project.phases[0].media.at(-1));
    assert.strictEqual(m.path, "\\\\10.1.1.94\\Stream\\stream1\\medias\\Logo_ete.png");
    await page.locator(".preview img").waitFor();
    const ok = await page.locator(".preview img").evaluate((i) => i.complete && i.naturalWidth > 0);
    assert.ok(ok, "aperçu image");
    await shot("05_medias");
  });

  await test("validation : une erreur bloque l'export", async () => {
    await page.keyboard.press("Control+3");
    await page.locator("label.field", { hasText: "Couleur" }).locator("input.mono").fill("#12");
    await page.keyboard.press("Control+e");
    assert.ok(await page.getByRole("button", { name: "Exporter", exact: true }).last().isDisabled());
    await page.keyboard.press("Control+9");
    await page.getByText("bgccolor « 12 »").waitFor();
    await shot("06_validation");
    await page.keyboard.press("Control+3");
    await page.locator("label.field", { hasText: "Couleur" }).locator("input.mono").fill("AA3355");
  });

  await test("export réel : fichiers écrits, sauvegardes, fichiers d'état intacts", async () => {
    await page.keyboard.press("Control+e");
    await page.locator("main").getByRole("button", { name: "Exporter", exact: true }).click();
    await clickDlg("Exporter");
    await page.getByText("Export terminé").first().waitFor();
    await shot("07_export");
    const s1 = path.join(root, "stream1");
    const p1 = JSON.parse(fs.readFileSync(path.join(s1, "phases/p01/phase_1.json"), "utf8"));
    assert.strictEqual(p1.intv1.name, "Camille");
    assert.strictEqual(p1.intv1.bgccolor, "AA3355");
    assert.strictEqual(p1.views.intv1_only.boxes[1].x, -12);
    assert.strictEqual(p1.scenes[0].prompteur, "annonce.txt");
    assert.strictEqual(fs.readFileSync(path.join(s1, "prompteur/annonce.txt"), "utf8"), "Bienvenue\nDeuxième ligne é");
    assert.strictEqual(sha(path.join(s1, "medias/Logo_ete.png")), sha(path.join(s1, "medias/titre.png")));
    assert.strictEqual(fs.readFileSync(path.join(s1, "phases/p02/phase_2.json"), "utf8"), fs.readFileSync(path.join(EXAMPLE, "stream1/phases/p02/phase_2.json"), "utf8"), "p02 inchangée");
    const backups = fs.readdirSync(path.join(s1, "_backups"));
    assert.strictEqual(backups.length, 1);
    assert.ok(fs.existsSync(path.join(s1, "_backups", backups[0], "phases/p01/phase_1.json")));
    for (const [f, h] of protectedFiles) assert.strictEqual(sha(path.join(root, f)), h, f);
    assert.strictEqual(fs.readdirSync(root).filter((e) => !["stream1", "state.json"].includes(e)).length, 0, "rien d'autre à la racine");
    assert.ok(!fs.readdirSync(path.join(s1, "phases/p01")).some((f) => f.startsWith(".jsg_")), "aucun fichier temporaire");
  });

  await test("l'export est lu par votre vrai api.php (streams, phases, vues)", async () => {
    const work = path.join(tmp, "userapi");
    copyDir(USER_API, work);
    let cfg = fs.readFileSync(path.join(work, "config_original.php"), "utf8").replace("'/home/juststream/Stream'", JSON.stringify(root).replace(/"/g, "'"));
    fs.writeFileSync(path.join(work, "config.php"), cfg);
    const run = (action) => JSON.parse(execFileSync("php", ["-r", `$_GET=['action'=>'${action}'];$_SERVER['REQUEST_METHOD']='GET';chdir('${work}');include '${work}/api.php';`]).toString());
    const streams = run("streams");
    assert.ok(JSON.stringify(streams).includes("stream1"), JSON.stringify(streams));
    const s1 = streams.streams.find((s) => s.name === "stream1");
    assert.deepStrictEqual(s1.phases.map((p) => p.id), ["p01", "p02"]);
    assert.ok(s1.phases.every((p) => p.valid), JSON.stringify(s1.phases));
  });

  await test("nouveau stream, dupliqué depuis stream1 : médias copiés depuis le stream d'origine", async () => {
    await page.keyboard.press("Control+1");
    await page.getByRole("button", { name: "Dupliquer sous un autre nom…" }).click();
    await page.locator("dialog[open] input").fill("stream2");
    await clickDlg("Valider");
    await page.keyboard.press("Control+e");
    await page.locator("main").getByRole("button", { name: "Exporter", exact: true }).click();
    await clickDlg("Exporter");
    await page.getByText("Export terminé").first().waitFor();
    const s2 = path.join(root, "stream2");
    const p1 = JSON.parse(fs.readFileSync(path.join(s2, "phases/p01/phase_1.json"), "utf8"));
    assert.ok(p1.media.every((m) => m.path.startsWith("\\\\10.1.1.94\\Stream\\stream2\\medias\\")), JSON.stringify(p1.media));
    for (const f of fs.readdirSync(path.join(s2, "medias"))) assert.strictEqual(sha(path.join(s2, "medias", f)), sha(path.join(root, "stream1/medias", f)));
    assert.ok(fs.existsSync(path.join(s2, "prompteur/annonce.txt")));
  });

  await test("brouillon conservé après rechargement de la page", async () => {
    await page.reload();
    await page.getByRole("button", { name: "Reprendre" }).click();
    assert.strictEqual(await page.evaluate(() => Generateur.project.name), "stream2");
  });

  await test("aucune erreur JavaScript", async () => { assert.deepStrictEqual(errors, []); });

  await browser.close();
  php.kill();
  fs.rmSync(tmp, { recursive: true, force: true });
  const ok = results.filter(Boolean).length;
  console.log(`\n${ok}/${results.length} tests réussis`);
  process.exit(ok === results.length ? 0 : 1);
})();
