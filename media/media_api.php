<?php
/**
 * JustStream — Lecteur de médias pour OBS : API du module « media ».
 *
 * Ce fichier ne modifie RIEN de l'existant :
 *   - la sélection (stream, phase, média courant) est lue auprès de l'API
 *     principale existante, par HTTP : stream_get_current, phase_get_current,
 *     media_get_current (réponses texte, vérifiées dans api.php) ;
 *   - les JSON de phase sont seulement lus (page, focus_top, légende) ;
 *   - le module écrit uniquement dans son propre dossier data/.
 *
 *   GET  media_api.php?action=media_get_state                    état pour le lecteur OBS (JSON)
 *   GET  media_api.php?action=media_get_state&format=text&field=visible   valeur pour Companion
 *   GET  media_api.php?action=file&stream=stream1&file=xx.pdf    fichier média (HTTP Range)
 *   GET  media_api.php?action=file&unc=\\10.1.1.94\Stream\stream1\medias\xx.pdf
 *   GET  media_api.php?action=diagnostic                         vérification de l'installation
 *   POST media_api.php?action=media_run | media_kill | media_blank | media_blank_on | media_blank_off
 *        | media_page_next | media_page_previous | media_zoom_in | media_zoom_out | media_view_reset
 *        | media_up | media_down | media_left | media_right
 *        | media_play | media_pause | media_play_pause | media_restart | media_stop
 *
 * Aucune extension PHP particulière n'est requise (curl est utilisé s'il est présent,
 * sinon file_get_contents avec allow_url_fopen).
 */

declare(strict_types=1);

/* ==========================================================================
   CONFIGURATION — à vérifier lors de l'installation
   ========================================================================== */
$CFG = [
    // Dossier racine des streams (même valeur que STREAM_ROOT de config.php). Lecture seule.
    'stream_root' => getenv('JUSTSTREAM_MEDIA_ROOT') ?: '/home/juststream/Stream',

    // Adresse de l'API principale existante, vue depuis le Raspberry Pi lui-même.
    // Ici : l'API « Preset Stream » (http://10.1.1.94/preset-stream/api.php), appelée depuis le Pi lui-même.
    // Vérifiez avec media_api.php?action=diagnostic.
    'api_url' => getenv('JUSTSTREAM_MEDIA_API') ?: 'http://127.0.0.1/preset-stream/api.php',
    'api_timeout' => 2.0,          // secondes par appel
    'api_refresh_s' => 5,          // l'API est relue au moins toutes les N secondes

    // Même valeur que PHASE_FILENAME de config.php (utilisé s'il n'y a aucun phase_*.json).
    'phase_filename' => 'phase.json',

    // Début des chemins UNC / Windows des JSON qui correspond à stream_root.
    'unc_roots' => ['\\\\10.1.1.94\\Stream', 'Z:\\Stream'],

    // Dossier d'état du module (doit être accessible en écriture par www-data).
    'state_dir' => getenv('JUSTSTREAM_MEDIA_STATE_DIR') ?: __DIR__ . '/data',

    // Si le média sélectionné change (Next / Previous Media) pendant qu'un média est affiché :
    //   'keep'   : le média affiché reste jusqu'au prochain Run Media (comportement d'origine)
    //   'follow' : le nouveau média remplace aussitôt l'ancien
    //   'hide'   : le média affiché est masqué
    'on_selection_change' => 'keep',

    // Refuser Run Media si le fichier n'est pas déclaré dans media[] de la phase courante.
    'require_in_phase' => false,

    // Lecture des 4 valeurs de focus_top (unités : points PDF ou pixels de l'image,
    // origine en haut à gauche de la page) :
    //   'xywh'      : [x, y, largeur, hauteur]
    //   'x1y1x2y2'  : [gauche, haut, droite, bas]
    //   'off'       : ignoré
    'focus_top_format' => 'off',

    // Affichage
    'poll_ms' => 300,
    'fade_ms' => 250,
    'letterbox' => '#000000',      // couleur autour du média affiché ('transparent' possible)
    'zoom_step' => 1.25,
    'zoom_max' => 8,
    'pan_step' => 0.10,            // fraction de la zone visible par appui
    'video_end' => 'hold',         // 'hold' (dernière image), 'hide' ou 'loop'
    'blank_pauses_video' => true,
    'seek_step' => 10,             // secondes pour media_forward / media_backward (ou &seconds=N)

    // Sécurité des commandes (mêmes règles que le prompteur)
    'allowed_networks' => ['127.0.0.1/32', '::1/128', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'],
    'api_token' => '',             // si non vide : en-tête X-Media-Token ou paramètre token
    'allow_get_actions' => false,  // true : accepter aussi les commandes en GET

    // Types affichés par le lecteur (le reste reste géré par l'ancien système Shell)
    'pdf_ext' => ['pdf'],
    'image_ext' => ['png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp'],
    'video_ext' => ['mp4', 'm4v', 'webm', 'mov', 'mkv', 'ogv'],
];
// @@OVERRIDES@@

// PHP 7.4 : fonctions de PHP 8 utilisées par ce fichier
if (!function_exists('str_contains')) {
    function str_contains(string $h, string $n): bool { return $n === '' || strpos($h, $n) !== false; }
}
if (!function_exists('str_starts_with')) {
    function str_starts_with(string $h, string $n): bool { return strncmp($h, $n, strlen($n)) === 0; }
}

const MD_VERSION = 1;
const MD_MIME = [
    'pdf' => 'application/pdf',
    'png' => 'image/png', 'jpg' => 'image/jpeg', 'jpeg' => 'image/jpeg', 'webp' => 'image/webp',
    'gif' => 'image/gif', 'bmp' => 'image/bmp',
    'mp4' => 'video/mp4', 'm4v' => 'video/mp4', 'webm' => 'video/webm', 'mov' => 'video/quicktime',
    'mkv' => 'video/x-matroska', 'ogv' => 'video/ogg',
];
const MD_WRITE_ACTIONS = [
    'media_run', 'media_kill', 'media_blank', 'media_blank_on', 'media_blank_off',
    'media_page_next', 'media_page_previous', 'media_zoom_in', 'media_zoom_out', 'media_view_reset',
    'media_up', 'media_down', 'media_left', 'media_right',
    'media_play', 'media_pause', 'media_play_pause', 'media_restart', 'media_stop',
    'media_forward', 'media_backward', 'media_seek', 'media_report_duration',
];
const MD_OPS = [
    'media_page_next' => 'n', 'media_page_previous' => 'p', 'media_zoom_in' => 'zi', 'media_zoom_out' => 'zo',
    'media_view_reset' => '0', 'media_up' => 'u', 'media_down' => 'd', 'media_left' => 'l', 'media_right' => 'r',
];
const MD_MAX_OPS = 500;

/* ==========================================================================
   Outils
   ========================================================================== */
function md_send(array $data, int $status = 200): void
{
    if (!headers_sent()) {
        http_response_code($status);
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store');
        header('X-Content-Type-Options: nosniff');
    }
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT | JSON_INVALID_UTF8_SUBSTITUTE);
}

function md_text(string $text, int $status = 200): void
{
    if (!headers_sent()) {
        http_response_code($status);
        header('Content-Type: text/plain; charset=utf-8');
        header('Cache-Control: no-store');
    }
    echo $text;
}

function md_fail(string $msg, int $status, string $action, array $extra = []): void
{
    if (md_param('format') === 'text') { md_text($msg, $status); return; }
    md_send(['ok' => false, 'api' => 'juststream-media', 'action' => $action, 'error' => $msg] + $extra, $status);
}

function md_param(string $name): ?string
{
    if (isset($_GET[$name]) && is_string($_GET[$name])) return $_GET[$name];
    if (isset($_POST[$name]) && is_string($_POST[$name])) return $_POST[$name];
    static $json = null;
    if ($json === null) {
        $json = [];
        if (stripos($_SERVER['CONTENT_TYPE'] ?? '', 'application/json') !== false) {
            $d = json_decode((string)file_get_contents('php://input', false, null, 0, 8192), true);
            if (is_array($d)) $json = $d;
        }
    }
    return isset($json[$name]) && is_scalar($json[$name]) ? (string)$json[$name] : null;
}

function md_ip_in(string $ip, string $cidr): bool
{
    [$net, $bits] = array_pad(explode('/', $cidr, 2), 2, null);
    $a = @inet_pton($ip);
    $b = @inet_pton((string)$net);
    if ($a === false || $b === false) return false;
    if (strlen($a) !== strlen($b)) {
        if (strlen($a) === 16 && strlen($b) === 4 && substr($a, 0, 12) === "\0\0\0\0\0\0\0\0\0\0\xff\xff") {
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

function md_client_allowed(array $cfg): bool
{
    if (!isset($_SERVER['REMOTE_ADDR']) && PHP_SAPI === 'cli') return true;
    $ip = (string)($_SERVER['REMOTE_ADDR'] ?? '');
    foreach ((array)$cfg['allowed_networks'] as $n) {
        if (md_ip_in($ip, (string)$n)) return true;
    }
    return false;
}

/** Refuse une commande envoyée par une page web d'un autre site (CSRF). */
function md_cross_site(): bool
{
    $site = $_SERVER['HTTP_SEC_FETCH_SITE'] ?? '';
    if ($site !== '' && $site !== 'same-origin' && $site !== 'none') return true;
    $origin = $_SERVER['HTTP_ORIGIN'] ?? '';
    if ($origin === '') return false;
    if ($origin === 'null') return true;
    $port = parse_url($origin, PHP_URL_PORT);
    return parse_url($origin, PHP_URL_HOST) . ($port ? ':' . $port : '') !== ($_SERVER['HTTP_HOST'] ?? '');
}

/** Nom d'un seul élément de chemin (pas de séparateur, pas de « . » / « .. », pas de fichier caché). */
function md_safe_name(?string $n): bool
{
    return is_string($n) && $n !== '' && strlen($n) <= 255 && $n[0] !== '.'
        && strpbrk($n, "/\\\0") === false && preg_match('//u', $n) === 1;
}

function md_now(): float
{
    return microtime(true);
}

/* ==========================================================================
   État du module (data/media_state.json) : verrou + écriture atomique
   ========================================================================== */
function md_state_default(): array
{
    return [
        'format' => 'juststream-media', 'version' => MD_VERSION,
        'revision' => 0, 'updated_at' => null, 'updated_by' => null,
        'run_seq' => 0, 'visible' => false, 'blank' => false, 'shown' => null,
        'ops' => [], 'ops_seq' => 0,
        'video' => ['playing' => false, 'base' => 0.0, 'started_at' => 0.0, 'token' => 0, 'resume_after_blank' => false,
                    'duration' => 0.0, 'loop' => false],
        'last_event' => null,
    ];
}

function md_read_json_file(string $path): ?array
{
    if (!is_file($path)) return null;
    $raw = @file_get_contents($path);
    if ($raw === false) return null;
    if (strncmp($raw, "\xEF\xBB\xBF", 3) === 0) $raw = substr($raw, 3);
    $d = json_decode($raw, true);
    return is_array($d) ? $d : null;
}

function md_state_read(array $cfg): array
{
    $d = md_read_json_file($cfg['state_dir'] . '/media_state.json');
    $s = md_state_default();
    if (is_array($d)) {
        foreach ($s as $k => $v) {
            if (array_key_exists($k, $d) && gettype($d[$k]) === gettype($v)) $s[$k] = $d[$k];
        }
        if (isset($d['shown']) && is_array($d['shown'])) $s['shown'] = $d['shown'];
        if (isset($d['last_event']) && is_array($d['last_event'])) $s['last_event'] = $d['last_event'];
        $s['video'] = (is_array($d['video'] ?? null) ? $d['video'] : []) + md_state_default()['video'];
        $s['ops'] = array_values(array_filter($s['ops'], 'is_string'));
    }
    return $s;
}

function md_write_atomic(string $path, string $data): bool
{
    $tmp = $path . '.tmp-' . getmypid() . '-' . bin2hex(random_bytes(3));
    if (@file_put_contents($tmp, $data) !== strlen($data)) { @unlink($tmp); return false; }
    if (!@rename($tmp, $path)) { @unlink($tmp); return false; }
    return true;
}

/**
 * Modifie l'état sous verrou exclusif. $fn reçoit l'état et renvoie true s'il a changé.
 * @throws RuntimeException si l'état ne peut pas être enregistré.
 */
function md_state_update(array $cfg, callable $fn, string $by): array
{
    $dir = $cfg['state_dir'];
    if (!is_dir($dir) && !@mkdir($dir, 0775, true)) throw new RuntimeException('Dossier d\'état du module introuvable : ' . $dir);
    $lock = @fopen($dir . '/media_state.lock', 'c');
    if ($lock === false) throw new RuntimeException('Dossier d\'état du module non accessible en écriture : ' . $dir);
    $t0 = md_now();
    while (!flock($lock, LOCK_EX | LOCK_NB)) {
        if (md_now() - $t0 > 5) { fclose($lock); throw new RuntimeException('Verrou de l\'état du module indisponible.'); }
        usleep(20000);
    }
    try {
        $s = md_state_read($cfg);
        if ($fn($s) === true) {
            $s['revision']++;
            $s['updated_at'] = date('c');
            $s['updated_by'] = $by;
            $json = json_encode($s, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT | JSON_INVALID_UTF8_SUBSTITUTE);
            if (!md_write_atomic($dir . '/media_state.json', (string)$json)) {
                throw new RuntimeException('Impossible d\'écrire l\'état du module dans ' . $dir);
            }
        }
        return $s;
    } finally {
        flock($lock, LOCK_UN);
        fclose($lock);
    }
}

/* ==========================================================================
   Sélection : lue auprès de l'API principale existante
   ========================================================================== */
/** Appel GET à l'API principale. Renvoie [code HTTP (0 si injoignable), corps]. */
function md_api_get(array $cfg, array $query): array
{
    $url = $cfg['api_url'] . (str_contains($cfg['api_url'], '?') ? '&' : '?') . http_build_query($query, '', '&', PHP_QUERY_RFC3986);
    $timeout = (float)$cfg['api_timeout'];
    if (function_exists('curl_init')) {
        $ch = curl_init($url);
        curl_setopt_array($ch, [
            CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT_MS => (int)($timeout * 1000),
            CURLOPT_CONNECTTIMEOUT_MS => (int)min(1000, $timeout * 1000), CURLOPT_FOLLOWLOCATION => false,
            CURLOPT_HTTPHEADER => ['Accept: text/plain', 'User-Agent: juststream-media'],
            CURLOPT_PROXY => '',
        ]);
        $body = curl_exec($ch);
        $code = (int)curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        curl_close($ch);
        return [$body === false ? 0 : $code, $body === false ? '' : (string)$body];
    }
    $ctx = stream_context_create(['http' => ['method' => 'GET', 'timeout' => $timeout, 'ignore_errors' => true,
        'header' => "Accept: text/plain\r\nUser-Agent: juststream-media\r\n"]]);
    $body = @file_get_contents($url, false, $ctx);
    $code = 0;
    foreach ($http_response_header ?? [] as $h) {
        if (preg_match('#^HTTP/\S+\s+(\d{3})#', $h, $m)) $code = (int)$m[1];
    }
    return [$body === false ? 0 : $code, $body === false ? '' : $body];
}

/** Texte renvoyé par une action de l'API (null si erreur). */
function md_api_text(array $cfg, array $query, array &$errors): ?string
{
    [$code, $body] = md_api_get($cfg, $query);
    if (strncmp($body, "\xEF\xBB\xBF", 3) === 0) $body = substr($body, 3);
    if ($code !== 200) {
        $errors[] = $query['action'] . ' : ' . ($code === 0 ? 'API principale injoignable' : 'HTTP ' . $code . ' ' . trim(substr($body, 0, 120)));
        return null;
    }
    return $body;
}

/** Stream, phase et média courants selon l'API principale. */
function md_fetch_selection(array $cfg): array
{
    $err = [];
    $sel = ['ok' => false, 'stream' => null, 'phase' => null, 'file' => null, 'errors' => [], 'fetched_at' => md_now()];
    $stream = md_api_text($cfg, ['action' => 'stream_get_current'], $err);
    if ($stream !== null && md_safe_name($stream)) {
        $sel['stream'] = $stream;
        // stream passé explicitement : phase et média de CE stream (pas de mélange entre deux appels)
        $phase = md_api_text($cfg, ['action' => 'phase_get_current', 'stream' => $stream], $err);
        $sel['phase'] = ($phase !== null && md_safe_name($phase)) ? $phase : null;
        $file = md_api_text($cfg, ['action' => 'media_get_current', 'stream' => $stream], $err);
        $sel['file'] = ($file !== null && md_safe_name($file)) ? $file : null;
        if ($file !== null && $sel['file'] === null) $err[] = 'media_get_current : nom de fichier refusé';
        $sel['ok'] = $stream !== null && ($phase !== null || str_contains(implode(' ', $err), 'phase_get_current : HTTP 404'));
    } elseif ($stream !== null) {
        $err[] = 'stream_get_current : nom de stream refusé';
    }
    $sel['errors'] = $err;
    return $sel;
}

/** Empreinte des fichiers d'état de l'API (métadonnées seulement) : l'API n'est relue que s'ils changent. */
function md_fingerprint(array $cfg, ?string $stream): string
{
    clearstatcache();
    $r = rtrim($cfg['stream_root'], '/');
    $paths = [$r, "$r/state.json", "$r/state_current.json"];
    if ($stream !== null && md_safe_name($stream)) {
        array_push($paths, "$r/$stream", "$r/$stream/state.json", "$r/$stream/state_media.json", "$r/$stream/medias", "$r/$stream/phases");
    }
    $parts = [];
    foreach ($paths as $p) {
        $st = @stat($p);
        $parts[] = $st ? $st['mtime'] . ':' . $st['size'] . ':' . $st['ino'] : '-';
    }
    return sha1(implode('|', $parts));
}

/** Sélection, depuis le cache si les fichiers d'état de l'API n'ont pas bougé. */
function md_selection(array $cfg, bool $force = false): array
{
    $file = $cfg['state_dir'] . '/selection_cache.json';
    $cache = md_read_json_file($file);
    $prevStream = is_array($cache) && is_string($cache['selection']['stream'] ?? null) ? $cache['selection']['stream'] : null;
    $fp = md_fingerprint($cfg, $prevStream);
    if (!$force && is_array($cache) && ($cache['fingerprint'] ?? '') === $fp
        && md_now() - (float)($cache['selection']['fetched_at'] ?? 0) < (float)$cfg['api_refresh_s']
        && is_array($cache['selection'] ?? null)) {
        $cache['selection']['cached'] = true;
        return $cache['selection'];
    }
    $sel = md_fetch_selection($cfg);
    $fp = md_fingerprint($cfg, $sel['stream']);
    if (is_dir($cfg['state_dir']) || @mkdir($cfg['state_dir'], 0775, true)) {
        @md_write_atomic($file, (string)json_encode(['fingerprint' => $fp, 'selection' => $sel], JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES));
    }
    $sel['cached'] = false;
    return $sel;
}

/* ==========================================================================
   Fichiers : chemins, JSON de phase, paramètres du média
   ========================================================================== */
function md_kind(array $cfg, string $ext): ?string
{
    if (in_array($ext, $cfg['pdf_ext'], true)) return 'pdf';
    if (in_array($ext, $cfg['image_ext'], true)) return 'image';
    if (in_array($ext, $cfg['video_ext'], true)) return 'video';
    return null;
}

/** Chemin réel d'un fichier de <root>/<stream>/medias/, ou erreur [code, message]. */
function md_media_path(array $cfg, string $stream, string $file): array
{
    if (!md_safe_name($stream) || !md_safe_name($file)) return [null, 400, 'Nom de stream ou de fichier invalide.'];
    $root = realpath($cfg['stream_root']);
    if ($root === false) return [null, 503, 'Dossier des streams introuvable.'];
    $dir = realpath("$root/$stream/medias");
    if ($dir === false || !str_starts_with($dir . '/', $root . '/')) return [null, 404, 'Dossier medias introuvable.'];
    $path = "$dir/$file";
    if (!is_file($path)) return [null, 404, 'Le fichier media n existe pas.'];
    $real = realpath($path);
    // le fichier doit être DANS medias/ (un lien symbolique vers l'extérieur est refusé)
    if ($real === false || !str_starts_with($real, $dir . '/') || !str_starts_with($real, $root . '/')) {
        return [null, 403, 'Chemin non autorise.'];
    }
    if (!is_readable($real)) return [null, 403, 'Fichier illisible.'];
    return [$real, 200, ''];
}

/** Chemin UNC / Windows du JSON -> [stream, fichier] dans stream_root, ou null. */
function md_unc_to_stream_file(array $cfg, string $unc): ?array
{
    $p = str_replace('/', '\\', trim($unc));
    foreach ((array)$cfg['unc_roots'] as $base) {
        $b = rtrim(str_replace('/', '\\', (string)$base), '\\') . '\\';
        if (strncasecmp($p, $b, strlen($b)) !== 0) continue;
        $parts = array_values(array_filter(explode('\\', substr($p, strlen($b))), fn($x) => $x !== ''));
        if (count($parts) === 3 && strcasecmp($parts[1], 'medias') === 0) return [$parts[0], $parts[2]];
        return null;
    }
    return null;
}

/** Fichier de phase : premier phase_*.json (ordre de getPhases()), sinon phase_filename. */
function md_phase_file(array $cfg, string $stream, string $phase): ?string
{
    if (!md_safe_name($stream) || !md_safe_name($phase)) return null;
    $dir = rtrim($cfg['stream_root'], '/') . "/$stream/phases/$phase";
    if (!is_dir($dir)) return null;
    foreach (scandir($dir) ?: [] as $f) {
        if (preg_match('/^phase_.*\.json$/i', $f) && is_file("$dir/$f")) return "$dir/$f";
    }
    $legacy = "$dir/" . $cfg['phase_filename'];
    return is_file($legacy) ? $legacy : null;
}

/** Entrée media[] de la phase qui désigne ce fichier (page, focus_top, légende). */
function md_phase_entry(array $cfg, string $stream, ?string $phase, string $file, array &$warn): ?array
{
    if ($phase === null) return null;
    $pf = md_phase_file($cfg, $stream, $phase);
    if ($pf === null) { $warn[] = 'Fichier de phase introuvable.'; return null; }
    $data = md_read_json_file($pf);
    if ($data === null) { $warn[] = 'JSON de phase illisible : ' . basename($pf); return null; }
    foreach (is_array($data['media'] ?? null) ? $data['media'] : [] as $m) {
        if (!is_array($m) || !is_string($m['path'] ?? null)) continue;
        $sf = md_unc_to_stream_file($cfg, $m['path']);
        if ($sf !== null && $sf[0] === $stream && $sf[1] === $file) return $m;
    }
    // Repli : même nom de fichier sans tenir compte de la casse (chemins Windows)
    foreach (is_array($data['media'] ?? null) ? $data['media'] : [] as $m) {
        if (!is_array($m) || !is_string($m['path'] ?? null)) continue;
        $sf = md_unc_to_stream_file($cfg, $m['path']);
        if ($sf !== null && strcasecmp($sf[0], $stream) === 0 && strcasecmp($sf[1], $file) === 0) return $m;
    }
    return null;
}

/** focus_top -> {x, y, w, h} ou null (absent, nul ou incohérent). */
function md_focus(array $cfg, $ft): ?array
{
    if ($cfg['focus_top_format'] === 'off' || !is_array($ft) || count($ft) !== 4) return null;
    $v = array_values($ft);
    foreach ($v as $n) if (!is_int($n) && !is_float($n)) return null;
    if ($v[0] == 0 && $v[1] == 0 && $v[2] == 0 && $v[3] == 0) return null;
    [$x, $y, $a, $b] = array_map('floatval', $v);
    [$w, $h] = $cfg['focus_top_format'] === 'x1y1x2y2' ? [$a - $x, $b - $y] : [$a, $b];
    if ($w <= 0 || $h <= 0 || $x < 0 || $y < 0) return null;
    return ['x' => $x, 'y' => $y, 'w' => $w, 'h' => $h];
}

function md_file_url(string $stream, string $file, string $etag): string
{
    return 'media_api.php?action=file&stream=' . rawurlencode($stream) . '&file=' . rawurlencode($file) . '&v=' . $etag;
}

/** Tout ce que le lecteur doit savoir sur un média. Renvoie [info|null, code, message, warnings]. */
function md_resolve(array $cfg, string $stream, ?string $phase, string $file): array
{
    $warn = [];
    [$real, $code, $msg] = md_media_path($cfg, $stream, $file);
    if ($real === null) return [null, $code, $msg, $warn];
    $ext = strtolower(pathinfo($file, PATHINFO_EXTENSION));
    $kind = md_kind($cfg, $ext);
    if ($kind === null) return [null, 415, 'Format non pris en charge par le lecteur OBS (' . ($ext ?: 'sans extension') . ').', $warn];
    $st = stat($real);
    $etag = substr(sha1($real . '|' . $st['size'] . '|' . $st['mtime']), 0, 16);
    $m = md_phase_entry($cfg, $stream, $phase, $file, $warn);
    $page = is_int($m['page'] ?? null) && $m['page'] >= 1 ? $m['page'] : 1;
    return [[
        'stream' => $stream, 'phase' => $phase, 'file' => $file, 'ext' => $ext, 'kind' => $kind,
        'mime' => MD_MIME[$ext] ?? 'application/octet-stream', 'size' => (int)$st['size'], 'mtime' => (int)$st['mtime'],
        'etag' => $etag, 'url' => md_file_url($stream, $file, $etag),
        'in_phase' => $m !== null,
        'name' => is_string($m['name'] ?? null) ? $m['name'] : null,
        'legend' => is_string($m['legend'] ?? null) ? $m['legend'] : null,
        'page' => $kind === 'pdf' ? $page : 1,
        'focus' => md_focus($cfg, $m['focus_top'] ?? null),
    ], 200, '', $warn];
}

/* ==========================================================================
   Envoi d'un fichier : HTTP Range, HEAD, 304, lecture par blocs (jamais en entier en mémoire)
   ========================================================================== */
function md_serve_file(string $path, string $mime, string $name): void
{
    $size = filesize($path);
    $mtime = filemtime($path);
    $etag = '"' . substr(sha1($path . '|' . $size . '|' . $mtime), 0, 20) . '"';
    $lastMod = gmdate('D, d M Y H:i:s', $mtime) . ' GMT';
    while (ob_get_level() > 0) ob_end_clean();

    header('Content-Type: ' . $mime);
    header('Accept-Ranges: bytes');
    header('ETag: ' . $etag);
    header('Last-Modified: ' . $lastMod);
    header('Cache-Control: no-cache');
    header('X-Content-Type-Options: nosniff');
    header("Content-Security-Policy: default-src 'none'; sandbox");
    header("Content-Disposition: inline; filename*=UTF-8''" . rawurlencode($name));

    $inm = $_SERVER['HTTP_IF_NONE_MATCH'] ?? null;
    $ims = $_SERVER['HTTP_IF_MODIFIED_SINCE'] ?? null;
    if (($inm !== null && trim($inm) === $etag) || ($inm === null && $ims !== null && strtotime($ims) >= $mtime)) {
        http_response_code(304);
        return;
    }

    $start = 0;
    $end = $size - 1;
    $status = 200;
    $range = $_SERVER['HTTP_RANGE'] ?? '';
    $ifRange = $_SERVER['HTTP_IF_RANGE'] ?? null;
    if ($range !== '' && ($ifRange === null || trim($ifRange) === $etag || trim($ifRange) === $lastMod)) {
        // Une seule plage (« bytes=a-b », « bytes=a- », « bytes=-n ») ; plusieurs plages : fichier entier.
        if (preg_match('/^bytes=(\d*)-(\d*)$/', trim($range), $m) && ($m[1] !== '' || $m[2] !== '')) {
            if ($m[1] === '') {
                $n = (int)$m[2];
                $start = max(0, $size - $n);
                if ($n === 0) $start = $size;
            } else {
                $start = (int)$m[1];
                if ($m[2] !== '') $end = min((int)$m[2], $size - 1);
            }
            if ($start > $end || $start >= $size) {
                http_response_code(416);
                header('Content-Range: bytes */' . $size);
                header('Content-Length: 0');
                return;
            }
            $status = 206;
            header("Content-Range: bytes $start-$end/$size");
        } elseif (!str_contains($range, ',')) {
            http_response_code(416);
            header('Content-Range: bytes */' . $size);
            header('Content-Length: 0');
            return;
        }
    }
    http_response_code($status);
    $length = $end - $start + 1;
    header('Content-Length: ' . $length);
    if (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'HEAD') return;

    @set_time_limit(0);
    $fh = fopen($path, 'rb');
    if ($fh === false) return;
    if ($start > 0) fseek($fh, $start);
    $left = $length;
    while ($left > 0 && !feof($fh)) {
        $chunk = fread($fh, (int)min(262144, $left));
        if ($chunk === false || $chunk === '') break;
        echo $chunk;
        $left -= strlen($chunk);
        flush();
        if (connection_aborted()) break;
    }
    fclose($fh);
}

/* ==========================================================================
   Logique d'affichage
   ========================================================================== */
/** Position de lecture (s), bornée à la durée de la vidéo quand le lecteur l'a transmise. */
function md_video_position(array $v): float
{
    $pos = (float)$v['base'] + (!empty($v['playing']) ? max(0.0, md_now() - (float)$v['started_at']) : 0.0);
    $dur = (float)($v['duration'] ?? 0);
    if ($dur > 0) $pos = !empty($v['loop']) ? fmod($pos, $dur) : min($pos, $dur);
    return round($pos, 3);
}

/** Va à une position (s) : bornée entre 0 et la fin ; la lecture continue si elle était en cours. */
function md_video_seek(array &$s, float $pos): void
{
    $dur = (float)$s['video']['duration'];
    $pos = max(0.0, $pos);
    if ($dur > 0) $pos = min($pos, max(0.0, $dur - 0.05));
    $s['video']['base'] = round($pos, 3);
    $s['video']['started_at'] = md_now();
    $s['video']['token']++;
}

function md_video_pause(array &$s): void
{
    if (!empty($s['video']['playing'])) {
        $s['video']['base'] = md_video_position($s['video']);
        $s['video']['playing'] = false;
    }
}

function md_video_play(array &$s): void
{
    if (empty($s['video']['playing'])) {
        $s['video']['started_at'] = md_now();
        $s['video']['playing'] = true;
    }
}

function md_event(array &$s, string $type, string $message): void
{
    $s['last_event'] = ['type' => $type, 'message' => $message, 'at' => date('c')];
}

/** Affiche un média résolu (Run Media). */
function md_show(array &$s, array $info, bool $loop = false): void
{
    $s['shown'] = $info + ['run_at' => date('c')];
    $s['visible'] = true;
    $s['blank'] = false;
    $s['ops'] = [];
    $s['ops_seq']++;
    $s['run_seq']++;
    $s['video'] = ['playing' => $info['kind'] === 'video', 'base' => 0.0, 'started_at' => md_now(),
                   'token' => (int)$s['video']['token'] + 1, 'resume_after_blank' => false,
                   'duration' => 0.0, 'loop' => $loop];
}

function md_hide(array &$s, string $type, string $why): bool
{
    if (!$s['visible'] && $s['shown'] === null) return false;
    $s['visible'] = false;
    $s['blank'] = false;
    md_video_pause($s);
    $s['video']['base'] = 0.0;
    $s['video']['token']++;
    md_event($s, $type, $why);
    return true;
}

/**
 * Confronte l'affichage à la sélection de l'API : un média d'un autre stream ou
 * d'une autre phase est masqué (et le reste : il faudra un nouveau Run Media).
 * Renvoie la raison du masquage, ou null.
 */
function md_check(array $cfg, array $s, ?array $sel): ?string
{
    if (!$s['visible'] || $s['shown'] === null) return null;
    $sh = $s['shown'];
    [$real] = md_media_path($cfg, (string)$sh['stream'], (string)$sh['file']);
    if ($real === null) return 'fichier supprimé ou inaccessible';
    if ($sel === null || !$sel['ok']) return null;           // API momentanément injoignable : on ne coupe pas l'antenne
    if ($sel['stream'] !== $sh['stream']) return 'stream changé';
    if ($sel['phase'] !== $sh['phase']) return 'phase changée';
    if ($sel['file'] !== null && $sel['file'] !== $sh['file']) {
        if ($cfg['on_selection_change'] === 'hide') return 'média changé';
        if ($cfg['on_selection_change'] === 'follow') return 'follow';
    }
    return null;
}

function md_public(array $cfg, array $s, ?array $sel, array $warn): array
{
    $sh = $s['shown'];
    $show = $s['visible'] && !$s['blank'] && $sh !== null;
    $selInfo = null;
    if ($sel !== null) {
        $selInfo = ['ok' => $sel['ok'], 'stream' => $sel['stream'], 'phase' => $sel['phase'], 'file' => $sel['file'],
                    'errors' => $sel['errors'], 'changed' => $sh !== null && $sel['file'] !== $sh['file']];
        if ($sel['ok'] && $sel['stream'] !== null && $sel['file'] !== null) {
            [$i] = md_resolve($cfg, $sel['stream'], $sel['phase'], $sel['file']);
            if ($i !== null) $selInfo += ['kind' => $i['kind'], 'url' => $i['url'], 'etag' => $i['etag'], 'page' => $i['page'], 'size' => $i['size']];
        }
    }
    return [
        'ok' => true, 'api' => 'juststream-media', 'version' => MD_VERSION, 'time' => date('c'),
        'revision' => $s['revision'], 'run_seq' => $s['run_seq'],
        'show' => $show, 'visible' => $s['visible'], 'blank' => $s['blank'],
        'shown' => $sh, 'ops' => $s['ops'], 'ops_seq' => $s['ops_seq'],
        'video' => ['playing' => (bool)$s['video']['playing'], 'position' => md_video_position($s['video']),
                    'token' => (int)$s['video']['token'], 'duration' => (float)$s['video']['duration']],
        'selection' => $selInfo,
        'last_event' => $s['last_event'],
        'display' => [
            'poll_ms' => max(100, min(5000, (int)$cfg['poll_ms'])), 'fade_ms' => max(0, min(3000, (int)$cfg['fade_ms'])),
            'letterbox' => preg_match('/^(transparent|#[0-9a-fA-F]{3,8})$/', (string)$cfg['letterbox']) ? $cfg['letterbox'] : '#000000',
            'zoom_step' => max(1.01, (float)$cfg['zoom_step']), 'zoom_max' => max(1.0, (float)$cfg['zoom_max']),
            'pan_step' => max(0.01, min(1.0, (float)$cfg['pan_step'])),
            'video_end' => in_array($cfg['video_end'], ['hold', 'hide', 'loop'], true) ? $cfg['video_end'] : 'hold',
        ],
        'warnings' => $warn,
    ];
}

/* ==========================================================================
   Actions
   ========================================================================== */
function md_get_state(array $cfg): void
{
    $warn = [];
    $s = md_state_read($cfg);
    $sel = md_selection($cfg);
    if (!$sel['ok']) $warn = array_merge($warn, $sel['errors']);
    $why = md_check($cfg, $s, $sel);
    if ($why !== null) {
        // Correction sous verrou (revérifiée : un autre appel a pu la faire entre-temps)
        try {
            $s = md_state_update($cfg, function (array &$st) use ($cfg, $sel) {
                $w = md_check($cfg, $st, $sel);
                if ($w === null) return false;
                if ($w === 'follow') {
                    [$info, , $msg] = md_resolve($cfg, $sel['stream'], $sel['phase'], $sel['file']);
                    if ($info !== null && (!$cfg['require_in_phase'] || $info['in_phase'])) { md_show($st, $info, $cfg['video_end'] === 'loop'); return true; }
                    return md_hide($st, 'auto', 'nouveau média non affichable : ' . ($msg ?: 'hors phase'));
                }
                return md_hide($st, 'auto', 'masqué automatiquement : ' . $w);
            }, 'auto');
        } catch (RuntimeException $e) {
            $warn[] = $e->getMessage();
            $s['visible'] = false;      // au pire : ne rien montrer
        }
    }
    $pub = md_public($cfg, $s, $sel, $warn);

    if (md_param('format') === 'text') {
        $field = (string)md_param('field');
        $sh = $s['shown'];
        $values = [
            'visible' => $s['visible'] ? '1' : '0', 'blank' => $s['blank'] ? '1' : '0', 'shown' => $pub['show'] ? '1' : '0',
            'file' => (string)($sh['file'] ?? ''), 'kind' => (string)($sh['kind'] ?? ''), 'name' => (string)($sh['name'] ?? ''),
            'legend' => (string)($sh['legend'] ?? ''), 'stream' => (string)($sh['stream'] ?? ''), 'phase' => (string)($sh['phase'] ?? ''),
            'playing' => $s['video']['playing'] ? '1' : '0',
            'position' => (string)(int)floor(md_video_position($s['video'])),
            'duration' => (string)(int)round((float)$s['video']['duration']),
            'remaining' => (float)$s['video']['duration'] > 0
                ? (string)(int)ceil(max(0.0, (float)$s['video']['duration'] - md_video_position($s['video']))) : '',
            'selection' => (string)($sel['file'] ?? ''), 'selection_changed' => !empty($pub['selection']['changed']) ? '1' : '0',
            'event' => (string)($s['last_event']['message'] ?? ''),
        ];
        if (!array_key_exists($field, $values)) { md_text('Champ inconnu.', 400); return; }
        md_text($values[$field]);
        return;
    }
    md_send($pub);
}

function md_command(array $cfg, string $action): void
{
    $result = ['code' => 200, 'message' => 'ok'];
    $s = md_state_update($cfg, function (array &$s) use ($cfg, $action, &$result) {
        switch ($action) {
            case 'media_run':
                $sel = md_selection($cfg, true);
                if (!$sel['ok'] || $sel['stream'] === null) {
                    $result = ['code' => 503, 'message' => 'Sélection indisponible : ' . implode(' ; ', $sel['errors'])];
                    return false;              // l'antenne n'est pas modifiée
                }
                if ($sel['file'] === null) {
                    $result = ['code' => 404, 'message' => 'Aucun media disponible.'];
                    return md_hide($s, 'run', $result['message']);
                }
                [$info, $code, $msg] = md_resolve($cfg, $sel['stream'], $sel['phase'], $sel['file']);
                if ($info === null) {
                    $result = ['code' => $code, 'message' => $msg];
                    md_hide($s, 'run', $sel['file'] . ' : ' . $msg);
                    $s['shown'] = null;
                    return true;
                }
                if ($cfg['require_in_phase'] && !$info['in_phase']) {
                    $result = ['code' => 409, 'message' => 'Ce média n\'est pas déclaré dans la phase courante.'];
                    md_hide($s, 'run', $sel['file'] . ' : hors phase');
                    $s['shown'] = null;
                    return true;
                }
                md_show($s, $info, $cfg['video_end'] === 'loop');
                md_event($s, 'run', 'affiché : ' . $info['file']);
                $result['message'] = $info['file'];
                return true;

            case 'media_kill':
                $changed = md_hide($s, 'kill', 'arrêté') || $s['shown'] !== null;
                $s['shown'] = null;
                return $changed;

            case 'media_blank':
            case 'media_blank_on':
            case 'media_blank_off':
                $want = $action === 'media_blank' ? !$s['blank'] : $action === 'media_blank_on';
                if ($want === $s['blank']) return false;
                $s['blank'] = $want;
                if ($cfg['blank_pauses_video'] && ($s['shown']['kind'] ?? '') === 'video') {
                    if ($want) {
                        $s['video']['resume_after_blank'] = (bool)$s['video']['playing'];
                        md_video_pause($s);
                    } elseif (!empty($s['video']['resume_after_blank'])) {
                        md_video_play($s);
                        $s['video']['resume_after_blank'] = false;
                    }
                }
                return true;

            case 'media_report_duration':
                // envoyé une fois par le lecteur OBS quand la vidéo est chargée
                $d = md_param('duration');
                $run = md_param('run');
                if (($s['shown']['kind'] ?? '') !== 'video' || $run === null || (int)$run !== (int)$s['run_seq']
                    || $d === null || !is_numeric($d) || (float)$d <= 0 || (float)$d > 86400) {
                    $result = ['code' => 409, 'message' => 'Durée ignorée.'];
                    return false;
                }
                if (abs((float)$s['video']['duration'] - (float)$d) < 0.01) return false;
                $pos = md_video_position(['duration' => 0.0] + $s['video']);
                $s['video']['duration'] = round((float)$d, 3);
                if ($pos > (float)$d && empty($s['video']['loop'])) {     // la vidéo est déjà finie
                    $s['video']['base'] = (float)$d;
                    $s['video']['started_at'] = md_now();
                }
                $result['message'] = (string)$s['video']['duration'];
                return true;

            case 'media_forward':
            case 'media_backward':
            case 'media_seek':
            case 'media_play':
            case 'media_pause':
            case 'media_play_pause':
            case 'media_restart':
            case 'media_stop':
                if (($s['shown']['kind'] ?? '') !== 'video') {
                    $result = ['code' => 409, 'message' => 'Aucune vidéo affichée.'];
                    return false;
                }
                if ($action === 'media_forward' || $action === 'media_backward') {
                    $sec = md_param('seconds');
                    $step = $sec !== null && is_numeric($sec) && (float)$sec > 0 && (float)$sec <= 3600 ? (float)$sec : (float)$cfg['seek_step'];
                    md_video_seek($s, md_video_position($s['video']) + ($action === 'media_forward' ? $step : -$step));
                    $result['message'] = (string)$s['video']['base'];
                    return true;
                }
                if ($action === 'media_seek') {
                    $p = md_param('position');
                    if ($p === null || !is_numeric($p)) {
                        $result = ['code' => 400, 'message' => 'Paramètre position (secondes) manquant.'];
                        return false;
                    }
                    md_video_seek($s, (float)$p);
                    $result['message'] = (string)$s['video']['base'];
                    return true;
                }
                if ($action === 'media_restart' || $action === 'media_stop') {
                    $s['video']['base'] = 0.0;
                    $s['video']['started_at'] = md_now();
                    $s['video']['playing'] = $action === 'media_restart';
                    $s['video']['token']++;
                } elseif ($action === 'media_play' || ($action === 'media_play_pause' && !$s['video']['playing'])) {
                    md_video_play($s);
                } else {
                    md_video_pause($s);
                }
                $s['video']['resume_after_blank'] = false;
                return true;

            default:   // pages, zoom, déplacements : journal rejoué par le lecteur
                if ($s['shown'] === null) {
                    $result = ['code' => 409, 'message' => 'Aucun média affiché.'];
                    return false;
                }
                if (in_array($action, ['media_page_next', 'media_page_previous'], true) && $s['shown']['kind'] !== 'pdf') {
                    $result = ['code' => 409, 'message' => 'Le média affiché n\'est pas un PDF.'];
                    return false;
                }
                $s['ops'][] = MD_OPS[$action];
                if (count($s['ops']) > MD_MAX_OPS) $s['ops'] = array_slice($s['ops'], -MD_MAX_OPS);
                $s['ops_seq']++;
                return true;
        }
    }, 'api:' . $action);

    $ok = $result['code'] < 400;
    if (md_param('format') === 'text') { md_text((string)$result['message'], $result['code']); return; }
    md_send(['ok' => $ok, 'api' => 'juststream-media', 'action' => $action, 'message' => $result['message'],
             'show' => $s['visible'] && !$s['blank'] && $s['shown'] !== null, 'visible' => $s['visible'], 'blank' => $s['blank'],
             'file' => $s['shown']['file'] ?? null, 'kind' => $s['shown']['kind'] ?? null, 'revision' => $s['revision']],
            $result['code']);
}

function md_diagnostic(array $cfg): void
{
    $checks = [];
    $root = realpath($cfg['stream_root']);
    $checks['stream_root'] = ['ok' => $root !== false && is_readable((string)$root), 'value' => $cfg['stream_root']];
    $dir = $cfg['state_dir'];
    $checks['state_dir'] = ['ok' => (is_dir($dir) || @mkdir($dir, 0775, true)) && is_writable($dir), 'value' => $dir];
    $checks['http_client'] = ['ok' => function_exists('curl_init') || filter_var(ini_get('allow_url_fopen'), FILTER_VALIDATE_BOOLEAN),
                              'value' => function_exists('curl_init') ? 'curl' : 'allow_url_fopen'];
    $sel = md_fetch_selection($cfg);
    $checks['api'] = ['ok' => $sel['ok'], 'value' => $cfg['api_url'], 'stream' => $sel['stream'], 'phase' => $sel['phase'],
                      'media' => $sel['file'], 'errors' => $sel['errors']];
    if ($sel['ok'] && $sel['file'] !== null) {
        [$info, $code, $msg, $w] = md_resolve($cfg, $sel['stream'], $sel['phase'], $sel['file']);
        $checks['media_courant'] = ['ok' => $info !== null, 'code' => $code, 'message' => $msg, 'info' => $info, 'warnings' => $w];
    }
    $checks['pdfjs'] = ['ok' => is_file(__DIR__ . '/vendor/pdfjs/pdf.min.js') && is_file(__DIR__ . '/vendor/pdfjs/pdf.worker.min.js')];
    $all = !in_array(false, array_column($checks, 'ok'), true);
    md_send(['ok' => $all, 'api' => 'juststream-media', 'action' => 'diagnostic', 'php' => PHP_VERSION, 'checks' => $checks]);
}

/* ==========================================================================
   Point d'entrée
   ========================================================================== */
$action = (string)(md_param('action') ?? 'media_get_state');
if ($action === '') $action = 'media_get_state';
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';

try {
    if (!md_client_allowed($CFG)) { md_fail('Adresse non autorisée (voir allowed_networks en tête de media_api.php).', 403, $action); return; }

    if ($action === 'file') {
        if ($method !== 'GET' && $method !== 'HEAD') { header('Allow: GET, HEAD'); md_fail('Méthode non autorisée.', 405, $action); return; }
        $stream = md_param('stream');
        $file = md_param('file');
        $unc = md_param('unc');
        if ($unc !== null) {
            $sf = md_unc_to_stream_file($CFG, $unc);
            if ($sf === null) { md_fail('Chemin non autorise.', 403, $action); return; }
            [$stream, $file] = $sf;
        }
        [$real, $code, $msg] = md_media_path($CFG, (string)$stream, (string)$file);
        if ($real === null) { md_fail($msg, $code, $action); return; }
        $ext = strtolower(pathinfo((string)$file, PATHINFO_EXTENSION));
        if (md_kind($CFG, $ext) === null) { md_fail('Format non pris en charge par le lecteur OBS.', 415, $action); return; }
        md_serve_file($real, MD_MIME[$ext], (string)$file);
        return;
    }
    if ($action === 'media_get_state') {
        if ($method !== 'GET' && $method !== 'HEAD' && $method !== 'POST') { header('Allow: GET, POST'); md_fail('Méthode non autorisée.', 405, $action); return; }
        md_get_state($CFG);
        return;
    }
    if ($action === 'diagnostic') {
        md_diagnostic($CFG);
        return;
    }
    if (!in_array($action, MD_WRITE_ACTIONS, true)) { md_fail('Action inconnue.', 400, $action); return; }
    if ($method !== 'POST' && !($method === 'GET' && !empty($CFG['allow_get_actions']))) {
        header('Allow: POST');
        md_fail('Utilisez POST pour cette action.', 405, $action);
        return;
    }
    if (md_cross_site()) { md_fail('Requête envoyée depuis un autre site : refusée.', 403, $action); return; }
    $token = (string)$CFG['api_token'];
    if ($token !== '') {
        $given = $_SERVER['HTTP_X_MEDIA_TOKEN'] ?? (md_param('token') ?? '');
        if (!is_string($given) || !hash_equals($token, $given)) { md_fail('Jeton absent ou incorrect.', 401, $action); return; }
    }
    md_command($CFG, $action);
} catch (RuntimeException $e) {
    md_fail($e->getMessage(), 500, $action);
} catch (Throwable $e) {
    error_log('juststream media : ' . $e);
    md_fail('Erreur interne du module media.', 500, $action);
}
