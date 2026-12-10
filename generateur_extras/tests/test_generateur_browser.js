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
const FIXTURES = path.resolve(__dirname, "fixtures");
const USER_API = path.resolve(__dirname, "..", "..", "JustStreamGenerator", "tests", "php_fixture");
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

  // stream1 : ancien rangement (p01/phase_1.json, <stream>/prompteur/*.txt) ;
  // stream2 : nouveau modèle (phase01/phase_d51efc.json + text.txt), copie du JSON de la régie.
  const initial = readTree(EXAMPLE);
  for (const [k, v] of Object.entries(readTree(FIXTURES))) initial[k] = v;
  const STATE = { "state.json": '{"current_stream":"stream2"}', "stream1/state.json": '{"current_phase":"p01"}',
    "stream1/phases/p01/state_view.json": '{"current_view":"intv1_only"}', "stream1/command.txt": "next", "stream1/state_media.json": '{"current_media":0}',
    "stream2/state.json": '{"current_phase":"phase01"}', "stream2/phases/phase01/state_view.json": '{"current_view":"intv1_media"}',
    "stream2/state_media.json": '{"current_media":"pdf1.pdf"}' };
  for (const [k, v] of Object.entries(STATE)) initial[k] = Buffer.from(v).toString("base64");
  initial["stream1/prompteur/text.txt"] = Buffer.from("ancien texte partagé").toString("base64");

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
  const json = (tree, rel) => JSON.parse(text(tree, rel));
  const checkState = (tree) => { for (const [k, v] of Object.entries(STATE)) assert.strictEqual(text(tree, k), v, "fichier d'état modifié : " + k); };
  const exportNow = async () => {
    await page.keyboard.press("Control+e");
    // retire le rapport précédent : on attend bien celui de CET export
    await page.evaluate(() => document.querySelectorAll("main h2").forEach((e) => { if (e.textContent === "Export terminé") e.parentElement.remove(); }));
    await page.locator("main").getByRole("button", { name: "Exporter", exact: true }).click();
    await clickDlg("Exporter");
    await page.locator("main h2", { hasText: "Export terminé" }).waitFor();
    return dump();
  };
  const open = async (name) => {
    await page.keyboard.press("Control+1");
    const it = page.locator(".item", { hasText: name });
    await it.getByRole("button", { name: "Ouvrir" }).click();
    if (await page.locator("dialog[open]").count()) await clickDlg("Continuer");
    await page.waitForFunction((n) => Generateur.project && Generateur.project.name === n, name);
    await page.getByRole("heading", { name: "Phases" }).waitFor();
  };
  const USER_JSON = json(initial, "stream2/phases/phase01/phase_d51efc.json");

  await page.goto(base + "/index.html");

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
    await page.locator(".item", { hasText: "stream2" }).waitFor();
    assert.strictEqual(await page.locator(".dot.ok").count(), 1);
    assert.ok((await page.locator(".item", { hasText: "stream1" }).innerText()).includes("2 phase(s)"));
    assert.ok((await page.locator(".item", { hasText: "stream2" }).innerText()).includes("1 phase(s)"));
  });

  await test("nouveau stream : modèle 2 intervenants, phase01/phase_xxxxxx.json, prompteur text.txt", async () => {
    await page.locator("input[placeholder='ex. stream2']").fill("nouveau");
    await page.getByRole("button", { name: "Créer" }).click();
    await page.getByRole("heading", { name: "Phases" }).waitFor();
    const r = await page.evaluate(() => { const ph = Generateur.project.phases[0]; return { j: JSON.parse(Generateur.dumps(ph)), file: ph._gen.file }; });
    assert.match(r.file, /^phase_[0-9a-f]{6}\.json$/);
    assert.strictEqual(r.j.template, "run_2people_0media");
    assert.deepStrictEqual(Object.keys(r.j), ["template", "intv1", "intv2", "media", "scenes", "views", "themes"], "aucun champ interne dans le JSON");
    assert.deepStrictEqual(Object.keys(r.j.views), Object.keys(USER_JSON.views));
    assert.deepStrictEqual(r.j.views, USER_JSON.views, "vues identiques au modèle de la régie");
    assert.ok(r.j.scenes.every((s) => s.prompteur === "text.txt"));
    assert.ok((await page.locator("main").innerText()).includes("phase01"));
    assert.deepStrictEqual(await page.evaluate(() => Generateur.validate().filter((x) => x.sev === "error")), []);
  });

  await test("ouvrir stream2 (nouveau modèle) : contenu identique, texte du prompteur relu", async () => {
    await open("stream2");
    const r = await page.evaluate(() => { const ph = Generateur.project.phases[0]; return { j: JSON.parse(Generateur.dumps(ph)), g: ph._gen }; });
    assert.deepStrictEqual(r.j, USER_JSON);
    assert.strictEqual(r.g.file, "phase_d51efc.json");
    assert.strictEqual(r.g.text, "Bonjour à tous\nDeuxième ligne\n");
    assert.deepStrictEqual(await page.evaluate(() => Generateur.validate().filter((x) => x.sev !== "info")), []);
    await shot("02_phases");
  });

  await test("analyse sans modification : rien n'est écrit", async () => {
    await page.keyboard.press("Control+e");
    await page.getByRole("button", { name: "Analyser (simulation)" }).click();
    await page.getByText("Analyse (rien n'a été écrit)").waitFor();
    assert.ok(/1 fichier\(s\) seraient écrit\(s\)/.test(await page.locator("main").innerText()), "seule la mise en forme du JSON change");
    assert.deepStrictEqual(await dump(), initial);
  });

  await test("intervenants : ajouter intv3 (vue intv3_only créée, template mis à jour), modifier, retirer", async () => {
    await page.keyboard.press("Control+3");
    assert.strictEqual(await page.locator(".card.speaker").count(), 2);
    await page.locator(".card.speaker[data-key=intv2] label.field", { hasText: "Nom (name)" }).locator("input").fill("Marc Dupont");
    await page.getByRole("button", { name: "Ajouter un intervenant" }).click();
    let r = await page.evaluate(() => { const ph = Generateur.project.phases[0]; return [Object.keys(ph).filter((k) => k !== "_gen"), ph.template, ph.intv3, ph.views.intv3_only.boxes.map((b) => b.on_air)]; });
    assert.deepStrictEqual(r[0], ["template", "intv1", "intv2", "intv3", "media", "scenes", "views", "themes"]);
    assert.strictEqual(r[1], "run_3people_1media");
    assert.deepStrictEqual(r[2], { name: "Intervenant 3", bgccolor: "339966", box: 3 });
    assert.deepStrictEqual(r[3], [false, false, true, false]);
    await page.getByRole("button", { name: "Ajouter un intervenant" }).click();
    assert.ok(await page.getByRole("button", { name: "Ajouter un intervenant" }).isDisabled(), "4 au maximum");
    await shot("03_intervenants");
    for (const k of ["intv4", "intv3"]) {
      await page.locator(".card.speaker[data-key=" + k + "]").getByRole("button", { name: "Retirer" }).click();
      await clickDlg("Retirer");
    }
    r = await page.evaluate(() => { const ph = Generateur.project.phases[0]; return [ph.template, "intv3" in ph, ph.intv2.name]; });
    assert.deepStrictEqual(r, ["run_2people_1media", false, "Marc Dupont"]);
  });

  await test("box à la souris (annuler / rétablir) et texte du prompteur de la phase", async () => {
    await page.keyboard.press("Control+5");
    await page.locator(".ss-wrap").waitFor();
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
    await page.locator("main h2", { hasText: "phase01/text.txt" }).waitFor();
    await page.locator("textarea").fill("Bienvenue\nDeuxième ligne é");
    await shot("04_prompteur");
    await page.keyboard.press("Control+6");
    assert.ok(!(await page.locator("main select").count() > 3 * 4), "pas de choix de prompteur par scène");
    await page.getByRole("button", { name: "Ajouter une scène" }).click();
    assert.ok(await page.evaluate(() => Generateur.project.phases[0].scenes.every((s) => s.prompteur === "text.txt")));
  });

  await test("import d'un média (nom accentué) : template inchangé (déjà 1media)", async () => {
    await page.keyboard.press("Control+4");
    await page.locator("input[type=file][multiple]").setInputFiles({ name: "Logo été.png", mimeType: "image/png",
      buffer: Buffer.from(initial["stream1/medias/titre.png"], "base64") });
    await page.getByText("Logo_ete.png").first().waitFor();
    const m = await page.evaluate(() => Generateur.project.phases[0].media.at(-1));
    assert.strictEqual(m.path, "\\\\10.1.1.94\\Stream\\stream2\\medias\\Logo_ete.png");
    assert.strictEqual(await page.evaluate(() => Generateur.project.phases[0].template), "run_2people_1media");
    await page.locator(".preview img").waitFor();
    await shot("05_medias");
  });

  await test("validation : une erreur bloque l'export", async () => {
    await page.keyboard.press("Control+3");
    const hex = page.locator(".card.speaker[data-key=intv1] label.field", { hasText: "Couleur" }).locator("input.mono");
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
  await test("export stream2 : phase_d51efc.json et text.txt dans phase01, sauvegarde, s01 et états intacts", async () => {
    exported = await exportNow();
    await shot("07_export");
    const p1 = json(exported, "stream2/phases/phase01/phase_d51efc.json");
    assert.strictEqual(p1.intv1.bgccolor, "AA3355");
    assert.strictEqual(p1.intv2.name, "Marc Dupont");
    assert.strictEqual(p1.views.intv1_only.boxes[1].x, -12);
    assert.ok(p1.scenes.every((s) => s.prompteur === "text.txt"));
    assert.ok(!("_gen" in p1));
    assert.ok(/^\{\n  "template": "run_2people_1media",\n/.test(text(exported, "stream2/phases/phase01/phase_d51efc.json")));
    assert.strictEqual(text(exported, "stream2/phases/phase01/text.txt"), "Bienvenue\nDeuxième ligne é");
    assert.strictEqual(exported["stream2/medias/Logo_ete.png"], initial["stream1/medias/titre.png"]);
    assert.strictEqual(exported["stream2/phases/phase01/s01/notes.txt"], initial["stream2/phases/phase01/s01/notes.txt"], "dossier s01 intact");
    assert.ok(!Object.keys(exported).some((k) => k.startsWith("stream2/prompteur/")), "aucun dossier prompteur partagé");
    const backups = Object.keys(exported).filter((k) => k.startsWith("stream2/_backups/")).sort();
    assert.deepStrictEqual(backups.map((k) => k.split("/").slice(3).join("/")), ["phases/phase01/phase_d51efc.json", "phases/phase01/text.txt"]);
    checkState(exported);
    for (const k of Object.keys(initial).filter((k) => k.startsWith("stream1/"))) assert.strictEqual(exported[k], initial[k], "stream1 non touché : " + k);
    assert.ok(!Object.keys(exported).some((k) => /\.crswap$|\.jsg_/.test(k)), "aucun fichier temporaire");
  });

  await test("ouvrir stream1 (ancien rangement) : phaseNN, textes repris, export, relu par votre api.php", async () => {
    await open("stream1");
    const r = await page.evaluate(() => Generateur.project.phases.map((ph) => [ph._gen.file, ph._gen.text, ph.template, ph.scenes.map((s) => s.prompteur)]));
    assert.deepStrictEqual(r.map((x) => x[0]), ["phase_1.json", "phase_2.json"]);
    assert.strictEqual(r[0][1], text(initial, "stream1/prompteur/test.txt"));
    assert.strictEqual(r[1][1], text(initial, "stream1/prompteur/ouverture.txt"));
    assert.deepStrictEqual(r.map((x) => x[2]), ["run_1people_1media", "run_1people_1media"]);
    assert.ok(r.every((x) => x[3].every((p) => p === "text.txt")));
    const t = await exportNow();
    for (const [d, f, src] of [["phase01", "phase_1.json", "p01"], ["phase02", "phase_2.json", "p02"]]) {
      const j = json(t, `stream1/phases/${d}/${f}`), o = json(initial, `stream1/phases/${src}/${f}`);
      o.scenes.forEach((s) => { s.prompteur = "text.txt"; });
      assert.deepStrictEqual(j, o, d);
      assert.ok(!(`stream1/phases/${src}/${f}` in t), "ancien JSON retiré : " + src);
    }
    assert.strictEqual(text(t, "stream1/phases/phase01/text.txt"), text(initial, "stream1/prompteur/test.txt"));
    assert.ok(!("stream1/prompteur/text.txt" in t), "ancien prompteur/text.txt retiré (il masquerait les textes des phases)");
    assert.ok(Object.keys(t).some((k) => /^stream1\/_backups\/[^/]+\/prompteur\/text\.txt$/.test(k)));
    assert.strictEqual(t["stream1/prompteur/test.txt"], initial["stream1/prompteur/test.txt"], "autres textes conservés");
    checkState(t);
    exported = t;

    try { execFileSync("php", ["-v"], { stdio: "ignore" }); } catch (e) { console.log("       (PHP absent : relecture par api.php ignorée)"); return; }
    const root = path.join(tmp, "Stream");
    writeTree(root, exported);
    const work = path.join(tmp, "userapi");
    fs.mkdirSync(work);
    for (const f of ["api.php", "functions.php"]) fs.copyFileSync(path.join(USER_API, f), path.join(work, f));
    fs.writeFileSync(path.join(work, "config.php"), fs.readFileSync(path.join(USER_API, "config_original.php"), "utf8").replace("'/home/juststream/Stream'", "'" + root + "'"));
    const out = JSON.parse(execFileSync("php", ["-r", `$_GET=['action'=>'streams'];include '${work}/api.php';`]).toString());
    const ids = (n) => out.streams.find((s) => s.name === n).phases;
    assert.deepStrictEqual(ids("stream1").map((p) => p.id), ["phase01", "phase02"]);
    assert.deepStrictEqual(ids("stream2").map((p) => p.id), ["phase01"]);
    assert.ok(ids("stream1").concat(ids("stream2")).every((p) => p.valid));
  });

  await test("phase dupliquée : nouveau fichier phase_xxxxxx.json, même texte ; suppression sauvegardée", async () => {
    await page.keyboard.press("Control+2");
    await page.locator("tr", { hasText: "phase02" }).getByRole("button", { name: "Dupliquer" }).click();
    const files = await page.evaluate(() => Generateur.project.phases.map((p) => p._gen.file));
    assert.strictEqual(files.length, 3);
    assert.match(files[2], /^phase_[0-9a-f]{6}\.json$/);
    let t = await exportNow();
    assert.ok(`stream1/phases/phase03/${files[2]}` in t);
    assert.strictEqual(t["stream1/phases/phase03/text.txt"], t["stream1/phases/phase02/text.txt"]);
    await page.keyboard.press("Control+2");
    await page.locator("tr", { hasText: "phase03" }).getByRole("button", { name: "Supprimer" }).click();
    await clickDlg("Supprimer");
    t = await exportNow();
    assert.ok(!(`stream1/phases/phase03/${files[2]}` in t));
    assert.ok(Object.keys(t).some((k) => new RegExp(`^stream1/_backups/[^/]+/phases/phase03/${files[2].replace(".", "\\.")}$`).test(k)));
    checkState(t);
  });

  await test("dupliquer en stream3 : médias copiés, phases et textes", async () => {
    await page.keyboard.press("Control+1");
    await page.getByRole("button", { name: "Dupliquer sous un autre nom…" }).click();
    await page.locator("dialog[open] input").fill("stream3");
    await clickDlg("Valider");
    const t = await exportNow();
    const p1 = json(t, "stream3/phases/phase01/phase_1.json");
    assert.ok(p1.media.every((m) => m.path.startsWith("\\\\10.1.1.94\\Stream\\stream3\\medias\\")), JSON.stringify(p1.media));
    for (const k of Object.keys(t).filter((k) => k.startsWith("stream3/medias/"))) assert.strictEqual(t[k], t[k.replace("stream3", "stream1")], k);
    assert.strictEqual(t["stream3/phases/phase02/text.txt"], t["stream1/phases/phase02/text.txt"]);
    checkState(t);
  });

  await test("export .zip : archive lisible et identique à l'export dossier", async () => {
    const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Télécharger stream3.zip" }).click()]);
    const zip = path.join(tmp, "stream3.zip");
    await dl.saveAs(zip);
    const out = path.join(tmp, "unzip");
    execFileSync("python3", ["-I", "-m", "zipfile", "-e", zip, out]);
    const t = await dump();
    const rels = Object.keys(readTree(path.join(out, "stream3")));
    for (const rel of rels) assert.strictEqual(fs.readFileSync(path.join(out, "stream3", rel)).toString("base64"), t["stream3/" + rel], rel);
    assert.ok(rels.includes("phases/phase01/phase_1.json") && rels.includes("phases/phase01/text.txt"), rels.join(", "));
    assert.ok(!rels.some((r) => r.startsWith("prompteur/")));
  });

  await test("brouillon conservé après rechargement", async () => {
    await page.reload();
    await page.getByRole("button", { name: "Reprendre" }).click();
    assert.strictEqual(await page.evaluate(() => Generateur.project.name), "stream3");
    assert.strictEqual(await page.evaluate(() => Generateur.project.phases[0]._gen.file), "phase_1.json");
  });

  await test("ancien brouillon (textes partagés) : texte repris dans la phase", async () => {
    await page.evaluate(() => {
      const ph = JSON.parse(Generateur.dumps(Generateur.project.phases[0]));
      ph.scenes[0].prompteur = "annonce.txt";
      localStorage.setItem("juststream_generateur_draft", JSON.stringify({ P: { name: "ancien", phases: [ph], prompteurs: { "annonce.txt": "Texte ancien" }, medias: {}, fixedPaths: [], origin: "new", notes: [] }, cur: 0, dirty: true, saved: new Date().toISOString() }));
    });
    await page.reload();
    await page.getByRole("button", { name: "Reprendre" }).click();
    const r = await page.evaluate(() => { const P = Generateur.project; return [P.phases[0]._gen.text, "prompteurs" in P, P.phases[0].scenes[0].prompteur]; });
    assert.deepStrictEqual(r, ["Texte ancien", false, "text.txt"]);
  });

  await test("ouverture directe du fichier (file://) sans erreur", async () => {
    const p2 = await ctx.newPage();
    const errs = [];
    p2.on("pageerror", (e) => errs.push(e.message));
    await p2.goto("file://" + path.join(MODULE, "index.html"));
    await p2.getByRole("heading", { name: "JustStream Generator" }).waitFor();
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
