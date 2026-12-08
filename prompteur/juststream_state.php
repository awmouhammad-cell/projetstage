<?php
/**
 * JustStream — bibliothèque commune V2 (état central, scènes, lecture des phases).
 *
 * UNE SEULE logique pour tous les modules : l'API principale (tout/api.php),
 * l'API des overlays (overlays/overlay_api.php) et l'API du prompteur
 * (prompteur/prompteur_api.php) incluent chacun une copie IDENTIQUE de ce
 * fichier. Les tests vérifient que les trois copies sont identiques octet par
 * octet : en cas de modification, recopiez-le dans les trois dossiers.
 *
 * Source de vérité unique : <STREAM_ROOT>/state_current.json
 *   - écrit uniquement sous verrou exclusif (<STREAM_ROOT>/.state_current.lock),
 *   - écrit de façon atomique (fichier temporaire puis rename) : un lecteur ne
 *     voit jamais un fichier incomplet,
 *   - créé automatiquement au premier appel à partir des anciens fichiers
 *     d'état (migration automatique, voir js_state_migrate_legacy()),
 *   - les anciens fichiers d'état (state.json, state_media.json,
 *     state_view.json) sont ensuite tenus à jour comme COPIES (miroirs) pour
 *     les outils qui les lisent encore ; ils ne sont plus jamais relus tant que
 *     state_current.json existe.
 *
 * Aucune extension PHP particulière n'est requise (ni mbstring, ni iconv, ni
 * ctype) : seules json et pcre, toujours présentes en PHP 8, sont utilisées.
 */

const JS_LIB_VERSION = 2;
const JS_STATE_FORMAT = 'juststream-state';
const JS_STATE_FILE = 'state_current.json';
const JS_LOCK_FILE = '.state_current.lock';
const JS_OVERLAY_KEYS = ['intervenant', 'sujet', 'media', 'direct', 'horloge', 'logo'];
const JS_SCENE_ID_RE = '/^[A-Za-z0-9_-]{1,64}$/';
const JS_MEDIA_EXTENSIONS = ['mp4', 'avi', 'mov', 'mkv', 'wmv', 'flv', 'webm', 'jpg', 'jpeg', 'png', 'gif',
    'bmp', 'webp', 'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt'];
const JS_BOX_FIELDS = ['box', 'on_air', 'source', 'size', 'x', 'y', 'crop_enable',
    'crop_top', 'crop_bottom', 'crop_left', 'crop_right'];

/* ==========================================================================
   Configuration (chaque module appelle js_config([...]) au démarrage)
   ========================================================================== */
function js_config(?array $set = null): array
{
    static $cfg = [
        // Ancien nom de fichier de phase (PHASE_FILENAME). Lu seulement si le
        // dossier de phase ne contient aucun phase_*.json.
        'phase_filename' => 'phase.json',
        // Tenir à jour les anciens fichiers d'état (copies de compatibilité).
        'legacy_mirror' => true,
        // Dossiers (relatifs au dossier des streams) où chercher les textes du prompteur.
        'text_dirs' => ['{stream}/prompteur', '{stream}/phases/{phase}', '{stream}'],
        // Texte présent dans le nom d'une vue qui affiche un média (fichiers V1 sans scène).
        'media_view_marker' => 'media',
        // Taille maximale d'un JSON lu (octets).
        'max_json_bytes' => 2097152,
        // Attente maximale du verrou (secondes).
        'lock_timeout' => 5.0,
    ];
    if ($set !== null) {
        foreach ($set as $k => $v) {
            if (array_key_exists($k, $cfg)) {
                $cfg[$k] = $v;
            }
        }
    }
    return $cfg;
}

/* ==========================================================================
   Texte UTF-8 sans mbstring
   ========================================================================== */
function js_utf8_valid(string $s): bool
{
    return $s === '' || preg_match('//u', $s) === 1;
}

/** Remplace chaque octet invalide par « ? » (comme mb_convert_encoding UTF-8 -> UTF-8). */
function js_utf8_scrub(string $s): string
{
    if (js_utf8_valid($s)) {
        return $s;
    }
    $re = '/([\x00-\x7F]|[\xC2-\xDF][\x80-\xBF]|\xE0[\xA0-\xBF][\x80-\xBF]|[\xE1-\xEC\xEE\xEF][\x80-\xBF]{2}'
        . '|\xED[\x80-\x9F][\x80-\xBF]|\xF0[\x90-\xBF][\x80-\xBF]{2}|[\xF1-\xF3][\x80-\xBF]{3}'
        . '|\xF4[\x80-\x8F][\x80-\xBF]{2})|./s';
    return (string)preg_replace_callback($re, fn($m) => isset($m[1]) && $m[1] !== '' ? $m[1] : '?', $s);
}

function js_strlen(string $s): int
{
    $s = js_utf8_scrub($s);
    return (int)preg_match_all('/./us', $s);
}

function js_substr(string $s, int $start, int $length): string
{
    $s = js_utf8_scrub($s);
    $chars = preg_split('//u', $s, -1, PREG_SPLIT_NO_EMPTY) ?: [];
    return implode('', array_slice($chars, $start, $length));
}

function js_truncate(string $s, int $max): string
{
    $s = js_utf8_scrub($s);
    return strlen($s) <= $max ? $s : (js_strlen($s) > $max ? js_substr($s, 0, $max) : $s);
}

function js_chr(int $cp): string
{
    if ($cp < 0x80) return chr($cp);
    if ($cp < 0x800) return chr(0xC0 | ($cp >> 6)) . chr(0x80 | ($cp & 0x3F));
    if ($cp >= 0xD800 && $cp <= 0xDFFF) return "\xEF\xBF\xBD";
    if ($cp < 0x10000) return chr(0xE0 | ($cp >> 12)) . chr(0x80 | (($cp >> 6) & 0x3F)) . chr(0x80 | ($cp & 0x3F));
    if ($cp <= 0x10FFFF) {
        return chr(0xF0 | ($cp >> 18)) . chr(0x80 | (($cp >> 12) & 0x3F))
            . chr(0x80 | (($cp >> 6) & 0x3F)) . chr(0x80 | ($cp & 0x3F));
    }
    return "\xEF\xBF\xBD";
}

/** Windows-1252 -> UTF-8. */
function js_cp1252_to_utf8(string $s): string
{
    static $map = [0x80 => 0x20AC, 0x82 => 0x201A, 0x83 => 0x0192, 0x84 => 0x201E, 0x85 => 0x2026, 0x86 => 0x2020,
        0x87 => 0x2021, 0x88 => 0x02C6, 0x89 => 0x2030, 0x8A => 0x0160, 0x8B => 0x2039, 0x8C => 0x0152, 0x8E => 0x017D,
        0x91 => 0x2018, 0x92 => 0x2019, 0x93 => 0x201C, 0x94 => 0x201D, 0x95 => 0x2022, 0x96 => 0x2013, 0x97 => 0x2014,
        0x98 => 0x02DC, 0x99 => 0x2122, 0x9A => 0x0161, 0x9B => 0x203A, 0x9C => 0x0153, 0x9E => 0x017E, 0x9F => 0x0178];
    $out = '';
    $n = strlen($s);
    for ($i = 0; $i < $n; $i++) {
        $b = ord($s[$i]);
        if ($b < 0x80) {
            $out .= $s[$i];
        } elseif ($b < 0xA0) {
            $out .= isset($map[$b]) ? js_chr($map[$b]) : js_chr(0xFFFD);
        } else {
            $out .= js_chr($b);
        }
    }
    return $out;
}

/** UTF-16 (sans BOM) -> UTF-8. */
function js_utf16_to_utf8(string $s, bool $bigEndian): string
{
    $out = '';
    $n = strlen($s) - (strlen($s) % 2);
    for ($i = 0; $i < $n; $i += 2) {
        $u = $bigEndian ? (ord($s[$i]) << 8) | ord($s[$i + 1]) : (ord($s[$i + 1]) << 8) | ord($s[$i]);
        if ($u >= 0xD800 && $u <= 0xDBFF && $i + 3 < $n) {
            $lo = $bigEndian ? (ord($s[$i + 2]) << 8) | ord($s[$i + 3]) : (ord($s[$i + 3]) << 8) | ord($s[$i + 2]);
            if ($lo >= 0xDC00 && $lo <= 0xDFFF) {
                $out .= js_chr(0x10000 + (($u - 0xD800) << 10) + ($lo - 0xDC00));
                $i += 2;
                continue;
            }
        }
        $out .= js_chr($u);
    }
    return $out;
}

/** Décode un fichier texte : UTF-8 (avec ou sans BOM), UTF-16 avec BOM, sinon Windows-1252. */
function js_decode_text(string $raw): string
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

/** Texte d'affichage : chaîne UTF-8 valide, sans caractère de contrôle, tronquée. */
function js_clean($v, int $max = 200): ?string
{
    if (!is_string($v) && !is_int($v) && !is_float($v)) {
        return null;
    }
    $s = js_utf8_scrub((string)$v);
    $s = trim(preg_replace('/[\x00-\x1F\x7F]+/', ' ', $s) ?? '');
    return js_truncate($s, $max);
}

/* ==========================================================================
   Fichiers
   ========================================================================== */
function js_list(string $dir): array
{
    $l = @scandir($dir);
    return $l === false ? [] : array_values(array_filter($l, fn($e) => $e !== '.' && $e !== '..'));
}

/** Nom d'entrée de dossier acceptable (aucun séparateur, pas de « . » ni « .. »). */
function js_is_entry_name($n): bool
{
    return is_string($n) && $n !== '' && $n !== '.' && $n !== '..' && strlen($n) <= 255
        && strpbrk($n, "/\\\0") === false;
}

/** Lit un JSON (objet ou tableau) ; null si absent, trop gros ou invalide. Le BOM UTF-8 est ignoré. */
function js_read_json(string $path, ?string &$err = null, ?int $max = null)
{
    $err = null;
    if (!is_file($path)) {
        $err = 'absent';
        return null;
    }
    $max = $max ?? (int)js_config()['max_json_bytes'];
    $size = @filesize($path);
    if ($size === false || $size > $max) {
        $err = 'trop volumineux';
        return null;
    }
    $raw = @file_get_contents($path);
    if ($raw === false) {
        $err = 'illisible';
        return null;
    }
    if (strncmp($raw, "\xEF\xBB\xBF", 3) === 0) {
        $raw = substr($raw, 3);
    }
    $d = json_decode($raw, true);
    if (!is_array($d)) {
        $err = 'JSON invalide' . (json_last_error() !== JSON_ERROR_NONE ? ' (' . json_last_error_msg() . ')' : '');
        return null;
    }
    return $d;
}

/** Écriture atomique : fichier temporaire dans le même dossier puis rename(). */
function js_write_atomic(string $path, string $content): bool
{
    $tmp = dirname($path) . '/.' . basename($path) . '.tmp-' . bin2hex(random_bytes(4));
    $fh = @fopen($tmp, 'xb');
    if ($fh === false) {
        return false;
    }
    $ok = fwrite($fh, $content) === strlen($content) && fflush($fh);
    if (function_exists('fsync')) {
        @fsync($fh);
    }
    fclose($fh);
    if (!$ok || !@rename($tmp, $path)) {
        @unlink($tmp);
        return false;
    }
    return true;
}

function js_json_pretty($data): string
{
    return json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES
        | JSON_INVALID_UTF8_SUBSTITUTE);
}

/* ==========================================================================
   Catalogue : streams, phases, médias (lecture seule)
   ========================================================================== */
function js_streams(string $root): array
{
    $out = [];
    foreach (js_list($root) as $e) {
        if ($e !== 'state.json' && is_dir($root . '/' . $e)) {
            $out[] = $e;
        }
    }
    usort($out, 'strnatcasecmp');
    return $out;
}

/**
 * Règle UNIQUE de recherche du fichier d'une phase, utilisée partout :
 *   1. le premier phase_*.json (ordre naturel : phase_1, phase_2, phase_10) ;
 *   2. sinon l'ancien nom (PHASE_FILENAME, « phase.json »).
 * Retourne le chemin complet ou ''.
 */
function js_find_phase_file(string $phaseDir): string
{
    $c = [];
    foreach (js_list($phaseDir) as $f) {
        if (preg_match('/^phase_.*\.json$/i', $f) && is_file($phaseDir . '/' . $f)) {
            $c[] = $f;
        }
    }
    if ($c) {
        usort($c, 'strnatcasecmp');
        return $phaseDir . '/' . $c[0];
    }
    $legacy = basename((string)js_config()['phase_filename']);
    if ($legacy !== '' && is_file($phaseDir . '/' . $legacy)) {
        return $phaseDir . '/' . $legacy;
    }
    return '';
}

/** Phases d'un stream : [id => chemin du fichier], triées. */
function js_phases(string $root, string $stream): array
{
    $dir = $root . '/' . $stream . '/phases';
    $out = [];
    foreach (js_list($dir) as $e) {
        if (!is_dir($dir . '/' . $e)) continue;
        $f = js_find_phase_file($dir . '/' . $e);
        if ($f !== '') $out[$e] = $f;
    }
    uksort($out, 'strnatcasecmp');
    return $out;
}

function js_medias(string $root, string $stream): array
{
    $dir = $root . '/' . $stream . '/medias';
    $out = [];
    foreach (js_list($dir) as $e) {
        if (is_file($dir . '/' . $e)) $out[] = $e;
    }
    usort($out, 'strnatcasecmp');
    return $out;
}

function js_basename_any(string $p): string
{
    $parts = preg_split('#[\\\\/]+#', $p) ?: [];
    return (string)end($parts);
}

/* ==========================================================================
   Modèle de phase V2 (les fichiers V1 sont migrés en mémoire, jamais réécrits)
   ========================================================================== */
function js_phase_is_v2(array $data): bool
{
    $v = $data['version'] ?? null;
    return (is_string($v) || is_int($v) || is_float($v)) && version_compare((string)$v, '2', '>=');
}

/** Valeurs par défaut des overlays d'une scène sans bloc "overlays" (fichiers V1). */
function js_default_overlays(string $sceneMedia): array
{
    $o = array_fill_keys(JS_OVERLAY_KEYS, true);
    $o['media'] = $sceneMedia !== '';
    return $o;
}

/**
 * Lit une phase et retourne un modèle normalisé :
 *   version, v2, views (nom => détails|null), view_names, scenes (liste),
 *   media (nom => entrée), speaker, themes, data (JSON brut).
 */
function js_phase_model(string $file, ?string &$err = null): ?array
{
    static $cache = [];
    $key = $file . '|' . @filemtime($file) . '|' . @filesize($file);
    if (isset($cache[$key])) {
        $err = null;
        return $cache[$key];
    }
    $data = js_read_json($file, $err);
    if (!is_array($data)) {
        return null;
    }
    $m = [
        'file' => basename($file),
        'version' => js_phase_is_v2($data) ? (string)$data['version'] : '1',
        'v2' => js_phase_is_v2($data),
        'views' => [], 'view_names' => [], 'scenes' => [], 'media' => [],
        'speaker' => null, 'themes' => [], 'data' => $data,
    ];

    // Vues (comme getAllViews : objet nom => vue, ou liste de noms sans détail)
    if (isset($data['views']) && is_array($data['views'])) {
        if (array_is_list($data['views'])) {
            foreach ($data['views'] as $n) {
                if (is_string($n) || is_int($n)) $m['views'][(string)$n] = null;
            }
        } else {
            foreach ($data['views'] as $n => $v) {
                $m['views'][(string)$n] = is_array($v) ? $v : null;
            }
        }
    }
    $m['view_names'] = array_map('strval', array_keys($m['views']));

    // Médias déclarés
    if (isset($data['media']) && is_array($data['media'])) {
        foreach ($data['media'] as $e) {
            if (!is_array($e) || !is_string($e['name'] ?? null) || $e['name'] === '') continue;
            if (isset($m['media'][$e['name']])) continue;
            $path = is_string($e['path'] ?? null) ? $e['path'] : '';
            $m['media'][$e['name']] = [
                'name' => $e['name'],
                'path' => $path,
                'file' => $path !== '' ? js_basename_any($path) : '',
                'legend' => is_string($e['legend'] ?? null) ? $e['legend'] : '',
                'page' => is_int($e['page'] ?? null) ? $e['page'] : null,
            ];
        }
    }

    // Intervenant principal
    if (isset($data['intv1']) && is_array($data['intv1'])) {
        $i = $data['intv1'];
        $m['speaker'] = [
            'name' => is_string($i['name'] ?? null) ? $i['name'] : '',
            'function' => is_string($i['function'] ?? null) ? $i['function'] : '',
            'color' => is_string($i['bgccolor'] ?? null) && preg_match('/^[0-9A-Fa-f]{6}$/', $i['bgccolor'])
                ? strtoupper($i['bgccolor']) : null,
            'box' => is_int($i['box'] ?? null) ? $i['box'] : null,
        ];
    }

    if (isset($data['themes']) && is_array($data['themes'])) {
        foreach ($data['themes'] as $t) {
            if (is_string($t) && $t !== '') $m['themes'][] = $t;
        }
    }

    // Scènes : identifiant explicite (V2) ou automatique scene_01, scene_02... (V1)
    $raw = isset($data['scenes']) && is_array($data['scenes']) ? array_values($data['scenes']) : [];
    $used = [];
    foreach ($raw as $s) {
        if (is_array($s) && is_string($s['id'] ?? null) && preg_match(JS_SCENE_ID_RE, $s['id'])) {
            $used[$s['id']] = ($used[$s['id']] ?? 0) + 1;
        }
    }
    $taken = [];
    foreach ($raw as $idx => $s) {
        if (!is_array($s)) continue;
        $id = is_string($s['id'] ?? null) ? $s['id'] : '';
        $idSource = 'file';
        if (!preg_match(JS_SCENE_ID_RE, $id) || ($used[$id] ?? 0) > 1 || isset($taken[$id])) {
            $base = sprintf('scene_%02d', $idx + 1);
            $id = $base;
            for ($k = 2; isset($used[$id]) || isset($taken[$id]); $k++) {
                $id = $base . '_' . $k;
            }
            $idSource = 'auto';
        }
        $taken[$id] = true;
        $media = is_string($s['media'] ?? null) ? $s['media'] : '';
        $ov = js_default_overlays($media);
        $ovSource = 'default';
        if (isset($s['overlays']) && is_array($s['overlays'])) {
            $ovSource = 'file';
            foreach (JS_OVERLAY_KEYS as $k) {
                if (is_bool($s['overlays'][$k] ?? null)) $ov[$k] = $s['overlays'][$k];
            }
        }
        $m['scenes'][] = [
            'index' => $idx + 1,
            'id' => $id,
            'id_source' => $idSource,
            'name' => is_string($s['name'] ?? null) ? $s['name'] : '',
            'view' => is_string($s['view'] ?? null) ? $s['view'] : '',
            'media' => $media,
            'media_file' => ($media !== '' && isset($m['media'][$media])) ? $m['media'][$media]['file'] : null,
            'theme' => is_string($s['theme'] ?? null) ? $s['theme'] : '',
            'prompteur' => is_string($s['prompteur'] ?? null) ? trim($s['prompteur']) : '',
            'overlays' => $ov,
            'overlays_source' => $ovSource,
        ];
    }
    if (count($cache) > 32) $cache = [];
    $cache[$key] = $m;
    return $m;
}

function js_find_scene(array $model, string $ref): ?array
{
    foreach ($model['scenes'] as $s) {
        if ($s['id'] === $ref) return $s;
    }
    if (preg_match('/^[0-9]{1,4}$/', $ref)) {
        foreach ($model['scenes'] as $s) {
            if ($s['index'] === (int)$ref) return $s;
        }
    }
    foreach ($model['scenes'] as $s) {
        if ($s['name'] !== '' && $s['name'] === $ref) return $s;
    }
    return null;
}

/** Entrée de média de la phase correspondant à un fichier de medias/ (exact puis sans casse). */
function js_media_entry_for_file(?array $model, ?string $file): ?array
{
    if ($model === null || $file === null || $file === '') return null;
    foreach ([true, false] as $exact) {
        foreach ($model['media'] as $e) {
            if ($e['file'] !== '' && ($exact ? $e['file'] === $file : strcasecmp($e['file'], $file) === 0)) {
                return $e;
            }
        }
    }
    return null;
}

/** Chemin du fichier texte du prompteur, ou '' s'il est introuvable. */
function js_prompteur_path(string $root, string $stream, string $phase, string $name): string
{
    if (!js_is_entry_name($name) || $name[0] === '.') return '';
    foreach ((array)js_config()['text_dirs'] as $pattern) {
        $rel = str_replace(['{stream}', '{phase}'], [$stream, $phase], (string)$pattern);
        if (strpos($rel, '..') !== false) continue;
        $p = $root . '/' . trim($rel, '/') . '/' . $name;
        if (is_file($p)) return $p;
    }
    return '';
}

/* ==========================================================================
   État central : lecture, migration, écriture
   ========================================================================== */
function js_state_empty(): array
{
    return [
        'current_stream' => null,
        'mem' => [],                    // stream => [phase, media, phases => [id => [scene, view]]]
        'overlay_overrides' => [],      // clé d'overlay => bool (modification manuelle)
        'prompteur_override' => null,   // id de scène dont le texte est imposé manuellement
        'scene_seq' => 0,               // incrémenté à chaque changement de scène
        'revision' => 0,
        'updated_at' => null,
        'updated_by' => null,
    ];
}

function js_str_or_null($v): ?string
{
    return (is_string($v) && $v !== '' && strlen($v) <= 255) ? $v : null;
}

function js_mem_entry(): array
{
    return ['phase' => null, 'media' => null, 'phases' => []];
}

/** Fichier state_current.json -> état interne (types vérifiés). */
function js_state_from_file(array $d): array
{
    $st = js_state_empty();
    if (isset($d['memory']) && is_array($d['memory'])) {
        foreach ($d['memory'] as $s => $m) {
            $s = (string)$s;
            if (!js_is_entry_name($s) || !is_array($m)) continue;
            $e = js_mem_entry();
            $e['phase'] = js_str_or_null($m['phase'] ?? null);
            $e['media'] = js_str_or_null($m['media'] ?? null);
            if (isset($m['phases']) && is_array($m['phases'])) {
                foreach ($m['phases'] as $p => $pm) {
                    $p = (string)$p;
                    if (!js_is_entry_name($p) || !is_array($pm)) continue;
                    $e['phases'][$p] = ['scene' => js_str_or_null($pm['scene'] ?? null),
                                        'view' => js_str_or_null($pm['view'] ?? null)];
                }
            }
            $st['mem'][$s] = $e;
        }
    }
    // Les champs current_* font foi pour le stream et la phase courants.
    $cs = js_str_or_null($d['current_stream'] ?? null);
    if ($cs !== null && js_is_entry_name($cs)) {
        $st['current_stream'] = $cs;
        $st['mem'][$cs] = $st['mem'][$cs] ?? js_mem_entry();
        if (array_key_exists('current_phase', $d)) $st['mem'][$cs]['phase'] = js_str_or_null($d['current_phase']);
        if (array_key_exists('current_media', $d)) $st['mem'][$cs]['media'] = js_str_or_null($d['current_media']);
        $cp = $st['mem'][$cs]['phase'];
        if ($cp !== null && js_is_entry_name($cp)) {
            $pm = $st['mem'][$cs]['phases'][$cp] ?? ['scene' => null, 'view' => null];
            if (array_key_exists('current_scene', $d)) $pm['scene'] = js_str_or_null($d['current_scene']);
            if (array_key_exists('current_view', $d)) $pm['view'] = js_str_or_null($d['current_view']);
            $st['mem'][$cs]['phases'][$cp] = $pm;
        }
    }
    if (isset($d['overlay_overrides']) && is_array($d['overlay_overrides'])) {
        foreach (JS_OVERLAY_KEYS as $k) {
            if (is_bool($d['overlay_overrides'][$k] ?? null)) $st['overlay_overrides'][$k] = $d['overlay_overrides'][$k];
        }
    }
    $st['prompteur_override'] = js_str_or_null($d['prompteur_override'] ?? null);
    foreach (['scene_seq', 'revision'] as $k) {
        if (is_int($d[$k] ?? null) && $d[$k] >= 0) $st[$k] = $d[$k];
    }
    foreach (['updated_at', 'updated_by'] as $k) {
        if (is_string($d[$k] ?? null)) $st[$k] = substr($d[$k], 0, 80);
    }
    return $st;
}

/** État interne -> contenu de state_current.json. */
function js_state_to_file(array $st): array
{
    $cs = $st['current_stream'];
    $m = $cs !== null ? ($st['mem'][$cs] ?? js_mem_entry()) : js_mem_entry();
    $cp = $m['phase'];
    $pm = $cp !== null ? ($m['phases'][$cp] ?? []) : [];
    $memory = [];
    foreach ($st['mem'] as $s => $e) {
        $phases = [];
        foreach ($e['phases'] as $p => $x) {
            if ($x['scene'] === null && $x['view'] === null) continue;
            $phases[(string)$p] = ['scene' => $x['scene'], 'view' => $x['view']];
        }
        if ($e['phase'] === null && $e['media'] === null && !$phases) continue;
        $memory[(string)$s] = ['phase' => $e['phase'], 'media' => $e['media'], 'phases' => (object)$phases];
    }
    $ov = [];
    foreach (JS_OVERLAY_KEYS as $k) {
        if (array_key_exists($k, $st['overlay_overrides'])) $ov[$k] = $st['overlay_overrides'][$k];
    }
    return [
        'format' => JS_STATE_FORMAT,
        'version' => 2,
        'current_stream' => $cs,
        'current_phase' => $cp,
        'current_scene' => $pm['scene'] ?? null,
        'current_view' => $pm['view'] ?? null,
        'current_media' => $m['media'],
        'overlay_overrides' => (object)$ov,
        'prompteur_override' => $st['prompteur_override'],
        'scene_seq' => $st['scene_seq'],
        'revision' => $st['revision'],
        'updated_at' => $st['updated_at'],
        'updated_by' => $st['updated_by'],
        'memory' => (object)$memory,
    ];
}

/** Signature du contenu utile (sans révision ni horodatage) pour détecter un changement. */
function js_state_signature(array $st): string
{
    $f = js_state_to_file($st);
    unset($f['revision'], $f['updated_at'], $f['updated_by']);
    return json_encode($f);
}

/** Valeur d'un ancien fichier d'état, ou null. */
function js_legacy_value(string $path, string $key): ?string
{
    $d = js_read_json($path, $err, 65536);
    return is_array($d) ? js_str_or_null($d[$key] ?? null) : null;
}

/**
 * Migration automatique : construit l'état central à partir des anciens
 * fichiers (state.json racine, <stream>/state.json, <stream>/state_media.json,
 * <stream>/phases/<id>/state_view.json). Les anciens fichiers ne sont pas modifiés.
 */
function js_state_migrate_legacy(string $root): array
{
    $st = js_state_empty();
    $st['current_stream'] = js_legacy_value($root . '/state.json', 'current_stream');
    foreach (js_streams($root) as $s) {
        $e = js_mem_entry();
        $e['phase'] = js_legacy_value("$root/$s/state.json", 'current_phase');
        $e['media'] = js_legacy_value("$root/$s/state_media.json", 'current_media');
        foreach (js_list("$root/$s/phases") as $p) {
            if (!is_dir("$root/$s/phases/$p")) continue;
            $v = js_legacy_value("$root/$s/phases/$p/state_view.json", 'current_view');
            if ($v !== null) $e['phases'][$p] = ['scene' => null, 'view' => $v];
        }
        if ($e['phase'] !== null || $e['media'] !== null || $e['phases']) $st['mem'][$s] = $e;
    }
    if ($st['current_stream'] !== null && !isset($st['mem'][$st['current_stream']])) {
        $st['mem'][$st['current_stream']] = js_mem_entry();
    }
    return $st;
}

/**
 * Lit l'état central. $info reçoit exists (fichier présent), migrated (état
 * reconstruit depuis les anciens fichiers) et corrupt (fichier illisible).
 */
function js_state_load(string $root, ?array &$info = null): array
{
    $info = ['exists' => false, 'migrated' => false, 'corrupt' => false, 'error' => null];
    $path = $root . '/' . JS_STATE_FILE;
    if (is_file($path)) {
        $info['exists'] = true;
        $d = js_read_json($path, $err, 1048576);
        if (is_array($d) && ($d['format'] ?? JS_STATE_FORMAT) === JS_STATE_FORMAT) {
            return js_state_from_file($d);
        }
        $info['corrupt'] = true;
        $info['error'] = $err ?? 'format inconnu';
    }
    $info['migrated'] = true;
    return js_state_migrate_legacy($root);
}

/** Met à jour les anciens fichiers d'état (copies de compatibilité) qui ont changé. */
function js_state_write_legacy(string $root, array $st): void
{
    $put = function (string $path, string $key, ?string $value) {
        if ($value === null || !is_dir(dirname($path))) return;
        if (js_legacy_value($path, $key) === $value) return;
        js_write_atomic($path, json_encode([$key => $value], JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT));
    };
    $put($root . '/state.json', 'current_stream', $st['current_stream']);
    foreach ($st['mem'] as $s => $e) {
        $s = (string)$s;
        if (!js_is_entry_name($s) || !is_dir("$root/$s")) continue;
        $put("$root/$s/state.json", 'current_phase', $e['phase']);
        $put("$root/$s/state_media.json", 'current_media', $e['media']);
        foreach ($e['phases'] as $p => $pm) {
            $p = (string)$p;
            if (js_is_entry_name($p)) $put("$root/$s/phases/$p/state_view.json", 'current_view', $pm['view']);
        }
    }
}

/**
 * Lecture-modification-écriture sous verrou exclusif.
 * $fn reçoit l'état par référence. Le fichier n'est réécrit que si l'état a
 * changé (ou s'il n'existait pas encore : migration). Retourne l'état final.
 * Lève RuntimeException si le verrou ou l'écriture échoue.
 */
function js_state_update(string $root, callable $fn, string $by): array
{
    if (!is_dir($root)) {
        throw new RuntimeException('Dossier des streams introuvable.');
    }
    $lock = @fopen($root . '/' . JS_LOCK_FILE, 'c');
    if ($lock === false) {
        throw new RuntimeException('Verrou de state_current.json impossible à créer (droits d\'écriture ?).');
    }
    $deadline = microtime(true) + (float)js_config()['lock_timeout'];
    while (!flock($lock, LOCK_EX | LOCK_NB)) {
        if (microtime(true) > $deadline) {
            fclose($lock);
            throw new RuntimeException('state_current.json est verrouillé par un autre appel.');
        }
        usleep(10000);
    }
    try {
        clearstatcache();
        $st = js_state_load($root, $info);
        $before = js_state_signature($st);
        $fn($st);
        if (!$info['exists'] || $info['corrupt'] || js_state_signature($st) !== $before) {
            $path = $root . '/' . JS_STATE_FILE;
            if ($info['corrupt']) {
                @copy($path, $path . '.corrompu-' . date('Ymd-His'));
            }
            $st['revision'] = ($st['revision'] + 1) % 1000000000;
            $st['updated_at'] = date('c');
            $st['updated_by'] = substr($by, 0, 80);
            if (!js_write_atomic($path, js_json_pretty(js_state_to_file($st)) . "\n")) {
                throw new RuntimeException('Écriture de state_current.json impossible.');
            }
            if (js_config()['legacy_mirror']) {
                js_state_write_legacy($root, $st);
            }
        }
        return $st;
    } finally {
        flock($lock, LOCK_UN);
        fclose($lock);
    }
}

/* ==========================================================================
   Résolution du contexte (même calcul pour l'API, les overlays et le prompteur)
   ========================================================================== */
/**
 * Calcule la sélection effective. Les valeurs absentes ou invalides de l'état
 * sont remplacées par une valeur de repli ÉCRITE DANS $st (l'appelant décide
 * d'enregistrer $st ou non : l'API principale l'enregistre, les modules en
 * lecture seule non).
 *
 * $req : ['stream' => ?string, 'phase' => ?string] paramètres explicites
 * (comme ?stream=...&phase=... de l'API existante). Un paramètre explicite
 * inconnu donne des listes vides, comme l'API d'origine.
 */
function js_context(string $root, array &$st, array $req = []): array
{
    $c = [
        'ok' => true, 'error' => null, 'warnings' => [],
        'streams' => [], 'stream' => null, 'stream_valid' => false, 'stream_source' => null,
        'phases' => [], 'phase' => null, 'phase_valid' => false, 'phase_source' => null,
        'phase_file' => null, 'model' => null, 'model_error' => null,
        'views' => [], 'view' => null, 'view_source' => null, 'view_details' => null,
        'scene' => null, 'scene_source' => null,
        'medias' => [], 'media' => null, 'media_source' => null, 'media_entry' => null,
        'overlays' => array_fill_keys(JS_OVERLAY_KEYS, true), 'overlay_sources' => array_fill_keys(JS_OVERLAY_KEYS, 'default'),
        'prompteur' => null, 'prompteur_source' => null, 'prompteur_scene' => null,
        'theme' => null, 'is_current' => false,
    ];
    if (!is_dir($root)) {
        $c['ok'] = false;
        $c['error'] = 'Dossier des streams introuvable.';
        return $c;
    }
    $c['streams'] = js_streams($root);

    // ---------------------------------------------------------------- stream
    $reqStream = js_str_or_null($req['stream'] ?? null);
    if ($reqStream !== null) {
        $c['stream'] = $reqStream;
        $c['stream_source'] = 'param';
        $c['stream_valid'] = in_array($reqStream, $c['streams'], true);
    } elseif ($c['streams']) {
        $cur = $st['current_stream'];
        if ($cur !== null && in_array($cur, $c['streams'], true)) {
            $c['stream_source'] = 'state';
        } else {
            $cur = $c['streams'][0];
            $st['current_stream'] = $cur;
            $c['stream_source'] = 'fallback';
        }
        $c['stream'] = $cur;
        $c['stream_valid'] = true;
    }
    if (!$c['stream_valid']) {
        return $c;
    }
    $s = $c['stream'];
    $c['is_current'] = $s === $st['current_stream'];
    if (!isset($st['mem'][$s])) $st['mem'][$s] = js_mem_entry();
    $mem = &$st['mem'][$s];
    $phaseFiles = js_phases($root, $s);
    $c['phases'] = array_map('strval', array_keys($phaseFiles));
    $c['medias'] = js_medias($root, $s);

    // ---------------------------------------------------------------- phase
    $reqPhase = js_str_or_null($req['phase'] ?? null);
    if ($reqPhase !== null) {
        $c['phase'] = $reqPhase;
        $c['phase_source'] = 'param';
        $c['phase_valid'] = in_array($reqPhase, $c['phases'], true);
        if ($reqPhase !== $mem['phase']) $c['is_current'] = false;
    } elseif ($c['phases']) {
        $cur = $mem['phase'];
        if ($cur !== null && in_array($cur, $c['phases'], true)) {
            $c['phase_source'] = 'state';
        } else {
            $cur = $c['phases'][0];
            $mem['phase'] = $cur;
            $c['phase_source'] = 'fallback';
        }
        $c['phase'] = $cur;
        $c['phase_valid'] = true;
    }

    $model = null;
    $sc = null;
    if ($c['phase_valid']) {
        $p = $c['phase'];
        $c['phase_file'] = basename($phaseFiles[$p]);
        $model = js_phase_model($phaseFiles[$p], $err);
        $c['model'] = $model;
        if ($model === null) {
            $c['model_error'] = $err;
            $c['warnings'][] = "Fichier de phase illisible ($err).";
        }
        if (!isset($mem['phases'][$p])) $mem['phases'][$p] = ['scene' => null, 'view' => null];
        $pm = &$mem['phases'][$p];

        if ($model !== null) {
            $c['views'] = $model['view_names'];
            // ------------------------------------------------------- scène
            if ($pm['scene'] !== null) {
                foreach ($model['scenes'] as $x) {
                    if ($x['id'] === $pm['scene']) { $sc = $x; break; }
                }
                if ($sc !== null) {
                    $c['scene_source'] = 'state';
                } else {
                    $c['warnings'][] = 'La scène mémorisée n\'existe plus dans la phase.';
                    $pm['scene'] = null;
                }
            }
            if ($sc === null && $model['scenes']) {
                $inferred = null;
                // Vue de référence : vue mémorisée, sinon (V1) la vue de repli d'origine.
                $refView = ($pm['view'] !== null && in_array($pm['view'], $c['views'], true)) ? $pm['view']
                    : (!$model['v2'] ? ($c['views'][0] ?? null) : null);
                if ($refView !== null) {
                    $cands = array_values(array_filter($model['scenes'], fn($x) => $x['view'] === $refView));
                    if (count($cands) > 1 && $mem['media'] !== null) {
                        $byMedia = array_values(array_filter($cands, fn($x) => $x['media_file'] === $mem['media']));
                        if ($byMedia) $cands = $byMedia;
                    }
                    if (count($cands) >= 1 && ($model['v2'] || count($cands) === 1)) $inferred = $cands[0];
                    if (count($cands) > 1 && !$model['v2']) {
                        $c['warnings'][] = 'Plusieurs scènes utilisent la vue courante : scène active indéterminée.';
                    }
                }
                if ($model['v2']) {
                    // V2 : il y a toujours une scène active.
                    $sc = $inferred ?? $model['scenes'][0];
                    $pm['scene'] = $sc['id'];
                    $c['scene_source'] = $inferred ? 'inferred' : 'fallback';
                } elseif ($inferred !== null) {
                    // V1 : scène seulement déduite (rien n'est enregistré).
                    $sc = $inferred;
                    $c['scene_source'] = 'inferred';
                }
            }
            $c['scene'] = $sc;

            // ------------------------------------------------------- vue
            if ($c['views']) {
                if ($pm['view'] !== null && in_array($pm['view'], $c['views'], true)) {
                    $c['view'] = $pm['view'];
                    $c['view_source'] = 'state';
                } else {
                    $v = ($model['v2'] && $sc !== null && in_array($sc['view'], $c['views'], true))
                        ? $sc['view'] : $c['views'][0];
                    $pm['view'] = $v;
                    $c['view'] = $v;
                    $c['view_source'] = 'fallback';
                }
                $c['view_details'] = $model['views'][$c['view']] ?? null;
            }
        }
        unset($pm);
    }

    // ---------------------------------------------------------------- média
    if ($c['medias']) {
        if ($mem['media'] !== null && in_array($mem['media'], $c['medias'], true)) {
            $c['media'] = $mem['media'];
            $c['media_source'] = 'state';
        } else {
            $f = ($model !== null && $model['v2'] && $sc !== null && $sc['media_file'] !== null
                && in_array($sc['media_file'], $c['medias'], true)) ? $sc['media_file'] : $c['medias'][0];
            $mem['media'] = $f;
            $c['media'] = $f;
            $c['media_source'] = 'fallback';
        }
        $c['media_entry'] = js_media_entry_for_file($model, $c['media']);
    }
    unset($mem);

    // ---------------------------------------------------------------- overlays
    foreach (JS_OVERLAY_KEYS as $k) {
        if ($c['is_current'] && array_key_exists($k, $st['overlay_overrides'])) {
            $c['overlays'][$k] = $st['overlay_overrides'][$k];
            $c['overlay_sources'][$k] = 'manual';
        } elseif ($sc !== null) {
            $c['overlays'][$k] = $sc['overlays'][$k];
            $c['overlay_sources'][$k] = 'scene';
        } elseif ($k === 'media') {
            // Fichier V1 sans scène : média affiché s'il appartient à la phase
            // et si la vue courante en affiche un (comportement V1).
            $marker = (string)js_config()['media_view_marker'];
            $c['overlays'][$k] = $c['media_entry'] !== null
                && ($marker === '' || ($c['view'] !== null && stripos($c['view'], $marker) !== false));
        }
    }

    // ---------------------------------------------------------------- prompteur
    if ($model !== null) {
        $ps = null;
        if ($c['is_current'] && $st['prompteur_override'] !== null) {
            foreach ($model['scenes'] as $x) {
                if ($x['id'] === $st['prompteur_override']) { $ps = $x; break; }
            }
            if ($ps !== null) $c['prompteur_source'] = 'manual';
        }
        if ($ps === null && $sc !== null) {
            $ps = $sc;
            $c['prompteur_source'] = 'scene';
        }
        if ($ps !== null) {
            $c['prompteur_scene'] = $ps;
            $c['prompteur'] = $ps['prompteur'] !== '' ? $ps['prompteur'] : null;
        }
    }
    $c['theme'] = ($sc !== null && $sc['theme'] !== '') ? $sc['theme'] : null;
    return $c;
}

/**
 * Applique une scène : vue, média, overlays et prompteur reviennent aux
 * valeurs de la scène (les modifications manuelles sont annulées).
 * $c doit être le contexte du stream et de la phase de la scène.
 */
function js_apply_scene(array &$st, array $c, array $scene): array
{
    $warn = [];
    $s = $c['stream'];
    $p = $c['phase'];
    if (!isset($st['mem'][$s])) $st['mem'][$s] = js_mem_entry();
    $prev = $st['mem'][$s]['phases'][$p]['scene'] ?? null;
    $st['mem'][$s]['phases'][$p] = $st['mem'][$s]['phases'][$p] ?? ['scene' => null, 'view' => null];
    $st['mem'][$s]['phases'][$p]['scene'] = $scene['id'];
    if ($scene['view'] !== '' && in_array($scene['view'], $c['views'], true)) {
        $st['mem'][$s]['phases'][$p]['view'] = $scene['view'];
    } else {
        $warn[] = "La vue « {$scene['view']} » de la scène n'existe pas : vue inchangée.";
    }
    if ($scene['media'] !== '') {
        if ($scene['media_file'] !== null && in_array($scene['media_file'], $c['medias'], true)) {
            $st['mem'][$s]['media'] = $scene['media_file'];
        } else {
            $warn[] = "Le média « {$scene['media']} » de la scène est introuvable dans medias/ : média inchangé.";
        }
    }
    if ($c['is_current']) {
        $st['overlay_overrides'] = [];
        $st['prompteur_override'] = null;
        $st['scene_seq'] = ($st['scene_seq'] + 1) % 1000000000;
    }
    return $warn;
}

/** Après un changement de stream ou de phase : les modifications manuelles ne suivent pas. */
function js_reset_manual(array &$st): void
{
    $st['overlay_overrides'] = [];
    $st['prompteur_override'] = null;
    $st['scene_seq'] = ($st['scene_seq'] + 1) % 1000000000;
}

/** Résumé public d'une scène. */
function js_scene_public(?array $sc, ?array $model = null): ?array
{
    if ($sc === null) return null;
    return [
        'id' => $sc['id'], 'index' => $sc['index'], 'count' => $model ? count($model['scenes']) : null,
        'name' => $sc['name'], 'view' => $sc['view'], 'media' => $sc['media'], 'theme' => $sc['theme'],
        'prompteur' => $sc['prompteur'], 'overlays' => $sc['overlays'], 'id_source' => $sc['id_source'],
    ];
}

/* ==========================================================================
   Validation des références d'une phase (scènes, vues, médias, textes, boxes)
   ========================================================================== */
function js_validate_phase(string $root, string $stream, string $phase): array
{
    $issues = [];
    $add = function (string $level, string $where, string $msg) use (&$issues) {
        $issues[] = ['level' => $level, 'where' => $where, 'message' => $msg];
    };
    $dir = "$root/$stream/phases/$phase";
    $files = array_values(array_filter(js_list($dir), fn($f) => preg_match('/^phase_.*\.json$/i', $f)));
    $legacy = basename((string)js_config()['phase_filename']);
    if (count($files) > 1) $add('warning', $phase, 'plusieurs fichiers phase_*.json : seul ' . basename(js_find_phase_file($dir)) . ' est lu.');
    if ($files && is_file("$dir/$legacy")) $add('warning', $phase, "$legacy est ignoré car un phase_*.json existe.");
    $file = js_find_phase_file($dir);
    if ($file === '') {
        $add('error', $phase, 'aucun fichier de phase.');
        return $issues;
    }
    $m = js_phase_model($file, $err);
    if ($m === null) {
        $add('error', basename($file), "JSON illisible ($err).");
        return $issues;
    }
    $d = $m['data'];
    if (!$m['v2']) $add('info', 'version', 'fichier V1 : identifiants de scène et overlays calculés automatiquement.');
    if (!$m['views']) $add('error', 'views', 'aucune vue.');
    foreach ($m['views'] as $vn => $v) {
        if ($v === null) { $add('error', "vue $vn", 'vue sans détail (liste de noms) : SuperSource impossible.'); continue; }
        if (!is_int($v['transition_rate_ms'] ?? null)) $add('error', "vue $vn", 'transition_rate_ms doit être un entier.');
        if (!is_string($v['transition_easing'] ?? null)) $add('error', "vue $vn", 'transition_easing doit être une chaîne.');
        $boxes = $v['boxes'] ?? null;
        if (!is_array($boxes) || !array_is_list($boxes) || count($boxes) !== 4) {
            $add('error', "vue $vn", 'boxes doit contenir exactement 4 boxes.');
            continue;
        }
        foreach ($boxes as $i => $b) {
            $w = "vue $vn › box " . ($i + 1);
            if (!is_array($b)) { $add('error', $w, 'box invalide.'); continue; }
            if (($b['box'] ?? null) !== $i + 1) $add('error', $w, 'le numéro de box doit être ' . ($i + 1) . '.');
            foreach (JS_BOX_FIELDS as $f) {
                if (!array_key_exists($f, $b)) { $add('error', $w, "propriété « $f » manquante (Companion recevrait une valeur vide)."); continue; }
                $val = $b[$f];
                $okType = match ($f) {
                    'on_air', 'crop_enable' => is_bool($val),
                    'source' => is_string($val) && $val !== '',
                    'box' => is_int($val),
                    default => (is_int($val) || is_float($val)),
                };
                if (!$okType) $add('error', $w, "« $f » a un type incorrect.");
            }
        }
    }
    $sp = $m['speaker'];
    if ($sp === null) $add('error', 'intv1', 'intervenant principal absent.');
    elseif ($sp['box'] === null || $sp['box'] < 1 || $sp['box'] > 4) $add('error', 'intv1', 'box doit être 1 à 4.');
    $medias = js_medias($root, $stream);
    foreach ($m['media'] as $e) {
        if ($e['file'] === '') { $add('error', "média {$e['name']}", 'path vide.'); continue; }
        if (!in_array($e['file'], $medias, true)) $add('error', "média {$e['name']}", "fichier « {$e['file']} » absent de $stream/medias/.");
        $ext = strtolower(pathinfo($e['file'], PATHINFO_EXTENSION));
        if (!in_array($ext, JS_MEDIA_EXTENSIONS, true)) $add('error', "média {$e['name']}", "extension .$ext non prise en charge.");
    }
    if (!$m['scenes']) $add($m['v2'] ? 'error' : 'warning', 'scenes', 'aucune scène.');
    $raw = isset($d['scenes']) && is_array($d['scenes']) ? array_values($d['scenes']) : [];
    $ids = [];
    foreach ($m['scenes'] as $sc) {
        $w = "scène {$sc['id']}";
        $r = $raw[$sc['index'] - 1] ?? [];
        if ($m['v2']) {
            if (!is_string($r['id'] ?? null) || !preg_match(JS_SCENE_ID_RE, $r['id'])) {
                $add('error', "scène n°{$sc['index']}", 'id manquant ou invalide (lettres, chiffres, _ et -, 64 caractères max).');
            } elseif (isset($ids[$r['id']])) {
                $add('error', $w, 'id en double.');
            }
            $ids[$r['id'] ?? ''] = true;
            if (!isset($r['overlays']) || !is_array($r['overlays'])) {
                $add('error', $w, 'bloc overlays manquant.');
            } else {
                foreach (JS_OVERLAY_KEYS as $k) {
                    if (!is_bool($r['overlays'][$k] ?? null)) $add('error', $w, "overlays.$k doit être true ou false.");
                }
                foreach (array_keys($r['overlays']) as $k) {
                    if (!in_array($k, JS_OVERLAY_KEYS, true)) $add('warning', $w, "overlay inconnu « $k » ignoré.");
                }
            }
        }
        if ($sc['name'] === '') $add('warning', $w, 'nom vide.');
        if (!in_array($sc['view'], $m['view_names'], true)) $add('error', $w, "vue « {$sc['view']} » inexistante.");
        if ($sc['media'] !== '' && !isset($m['media'][$sc['media']])) $add('error', $w, "média « {$sc['media']} » inexistant dans la phase.");
        if ($sc['theme'] !== '' && !in_array($sc['theme'], $m['themes'], true)) $add('error', $w, "thème « {$sc['theme']} » inexistant.");
        if ($sc['prompteur'] !== '') {
            if (!preg_match('/\.txt$/i', $sc['prompteur'])) $add('warning', $w, 'le prompteur devrait être un fichier .txt.');
            if (js_prompteur_path($root, $stream, $phase, $sc['prompteur']) === '') {
                $add('error', $w, "fichier prompteur « {$sc['prompteur']} » introuvable.");
            }
        }
        if ($sc['overlays']['media'] && $sc['media'] === '') $add('warning', $w, 'overlay média activé sans média.');
    }
    return $issues;
}
