<?php
/**
 * API overlay JustStream — LECTURE SEULE (V2).
 *
 * Renvoie en JSON tout ce dont la page index.html a besoin : stream, phase,
 * scène active, vue, intervenant, média, thème et VISIBILITÉ de chacun des six
 * overlays (intervenant, sujet, media, direct, horloge, logo).
 *
 * L'état vient de state_current.json (état central commun à l'API principale,
 * aux overlays et au prompteur), calculé par juststream_state.php : les
 * overlays affichent exactement ce que l'API principale renvoie à Companion.
 *
 * Garanties :
 *  - aucun fichier n'est créé, modifié ou supprimé ; les valeurs de repli
 *    (premier stream, première phase...) sont calculées mais jamais enregistrées ;
 *  - aucune extension PHP particulière n'est nécessaire (pas de mbstring).
 *
 * Pour AFFICHER / MASQUER un overlay depuis Companion, utilisez l'API
 * principale : api.php?action=overlay_show|overlay_hide|overlay_toggle|overlay_reset&type=...
 * (voir COMPANION.md). Cette API-ci reste en lecture seule.
 */

declare(strict_types=1);

require_once __DIR__ . '/juststream_state.php';

const OVERLAY_API_VERSION = 2;

/* ==========================================================================
   CONFIGURATION — à vérifier lors de l'installation
   ========================================================================== */
$CFG = [
    // Dossier racine des streams (même valeur que STREAM_ROOT dans config.php).
    // La variable d'environnement JUSTSTREAM_OVERLAY_ROOT est prioritaire (tests).
    'stream_root' => getenv('JUSTSTREAM_OVERLAY_ROOT') ?: '/home/juststream/Stream',

    // Même valeur que PHASE_FILENAME (lu seulement s'il n'y a aucun phase_*.json).
    'phase_filename' => 'phase.json',

    // Fichiers V1 sans scène : le bandeau Média n'est affiché que si le nom de
    // la vue courante contient ce texte (ex. intv1_media). '' = ignorer la vue.
    'media_view_marker' => 'media',

    // En-tête Access-Control-Allow-Origin.
    'allow_origin' => '*',

    // Longueur maximale des textes renvoyés (caractères).
    'max_text_length' => 200,
];
// @@OVERRIDES@@

js_config([
    'phase_filename' => $CFG['phase_filename'],
    'media_view_marker' => (string)$CFG['media_view_marker'],
    'legacy_mirror' => false,
]);

function send_json(array $data, int $status = 200): void
{
    global $CFG;
    if (!headers_sent()) {
        http_response_code($status);
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store, no-cache, must-revalidate, max-age=0');
        header('Pragma: no-cache');
        header('X-Content-Type-Options: nosniff');
        if (!empty($CFG['allow_origin'])) {
            header('Access-Control-Allow-Origin: ' . $CFG['allow_origin']);
            header('Access-Control-Allow-Methods: GET, OPTIONS');
        }
    }
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES
        | JSON_INVALID_UTF8_SUBSTITUTE | JSON_PARTIAL_OUTPUT_ON_ERROR);
}

function clean_text($v, ?int $max = null): ?string
{
    global $CFG;
    return js_clean($v, $max ?? (int)$CFG['max_text_length']);
}

function build_state(array $CFG): array
{
    $result = [
        'ok' => true,
        'api' => 'juststream-overlay',
        'version' => OVERLAY_API_VERSION,
        'read_only' => true,
        'time' => date('c'),
        'revision' => null,
        'stream' => null,
        'phase' => null,
        'view' => null,
        'speaker' => null,
        'media' => ['selected' => false, 'reason' => 'aucun stream'],
        'scene' => null,
        'scenes' => [],
        'themes' => [],
        'theme' => null,
        'overlays' => array_fill_keys(JS_OVERLAY_KEYS, true),
        'overlay_sources' => array_fill_keys(JS_OVERLAY_KEYS, 'default'),
        'warnings' => [],
    ];
    $root = rtrim((string)$CFG['stream_root'], '/');
    $rootReal = $root !== '' ? realpath($root) : false;
    if ($rootReal === false || !is_dir($rootReal)) {
        $result['ok'] = false;
        $result['error'] = 'Dossier des streams inaccessible.';
        return $result;
    }
    $st = js_state_load($rootReal, $info);
    if ($info['corrupt']) {
        $result['warnings'][] = 'state_current.json illisible : état reconstruit depuis les anciens fichiers.';
    }
    $result['revision'] = $info['exists'] ? $st['revision'] : null;
    $c = js_context($rootReal, $st);           // $st local : jamais enregistré
    $result['warnings'] = array_merge($result['warnings'], $c['warnings']);
    if ($c['stream'] === null) {
        $result['warnings'][] = 'Aucun stream disponible.';
        return $result;
    }
    $result['stream'] = ['name' => clean_text($c['stream'], 128), 'source' => $c['stream_source'] === 'fallback' ? 'fallback' : 'state'];
    $result['overlays'] = $c['overlays'];
    $result['overlay_sources'] = $c['overlay_sources'];
    if (!$c['phase_valid']) {
        $result['warnings'][] = 'Aucune phase disponible dans ce stream.';
        $result['media'] = ['selected' => false, 'reason' => 'aucune phase'];
        return $result;
    }
    $m = $c['model'];
    $result['phase'] = ['id' => $c['phase'], 'file' => $c['phase_file'], 'source' => $c['phase_source'] === 'fallback' ? 'fallback' : 'state',
                        'valid' => $m !== null, 'format' => $m['version'] ?? null];
    if ($m === null) {
        $result['media'] = ['selected' => false, 'reason' => 'phase illisible'];
        return $result;
    }

    if ($m['speaker'] !== null) {
        $result['speaker'] = [
            'name' => clean_text($m['speaker']['name']) ?? '',
            'function' => clean_text($m['speaker']['function']) ?? '',
            'color' => $m['speaker']['color'],
            'box' => $m['speaker']['box'],
        ];
    }
    foreach ($m['themes'] as $t) {
        $t = clean_text($t, 64);
        if ($t !== null && $t !== '') $result['themes'][] = $t;
    }
    if ($c['view'] !== null) {
        $result['view'] = ['name' => clean_text($c['view'], 128), 'source' => $c['view_source'] === 'fallback' ? 'fallback' : 'state'];
    }

    // Média : la légende n'est disponible que pour un média déclaré dans la phase.
    $media = ['selected' => false, 'reason' => 'aucun média sélectionné'];
    if ($c['media'] !== null) {
        $e = $c['media_entry'];
        $media = [
            'selected' => $e !== null && $c['overlays']['media'],
            'file' => clean_text($c['media'], 255),
            'name' => $e ? clean_text($e['name']) : null,
            'legend' => $e ? clean_text($e['legend']) : null,
            'page' => $e['page'] ?? null,
            'in_phase' => $e !== null,
            'source' => $c['media_source'] === 'fallback' ? 'fallback' : 'state',
        ];
        if ($e === null) {
            $media['reason'] = 'média absent de la phase courante';
        } elseif (!$c['overlays']['media']) {
            $media['reason'] = match ($c['overlay_sources']['media']) {
                'manual' => 'overlay média masqué depuis Companion',
                'scene' => 'overlay média masqué par la scène (vue sans média)',
                default => 'la vue courante n\'affiche pas de média',
            };
        }
    }
    $result['media'] = $media;

    foreach ($m['scenes'] as $s) {
        $result['scenes'][] = [
            'index' => $s['index'], 'id' => $s['id'],
            'name' => clean_text($s['name']) ?? '', 'view' => clean_text($s['view'], 128) ?? '',
            'media' => clean_text($s['media']) ?? '', 'theme' => clean_text($s['theme'], 64) ?? '',
        ];
    }
    if ($c['scene'] !== null) {
        $sc = $c['scene'];
        $result['scene'] = [
            'index' => $sc['index'], 'id' => $sc['id'], 'name' => clean_text($sc['name']) ?? '',
            'view' => clean_text($sc['view'], 128) ?? '', 'media' => clean_text($sc['media']) ?? '',
            'theme' => clean_text($sc['theme'], 64) ?? '',
            'source' => $c['scene_source'] === 'state' ? 'state' : 'inferred',
        ];
        $result['theme'] = $c['theme'] !== null ? clean_text($c['theme'], 64) : null;
    }
    return $result;
}

// ---------------------------------------------------------------- point d'entrée
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
if ($method === 'OPTIONS') {
    send_json(['ok' => true], 204);
    return;
}
if ($method !== 'GET' && $method !== 'HEAD') {
    header('Allow: GET, HEAD, OPTIONS');
    send_json(['ok' => false, 'error' => 'Méthode non autorisée (lecture seule). Pour piloter les overlays : api.php?action=overlay_show / overlay_hide / overlay_toggle.'], 405);
    return;
}

clearstatcache();
try {
    $state = build_state($CFG);
    send_json($state, $state['ok'] ? 200 : 503);
} catch (Throwable $e) {
    send_json(['ok' => false, 'error' => 'Erreur interne de l\'API overlay.'], 500);
}
