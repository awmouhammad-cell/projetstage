<?php
/**
 * JustStream — page de téléchargement (réseau local).
 *
 * Affiche les fichiers .zip / .exe / .msi présents dans ce dossier.
 * Pour ajouter un fichier, il suffit de le copier ici : il apparaît
 * automatiquement. Aucun envoi de fichier n'est possible depuis la page.
 */

declare(strict_types=1);

$DIR = __DIR__;
$ALLOWED = ['zip', 'exe', 'msi'];

// Descriptions des fichiers connus (le premier trouvé est mis en avant).
$KNOWN = [
    'JustStreamGenerator-Windows.zip' => [
        'titre' => 'JustStream Generator — version Windows prête à l\'emploi',
        'texte' => 'Logiciel de création des JSON (streams, phases, scènes, SuperSource). Aucune installation de Python nécessaire.',
        'etapes' => [
            'Téléchargez le fichier, puis clic droit → <b>Extraire tout…</b> (par exemple dans <code>C:\\JustStreamGenerator</code>).',
            'Ouvrez le dossier extrait et double-cliquez sur <b>JustStreamGenerator.exe</b>.',
            'Si Windows affiche « Windows a protégé votre ordinateur », cliquez sur <b>Informations complémentaires</b> → <b>Exécuter quand même</b> (le programme n\'est pas signé).',
            'Facultatif : clic droit sur l\'exe → <b>Envoyer vers</b> → <b>Bureau (créer un raccourci)</b>.',
        ],
        'ordre' => 1,
    ],
    'JustStreamGenerator.zip' => [
        'titre' => 'JustStream Generator — sources (pour créer l\'exe)',
        'texte' => 'À utiliser tant que la version Windows prête à l\'emploi n\'est pas disponible ci-dessus.',
        'etapes' => [
            'Installez <b>Python 3.12</b> depuis python.org en cochant <b>« Add python.exe to PATH »</b>.',
            'Extrayez le zip (par exemple dans <code>C:\\JustStreamGenerator</code>).',
            'Double-cliquez sur <b>install.bat</b> (quelques minutes), puis sur <b>launch.bat</b> pour utiliser le logiciel.',
            'Pour créer l\'exe : double-cliquez sur <b>build.bat</b>. Le résultat est dans <code>dist\\JustStreamGenerator</code>. Voir « Publier l\'exe sur cette page » en bas.',
        ],
        'ordre' => 2,
    ],
    'generateur.zip' => [
        'titre' => 'JustStream Generator — version site web (sans installation)',
        'texte' => 'Le générateur de JSON dans le navigateur, hébergé sur le Raspberry Pi.',
        'etapes' => [
            'Copiez le zip dans <code>\\\\10.1.1.94\\Stream\\</code> (sans le décompresser).',
            'Sur le Pi : <code>sudo python3 -m zipfile -e /home/juststream/Stream/generateur.zip /var/www/html/</code>',
            'Puis : <code>sudo chown -R www-data:www-data /var/www/html/generateur</code> et <code>rm /home/juststream/Stream/generateur.zip</code>',
            'Droits d\'écriture : voir generateur_extras/README.md (setfacl).',
            'Ouvrir : <code>http://10.1.1.94/generateur/</code>',
        ],
        'ordre' => 0,
    ],
    'overlays.zip' => [
        'titre' => 'Overlays OBS (intervenant, sujet, média, direct, horloge, logo)',
        'texte' => 'À installer sur le Raspberry Pi, dans le site web.',
        'etapes' => [
            'Copiez le zip dans <code>\\\\10.1.1.94\\Stream\\</code> (sans le décompresser).',
            'Sur le Pi : <code>sudo python3 -m zipfile -e /home/juststream/Stream/overlays.zip /var/www/html/</code>',
            'Puis : <code>sudo chown -R www-data:www-data /var/www/html/overlays</code> et <code>rm /home/juststream/Stream/overlays.zip</code>',
            'Test : <code>http://10.1.1.94/overlays/preview.html</code>',
        ],
        'ordre' => 3,
    ],
    'prompteur.zip' => [
        'titre' => 'Prompteur (bandeau défilant OBS)',
        'texte' => 'À installer sur le Raspberry Pi, dans le site web.',
        'etapes' => [
            'Copiez le zip dans <code>\\\\10.1.1.94\\Stream\\</code> (sans le décompresser).',
            'Sur le Pi : <code>sudo python3 -m zipfile -e /home/juststream/Stream/prompteur.zip /var/www/html/</code>',
            'Puis : <code>sudo chown -R www-data:www-data /var/www/html/prompteur</code> et <code>rm /home/juststream/Stream/prompteur.zip</code>',
            'Test : <code>http://10.1.1.94/prompteur/preview.html</code>',
        ],
        'ordre' => 4,
    ],
];

function taille(int $o): string
{
    if ($o >= 1048576) return number_format($o / 1048576, 1, ',', ' ') . ' Mo';
    if ($o >= 1024) return number_format($o / 1024, 0, ',', ' ') . ' Ko';
    return $o . ' o';
}

function e(string $s): string
{
    return htmlspecialchars($s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

// Liste des fichiers téléchargeables : nom simple, extension autorisée, vrai fichier du dossier.
$files = [];
foreach (scandir($DIR) ?: [] as $f) {
    if ($f[0] === '.' || !preg_match('/^[A-Za-z0-9 ._()-]{1,120}$/', $f)) continue;
    $ext = strtolower(pathinfo($f, PATHINFO_EXTENSION));
    $path = $DIR . '/' . $f;
    if (!in_array($ext, $ALLOWED, true) || !is_file($path) || is_link($path)) continue;
    $files[$f] = ['taille' => (int)filesize($path), 'date' => (int)filemtime($path)];
}
uksort($files, function ($a, $b) use ($KNOWN) {
    $oa = $KNOWN[$a]['ordre'] ?? 99;
    $ob = $KNOWN[$b]['ordre'] ?? 99;
    return $oa <=> $ob ?: strnatcasecmp($a, $b);
});
$hasExe = isset($files['JustStreamGenerator-Windows.zip']);
header('Content-Type: text/html; charset=utf-8');
header('X-Content-Type-Options: nosniff');
?>
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>JustStream — Téléchargements</title>
<style>
  :root { --bg: #0b0f19; --panel: #101827; --line: #1f2a44; --text: #e5e9f2; --muted: #8b95a9;
          --blue: #08278B; --accent: #2f6bff; --red: #DC2626; --ok: #22c55e; }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--text); font: 15px/1.55 "Segoe UI", system-ui, sans-serif; }
  header { background: var(--panel); border-bottom: 1px solid var(--line); }
  .wrap { max-width: 980px; margin: 0 auto; padding: 0 20px; }
  header .wrap { display: flex; align-items: center; gap: 16px; padding-top: 18px; padding-bottom: 18px; }
  .logo { display: inline-flex; font: 800 26px/1 "Bahnschrift SemiCondensed", "Arial Narrow", sans-serif; text-transform: uppercase; letter-spacing: .5px; }
  .logo b { background: var(--blue); padding: 6px 10px 4px; } .logo i { font-style: normal; background: var(--red); padding: 6px 10px 4px; }
  header p { margin: 0; color: var(--muted); }
  h2 { font-size: 13px; text-transform: uppercase; letter-spacing: 1px; color: var(--muted); margin: 34px 0 12px; }
  .card { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 18px 20px; margin-bottom: 14px; }
  .card.main { border-color: var(--accent); box-shadow: 0 0 0 1px rgba(47,107,255,.35); }
  .top { display: flex; gap: 16px; align-items: flex-start; justify-content: space-between; flex-wrap: wrap; }
  .card h3 { margin: 0 0 4px; font-size: 18px; }
  .meta { color: var(--muted); font-size: 13px; }
  .btn { display: inline-flex; align-items: center; gap: 8px; padding: 10px 18px; border-radius: 8px; background: var(--accent);
         color: #fff; text-decoration: none; font-weight: 600; white-space: nowrap; }
  .btn:hover { background: #4a80ff; }
  details { margin-top: 12px; }
  summary { cursor: pointer; color: #9fb7ff; }
  ol { margin: 10px 0 0; padding-left: 22px; } li { margin: 4px 0; }
  code { background: #0b1220; border: 1px solid var(--line); border-radius: 5px; padding: 1px 6px; font-size: 13px; overflow-wrap: anywhere; }
  .note { background: rgba(245,158,11,.08); border: 1px solid rgba(245,158,11,.35); color: #f3c77a; border-radius: 10px; padding: 12px 16px; }
  .empty { color: var(--muted); }
  footer { color: var(--muted); font-size: 13px; padding: 30px 0 40px; }
</style>
</head>
<body>
<header><div class="wrap">
  <div class="logo"><b>Just</b><i>Stream</i></div>
  <p>Téléchargements de la régie — réseau local</p>
</div></header>

<main class="wrap">
<?php if (!$hasExe): ?>
  <h2>Information</h2>
  <div class="note">
    La version Windows prête à l'emploi (<code>JustStreamGenerator-Windows.zip</code>) n'est pas encore publiée sur cette page.
    En attendant, utilisez « JustStream Generator — sources » ci-dessous, puis suivez « Publier l'exe sur cette page ».
  </div>
<?php endif; ?>

  <h2>Fichiers disponibles</h2>
<?php if (!$files): ?>
  <p class="empty">Aucun fichier pour le moment.</p>
<?php endif; ?>
<?php $first = true; foreach ($files as $name => $info):
    $k = $KNOWN[$name] ?? null; ?>
  <div class="card<?= ($first && $hasExe) ? ' main' : '' ?>">
    <div class="top">
      <div>
        <h3><?= e($k['titre'] ?? $name) ?></h3>
        <div class="meta"><?= e($name) ?> · <?= taille($info['taille']) ?> · mis à jour le <?= date('d/m/Y à H:i', $info['date']) ?></div>
        <?php if ($k): ?><div style="margin-top:6px"><?= e($k['texte']) ?></div><?php endif; ?>
      </div>
      <a class="btn" href="<?= e(rawurlencode($name)) ?>" download>⬇ Télécharger</a>
    </div>
    <?php if ($k): ?>
    <details<?= $first ? ' open' : '' ?>>
      <summary>Installation</summary>
      <ol><?php foreach ($k['etapes'] as $step): ?><li><?= $step ?></li><?php endforeach; ?></ol>
    </details>
    <?php endif; ?>
  </div>
<?php $first = false; endforeach; ?>

  <h2>Publier l'exe sur cette page</h2>
  <div class="card">
    <ol>
      <li>Sur un PC Windows, avec les sources : double-cliquez sur <b>install.bat</b>, puis sur <b>build.bat</b>.</li>
      <li>Clic droit sur le dossier <code>dist\JustStreamGenerator</code> → <b>Compresser dans un fichier ZIP</b>,
          puis renommez le fichier en <code>JustStreamGenerator-Windows.zip</code>.</li>
      <li>Copiez ce fichier dans <code>\\10.1.1.94\Stream\</code>.</li>
      <li>Sur le Raspberry Pi :<br>
          <code>sudo mv /home/juststream/Stream/JustStreamGenerator-Windows.zip /var/www/html/telechargement/</code></li>
      <li>Rechargez cette page : la version Windows apparaît en premier.</li>
    </ol>
  </div>
</main>
<footer class="wrap">Page servie par le Raspberry Pi (<?= e($_SERVER['SERVER_ADDR'] ?? '10.1.1.94') ?>). Aucun accès à Internet n'est nécessaire.</footer>
</body>
</html>
