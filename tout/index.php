<?php
require_once __DIR__ . '/functions.php';
$streams = getStreams();
$rootExists = streamRootExists();
?>
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title><?= htmlspecialchars(APP_NAME) ?></title>
    <link rel="stylesheet" href="style.css">
</head>
<body>
<header class="topbar">
    <div>
        <p class="eyebrow">GESTION DES PRESETS</p>
        <h1>Preset Stream</h1>
        <p class="subtitle">Importation et consultation des phases Companion</p>
    </div>
    <button id="refreshButton" class="button secondary">Actualiser</button>
</header>

<main class="container">
    <section class="summary">
        <article class="summary-card">
            <span>Streams détectés</span>
            <strong><?= count($streams) ?></strong>
        </article>
        <article class="summary-card">
            <span>Phases détectées</span>
            <strong><?= array_sum(array_map(
                fn($stream) => count($stream['phases']),
                $streams
            )) ?></strong>
        </article>
        <article class="summary-card">
            <span>Connexion Samba</span>
            <strong class="<?= $rootExists ? 'status-ok' : 'status-error' ?>">
                <?= $rootExists ? 'Connectée' : 'Indisponible' ?>
            </strong>
        </article>
    </section>

    <?php if (!$rootExists): ?>
        <div class="notice error">
            Le dossier partagé est introuvable. Vérifie la connexion Samba.
        </div>
    <?php elseif (count($streams) === 0): ?>
        <div class="notice">Aucun stream détecté.</div>
    <?php else: ?>
        <section>
            <div class="section-heading">
                <div>
                    <h2>Mes streams</h2>
                    <p>Sélectionne une phase pour consulter son contenu.</p>
                </div>
            </div>

            <div class="stream-grid">
                <?php foreach ($streams as $stream): ?>
                    <article class="stream-card">
                        <div class="stream-heading">
                            <div class="stream-icon">S</div>
                            <div>
                                <h3><?= htmlspecialchars($stream['name']) ?></h3>
                                <p><?= count($stream['phases']) ?> phase(s)</p>
                            </div>
                        </div>

                        <?php if (empty($stream['phases'])): ?>
                            <p class="empty">Aucune phase disponible.</p>
                        <?php else: ?>
                            <div class="phase-list">
                                <?php foreach ($stream['phases'] as $phase): ?>
                                    <button
                                        class="phase-button"
                                        data-stream="<?= htmlspecialchars($stream['name'], ENT_QUOTES) ?>"
                                        data-phase="<?= htmlspecialchars($phase['id'], ENT_QUOTES) ?>"
                                    >
                                        <span class="phase-name">
                                            <span class="phase-dot <?= $phase['valid'] ? 'valid' : 'invalid' ?>"></span>
                                            <?= htmlspecialchars($phase['id']) ?>
                                        </span>
                                        <span class="phase-status">
                                            <?= $phase['valid'] ? 'JSON valide' : 'JSON invalide' ?>
                                        </span>
                                        <span class="arrow">›</span>
                                    </button>
                                <?php endforeach; ?>
                            </div>
                        <?php endif; ?>
                    </article>
                <?php endforeach; ?>
            </div>
        </section>
    <?php endif; ?>

    <section id="phasePanel" class="phase-panel" hidden>
        <div class="section-heading">
            <div>
                <p class="eyebrow">DÉTAILS DE LA PHASE</p>
                <h2 id="phaseTitle">Phase sélectionnée</h2>
            </div>
            <button id="closePhase" class="button secondary">Fermer</button>
        </div>
        <div id="phaseMessage" class="notice" hidden></div>
        <pre id="phaseContent" class="json-viewer"></pre>
    </section>
</main>

<footer>
    Preset Stream · Les fichiers sources du partage ne sont pas modifiés.
</footer>

<script src="assets/app.js"></script>
</body>
</html>
