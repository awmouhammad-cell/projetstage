<?php
/**
 * API overlay JustStream — LECTURE SEULE.
 *
 * Renvoie en JSON l'état courant utile aux overlays : stream, phase, vue,
 * intervenant, média, scène (déduite), thèmes.
 *
 * Garanties :
 *  - aucun fichier n'est créé, modifié ou supprimé (aucune fonction d'écriture
 *    n'est appelée ; functions.php n'est volontairement PAS inclus, car ses
 *    actions « get_current » réécrivent les fichiers d'état) ;
 *  - aucune action next / previous n'est déclenchée ;
 *  - les noms lus dans les fichiers d'état sont validés avant d'être utilisés
 *    dans un chemin ; tous les chemins sont vérifiés à l'intérieur de la racine.
 *
 * Quand un fichier d'état manque ou est invalide, la même valeur de repli que
 * l'API existante est calculée (premier élément de la liste) MAIS elle n'est
 * jamais enregistrée : le champ "source" vaut alors "fallback".
 */

declare(strict_types=1);

const OVERLAY_API_VERSION = 1;
const NAME_PATTERN = '/^[A-Za-z0-9_-]{1,64}$/';

/* ==========================================================================
   CONFIGURATION — à vérifier lors de l'installation
   ========================================================================== */
$CFG = [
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
// @@OVERRIDES@@

// ---------------------------------------------------------------- HTTP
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

// ---------------------------------------------------------------- utilitaires
function is_valid_name($v): bool
{
    return is_string($v) && preg_match(NAME_PATTERN, $v) === 1;
}

/** Texte sûr : chaîne, UTF-8 valide, sans caractères de contrôle, tronquée. */
function clean_text($v, ?int $max = null): ?string
{
    global $CFG;
    if (!is_string($v) && !is_int($v) && !is_float($v)) {
        return null;
    }
    $s = (string)$v;
    if (!mb_check_encoding($s, 'UTF-8')) {
        $s = mb_convert_encoding($s, 'UTF-8', 'UTF-8');
    }
    $s = preg_replace('/[\x00-\x1F\x7F]+/u', ' ', $s) ?? '';
    $s = trim($s);
    $max = $max ?? (int)$CFG['max_text_length'];
    if (mb_strlen($s) > $max) {
        $s = mb_substr($s, 0, $max);
    }
    return $s;
}

/** Vrai si $path (existant) se trouve réellement sous $root (liens symboliques résolus). */
function inside_root(string $path, string $rootReal): bool
{
    $real = realpath($path);
    if ($real === false) {
        return false;
    }
    return $real === $rootReal || strncmp($real, $rootReal . DIRECTORY_SEPARATOR, strlen($rootReal) + 1) === 0;
}

/** Lecture d'un JSON (tableau) sans jamais écrire ; null si absent, trop gros ou invalide. */
function read_json(string $path, string $rootReal, ?string &$error = null)
{
    global $CFG;
    $error = null;
    if (!is_file($path)) {
        $error = 'absent';
        return null;
    }
    if (!inside_root($path, $rootReal)) {
        $error = 'hors racine';
        return null;
    }
    $size = @filesize($path);
    if ($size === false || $size > (int)$CFG['max_json_bytes']) {
        $error = 'trop volumineux';
        return null;
    }
    $content = @file_get_contents($path);
    if ($content === false) {
        $error = 'illisible';
        return null;
    }
    $data = json_decode($content, true);
    if (!is_array($data)) {
        $error = 'JSON invalide' . (json_last_error() !== JSON_ERROR_NONE ? ' (' . json_last_error_msg() . ')' : '');
        return null;
    }
    return $data;
}

function list_entries(string $dir): array
{
    $list = @scandir($dir);
    if ($list === false) {
        return [];
    }
    return array_values(array_filter($list, fn($e) => $e !== '.' && $e !== '..'));
}

// ---------------------------------------------------------------- lecture (reproduit functions.php sans écriture)
/** Équivalent de getAllStreams() : dossiers de la racine, tri naturel. */
function overlay_streams(string $root): array
{
    $out = [];
    foreach (list_entries($root) as $e) {
        if ($e === 'state.json') {
            continue;
        }
        if (is_dir($root . '/' . $e)) {
            $out[] = $e;
        }
    }
    usort($out, 'strnatcasecmp');
    return $out;
}

/** Équivalent de getAllPhases() : dossiers de phases/ contenant un phase_*.json. */
function overlay_phases(string $streamPath): array
{
    $phasesPath = $streamPath . '/phases';
    if (!is_dir($phasesPath)) {
        return [];
    }
    $out = [];
    foreach (list_entries($phasesPath) as $e) {
        $dir = $phasesPath . '/' . $e;
        if (!is_dir($dir)) {
            continue;
        }
        foreach (list_entries($dir) as $f) {
            if (preg_match('/^phase_.*\.json$/i', $f) && is_file($dir . '/' . $f)) {
                $out[] = $e;
                break;
            }
        }
    }
    usort($out, 'strnatcasecmp');
    return $out;
}

/** Équivalent de getPhaseFilePath() : PHASE_FILENAME d'abord, puis le premier phase_*.json. */
function overlay_phase_file(string $phaseDir): string
{
    global $CFG;
    $preferred = basename((string)$CFG['phase_filename']);
    if ($preferred !== '' && is_file($phaseDir . '/' . $preferred)) {
        return $phaseDir . '/' . $preferred;
    }
    foreach (list_entries($phaseDir) as $f) {
        if (preg_match('/^phase_.*\.json$/i', $f)) {
            return $phaseDir . '/' . $f;
        }
    }
    return '';
}

/** Valeur lue dans un fichier d'état, ou null. */
function state_value(string $path, string $key, string $rootReal, array &$warnings, string $label)
{
    if (!is_file($path)) {
        return null;
    }
    $err = null;
    $data = read_json($path, $rootReal, $err);
    if ($data === null) {
        $warnings[] = "$label : fichier d'état illisible ($err), valeur par défaut utilisée.";
        return null;
    }
    return $data[$key] ?? null;
}

function basename_any(string $path): string
{
    $parts = preg_split('#[\\\\/]+#', $path) ?: [];
    return (string)end($parts);
}

// ---------------------------------------------------------------- calcul de l'état
function build_state(array $CFG): array
{
    $warnings = [];
    $result = [
        'ok' => true,
        'api' => 'juststream-overlay',
        'version' => OVERLAY_API_VERSION,
        'read_only' => true,
        'time' => date('c'),
        'stream' => null,
        'phase' => null,
        'view' => null,
        'speaker' => null,
        'media' => ['selected' => false, 'reason' => 'aucun stream'],
        'scene' => null,
        'scenes' => [],
        'themes' => [],
        'theme' => null,
        'warnings' => &$warnings,
    ];

    $root = rtrim((string)$CFG['stream_root'], '/');
    $rootReal = $root !== '' ? realpath($root) : false;
    if ($rootReal === false || !is_dir($rootReal)) {
        $result['ok'] = false;
        $result['error'] = 'Dossier des streams inaccessible.';
        return $result;
    }

    // --- stream courant (state.json racine)
    $streams = overlay_streams($rootReal);
    if (!$streams) {
        $warnings[] = 'Aucun stream disponible.';
        return $result;
    }
    $want = state_value($rootReal . '/state.json', 'current_stream', $rootReal, $warnings, 'Stream');
    if (is_valid_name($want) && in_array($want, $streams, true)) {
        $stream = $want;
        $src = 'state';
    } else {
        if ($want !== null) {
            $warnings[] = 'Stream de state.json invalide ou introuvable : premier stream utilisé.';
        }
        $stream = $streams[0];
        $src = 'fallback';
    }
    if (!is_valid_name($stream)) {
        $warnings[] = 'Nom de stream non conforme : ignoré.';
        return $result;
    }
    $streamPath = $rootReal . '/' . $stream;
    if (!inside_root($streamPath, $rootReal)) {
        $warnings[] = 'Dossier de stream hors de la racine : ignoré.';
        return $result;
    }
    $result['stream'] = ['name' => $stream, 'source' => $src];
    $result['media'] = ['selected' => false, 'reason' => 'aucune phase'];

    // --- phase courante (<stream>/state.json)
    $phases = overlay_phases($streamPath);
    if (!$phases) {
        $warnings[] = 'Aucune phase disponible dans ce stream.';
        return $result;
    }
    $want = state_value($streamPath . '/state.json', 'current_phase', $rootReal, $warnings, 'Phase');
    if (is_valid_name($want) && in_array($want, $phases, true)) {
        $phaseId = $want;
        $src = 'state';
    } else {
        if ($want !== null) {
            $warnings[] = 'Phase de state.json invalide ou introuvable : première phase utilisée.';
        }
        $phaseId = $phases[0];
        $src = 'fallback';
    }
    if (!is_valid_name($phaseId)) {
        $warnings[] = 'Identifiant de phase non conforme : ignoré.';
        return $result;
    }
    $phaseDir = $streamPath . '/phases/' . $phaseId;
    $phaseFile = overlay_phase_file($phaseDir);
    $err = null;
    $phase = $phaseFile !== '' ? read_json($phaseFile, $rootReal, $err) : null;
    $result['phase'] = [
        'id' => $phaseId,
        'file' => $phaseFile !== '' ? basename($phaseFile) : null,
        'source' => $src,
        'valid' => $phase !== null,
    ];
    if ($phase === null) {
        $warnings[] = 'Fichier de phase illisible' . ($err ? " ($err)" : '') . '.';
        $result['media'] = ['selected' => false, 'reason' => 'phase illisible'];
        return $result;
    }

    // --- intervenant
    if (isset($phase['intv1']) && is_array($phase['intv1'])) {
        $i = $phase['intv1'];
        $color = isset($i['bgccolor']) && is_string($i['bgccolor'])
            && preg_match('/^[0-9A-Fa-f]{6}$/', $i['bgccolor']) ? strtoupper($i['bgccolor']) : null;
        $result['speaker'] = [
            'name' => clean_text($i['name'] ?? '') ?? '',
            'color' => $color,
            'box' => is_int($i['box'] ?? null) ? $i['box'] : null,
        ];
    }

    // --- thèmes
    if (isset($phase['themes']) && is_array($phase['themes'])) {
        foreach ($phase['themes'] as $t) {
            $t = clean_text($t, 64);
            if ($t !== null && $t !== '') {
                $result['themes'][] = $t;
            }
        }
    }

    // --- vues et vue courante (<stream>/phases/<id>/state_view.json)
    $views = [];
    if (isset($phase['views']) && is_array($phase['views'])) {
        $views = array_is_list($phase['views'])
            ? array_values(array_filter($phase['views'], 'is_string'))
            : array_map('strval', array_keys($phase['views']));
    }
    $viewName = null;
    if ($views) {
        $want = state_value($phaseDir . '/state_view.json', 'current_view', $rootReal, $warnings, 'Vue');
        if (is_string($want) && in_array($want, $views, true)) {
            $viewName = $want;
            $src = 'state';
        } else {
            if ($want !== null) {
                $warnings[] = 'Vue de state_view.json introuvable : première vue utilisée.';
            }
            $viewName = $views[0];
            $src = 'fallback';
        }
        $result['view'] = ['name' => clean_text($viewName, 128), 'source' => $src];
    }

    // --- médias déclarés dans la phase
    $phaseMedia = [];
    if (isset($phase['media']) && is_array($phase['media'])) {
        foreach ($phase['media'] as $m) {
            if (is_array($m)) {
                $phaseMedia[] = $m;
            }
        }
    }

    // --- média courant (<stream>/state_media.json) : aucun repli
    $mediaFile = state_value($streamPath . '/state_media.json', 'current_media', $rootReal, $warnings, 'Média');
    $media = ['selected' => false, 'reason' => 'aucun média sélectionné'];
    $mediaEntry = null;
    if ($mediaFile !== null) {
        if (!is_string($mediaFile) || $mediaFile === '' || strlen($mediaFile) > 255
            || $mediaFile !== basename($mediaFile) || strpbrk($mediaFile, "\\/\0") !== false
            || $mediaFile[0] === '.') {
            $warnings[] = 'Nom de média de state_media.json refusé (chemin non autorisé).';
            $media['reason'] = 'nom de média refusé';
        } elseif (!is_file($streamPath . '/medias/' . $mediaFile)
            || !inside_root($streamPath . '/medias/' . $mediaFile, $rootReal)) {
            $media['reason'] = 'fichier média introuvable';
        } else {
            foreach ([true, false] as $exact) {
                foreach ($phaseMedia as $m) {
                    $p = isset($m['path']) && is_string($m['path']) ? basename_any($m['path']) : '';
                    if ($p !== '' && ($exact ? $p === $mediaFile : strcasecmp($p, $mediaFile) === 0)) {
                        $mediaEntry = $m;
                        break 2;
                    }
                }
            }
            $media = [
                'selected' => true,
                'file' => clean_text($mediaFile, 255),
                'name' => $mediaEntry ? clean_text($mediaEntry['name'] ?? '') : null,
                'legend' => $mediaEntry ? clean_text($mediaEntry['legend'] ?? '') : null,
                'page' => $mediaEntry && is_int($mediaEntry['page'] ?? null) ? $mediaEntry['page'] : null,
                'in_phase' => $mediaEntry !== null,
                'source' => 'state',
            ];
            if ($mediaEntry === null) {
                $media['selected'] = false;
                $media['reason'] = 'média absent de la phase courante';
            }
            $marker = (string)($CFG['media_view_marker'] ?? '');
            if ($media['selected'] && $marker !== '' && $viewName !== null
                && stripos($viewName, $marker) === false) {
                $media['selected'] = false;
                $media['reason'] = 'la vue courante n\'affiche pas de média';
            }
        }
    }
    $result['media'] = $media;

    // --- scènes et scène déduite
    $scenes = [];
    if (isset($phase['scenes']) && is_array($phase['scenes'])) {
        foreach (array_values($phase['scenes']) as $idx => $s) {
            if (!is_array($s)) {
                continue;
            }
            $scenes[] = [
                'index' => $idx + 1,
                'name' => clean_text($s['name'] ?? '') ?? '',
                'view' => clean_text($s['view'] ?? '', 128) ?? '',
                'media' => clean_text($s['media'] ?? '') ?? '',
                'theme' => clean_text($s['theme'] ?? '', 64) ?? '',
            ];
        }
    }
    $result['scenes'] = $scenes;

    // L'existant ne mémorise pas de scène active. On ne la déduit que si elle est
    // déterminée sans ambiguïté par la vue courante (et, à défaut, le média).
    if ($viewName !== null && $scenes) {
        $cands = array_values(array_filter($scenes, fn($s) => $s['view'] === $viewName));
        if (count($cands) > 1) {
            $mname = $media['selected'] ? (string)($media['name'] ?? '') : '';
            $cands = array_values(array_filter($cands, fn($s) => $s['media'] === $mname));
        }
        if (count($cands) === 1) {
            $result['scene'] = $cands[0] + ['source' => 'inferred'];
            $result['theme'] = $cands[0]['theme'] !== '' ? $cands[0]['theme'] : null;
        } elseif (count($cands) > 1) {
            $warnings[] = 'Plusieurs scènes correspondent à la vue courante : scène active indéterminée.';
        }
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
    send_json(['ok' => false, 'error' => 'Méthode non autorisée (lecture seule).'], 405);
    return;
}

clearstatcache();
try {
    $state = build_state($CFG);
    send_json($state, $state['ok'] ? 200 : 503);
} catch (Throwable $e) {
    send_json(['ok' => false, 'error' => 'Erreur interne de l\'API overlay.'], 500);
}
