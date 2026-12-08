<?php
/**
 * Configuration de l'API overlay JustStream (lecture seule).
 *
 * Ce fichier est indépendant du config.php de votre API existante : il ne
 * l'inclut pas et ne le modifie pas. Recopiez simplement ici la même valeur de
 * STREAM_ROOT.
 */

return [
    // Dossier racine des streams (même valeur que STREAM_ROOT dans votre config.php).
    // La variable d'environnement JUSTSTREAM_OVERLAY_ROOT, si elle est définie,
    // est prioritaire (utile pour les tests sur un dossier temporaire).
    'stream_root' => getenv('JUSTSTREAM_OVERLAY_ROOT') ?: '/home/juststream/Stream',

    // Nom du fichier de phase lu en priorité (même valeur que PHASE_FILENAME).
    // Comme getPhaseFilePath() : phase.json d'abord, puis le premier phase_*.json.
    'phase_filename' => 'phase.json',

    // Le bandeau Média n'est considéré « affiché » que si le nom de la vue
    // courante contient ce texte (ex. intv1_media). Mettre '' pour ignorer la vue
    // et se baser uniquement sur state_media.json.
    'media_view_marker' => 'media',

    // En-tête Access-Control-Allow-Origin. '*' permet d'ouvrir les overlays
    // depuis un autre serveur du réseau local (ou depuis un fichier local).
    'allow_origin' => '*',

    // Taille maximale lue pour un fichier JSON (octets).
    'max_json_bytes' => 2 * 1024 * 1024,

    // Longueur maximale des textes renvoyés (caractères).
    'max_text_length' => 200,
];
