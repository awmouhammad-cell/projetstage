<?php
/**
 * JustStream — Prompteur : API (un seul fichier).
 *
 *   GET  prompteur_api.php?action=prompteur_get_state          état + texte à afficher
 *   POST prompteur_api.php?action=prompteur_show | hide | toggle | play | pause | toggle_play
 *                     | speed_up | speed_down | restart | reload
 *   POST prompteur_api.php?action=prompteur_set_speed&value=150
 *   POST prompteur_api.php?action=prompteur_scene&scene=scene_02  (imposer le texte d'une scène)
 *   POST prompteur_api.php?action=prompteur_scene_auto            (revenir au texte de la scène active)
 *
 * V2 : le texte affiché est celui de la scène active de l'état central
 * (state_current.json, partagé avec l'API principale et les overlays, calculé
 * par juststream_state.php). prompteur_scene / prompteur_scene_auto modifient
 * seulement le champ "prompteur_override" de cet état (sous verrou).
 * L'affichage (visible, lecture, vitesse) reste dans prompteur_state.json.
 * Vos JSON de phase ne sont jamais modifiés. Aucune extension mbstring requise.
 */

declare(strict_types=1);

require_once __DIR__ . '/juststream_state.php';

/* ==========================================================================
   CONFIGURATION — à vérifier lors de l'installation
   ========================================================================== */
$CFG = [
    // ------------------------------------------------------------ sources
    // Dossier racine des streams (même valeur que STREAM_ROOT de votre config.php).
    // La variable d'environnement JUSTSTREAM_PROMPTEUR_ROOT est prioritaire (tests).
    'stream_root' => getenv('JUSTSTREAM_PROMPTEUR_ROOT') ?: '/home/juststream/Stream',

    // Fichier de phase lu en priorité (même valeur que PHASE_FILENAME), puis phase_*.json.
    'phase_filename' => 'phase.json',

    // Dossiers où chercher le fichier indiqué par "prompteur", dans cet ordre.
    // {stream} et {phase} sont remplacés par le stream et la phase courants.
    'text_dirs' => [
        '{stream}/prompteur',          // convention du JustStream Generator
        '{stream}/phases/{phase}',     // à côté du JSON de la phase
        '{stream}',                    // racine du stream
    ],

    // Extensions autorisées pour les fichiers texte.
    'text_extensions' => ['txt'],

    // Taille maximale d'un fichier texte (octets) et du texte affiché (caractères).
    'max_text_bytes' => 65536,
    'max_text_chars' => 10000,

    // Les lignes du fichier sont mises bout à bout avec ce séparateur.
    'line_separator' => '   •   ',


    // ------------------------------------------------------------ état
    // Fichier d'état du prompteur, créé automatiquement à côté de ce fichier
    // (le dossier doit être accessible en écriture par le serveur web).
    'state_file' => __DIR__ . '/prompteur_state.json',

    // Vitesse de défilement en pixels par seconde.
    'speed_default' => 120,
    'speed_step' => 20,
    'speed_min' => 20,
    'speed_max' => 600,

    // ------------------------------------------------------------ sécurité
    // Adresses autorisées à appeler l'API (réseau local). Les actions comme la
    // lecture de l'état sont refusées aux autres adresses.
    'allowed_networks' => ['127.0.0.1/32', '::1/128', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'],

    // Jeton facultatif exigé pour les actions qui modifient l'état.
    // Vide = pas de jeton. Sinon, Companion doit envoyer l'en-tête
    // "X-Prompteur-Token: <jeton>" (ou le paramètre token=<jeton>).
    'api_token' => '',

    // Autoriser aussi GET pour les actions qui modifient l'état (déconseillé :
    // un simple lien ou un aperçu de navigateur pourrait déclencher une action).
    'allow_get_actions' => false,

    // ------------------------------------------------------------ affichage
    // Valeurs par défaut du bandeau (remplaçables par les paramètres d'URL de index.html).
    'display' => [
        'height' => 60,                 // hauteur du bandeau (px)
        'font_size' => 28,              // taille du texte (px)
        'font_weight' => 600,           // 500 ou 600
        'text_color' => '#FFFFFF',
        'background_color' => '#000000',
        'background_opacity' => 0.6,    // 0 = transparent, 1 = opaque
        'edge_fade' => 48,              // fondu du texte sur les bords (px, 0 = aucun)
        'position' => 'bottom',         // bottom, top ou center dans la source OBS
        'hide_animation_ms' => 300,     // apparition / disparition du bandeau
        'scroll_when_hidden' => false,  // continuer à défiler quand le bandeau est masqué
    ],

    // Intervalle de lecture de l'état par la page OBS (ms).
    'poll_ms' => 400,
];
// @@OVERRIDES@@

js_config([
    'phase_filename' => $CFG['phase_filename'],
    'text_dirs' => $CFG['text_dirs'],
]);

/* ==========================================================================
   LECTURE DE L'INFRASTRUCTURE (lecture seule)
   ========================================================================== */
const PR_NAME_PATTERN = '/^[A-Za-z0-9_-]{1,64}$/';

function pr_is_name($v): bool
{
    return is_string($v) && preg_match(PR_NAME_PATTERN, $v) === 1;
}

/** Vrai si $path existe et se trouve réellement sous $rootReal (liens résolus). */
function pr_inside(string $path, string $rootReal): bool
{
    $real = realpath($path);
    return $real !== false
        && ($real === $rootReal || strncmp($real, $rootReal . DIRECTORY_SEPARATOR, strlen($rootReal) + 1) === 0);
}

function pr_entries(string $dir): array
{
    $list = @scandir($dir);
    return $list === false ? [] : array_values(array_filter($list, fn($e) => $e !== '.' && $e !== '..'));
}

function pr_clean(?string $s, int $max = 200): string
{
    return $s === null ? '' : (js_clean($s, $max) ?? '');
}

/** Contexte courant calculé par la bibliothèque commune (jamais enregistré ici). */
function pr_context(array $cfg, array &$warn): array
{
    $ctx = ['ok' => false, 'root' => null, 'stream' => null, 'stream_source' => null,
            'phase' => null, 'phase_source' => null, 'phase_file' => null, 'view' => null,
            'view_source' => null, 'scene' => null, 'scene_source' => null, 'scenes' => [],
            'prompteur' => null, 'prompteur_source' => null, 'scene_seq' => 0, 'model' => null];
    $root = rtrim((string)$cfg['stream_root'], '/');
    $rootReal = $root !== '' ? realpath($root) : false;
    if ($rootReal === false || !is_dir($rootReal)) {
        $ctx['error'] = 'Dossier des streams inaccessible.';
        return $ctx;
    }
    $ctx['ok'] = true;
    $ctx['root'] = $rootReal;
    $st = js_state_load($rootReal, $info);
    if ($info['corrupt']) $warn[] = 'state_current.json illisible : état reconstruit depuis les anciens fichiers.';
    $ctx['scene_seq'] = $st['scene_seq'];
    $c = js_context($rootReal, $st);
    foreach ($c['warnings'] as $w) $warn[] = $w;
    if ($c['stream'] === null) { $warn[] = 'Aucun stream disponible.'; return $ctx; }
    $ctx['stream'] = $c['stream'];
    $ctx['stream_source'] = $c['stream_source'] === 'fallback' ? 'fallback' : 'state';
    if (!$c['phase_valid']) { $warn[] = 'Aucune phase dans le stream.'; return $ctx; }
    $ctx['phase'] = $c['phase'];
    $ctx['phase_source'] = $c['phase_source'] === 'fallback' ? 'fallback' : 'state';
    $ctx['phase_file'] = $c['phase_file'];
    $ctx['model'] = $c['model'];
    $ctx['view'] = $c['view'];
    $ctx['view_source'] = $c['view_source'] === 'fallback' ? 'fallback' : ($c['view_source'] ? 'state' : null);
    if ($c['model'] !== null) {
        foreach ($c['model']['scenes'] as $sc) {
            $ctx['scenes'][] = ['index' => $sc['index'], 'id' => $sc['id'], 'name' => pr_clean($sc['name']),
                                'view' => $sc['view'], 'media' => $sc['media'], 'prompteur' => $sc['prompteur']];
        }
    }
    $ctx['scene'] = $c['scene'];
    $ctx['scene_source'] = $c['scene_source'];
    if ($c['prompteur_scene'] !== null) {
        $ps = $c['prompteur_scene'];
        $ctx['prompteur'] = ['index' => $ps['index'], 'id' => $ps['id'], 'name' => pr_clean($ps['name']), 'prompteur' => $ps['prompteur']];
        $ctx['prompteur_source'] = $c['prompteur_source'] === 'manual' ? 'manual'
            : ($c['scene_source'] === 'state' ? 'state' : 'inferred');
    }
    return $ctx;
}

/** Nom de fichier texte accepté (nom simple, extension autorisée). */
function pr_valid_text_name($name, array $cfg): bool
{
    if (!is_string($name) || $name === '' || strlen($name) > 128) return false;
    if ($name !== basename($name) || strpbrk($name, "\\/\0:") !== false || $name[0] === '.') return false;
    if (preg_match('/[\x00-\x1F\x7F]/', $name)) return false;
    $ext = strtolower(pathinfo($name, PATHINFO_EXTENSION));
    return in_array($ext, array_map('strtolower', (array)$cfg['text_extensions']), true);
}

/** Décode un fichier texte : UTF-8 (avec ou sans BOM), UTF-16 (BOM) ou Windows-1252. */
function pr_decode_text(string $raw): string
{
    if (strncmp($raw, "\xEF\xBB\xBF", 3) === 0) {
        $raw = substr($raw, 3);
    } elseif (strncmp($raw, "\xFF\xFE", 2) === 0) {
        return js_utf16_to_utf8(substr($raw, 2), false);
    } elseif (strncmp($raw, "\xFE\xFF", 2) === 0) {
        return js_utf16_to_utf8(substr($raw, 2), true);
    }
    return js_utf8_valid($raw) ? $raw : js_cp1252_to_utf8($raw);
}

/** Texte prêt à afficher sur une seule ligne. */
function pr_one_line(string $text, array $cfg): string
{
    $lines = preg_split('/\R/u', $text) ?: [];
    $out = [];
    foreach ($lines as $l) {
        $l = preg_replace('/[\x00-\x1F\x7F\x{2028}\x{2029}]+/u', ' ', $l) ?? '';
        $l = trim(preg_replace('/\s+/u', ' ', $l) ?? '');
        if ($l !== '') $out[] = $l;
    }
    $s = implode((string)$cfg['line_separator'], $out);
    $max = (int)$cfg['max_text_chars'];
    return js_truncate($s, $max);
}

/**
 * Cherche et lit le fichier texte de la scène. Retourne
 * ['file' => ..., 'dir' => ..., 'text' => ..., 'reason' => ...].
 */
function pr_load_text(array $ctx, ?array $scene, array $cfg, array &$warn): array
{
    $res = ['file' => null, 'dir' => null, 'text' => '', 'reason' => ''];
    if ($scene === null) { $res['reason'] = 'scène indéterminée'; return $res; }
    $name = trim($scene['prompteur']);
    if ($name === '') { $res['reason'] = 'aucun prompteur pour cette scène'; return $res; }
    if (!pr_valid_text_name($name, $cfg)) {
        $warn[] = 'Nom de fichier prompteur refusé : ' . pr_clean($name, 80);
        $res['reason'] = 'nom de fichier refusé';
        return $res;
    }
    $res['file'] = $name;
    $root = $ctx['root'];
    foreach ((array)$cfg['text_dirs'] as $pattern) {
        $rel = str_replace(['{stream}', '{phase}'], [$ctx['stream'], $ctx['phase']], (string)$pattern);
        if (strpos($rel, '..') !== false) continue;
        $path = $root . '/' . trim($rel, '/') . '/' . $name;
        if (!is_file($path)) continue;
        if (!pr_inside($path, $root)) { $warn[] = "Fichier prompteur hors du dossier des streams : ignoré."; continue; }
        $size = @filesize($path);
        if ($size === false || $size > (int)$cfg['max_text_bytes']) {
            $warn[] = "Fichier prompteur trop volumineux ($name).";
            $res['reason'] = 'fichier trop volumineux';
            return $res;
        }
        $raw = @file_get_contents($path);
        if ($raw === false) { $res['reason'] = 'fichier illisible'; return $res; }
        $res['dir'] = $rel;
        $res['text'] = pr_one_line(pr_decode_text($raw), $cfg);
        if ($res['text'] === '') $res['reason'] = 'fichier vide';
        return $res;
    }
    $warn[] = "Fichier prompteur introuvable : $name";
    $res['reason'] = 'fichier introuvable';
    return $res;
}

/* ==========================================================================
   API
   ========================================================================== */
const PR_VERSION = 1;

const PR_WRITE_ACTIONS = [
    'prompteur_show', 'prompteur_hide', 'prompteur_toggle',
    'prompteur_play', 'prompteur_pause', 'prompteur_toggle_play',
    'prompteur_speed_up', 'prompteur_speed_down', 'prompteur_set_speed',
    'prompteur_restart', 'prompteur_reload',
    'prompteur_scene', 'prompteur_scene_auto',
];

// ------------------------------------------------------------------ réponses
function pr_send(array $data, int $status = 200): void
{
    if (!headers_sent()) {
        http_response_code($status);
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store, no-cache, must-revalidate, max-age=0');
        header('X-Content-Type-Options: nosniff');
    }
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_INVALID_UTF8_SUBSTITUTE);
}

function pr_fail(string $error, int $status, string $action = ''): void
{
    pr_send(['ok' => false, 'action' => $action, 'error' => $error], $status);
}

// ------------------------------------------------------------------ sécurité
function pr_ip_in(string $ip, string $cidr): bool
{
    [$net, $bits] = array_pad(explode('/', $cidr, 2), 2, null);
    $a = @inet_pton($ip);
    $b = @inet_pton((string)$net);
    if ($a === false || $b === false || strlen($a) !== strlen($b)) {
        // IPv4 vue en IPv6 (::ffff:10.1.1.20)
        if ($a !== false && strlen($a) === 16 && strlen((string)$b) === 4 && substr($a, 0, 12) === "\0\0\0\0\0\0\0\0\0\0\xff\xff") {
            $a = substr($a, 12);
        } else {
            return false;
        }
    }
    $bits = $bits === null ? strlen($b) * 8 : (int)$bits;
    $bytes = intdiv($bits, 8);
    if (strncmp($a, $b, $bytes) !== 0) return false;
    $rest = $bits % 8;
    if ($rest === 0) return true;
    $mask = chr((0xFF << (8 - $rest)) & 0xFF);
    return (($a[$bytes] & $mask) === ($b[$bytes] & $mask));
}

function pr_client_allowed(array $cfg): bool
{
    if (!isset($_SERVER['REMOTE_ADDR']) && PHP_SAPI === 'cli') return true;   // ligne de commande
    $ip = (string)($_SERVER['REMOTE_ADDR'] ?? '');
    foreach ((array)$cfg['allowed_networks'] as $n) {
        if (pr_ip_in($ip, (string)$n)) return true;
    }
    return false;
}

/** Refuse les requêtes envoyées par une page web d'un autre site (CSRF). */
function pr_cross_site(): bool
{
    $site = $_SERVER['HTTP_SEC_FETCH_SITE'] ?? '';
    if ($site !== '' && $site !== 'same-origin' && $site !== 'none') return true;
    $origin = $_SERVER['HTTP_ORIGIN'] ?? '';
    if ($origin === '' || $origin === 'null') return $origin === 'null';
    $host = $_SERVER['HTTP_HOST'] ?? '';
    return parse_url($origin, PHP_URL_HOST) . (parse_url($origin, PHP_URL_PORT) ? ':' . parse_url($origin, PHP_URL_PORT) : '') !== $host;
}

// ------------------------------------------------------------------ paramètres
function pr_param(string $name): ?string
{
    if (isset($_GET[$name]) && is_string($_GET[$name])) return $_GET[$name];
    if (isset($_POST[$name]) && is_string($_POST[$name])) return $_POST[$name];
    static $json = null;
    if ($json === null) {
        $json = [];
        $ct = $_SERVER['CONTENT_TYPE'] ?? '';
        if (stripos($ct, 'application/json') !== false) {
            $body = file_get_contents('php://input', false, null, 0, 8192);
            $d = json_decode((string)$body, true);
            if (is_array($d)) $json = $d;
        }
    }
    $v = $json[$name] ?? null;
    return is_scalar($v) ? (string)$v : null;
}

// ------------------------------------------------------------------ état
function pr_default_state(array $cfg): array
{
    return [
        'version' => PR_VERSION,
        'visible' => true,
        'playing' => true,
        'speed' => (int)$cfg['speed_default'],
        'restart_token' => 0,
        'reload_token' => 0,
        'revision' => 0,
        'updated_at' => null,
        'last_action' => null,
    ];
}

/** Valide et complète un état lu sur le disque. */
function pr_sanitize_state($s, array $cfg): array
{
    $d = pr_default_state($cfg);
    if (!is_array($s)) return $d;
    foreach (['visible', 'playing'] as $k) if (is_bool($s[$k] ?? null)) $d[$k] = $s[$k];
    if (is_int($s['speed'] ?? null) || is_float($s['speed'] ?? null)) {
        $d['speed'] = (int)max($cfg['speed_min'], min($cfg['speed_max'], round($s['speed'])));
    }
    foreach (['restart_token', 'reload_token', 'revision'] as $k) {
        if (is_int($s[$k] ?? null) && $s[$k] >= 0) $d[$k] = $s[$k] % 1000000000;
    }
    if (is_string($s['updated_at'] ?? null)) $d['updated_at'] = substr($s['updated_at'], 0, 40);
    if (is_string($s['last_action'] ?? null) && in_array($s['last_action'], PR_WRITE_ACTIONS, true)) {
        $d['last_action'] = $s['last_action'];
    }
    return $d;
}

function pr_state_path(array $cfg): string
{
    return (string)$cfg['state_file'];
}

function pr_read_state(array $cfg, ?string &$warning = null): array
{
    $warning = null;
    $p = pr_state_path($cfg);
    if (!is_file($p)) return pr_default_state($cfg);
    $raw = @file_get_contents($p, false, null, 0, 65536);
    $d = $raw === false ? null : json_decode($raw, true);
    if (!is_array($d)) {
        $warning = 'prompteur_state.json illisible : valeurs par défaut utilisées.';
        return pr_default_state($cfg);
    }
    return pr_sanitize_state($d, $cfg);
}

/** Lecture-modification-écriture sous verrou exclusif, écriture atomique. */
function pr_update_state(array $cfg, callable $mutate): array
{
    $p = pr_state_path($cfg);
    $dir = dirname($p);
    if (!is_dir($dir) || !is_writable($dir)) {
        throw new RuntimeException("Le dossier d'état n'est pas accessible en écriture : " . basename($dir) . '/');
    }
    $lock = @fopen($dir . '/.prompteur.lock', 'c');
    if ($lock === false || !flock($lock, LOCK_EX)) {
        throw new RuntimeException("Impossible de verrouiller l'état du prompteur.");
    }
    try {
        $w = null;
        $state = pr_read_state($cfg, $w);
        if ($w !== null && is_file($p)) {
            @copy($p, $p . '.corrompu-' . date('Ymd-His'));      // conserve le fichier abîmé
        }
        $state = $mutate($state);
        $state = pr_sanitize_state($state, $cfg);
        $state['revision'] = ($state['revision'] + 1) % 1000000000;
        $state['updated_at'] = date('c');
        $tmp = $p . '.tmp-' . bin2hex(random_bytes(4));
        $json = json_encode($state, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES) . "\n";
        if (@file_put_contents($tmp, $json) !== strlen($json) || !@rename($tmp, $p)) {
            @unlink($tmp);
            throw new RuntimeException("Écriture de prompteur_state.json impossible.");
        }
        return $state;
    } finally {
        flock($lock, LOCK_UN);
        fclose($lock);
    }
}

/** État visible par les clients (sans détails internes). */
function pr_public_state(array $s): array
{
    return [
        'visible' => $s['visible'],
        'playing' => $s['playing'],
        'speed' => $s['speed'],
        'restart_token' => $s['restart_token'],
        'reload_token' => $s['reload_token'],
        'revision' => $s['revision'],
        'updated_at' => $s['updated_at'],
        'last_action' => $s['last_action'],
    ];
}

/**
 * État public complété par la scène : restart_token augmente aussi à chaque
 * changement de scène de l'état central, ce qui relance le texte au début.
 */
function pr_public_with_scene(array $s, array $content): array
{
    $p = pr_public_state($s);
    $p['restart_token'] = ($p['restart_token'] + (int)($content['scene_seq'] ?? 0)) % 1000000000;
    $p['scene_mode'] = ($content['scene']['source'] ?? '') === 'manual' ? 'manual' : 'auto';
    $p['scene'] = $content['scene']['id'] ?? null;
    return $p;
}

// ------------------------------------------------------------------ contenu
function pr_content(array $cfg, array $state, array &$warn): array
{
    $ctx = pr_context($cfg, $warn);
    $out = [
        'stream' => $ctx['stream'], 'stream_source' => $ctx['stream_source'],
        'phase' => $ctx['phase'], 'phase_source' => $ctx['phase_source'], 'phase_file' => $ctx['phase_file'],
        'view' => $ctx['view'], 'view_source' => $ctx['view_source'],
        'scene' => null, 'file' => null, 'dir' => null, 'text' => '', 'reason' => '',
    ];
    if (!$ctx['ok']) {
        $out['reason'] = $ctx['error'] ?? 'indisponible';
        $out['unavailable'] = true;
        return $out;
    }
    $out['scene_seq'] = $ctx['scene_seq'];
    $out['active_scene'] = $ctx['scene'] !== null
        ? ['id' => $ctx['scene']['id'], 'index' => $ctx['scene']['index'], 'name' => pr_clean($ctx['scene']['name'])] : null;
    $scene = $ctx['prompteur'];
    if ($scene !== null) {
        $out['scene'] = ['index' => $scene['index'], 'id' => $scene['id'], 'name' => $scene['name'], 'source' => $ctx['prompteur_source']];
    } elseif ($ctx['phase'] === null) {
        $out['reason'] = 'aucune phase';
    } elseif (!$ctx['scenes']) {
        $out['reason'] = 'aucune scène dans la phase';
    } else {
        $out['reason'] = 'aucune scène active (fichier V1 : choisissez-la avec scene_set ou prompteur_scene)';
    }
    if ($scene !== null) {
        $t = pr_load_text($ctx, $scene, $cfg, $warn);
        $out['file'] = $t['file'] !== null ? pr_clean($t['file'], 128) : null;
        $out['dir'] = $t['dir'];
        $out['text'] = $t['text'];
        $out['reason'] = $t['reason'];
    }
    return $out;
}

function pr_display(array $cfg): array
{
    $d = (array)($cfg['display'] ?? []);
    $color = fn($v, $def) => is_string($v) && preg_match('/^#?[0-9A-Fa-f]{6}$/', $v) ? '#' . ltrim(strtoupper($v), '#') : $def;
    $num = fn($v, $def, $min, $max) => is_numeric($v) ? max($min, min($max, $v + 0)) : $def;
    return [
        'height' => (int)$num($d['height'] ?? 60, 60, 20, 400),
        'font_size' => (int)$num($d['font_size'] ?? 28, 28, 10, 200),
        'font_weight' => in_array((int)($d['font_weight'] ?? 600), [500, 600], true) ? (int)$d['font_weight'] : 600,
        'text_color' => $color($d['text_color'] ?? null, '#FFFFFF'),
        'background_color' => $color($d['background_color'] ?? null, '#000000'),
        'background_opacity' => (float)$num($d['background_opacity'] ?? 0.6, 0.6, 0, 1),
        'edge_fade' => (int)$num($d['edge_fade'] ?? 48, 48, 0, 400),
        'position' => in_array($d['position'] ?? 'bottom', ['bottom', 'top', 'center'], true) ? $d['position'] : 'bottom',
        'hide_animation_ms' => (int)$num($d['hide_animation_ms'] ?? 300, 300, 0, 3000),
        'scroll_when_hidden' => (bool)($d['scroll_when_hidden'] ?? false),
    ];
}

// ------------------------------------------------------------------ actions
/**
 * Impose (ou annule avec null) le texte d'une scène de la phase courante dans
 * l'état central. Les scènes, vues et médias ne changent pas.
 */
function pr_set_override(array $cfg, ?string $want): void
{
    $root = realpath(rtrim((string)$cfg['stream_root'], '/'));
    if ($root === false) throw new RuntimeException('Dossier des streams inaccessible.');
    $error = null;
    js_state_update($root, function (array &$st) use ($root, $want, &$error) {
        if ($want === null) {
            $st['prompteur_override'] = null;
            return;
        }
        $c = js_context($root, $st);
        if (!$c['phase_valid'] || $c['model'] === null) { $error = 'Aucune phase courante.'; return; }
        $sc = js_find_scene($c['model'], trim($want));
        if ($sc === null) { $error = 'Scène introuvable dans la phase courante.'; return; }
        $st['prompteur_override'] = $sc['id'];
    }, 'prompteur:' . ($want === null ? 'prompteur_scene_auto' : 'prompteur_scene'));
    if ($error !== null) throw new InvalidArgumentException($error);
}

function pr_apply(string $action, array $s, array $cfg): array
{
    $step = (int)$cfg['speed_step'];
    switch ($action) {
        case 'prompteur_show':        $s['visible'] = true; break;
        case 'prompteur_hide':        $s['visible'] = false; break;
        case 'prompteur_toggle':      $s['visible'] = !$s['visible']; break;
        case 'prompteur_play':        $s['playing'] = true; break;
        case 'prompteur_pause':       $s['playing'] = false; break;
        case 'prompteur_toggle_play': $s['playing'] = !$s['playing']; break;
        case 'prompteur_speed_up':    $s['speed'] += $step; break;
        case 'prompteur_speed_down':  $s['speed'] -= $step; break;
        case 'prompteur_set_speed':
            $v = pr_param('value');
            if ($v === null || !preg_match('/^\d{1,4}$/', $v)) throw new InvalidArgumentException('Paramètre value invalide (nombre entier de pixels par seconde).');
            $s['speed'] = (int)$v;
            break;
        case 'prompteur_restart':     $s['restart_token']++; break;
        case 'prompteur_reload':      $s['reload_token']++; break;
        case 'prompteur_scene_auto':
            pr_set_override($cfg, null);
            $s['restart_token']++;
            break;
        case 'prompteur_scene':
            $want = pr_param('scene');
            if ($want === null || trim($want) === '' || strlen($want) > 400) {
                throw new InvalidArgumentException('Paramètre scene manquant (identifiant, numéro ou nom de la scène).');
            }
            pr_set_override($cfg, $want);
            $s['restart_token']++;
            break;
    }
    $s['speed'] = (int)max($cfg['speed_min'], min($cfg['speed_max'], $s['speed']));
    $s['last_action'] = $action;
    return $s;
}

// ------------------------------------------------------------------ point d'entrée
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
$rawAction = pr_param('action');
$action = $rawAction === null ? '' : (preg_match('/^[a-z_]{1,40}$/', $rawAction) ? $rawAction : 'invalide');

if (!pr_client_allowed($CFG)) {
    pr_fail('Adresse non autorisée (voir allowed_networks en tête de prompteur_api.php).', 403, $action);
    return;
}

try {
    if ($action === 'prompteur_get_state' || $action === '') {
        if ($method !== 'GET' && $method !== 'HEAD' && $method !== 'POST') {
            header('Allow: GET, POST');
            pr_fail('Méthode non autorisée.', 405, 'prompteur_get_state');
            return;
        }
        clearstatcache();
        $warn = [];
        $sw = null;
        $state = pr_read_state($CFG, $sw);
        if ($sw) $warn[] = $sw;
        $content = pr_content($CFG, $state, $warn);
        $text = $content['text'];
        $hash = substr(sha1($text), 0, 16);
        $known = pr_param('known');

        $field = pr_param('field');
        if (pr_param('format') === 'text' && $field !== null) {
            // Valeur unique en texte brut, pratique pour les variables Companion.
            $values = [
                'visible' => $state['visible'] ? '1' : '0',
                'playing' => $state['playing'] ? '1' : '0',
                'speed' => (string)$state['speed'],
                'shown' => ($state['visible'] && $text !== '') ? '1' : '0',
                'has_text' => $text !== '' ? '1' : '0',
                'scene' => $content['scene']['name'] ?? '',
                'scene_id' => $content['scene']['id'] ?? '',
                'file' => (string)($content['file'] ?? ''),
            ];
            if (!array_key_exists($field, $values)) { pr_fail('Champ inconnu.', 400, 'prompteur_get_state'); return; }
            header('Content-Type: text/plain; charset=utf-8');
            header('Cache-Control: no-store');
            echo $values[$field];
            return;
        }

        $content['text_hash'] = $hash;
        $content['length'] = js_strlen($text);
        if ($known !== null && hash_equals($hash, $known)) {
            unset($content['text']);                 // le client a déjà ce texte
            $content['text_unchanged'] = true;
        }
        pr_send([
            'ok' => true,
            'api' => 'juststream-prompteur',
            'version' => PR_VERSION,
            'action' => 'prompteur_get_state',
            'time' => date('c'),
            'state' => pr_public_with_scene($state, $content),
            'shown' => $state['visible'] && $text !== '',
            'content' => $content,
            'display' => pr_display($CFG),
            'poll_ms' => max(150, min(5000, (int)$CFG['poll_ms'])),
            'warnings' => $warn,
        ]);
        return;
    }

    if (!in_array($action, PR_WRITE_ACTIONS, true)) {
        pr_fail('Action inconnue.', 400, $action);
        return;
    }
    if ($method !== 'POST' && !($method === 'GET' && !empty($CFG['allow_get_actions']))) {
        header('Allow: POST');
        pr_fail('Utilisez POST pour cette action.', 405, $action);
        return;
    }
    if (pr_cross_site()) {
        pr_fail('Requête envoyée depuis un autre site : refusée.', 403, $action);
        return;
    }
    $token = (string)($CFG['api_token'] ?? '');
    if ($token !== '') {
        $given = $_SERVER['HTTP_X_PROMPTEUR_TOKEN'] ?? (pr_param('token') ?? '');
        if (!is_string($given) || !hash_equals($token, $given)) {
            pr_fail('Jeton absent ou incorrect.', 401, $action);
            return;
        }
    }
    $state = pr_update_state($CFG, fn($s) => pr_apply($action, $s, $CFG));
    $w = [];
    pr_send(['ok' => true, 'api' => 'juststream-prompteur', 'action' => $action,
             'state' => pr_public_with_scene($state, pr_content($CFG, $state, $w))]);
} catch (InvalidArgumentException $e) {
    pr_fail($e->getMessage(), 400, $action);
} catch (RuntimeException $e) {
    pr_fail($e->getMessage(), 500, $action);
} catch (Throwable $e) {
    pr_fail('Erreur interne du prompteur.', 500, $action);
}
