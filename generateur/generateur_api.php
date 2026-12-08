<?php
/**
 * JustStream — Générateur (version site web) : API (un seul fichier).
 *
 *   GET  ?action=info                         configuration, état du dossier des streams
 *   GET  ?action=streams                      liste des streams (comme getStreams)
 *   GET  ?action=load&stream=stream1          phases, médias et textes d'un stream
 *   GET  ?action=media&stream=stream1&file=x.pdf   fichier média (aperçu)
 *   GET  ?action=media&upload=<id>            fichier envoyé mais pas encore exporté
 *   POST ?action=upload&id=<id>&offset=N&size=T&name=x.pdf   envoi d'un média par morceaux
 *   POST ?action=export   (corps JSON)        analyse (dry_run) ou export du stream
 *
 * Garanties :
 *  - state.json, state_media.json, state_view.json et command.txt ne sont JAMAIS
 *    écrits, déplacés ni supprimés ;
 *  - tout fichier remplacé ou retiré est d'abord copié dans <stream>/_backups/<date>/ ;
 *  - écriture atomique (fichier temporaire puis renommage) ;
 *  - rien n'est écrit à la racine du dossier des streams, à part le dossier du stream ;
 *  - le dossier des streams n'est jamais créé (un partage absent ne devient pas un
 *    dossier local vide) ;
 *  - votre api.php, functions.php et config.php ne sont ni inclus ni modifiés ;
 *  - aucune action de navigation de l'API n'est appelée.
 */

declare(strict_types=1);

/* ==========================================================================
   CONFIGURATION — à vérifier lors de l'installation
   ========================================================================== */
$CFG = [
    // Dossier racine des streams (même valeur que STREAM_ROOT de votre config.php).
    // La variable d'environnement JUSTSTREAM_GENERATEUR_ROOT est prioritaire (tests).
    'stream_root' => getenv('JUSTSTREAM_GENERATEUR_ROOT') ?: '/home/juststream/Stream',

    // Chemin UNC écrit dans le champ "path" des médias : \\<host>\<share>\<stream>\medias\<fichier>
    'host' => '10.1.1.94',
    'share_name' => 'Stream',

    // Dossier des textes du prompteur dans chaque stream (convention du générateur).
    'prompteur_dirname' => 'prompteur',

    // Sauvegardes : <stream>/_backups/<date_heure>/ ; nombre conservé.
    'backup_dirname' => '_backups',
    'backup_keep' => 30,

    // Médias envoyés depuis le navigateur, en attente d'export (à côté de ce fichier).
    'upload_dir' => __DIR__ . '/data/uploads',
    'upload_max_bytes' => 4 * 1024 * 1024 * 1024,   // 4 Go par fichier
    'upload_keep_days' => 7,

    // Sécurité : réseaux autorisés et jeton facultatif (en-tête X-Generateur-Token).
    'allowed_networks' => ['127.0.0.1/32', '::1/128', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'],
    'api_token' => '',

    // Taille maximale du corps d'un export (phases + textes).
    'max_export_bytes' => 16 * 1024 * 1024,
];
// @@OVERRIDES@@

const GE_VERSION = '1.0.0';
const GE_NAME = '/^[A-Za-z0-9_-]{1,64}$/';
const GE_FILE = '/^[A-Za-z0-9][A-Za-z0-9 ._()-]{0,119}$/';
const GE_PROTECTED = ['state.json', 'state_media.json', 'state_view.json', 'command.txt'];
const GE_MEDIA_EXT = ['mp4', 'avi', 'mov', 'mkv', 'wmv', 'flv', 'webm',
    'jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp',
    'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt'];
const GE_MIME = ['mp4' => 'video/mp4', 'webm' => 'video/webm', 'mov' => 'video/quicktime',
    'mkv' => 'video/x-matroska', 'avi' => 'video/x-msvideo', 'wmv' => 'video/x-ms-wmv', 'flv' => 'video/x-flv',
    'jpg' => 'image/jpeg', 'jpeg' => 'image/jpeg', 'png' => 'image/png', 'gif' => 'image/gif',
    'bmp' => 'image/bmp', 'webp' => 'image/webp', 'pdf' => 'application/pdf',
    'txt' => 'text/plain; charset=utf-8'];

class GeUserError extends RuntimeException {}

/* ==========================================================================
   OUTILS
   ========================================================================== */
function ge_send(array $data, int $status = 200): void
{
    if (!headers_sent()) {
        http_response_code($status);
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store');
        header('X-Content-Type-Options: nosniff');
    }
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_INVALID_UTF8_SUBSTITUTE);
}

function ge_fail(string $error, int $status): void
{
    ge_send(['ok' => false, 'error' => $error], $status);
}

function ge_is_name($v): bool
{
    return is_string($v) && preg_match(GE_NAME, $v) === 1;
}

function ge_is_protected(string $name): bool
{
    return in_array(strtolower(basename($name)), GE_PROTECTED, true);
}

function ge_guard(string $path): void
{
    if (ge_is_protected($path)) {
        throw new GeUserError('Opération refusée : ' . basename($path) . ' est un fichier d\'état utilisé par la régie.');
    }
}

function ge_ext(string $name): string
{
    $p = strrpos($name, '.');
    return $p === false ? '' : strtolower(substr($name, $p + 1));
}

function ge_entries(string $dir): array
{
    $list = @scandir($dir);
    return $list === false ? [] : array_values(array_filter($list, fn($e) => $e !== '.' && $e !== '..'));
}

/** Vrai si $path existe et se trouve réellement sous $rootReal (liens résolus). */
function ge_inside(string $path, string $rootReal): bool
{
    $real = realpath($path);
    return $real !== false
        && ($real === $rootReal || strncmp($real, $rootReal . DIRECTORY_SEPARATOR, strlen($rootReal) + 1) === 0);
}

function ge_root(array $cfg): string
{
    $root = realpath((string)$cfg['stream_root']);
    if ($root === false || !is_dir($root)) {
        throw new GeUserError('Le dossier des streams « ' . $cfg['stream_root'] . ' » est inaccessible.');
    }
    return $root;
}

function ge_stream_dir(array $cfg, string $stream, bool $mustExist = true): string
{
    if (!ge_is_name($stream) || $stream[0] === '_' || ge_is_protected($stream)) {
        throw new GeUserError('Nom de stream invalide (lettres, chiffres, « _ » et « - »).');
    }
    $root = ge_root($cfg);
    $dir = $root . '/' . $stream;
    if (is_link($dir)) throw new GeUserError('Le dossier du stream est un lien : refusé.');
    if ($mustExist && !is_dir($dir)) throw new GeUserError("Stream « $stream » introuvable.");
    if (is_dir($dir) && !ge_inside($dir, $root)) throw new GeUserError('Dossier hors racine.');
    return $dir;
}

/** Décode un texte (UTF-8 avec ou sans BOM, UTF-16 avec BOM, sinon Windows-1252). */
function ge_decode_text(string $raw): string
{
    if (strncmp($raw, "\xEF\xBB\xBF", 3) === 0) {
        $raw = substr($raw, 3);
    } elseif (strncmp($raw, "\xFF\xFE", 2) === 0) {
        return mb_convert_encoding(substr($raw, 2), 'UTF-8', 'UTF-16LE');
    } elseif (strncmp($raw, "\xFE\xFF", 2) === 0) {
        return mb_convert_encoding(substr($raw, 2), 'UTF-8', 'UTF-16BE');
    }
    if (!mb_check_encoding($raw, 'UTF-8')) {
        $raw = mb_convert_encoding($raw, 'UTF-8', 'Windows-1252');
    }
    return $raw;
}

function ge_natcmp(string $a, string $b): int
{
    return strnatcasecmp($a, $b);
}

/** Fichiers de phase d'un dossier, dans l'ordre de scandir(). */
function ge_phase_files(string $pdir): array
{
    if (!is_dir($pdir)) return [];
    $out = [];
    foreach (ge_entries($pdir) as $f) {
        if ((preg_match('/^phase_.*\.json$/i', $f) || strtolower($f) === 'phase.json') && is_file("$pdir/$f")) {
            $out[] = $f;
        }
    }
    return $out;
}

/* ------------------------------------------------------------------ sécurité */
function ge_ip_in(string $ip, string $cidr): bool
{
    [$net, $bits] = array_pad(explode('/', $cidr, 2), 2, null);
    $a = @inet_pton($ip);
    $b = @inet_pton((string)$net);
    if ($a === false || $b === false || strlen($a) !== strlen($b)) {
        if ($a !== false && $b !== false && strlen($a) === 16 && strlen($b) === 4
            && substr($a, 0, 12) === "\0\0\0\0\0\0\0\0\0\0\xff\xff") {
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

function ge_client_allowed(array $cfg): bool
{
    if (!isset($_SERVER['REMOTE_ADDR']) && PHP_SAPI === 'cli') return true;
    $ip = (string)($_SERVER['REMOTE_ADDR'] ?? '');
    foreach ((array)$cfg['allowed_networks'] as $n) {
        if (ge_ip_in($ip, (string)$n)) return true;
    }
    return false;
}

/** Refuse les requêtes envoyées par une page d'un autre site (CSRF). */
function ge_cross_site(): bool
{
    $site = $_SERVER['HTTP_SEC_FETCH_SITE'] ?? '';
    if ($site !== '' && $site !== 'same-origin' && $site !== 'none') return true;
    $origin = $_SERVER['HTTP_ORIGIN'] ?? '';
    if ($origin === '' ) return false;
    if ($origin === 'null') return true;
    $host = $_SERVER['HTTP_HOST'] ?? '';
    $port = parse_url($origin, PHP_URL_PORT);
    return parse_url($origin, PHP_URL_HOST) . ($port ? ':' . $port : '') !== $host;
}

function ge_param(string $name): ?string
{
    $v = $_GET[$name] ?? null;
    return is_string($v) ? $v : null;
}

function ge_unc(array $cfg, string $stream, string $file): string
{
    $h = trim((string)$cfg['host'], "\\/ ");
    $s = trim((string)$cfg['share_name'], "\\/ ");
    return '\\\\' . $h . '\\' . $s . '\\' . $stream . '\\medias\\' . $file;
}

/* ==========================================================================
   LECTURE
   ========================================================================== */
function ge_info(array $cfg): array
{
    $root = realpath((string)$cfg['stream_root']);
    $ok = $root !== false && is_dir($root);
    return [
        'ok' => true,
        'api' => 'juststream-generateur',
        'version' => GE_VERSION,
        'stream_root' => (string)$cfg['stream_root'],
        'root_ok' => $ok,
        'root_writable' => $ok && is_writable($root),
        'host' => (string)$cfg['host'],
        'share_name' => (string)$cfg['share_name'],
        'prompteur_dirname' => (string)$cfg['prompteur_dirname'],
        'upload_max_bytes' => (int)$cfg['upload_max_bytes'],
        'protected_files' => GE_PROTECTED,
        'media_extensions' => GE_MEDIA_EXT,
    ];
}

function ge_streams(array $cfg): array
{
    $root = ge_root($cfg);
    $out = [];
    foreach (ge_entries($root) as $e) {
        $d = "$root/$e";
        if (!is_dir($d) || $e[0] === '.') continue;
        $phases = 0;
        foreach (ge_entries("$d/phases") as $p) {
            if (is_dir("$d/phases/$p") && $p[0] !== '.'
                && preg_grep('/^phase_.*\.json$/i', ge_entries("$d/phases/$p"))) $phases++;
        }
        $out[] = [
            'name' => $e,
            'phases' => $phases,
            'editable' => ge_is_name($e) && $e[0] !== '_',
            'modified' => date('c', (int)@filemtime($d)),
        ];
    }
    usort($out, fn($a, $b) => ge_natcmp($a['name'], $b['name']));
    return $out;
}

/** Lecture d'un stream, en reproduisant la détection de getPhases(). */
function ge_load(array $cfg, string $stream): array
{
    $dir = ge_stream_dir($cfg, $stream);
    $root = ge_root($cfg);
    $notes = [];
    $found = [];
    $pdir = "$dir/phases";
    foreach (ge_entries($pdir) as $entry) {
        $d = "$pdir/$entry";
        if (!is_dir($d) || $entry[0] === '.') continue;
        $files = ge_entries($d);
        $json = null;
        foreach ($files as $f) {
            if (preg_match('/^phase_.*\.json$/i', $f)) { $json = $f; break; }
        }
        if ($json === null && in_array('phase.json', $files, true)) {
            $json = 'phase.json';
            $notes[] = ['warning', $entry, 'seul phase.json est présent : getPhases() ne détecte pas cette phase. Elle sera réexportée en phase_N.json.'];
        }
        if ($json === null) continue;
        $others = array_filter($files, fn($f) => preg_match('/^phase_.*\.json$/i', $f) && $f !== $json);
        if ($others) $notes[] = ['warning', $entry, "plusieurs fichiers de phase ; $json est utilisé (comme getPhases)."];
        $path = "$d/$json";
        if (!ge_inside($path, $root) || filesize($path) > 8 * 1024 * 1024) {
            $notes[] = ['warning', $entry, 'phase ignorée : fichier inaccessible ou trop volumineux.'];
            continue;
        }
        $text = (string)file_get_contents($path);
        if (!mb_check_encoding($text, 'UTF-8')) {
            $notes[] = ['warning', $entry, "phase ignorée : $json n'est pas encodé en UTF-8."];
            continue;
        }
        $found[] = ['dir' => $entry, 'file' => $json, 'text' => $text];
    }
    usort($found, fn($a, $b) => ge_natcmp($a['dir'], $b['dir']));
    foreach ($found as $i => $f) {
        $exp = sprintf('p%02d', $i + 1);
        if ($f['dir'] !== $exp) $notes[] = ['info', $f['dir'], "sera renumérotée « $exp »."];
    }

    $medias = [];
    foreach (ge_entries("$dir/medias") as $m) {
        $p = "$dir/medias/$m";
        if (is_file($p) && strncmp($m, '.jsg_', 5) !== 0) {
            $medias[] = ['file' => $m, 'size' => (int)filesize($p)];
        }
    }

    $prompteurs = [];
    $tdir = $dir . '/' . $cfg['prompteur_dirname'];
    foreach (ge_entries($tdir) as $t) {
        $p = "$tdir/$t";
        if (ge_ext($t) === 'txt' && is_file($p) && ge_inside($p, $root) && filesize($p) <= 1048576) {
            $prompteurs[$t] = ge_decode_text((string)file_get_contents($p));
        }
    }
    // Textes référencés mais rangés ailleurs (dossier de phase, racine du stream).
    foreach ($found as $f) {
        $d = json_decode(preg_replace('/^\xEF\xBB\xBF/', '', $f['text']), true);
        foreach ((is_array($d) && is_array($d['scenes'] ?? null)) ? $d['scenes'] : [] as $s) {
            $n = is_array($s) ? ($s['prompteur'] ?? '') : '';
            if (!is_string($n) || $n === '' || isset($prompteurs[$n]) || strpbrk($n, "/\\") !== false) continue;
            foreach (["$pdir/{$f['dir']}/$n", "$dir/$n"] as $cand) {
                if (is_file($cand) && ge_inside($cand, $root) && filesize($cand) <= 1048576) {
                    $prompteurs[$n] = ge_decode_text((string)file_get_contents($cand));
                    break;
                }
            }
        }
    }
    ksort($prompteurs, SORT_NATURAL | SORT_FLAG_CASE);
    return ['ok' => true, 'stream' => $stream, 'phases' => $found, 'medias' => $medias,
        'prompteurs' => $prompteurs, 'notes' => $notes];
}

function ge_serve_file(string $path, string $name): void
{
    $ext = ge_ext($name);
    $type = GE_MIME[$ext] ?? 'application/octet-stream';
    $size = (int)filesize($path);
    header('Content-Type: ' . $type);
    header('X-Content-Type-Options: nosniff');
    header("Content-Security-Policy: sandbox; default-src 'none'; img-src 'self'; media-src 'self'; style-src 'unsafe-inline'");
    header('Cache-Control: private, max-age=60');
    header('Accept-Ranges: bytes');
    $disp = isset(GE_MIME[$ext]) ? 'inline' : 'attachment';
    header("Content-Disposition: $disp; filename=\"" . str_replace('"', '', $name) . '"');
    $start = 0;
    $end = $size - 1;
    if (isset($_SERVER['HTTP_RANGE']) && preg_match('/^bytes=(\d*)-(\d*)$/', (string)$_SERVER['HTTP_RANGE'], $m) && $size > 0) {
        if ($m[1] === '') { $start = max(0, $size - (int)$m[2]); }
        else { $start = (int)$m[1]; if ($m[2] !== '') $end = min($end, (int)$m[2]); }
        if ($start > $end) { http_response_code(416); header("Content-Range: bytes */$size"); return; }
        http_response_code(206);
        header("Content-Range: bytes $start-$end/$size");
    }
    header('Content-Length: ' . ($end - $start + 1));
    if (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'HEAD') return;
    $fh = fopen($path, 'rb');
    fseek($fh, $start);
    $left = $end - $start + 1;
    while ($left > 0 && !feof($fh)) {
        $chunk = fread($fh, (int)min(1048576, $left));
        if ($chunk === false) break;
        echo $chunk;
        $left -= strlen($chunk);
    }
    fclose($fh);
}

/* ==========================================================================
   ENVOI DES MÉDIAS (par morceaux, pour dépasser upload_max_filesize)
   ========================================================================== */
function ge_upload_paths(array $cfg, string $id): array
{
    if (!preg_match('/^[a-f0-9]{32}$/', $id)) throw new GeUserError('Identifiant d\'envoi invalide.');
    $dir = (string)$cfg['upload_dir'];
    return ["$dir/$id.part", "$dir/$id.bin", "$dir/$id.json"];
}

function ge_upload_info(array $cfg, string $id): ?array
{
    [, $bin, $meta] = ge_upload_paths($cfg, $id);
    if (!is_file($bin) || !is_file($meta)) return null;
    $m = json_decode((string)file_get_contents($meta), true);
    return is_array($m) ? $m + ['path' => $bin] : null;
}

function ge_upload_cleanup(array $cfg): void
{
    $dir = (string)$cfg['upload_dir'];
    $limit = time() - 86400 * max(1, (int)$cfg['upload_keep_days']);
    foreach (ge_entries($dir) as $f) {
        if (preg_match('/^[a-f0-9]{32}\.(part|bin|json)$/', $f) && @filemtime("$dir/$f") < $limit) @unlink("$dir/$f");
    }
}

function ge_upload(array $cfg): array
{
    $id = (string)ge_param('id');
    [$part, $bin, $meta] = ge_upload_paths($cfg, $id);
    $name = (string)ge_param('name');
    if (!preg_match(GE_FILE, $name) || ge_is_protected($name)) throw new GeUserError('Nom de fichier refusé.');
    if (!in_array(ge_ext($name), GE_MEDIA_EXT, true)) {
        throw new GeUserError('Format « .' . ge_ext($name) . ' » refusé par l\'API (formats : ' . implode(', ', GE_MEDIA_EXT) . ').');
    }
    $offset = (int)ge_param('offset');
    $size = (int)ge_param('size');
    if ($size < 0 || $size > (int)$cfg['upload_max_bytes']) throw new GeUserError('Fichier trop volumineux.');
    $dir = (string)$cfg['upload_dir'];
    if (!is_dir($dir) && !@mkdir($dir, 0775, true)) {
        throw new RuntimeException("Impossible de créer $dir : vérifiez les droits (chown www-data).");
    }
    if ($offset === 0) {
        ge_upload_cleanup($cfg);
        @unlink($part);
        @unlink($bin);
        @unlink($meta);
    }
    $current = is_file($part) ? (int)filesize($part) : 0;
    if ($current !== $offset) {
        return ['ok' => false, 'error' => 'Position inattendue.', 'received' => $current, 'status' => 409];
    }
    $in = fopen('php://input', 'rb');
    $out = fopen($part, 'ab');
    if (!$in || !$out) throw new RuntimeException('Écriture impossible dans le dossier des envois.');
    $written = 0;
    while (!feof($in)) {
        $buf = fread($in, 1048576);
        if ($buf === false || $buf === '') break;
        $written += strlen($buf);
        if ($offset + $written > $size) { fclose($out); @unlink($part); throw new GeUserError('Données en trop.'); }
        fwrite($out, $buf);
    }
    fclose($out);
    fclose($in);
    clearstatcache();
    $received = (int)filesize($part);
    $done = $received === $size;
    if ($done) {
        rename($part, $bin);
        file_put_contents($meta, json_encode(['name' => $name, 'size' => $size, 'sha1' => sha1_file($bin)]));
    }
    return ['ok' => true, 'id' => $id, 'received' => $received, 'done' => $done];
}

/* ==========================================================================
   EXPORT
   ========================================================================== */
final class GeWriter
{
    public array $written = [];
    public array $unchanged = [];
    public array $backed_up = [];
    public array $removed = [];
    public array $warnings = [];
    public string $backupDir;

    public function __construct(public string $root, public bool $dry, string $backupSub)
    {
        $this->backupDir = "$root/$backupSub/" . date('Ymd_His');
    }

    public function rel(string $p): string
    {
        return ltrim(substr($p, strlen($this->root)), '/');
    }

    private function mkdirFor(string $path): void
    {
        $d = dirname($path);
        if (!is_dir($d) && !@mkdir($d, 0775, true) && !is_dir($d)) {
            throw new RuntimeException('Impossible de créer ' . $this->rel($d) . ' : droit d\'écriture refusé.');
        }
    }

    public function backup(string $path): void
    {
        ge_guard($path);
        if (!is_file($path)) return;
        $this->backed_up[] = $this->rel($path);
        if ($this->dry) return;
        $dest = $this->backupDir . '/' . $this->rel($path);
        $this->mkdirFor($dest);
        if (!@copy($path, $dest)) throw new RuntimeException('Sauvegarde impossible : ' . $this->rel($path));
    }

    private function atomic(string $path, callable $fill): void
    {
        $this->mkdirFor($path);
        $tmp = dirname($path) . '/.jsg_' . bin2hex(random_bytes(6)) . '.tmp';
        try {
            $fill($tmp);
            if (!@rename($tmp, $path)) throw new RuntimeException('Écriture impossible : ' . $this->rel($path));
        } finally {
            if (is_file($tmp)) @unlink($tmp);
        }
    }

    public function writeText(string $path, string $text): void
    {
        ge_guard($path);
        if (is_link($path)) throw new GeUserError('Lien symbolique refusé : ' . $this->rel($path));
        if (is_file($path)) {
            if (@file_get_contents($path) === $text) { $this->unchanged[] = $this->rel($path); return; }
            $this->backup($path);
        }
        $this->written[] = $this->rel($path);
        if ($this->dry) return;
        $this->atomic($path, function ($tmp) use ($text) {
            if (@file_put_contents($tmp, $text) !== strlen($text)) throw new RuntimeException('Écriture impossible : ' . $this->rel($tmp));
        });
    }

    public function copyFile(string $src, string $dest): void
    {
        ge_guard($dest);
        if (is_link($dest)) throw new GeUserError('Lien symbolique refusé : ' . $this->rel($dest));
        if (is_file($dest)) {
            if (filesize($dest) === filesize($src) && sha1_file($dest) === sha1_file($src)) {
                $this->unchanged[] = $this->rel($dest);
                return;
            }
            $this->backup($dest);
        }
        $this->written[] = $this->rel($dest);
        if ($this->dry) return;
        $this->atomic($dest, function ($tmp) use ($src) {
            if (!@copy($src, $tmp)) throw new RuntimeException('Copie impossible : ' . $this->rel($tmp));
        });
    }

    public function remove(string $path): void
    {
        ge_guard($path);
        if (!is_file($path) || is_link($path)) return;
        $this->backup($path);
        $this->removed[] = $this->rel($path);
        if (!$this->dry) @unlink($path);
    }

    public function prune(string $base, int $keep): void
    {
        if ($this->dry || $keep <= 0 || !is_dir($base)) return;
        $dirs = array_values(array_filter(ge_entries($base), fn($d) => is_dir("$base/$d") && !is_link("$base/$d")));
        sort($dirs);
        foreach (array_slice($dirs, 0, max(0, count($dirs) - $keep)) as $old) ge_rmtree("$base/$old");
    }
}

function ge_rmtree(string $dir): void
{
    foreach (ge_entries($dir) as $e) {
        $p = "$dir/$e";
        if (is_dir($p) && !is_link($p)) ge_rmtree($p);
        elseif (!ge_is_protected($e)) @unlink($p);
    }
    @rmdir($dir);
}

function ge_read_body(array $cfg): array
{
    $ct = $_SERVER['CONTENT_TYPE'] ?? '';
    if (stripos($ct, 'application/json') === false) throw new GeUserError('Corps JSON attendu.');
    $max = (int)$cfg['max_export_bytes'];
    $raw = (string)file_get_contents('php://input', false, null, 0, $max + 1);
    if (strlen($raw) > $max) throw new GeUserError('Export trop volumineux.');
    $d = json_decode($raw, true);
    if (!is_array($d)) throw new GeUserError('Corps JSON invalide.');
    return $d;
}

/**
 * $req = {
 *   stream: "stream1", dry_run: bool,
 *   options: { legacy_phase_json: bool, disable_orphan_phases: bool },
 *   phases: ["<texte JSON exact de phase_1.json>", ...],
 *   prompteurs: { "test.txt": "texte", ... },
 *   medias: { "pdf.pdf": "<id d'envoi>" | {"from_stream": "stream1"} | null, ... }
 *            null = déjà présent dans medias/ du stream exporté
 * }
 */
function ge_export(array $cfg, array $req): array
{
    $stream = $req['stream'] ?? null;
    if (!is_string($stream)) throw new GeUserError('Nom de stream manquant.');
    $dir = ge_stream_dir($cfg, $stream, false);
    $root = ge_root($cfg);
    $dry = !empty($req['dry_run']);
    $opts = is_array($req['options'] ?? null) ? $req['options'] : [];
    $legacy = !empty($opts['legacy_phase_json']);
    $disableOrphans = !array_key_exists('disable_orphan_phases', $opts) || !empty($opts['disable_orphan_phases']);

    // ---------------------------------------------------------- vérifications
    $phases = $req['phases'] ?? null;
    if (!is_array($phases) || !array_is_list($phases) || !$phases) throw new GeUserError('Aucune phase à exporter.');
    if (count($phases) > 999) throw new GeUserError('Trop de phases.');
    foreach ($phases as $i => $t) {
        if (!is_string($t)) throw new GeUserError('Phase ' . ($i + 1) . ' : texte JSON attendu.');
        if (strncmp($t, "\xEF\xBB\xBF", 3) === 0) throw new GeUserError('Phase ' . ($i + 1) . ' : BOM refusé (json_decode de PHP échouerait).');
        $d = json_decode($t, true);
        if (!is_array($d) || ltrim($t)[0] !== '{') throw new GeUserError('Phase ' . ($i + 1) . ' : JSON invalide (' . json_last_error_msg() . ').');
        if (!is_array($d['views'] ?? null) || !$d['views']) throw new GeUserError('Phase ' . ($i + 1) . ' : aucune vue.');
    }
    $prompteurs = $req['prompteurs'] ?? [];
    if (!is_array($prompteurs)) throw new GeUserError('Liste des textes invalide.');
    foreach ($prompteurs as $n => $t) {
        if (!is_string($n) || !preg_match(GE_FILE, $n) || ge_ext($n) !== 'txt' || ge_is_protected($n) || !is_string($t)) {
            throw new GeUserError("Texte de prompteur « $n » : nom ou contenu invalide.");
        }
    }
    $medias = $req['medias'] ?? [];
    if (!is_array($medias)) throw new GeUserError('Liste des médias invalide.');
    foreach ($medias as $n => $id) {
        if (!is_string($n) || !preg_match(GE_FILE, $n) || ge_is_protected($n) || !in_array(ge_ext($n), GE_MEDIA_EXT, true)) {
            throw new GeUserError("Média « $n » : nom de fichier refusé.");
        }
        if ($id === null) continue;
        if (is_array($id)) {
            $from = $id['from_stream'] ?? null;
            $src = is_string($from) ? ge_stream_dir($cfg, $from) . "/medias/$n" : '';
            if ($src === '' || !is_file($src) || is_link($src) || !ge_inside($src, $root)) {
                throw new GeUserError("Média « $n » : introuvable dans le stream d'origine.");
            }
            $medias[$n] = ['path' => $src];
        } elseif (!is_string($id) || ($info = ge_upload_info($cfg, $id)) === null) {
            throw new GeUserError("Média « $n » : fichier envoyé introuvable (renvoyez-le depuis la page Médias).");
        } else {
            $medias[$n] = ['path' => $info['path']];
        }
    }

    // ---------------------------------------------------------- écriture
    $lockFile = (string)$cfg['upload_dir'] . '/../export.lock';
    $lock = null;
    if (!$dry) {
        if (!is_dir(dirname($lockFile)) && !@mkdir(dirname($lockFile), 0775, true)) {
            throw new RuntimeException('Impossible de créer le dossier data/ du générateur (droits).');
        }
        $lock = @fopen($lockFile, 'c');
        if (!$lock || !flock($lock, LOCK_EX | LOCK_NB)) throw new GeUserError('Un autre export est en cours : réessayez.');
        if (!is_dir($dir) && !@mkdir($dir, 0775)) {
            throw new RuntimeException("Impossible de créer le dossier du stream : droit d'écriture refusé sur " . $cfg['stream_root'] . '.');
        }
    }
    try {
        $w = new GeWriter($dir, $dry, (string)$cfg['backup_dirname']);
        $phasesDir = "$dir/phases";
        $wanted = [];
        foreach ($phases as $i => $text) {
            $pid = sprintf('p%02d', $i + 1);
            $wanted[$pid] = true;
            $fname = 'phase_' . ($i + 1) . '.json';
            $w->writeText("$phasesDir/$pid/$fname", $text);
            $keep = [strtolower($fname)];
            if ($legacy) { $w->writeText("$phasesDir/$pid/phase.json", $text); $keep[] = 'phase.json'; }
            foreach (ge_phase_files("$phasesDir/$pid") as $other) {
                if (!in_array(strtolower($other), $keep, true)) $w->remove("$phasesDir/$pid/$other");
            }
        }
        $entries = ge_entries($phasesDir);
        usort($entries, 'ge_natcmp');
        foreach ($entries as $entry) {
            if (isset($wanted[$entry]) || !is_dir("$phasesDir/$entry")) continue;
            $files = ge_phase_files("$phasesDir/$entry");
            if (!$files) continue;
            if ($disableOrphans) {
                foreach ($files as $f) $w->remove("$phasesDir/$entry/$f");
                $w->warnings[] = "Phase « $entry » absente du projet : son JSON a été sauvegardé puis retiré (le dossier et state_view.json sont conservés).";
            } else {
                $w->warnings[] = "Phase « $entry » absente du projet mais toujours présente : elle restera visible par l'API.";
            }
        }

        ksort($medias, SORT_STRING);
        foreach ($medias as $n => $id) {
            $dest = "$dir/medias/$n";
            if ($id === null) {
                if (is_file($dest)) $w->unchanged[] = "medias/$n";
                else $w->warnings[] = "Média « $n » : fichier absent de medias/ et non envoyé.";
                continue;
            }
            $w->copyFile($id['path'], $dest);
        }
        $extra = array_filter(ge_entries("$dir/medias"), fn($n) => is_file("$dir/medias/$n") && !array_key_exists($n, $medias) && strncmp($n, '.jsg_', 5) !== 0);
        if ($extra) {
            $w->warnings[] = 'Fichiers présents dans medias/ mais non référencés (ils restent accessibles via media_get_next) : ' . implode(', ', $extra);
        }

        ksort($prompteurs, SORT_STRING);
        foreach ($prompteurs as $n => $t) {
            $w->writeText($dir . '/' . $cfg['prompteur_dirname'] . '/' . $n, $t);
        }
        $w->prune($dir . '/' . $cfg['backup_dirname'], (int)$cfg['backup_keep']);
    } finally {
        if ($lock) { flock($lock, LOCK_UN); fclose($lock); }
    }

    return [
        'ok' => true,
        'dry_run' => $dry,
        'stream' => $stream,
        'target' => ge_unc($cfg, $stream, ''),
        'written' => $w->written,
        'unchanged' => $w->unchanged,
        'backed_up' => $w->backed_up,
        'removed' => $w->removed,
        'warnings' => $w->warnings,
        'backup_dir' => $w->backed_up ? $w->rel($w->backupDir) : '',
        'compat' => $dry ? null : ge_compat($cfg, $stream),
    ];
}

/** Relit le stream comme l'API PHP (getPhases, vues, médias) après l'export. */
function ge_compat(array $cfg, string $stream): array
{
    $dir = ge_stream_dir($cfg, $stream);
    $phases = [];
    $pdir = "$dir/phases";
    $entries = array_filter(ge_entries($pdir), fn($e) => is_dir("$pdir/$e") && $e[0] !== '.');
    usort($entries, 'ge_natcmp');
    foreach ($entries as $e) {
        $file = null;
        foreach (ge_entries("$pdir/$e") as $f) if (preg_match('/^phase_.*\.json$/i', $f)) { $file = $f; break; }
        if ($file === null) continue;
        $d = json_decode((string)file_get_contents("$pdir/$e/$file"), true);
        $views = is_array($d['views'] ?? null) ? array_keys($d['views']) : [];
        $boxesOk = true;
        foreach ($views as $v) {
            $b = $d['views'][$v]['boxes'] ?? null;
            if (!is_array($b) || count($b) !== 4) $boxesOk = false;
        }
        $missing = [];
        foreach ((is_array($d['media'] ?? null) ? $d['media'] : []) as $m) {
            $path = is_array($m) ? (string)($m['path'] ?? '') : '';
            $f = basename(str_replace('\\', '/', $path));
            if ($f !== '' && !is_file("$dir/medias/$f")) $missing[] = $f;
        }
        $phases[] = ['id' => $e, 'file' => $file, 'json_ok' => is_array($d), 'views' => count($views),
            'boxes_ok' => $boxesOk, 'scenes' => is_array($d['scenes'] ?? null) ? count($d['scenes']) : 0,
            'missing_medias' => $missing];
    }
    return ['phases' => $phases];
}

/* ==========================================================================
   POINT D'ENTRÉE
   ========================================================================== */
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
$action = (string)(ge_param('action') ?? 'info');
if (!preg_match('/^[a-z_]{1,20}$/', $action)) $action = 'invalide';

if (!ge_client_allowed($CFG)) {
    ge_fail('Adresse non autorisée (voir allowed_networks en tête de generateur_api.php).', 403);
    return;
}

try {
    $reads = ['info', 'streams', 'load', 'media'];
    $writes = ['upload', 'export'];
    if (in_array($action, $reads, true)) {
        if ($method !== 'GET' && $method !== 'HEAD') { header('Allow: GET'); ge_fail('Utilisez GET.', 405); return; }
    } elseif (in_array($action, $writes, true)) {
        if ($method !== 'POST') { header('Allow: POST'); ge_fail('Utilisez POST pour cette action.', 405); return; }
        if (ge_cross_site()) { ge_fail('Requête envoyée depuis un autre site : refusée.', 403); return; }
    } else {
        ge_fail('Action inconnue.', 400);
        return;
    }
    $token = (string)($CFG['api_token'] ?? '');
    if ($token !== '') {
        $given = $_SERVER['HTTP_X_GENERATEUR_TOKEN'] ?? ($_COOKIE['generateur_token'] ?? '');
        if (!is_string($given) || !hash_equals($token, $given)) { ge_fail('Jeton absent ou incorrect.', 401); return; }
    }

    switch ($action) {
        case 'info':
            ge_send(ge_info($CFG));
            return;
        case 'streams':
            ge_send(['ok' => true, 'streams' => ge_streams($CFG)]);
            return;
        case 'load':
            ge_send(ge_load($CFG, (string)ge_param('stream')));
            return;
        case 'media':
            $up = ge_param('upload');
            if ($up !== null) {
                $info = ge_upload_info($CFG, $up);
                if (!$info) { ge_fail('Fichier introuvable.', 404); return; }
                ge_serve_file($info['path'], (string)$info['name']);
                return;
            }
            $dir = ge_stream_dir($CFG, (string)ge_param('stream'));
            $file = (string)ge_param('file');
            $path = "$dir/medias/$file";
            if (!preg_match(GE_FILE, $file) || ge_is_protected($file) || !is_file($path) || !ge_inside($path, ge_root($CFG))) {
                ge_fail('Fichier introuvable.', 404);
                return;
            }
            ge_serve_file($path, $file);
            return;
        case 'upload':
            $r = ge_upload($CFG);
            ge_send($r, (int)($r['status'] ?? 200));
            return;
        case 'export':
            ge_send(ge_export($CFG, ge_read_body($CFG)));
            return;
    }
} catch (GeUserError $e) {
    ge_fail($e->getMessage(), 400);
} catch (Throwable $e) {
    ge_fail($e instanceof RuntimeException ? $e->getMessage() : 'Erreur interne du générateur.', 500);
}
