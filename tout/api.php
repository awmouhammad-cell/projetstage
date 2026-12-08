<?php
/**
 * API principale JustStream — V2.
 *
 * Toutes les actions d'origine sont conservées avec les mêmes noms, les mêmes
 * paramètres et les mêmes réponses (texte brut ou JSON). Nouveautés V2 :
 * scènes, état central (state_current.json), contrôle des overlays, sélection
 * directe (stream_set, phase_set, view_set, media_set), validation.
 * La liste complète des appels est dans COMPANION.md.
 *
 * Paramètres : en GET (comme avant) ou en POST (formulaire ou JSON).
 */

require_once __DIR__ . '/functions.php';

function respond(array $data, int $status = 200): void
{
    http_response_code($status);
    echo json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function respondText(string $text, int $status = 200): void
{
    http_response_code($status);
    header('Content-Type: text/plain; charset=utf-8');
    echo $text;
    exit;
}

/* ---------------------------------------------------------------- paramètres */
function api_param(string $name): string
{
    static $body = null;
    if (isset($_GET[$name]) && is_string($_GET[$name])) return $_GET[$name];
    if (isset($_POST[$name]) && is_string($_POST[$name])) return $_POST[$name];
    if ($body === null) {
        $body = [];
        if (stripos($_SERVER['CONTENT_TYPE'] ?? '', 'application/json') !== false) {
            $d = json_decode((string)file_get_contents('php://input', false, null, 0, 65536), true);
            if (is_array($d)) $body = $d;
        }
    }
    $v = $body[$name] ?? '';
    return is_scalar($v) ? (string)$v : '';
}

/** Comme l'API d'origine : un paramètre vide (empty()) est considéré comme absent. */
function api_opt(string $name): ?string
{
    $v = api_param($name);
    return empty($v) ? null : $v;
}

/* ---------------------------------------------------------------- réponses */
function T(string $text, int $status = 200): array { return ['text', $text, $status]; }
function J(array $data, int $status = 200): array { return ['json', $data, $status]; }
/** Erreur au format texte ($text = true) ou JSON. */
function E(bool $text, string $msg, int $status = 404): array
{
    return $text ? T($msg, $status) : J(['success' => false, 'error' => $msg], $status);
}

function emit(array $r): void
{
    if ($r[0] === 'text') respondText((string)$r[1], $r[2]);
    respond($r[1], $r[2]);
}

/** Valeur scalaire -> texte, comme le transtypage de l'API d'origine (16 -> "16", 17.28 -> "17.28"). */
function scalar_text($v): string
{
    if (is_bool($v)) return $v ? '1' : '';
    return is_scalar($v) ? (string)$v : '';
}

function bool_text($v): string
{
    return $v ? 'true' : 'false';
}

/**
 * Exécute une action sous le verrou de state_current.json. Les valeurs de
 * repli calculées pendant l'action sont enregistrées (comme l'API d'origine).
 * Si l'état ne peut pas être enregistré : les lectures répondent quand même,
 * les actions de modification renvoient une erreur 500.
 */
function run(string $action, callable $fn, bool $writes, bool $text): void
{
    $resp = null;
    try {
        js_state_update(STREAM_ROOT, function (array &$st) use ($fn, &$resp) {
            $resp = $fn($st);
        }, 'api:' . $action);
    } catch (RuntimeException $e) {
        if ($writes && is_dir(STREAM_ROOT)) {
            emit(E($text, 'État non enregistré : ' . $e->getMessage(), 500));
        }
        $st = js_state_load(STREAM_ROOT);
        $resp = $fn($st);
        if (!headers_sent()) header('X-JustStream-Warning: etat non enregistre');
    }
    emit($resp);
}

function ctx(array &$st, bool $withPhase = true): array
{
    return js_context(STREAM_ROOT, $st, [
        'stream' => api_opt('stream'),
        'phase' => $withPhase ? api_opt('phase') : null,
    ]);
}

/** Contrôles d'origine des actions de vue. $mode : 'json' (view_*), 'text' (getters), 'load' (view_load_current). */
function view_chain(array $c, string $mode): ?array
{
    $textErr = $mode === 'text';
    if ($c['stream'] === null) return E($textErr, 'Aucun stream disponible.');
    if (api_opt('phase') === null && !$c['phases']) return E($textErr, 'Aucune phase disponible.');
    if (!$c['views']) return E($mode !== 'load', 'Aucune vue disponible.');
    return null;
}

function media_chain(array $c, bool $text): ?array
{
    if ($c['stream'] === null) return E($text, 'Aucun stream disponible.');
    if (!$c['medias']) return E($text, 'Aucun media disponible.');
    return null;
}

function scene_chain(array $c): ?array
{
    if ($c['stream'] === null) return T('Aucun stream disponible.', 404);
    if (!$c['phase_valid']) return T('Aucune phase disponible.', 404);
    if ($c['model'] === null || !$c['model']['scenes']) return T('Aucune scène disponible.', 404);
    return null;
}

/** Vérifications d'origine avant d'utiliser le fichier média courant. */
function media_file_check(array $c, bool $text): array
{
    $stream = $c['stream'];
    $current = $c['media'];
    $mediaPath = STREAM_ROOT . '/' . $stream . '/medias/' . $current;
    if (!is_file($mediaPath)) return [E($text, 'Le fichier media n existe pas.'), null, null];
    $realPath = realpath($mediaPath);
    $mediaDir = realpath(STREAM_ROOT . '/' . $stream . '/medias');
    if ($realPath === false || $mediaDir === false || strpos($realPath, $mediaDir) !== 0) {
        return [E($text, 'Chemin non autorise.', 403), null, null];
    }
    $extension = strtolower(pathinfo($current, PATHINFO_EXTENSION));
    if (!in_array($extension, JS_MEDIA_EXTENSIONS, true)) {
        return [$text ? T('Extension non prise en charge.', 400)
            : J(['success' => false, 'error' => 'Extension non prise en charge.', 'extension' => $extension], 400), null, null];
    }
    return [null, $realPath, $extension];
}

/** Données complètes de l'état courant (state_get_current, scene_load_current...). */
function state_payload(array $c, array $st, array $extraWarnings = []): array
{
    $m = $c['model'];
    $sc = $c['scene'];
    $me = $c['media_entry'];
    $prompteurFound = null;
    if ($c['prompteur'] !== null && $c['phase_valid']) {
        $prompteurFound = js_prompteur_path(STREAM_ROOT, $c['stream'], $c['phase'], $c['prompteur']) !== '';
    }
    return [
        'success' => true,
        'revision' => $st['revision'],
        'scene_seq' => $st['scene_seq'],
        'updated_at' => $st['updated_at'],
        'stream' => $c['stream'],
        'phase' => $c['phase_valid'] ? $c['phase'] : null,
        'phase_file' => $c['phase_file'],
        'phase_version' => $m['version'] ?? null,
        'is_current' => $c['is_current'],
        'scene' => $sc ? js_scene_public($sc, $m) + ['source' => $c['scene_source']] : null,
        'scenes' => $m ? array_map(fn($x) => ['id' => $x['id'], 'index' => $x['index'], 'name' => $x['name']], $m['scenes']) : [],
        'view' => $c['view'],
        'view_source' => $c['view_source'],
        'view_matches_scene' => $sc ? $sc['view'] === $c['view'] : null,
        'media' => $c['media'] === null ? null : [
            'file' => $c['media'],
            'name' => $me['name'] ?? null,
            'legend' => $me['legend'] ?? null,
            'page' => $me['page'] ?? null,
            'in_phase' => $me !== null,
            'unc' => mediaUncPath($c['stream'], $c['media']),
            'source' => $c['media_source'],
        ],
        'media_matches_scene' => ($sc && $sc['media'] !== '') ? $sc['media_file'] === $c['media'] : null,
        'overlays' => $c['overlays'],
        'overlay_sources' => $c['overlay_sources'],
        'prompteur' => [
            'file' => $c['prompteur'],
            'source' => $c['prompteur_source'],
            'scene' => $c['prompteur_scene']['id'] ?? null,
            'found' => $prompteurFound,
        ],
        'theme' => $c['theme'],
        'speaker' => $m['speaker'] ?? null,
        'warnings' => array_values(array_merge($c['warnings'], $extraWarnings)),
    ];
}

function view_load_payload(array $c): array
{
    $d = $c['view_details'];
    return [
        'view_id' => $c['view'],
        'view_name' => $c['view'],
        'transition_rate_ms' => $d['transition_rate_ms'] ?? null,
        'transition_easing' => $d['transition_easing'] ?? null,
        'boxes' => $d['boxes'] ?? [],
        'view' => $d,
    ];
}

function overlay_keys(string $type): ?array
{
    if ($type === 'all' || $type === 'tout') return JS_OVERLAY_KEYS;
    return in_array($type, JS_OVERLAY_KEYS, true) ? [$type] : null;
}

/* ==========================================================================
   Actions
   ========================================================================== */
$action = api_param('action');
const BOX_FIELD_RE = '/^view_get_box([1-4])_(size|x|y|source|on_air|crop_enable|crop_top|crop_bottom|crop_left|crop_right)$/';

switch (true) {
    // ------------------------------------------------------------ streams
    case $action === 'stream_get_current':
        run($action, function (array &$st) {
            $c = ctx($st, false);
            return $c['stream'] === null ? T('Aucun stream disponible.', 404) : T($c['stream']);
        }, false, true);

    case $action === 'stream_get_next':
    case $action === 'stream_get_previous':
        run($action, function (array &$st) use ($action) {
            $streams = js_streams(STREAM_ROOT);
            if (!$streams) return T('Aucun stream disponible.', 404);
            $new = cycleName($streams, $st['current_stream'], $action === 'stream_get_next' ? 1 : -1);
            if ($new !== $st['current_stream']) {
                $st['current_stream'] = $new;
                js_reset_manual($st);
            }
            js_context(STREAM_ROOT, $st);       // initialise la phase / scène du stream
            return T($new);
        }, true, true);

    case $action === 'stream_set':
        run($action, function (array &$st) {
            $want = api_param('stream');
            $streams = js_streams(STREAM_ROOT);
            if (!$streams) return T('Aucun stream disponible.', 404);
            if (!in_array($want, $streams, true)) return T('Stream introuvable.', 404);
            if ($want !== $st['current_stream']) {
                $st['current_stream'] = $want;
                js_reset_manual($st);
            }
            js_context(STREAM_ROOT, $st);
            return T($want);
        }, true, true);

    // ------------------------------------------------------------ phases
    case $action === 'phase_get_current':
        run($action, function (array &$st) {
            $c = ctx($st, false);
            if ($c['stream'] === null) return T('Aucun stream disponible.', 404);
            if (!$c['phases']) return T('Aucune phase disponible.', 404);
            return T($c['phase']);
        }, false, true);

    case $action === 'phase_get_next':
    case $action === 'phase_get_previous':
    case $action === 'phase_set':
        run($action, function (array &$st) use ($action) {
            $raw = $st;
            $c = ctx($st, false);
            if ($c['stream'] === null) return T('Aucun stream disponible.', 404);
            if (!$c['phases']) return T('Aucune phase disponible.', 404);
            $s = $c['stream'];
            if ($action === 'phase_set') {
                $new = api_param('phase');
                if (!in_array($new, $c['phases'], true)) return T('Phase introuvable.', 404);
            } else {
                $cur = $raw['mem'][$s]['phase'] ?? $c['phase'];
                $new = cycleName($c['phases'], $cur, $action === 'phase_get_next' ? 1 : -1);
            }
            $st['mem'][$s]['phase'] = $new;
            if ($new !== $c['phase'] && $s === $st['current_stream']) js_reset_manual($st);
            js_context(STREAM_ROOT, $st, ['stream' => api_opt('stream')]);   // initialise scène / vue
            return T($new);
        }, true, true);

    // ------------------------------------------------------------ médias
    case $action === 'media_get_current':
        run($action, function (array &$st) {
            $c = ctx($st, false);
            return media_chain($c, true) ?? T($c['media']);
        }, false, true);

    case $action === 'media_get_next':
    case $action === 'media_get_previous':
        run($action, function (array &$st) use ($action) {
            $raw = $st;
            $c = ctx($st, false);
            if ($e = media_chain($c, true)) return $e;
            $cur = $raw['mem'][$c['stream']]['media'] ?? $c['media'];
            $new = cycleName($c['medias'], $cur, $action === 'media_get_next' ? 1 : -1);
            $st['mem'][$c['stream']]['media'] = $new;
            return T($new);
        }, true, true);

    case $action === 'media_set':
        run($action, function (array &$st) {
            $c = ctx($st);
            if ($e = media_chain($c, true)) return $e;
            $want = api_param('media');
            $file = in_array($want, $c['medias'], true) ? $want : null;
            if ($file === null && $c['model'] !== null && isset($c['model']['media'][$want])) {
                $f = $c['model']['media'][$want]['file'];
                $file = in_array($f, $c['medias'], true) ? $f : null;
            }
            if ($file === null) return T('Media introuvable.', 404);
            $st['mem'][$c['stream']]['media'] = $file;
            return T($file);
        }, true, true);

    case $action === 'media_open_current':
        run($action, function (array &$st) {
            $c = ctx($st, false);
            if ($e = media_chain($c, false)) return $e;
            [$err, $realPath, $extension] = media_file_check($c, false);
            if ($err) return $err;
            $windowsPath = str_replace('/', '\\', str_replace(LINUX_PATH_PREFIX, WINDOWS_PATH_PREFIX, $realPath));
            $commandFile = STREAM_ROOT . '/command.txt';
            if (!js_write_atomic($commandFile, $windowsPath)) {
                @file_put_contents($commandFile, $windowsPath);
            }
            return J([
                'success' => true,
                'stream' => $c['stream'],
                'media' => $c['media'],
                'path_linux' => $realPath,
                'path_windows' => $windowsPath,
                'extension' => $extension,
                'command_file' => $commandFile,
                'message' => 'Chemin ecrit dans command.txt. Le script PowerShell sur Windows va ouvrir le fichier.',
            ]);
        }, true, false);

    case $action === 'media_get_unc':
    case $action === 'media_get_command':
        run($action, function (array &$st) use ($action) {
            $c = ctx($st, false);
            if ($e = media_chain($c, true)) return $e;
            [$err] = media_file_check($c, true);
            if ($err) return $err;
            $unc = mediaUncPath($c['stream'], $c['media']);
            return T($action === 'media_get_unc' ? $unc : "Start-Process -FilePath '$unc'");
        }, false, true);

    // ------------------------------------------------------------ vues
    case $action === 'view_get_current':
        run($action, function (array &$st) {
            $c = ctx($st);
            return view_chain($c, 'json') ?? T($c['view']);
        }, false, true);

    case $action === 'view_next':
    case $action === 'view_previous':
    case $action === 'view_set':
        run($action, function (array &$st) use ($action) {
            $raw = $st;
            $c = ctx($st);
            if ($e = view_chain($c, 'json')) return $e;
            if (!$c['phase_valid']) return T('Aucune vue disponible.', 404);
            $s = $c['stream'];
            $p = $c['phase'];
            if ($action === 'view_set') {
                $new = api_param('view');
                if (!in_array($new, $c['views'], true)) return T('Vue introuvable.', 404);
            } else {
                $cur = $raw['mem'][$s]['phases'][$p]['view'] ?? $c['view'];
                $new = cycleName($c['views'], $cur, $action === 'view_next' ? 1 : -1);
            }
            $st['mem'][$s]['phases'][$p]['view'] = $new;
            return T($new);
        }, true, true);

    case $action === 'view_load_current':
        run($action, function (array &$st) {
            $c = ctx($st);
            if ($e = view_chain($c, 'load')) return $e;
            if ($c['view_details'] === null) return E(false, 'Vue introuvable.');
            return J(['success' => true] + view_load_payload($c));
        }, false, false);

    case preg_match(BOX_FIELD_RE, $action, $bm) === 1:
        run($action, function (array &$st) use ($bm) {
            $c = ctx($st);
            if ($e = view_chain($c, 'text')) return $e;
            $n = (int)$bm[1];
            $f = $bm[2];
            $b = $c['view_details']['boxes'][$n - 1] ?? null;
            if (!is_array($b)) return T("Box $n introuvable.", 404);
            if ($f === 'on_air' || $f === 'crop_enable') return T(bool_text($b[$f] ?? false));
            return T(scalar_text($b[$f] ?? ''));
        }, false, true);

    case $action === 'view_get_transition_rate_ms':
    case $action === 'view_get_transition_easing':
        run($action, function (array &$st) use ($action) {
            $c = ctx($st);
            if ($e = view_chain($c, 'text')) return $e;
            if ($c['view_details'] === null) return T('Vue introuvable.', 404);
            return T(scalar_text($c['view_details'][substr($action, 9)] ?? ''));
        }, false, true);

    // ------------------------------------------------------------ scènes (V2)
    case $action === 'scene_get_current':
    case $action === 'scene_get_name':
        run($action, function (array &$st) use ($action) {
            $c = ctx($st);
            if ($e = scene_chain($c)) return $e;
            if ($c['scene'] === null) return T('Aucune scène active.', 404);
            return T($action === 'scene_get_current' ? $c['scene']['id'] : $c['scene']['name']);
        }, false, true);

    case $action === 'scene_next':
    case $action === 'scene_previous':
    case $action === 'scene_set':
        run($action, function (array &$st) use ($action) {
            $c = ctx($st);
            if ($e = scene_chain($c)) return $e;
            $scenes = $c['model']['scenes'];
            if ($action === 'scene_set') {
                $target = js_find_scene($c['model'], api_param('scene'));
                if ($target === null) return T('Scène introuvable.', 404);
            } else {
                $ids = array_column($scenes, 'id');
                $i = $c['scene'] ? array_search($c['scene']['id'], $ids, true) : false;
                $n = count($ids);
                $i = $i === false ? ($action === 'scene_next' ? 0 : $n - 1)
                    : ($i + ($action === 'scene_next' ? 1 : -1) + $n) % $n;
                $target = $scenes[$i];
            }
            js_apply_scene($st, $c, $target);
            return T($target['id']);
        }, true, true);

    case $action === 'scene_load_current':
        run($action, function (array &$st) {
            $c = ctx($st);
            if ($c['stream'] === null) return E(false, 'Aucun stream disponible.');
            if (!$c['phase_valid']) return E(false, 'Aucune phase disponible.');
            if ($c['model'] === null || !$c['model']['scenes']) return E(false, 'Aucune scène disponible.');
            $target = $c['scene'] ?? $c['model']['scenes'][0];
            $warn = js_apply_scene($st, $c, $target);
            $c = ctx($st);
            return J(state_payload($c, $st, $warn) + view_load_payload($c));
        }, true, false);

    case $action === 'state_get_current':
        run($action, function (array &$st) {
            $c = ctx($st);
            if (!$c['ok']) return E(api_param('format') === 'text', 'Dossier des streams introuvable.');
            if ($c['stream'] === null) return E(api_param('format') === 'text', 'Aucun stream disponible.');
            $p = state_payload($c, $st);
            if (api_param('format') !== 'text') return J($p);
            $field = api_param('field');
            $values = [
                'stream' => $p['stream'], 'phase' => $p['phase'],
                'scene' => $p['scene']['id'] ?? '', 'scene_name' => $p['scene']['name'] ?? '',
                'scene_index' => $p['scene']['index'] ?? '', 'scene_count' => count($p['scenes']),
                'view' => $p['view'], 'media' => $p['media']['file'] ?? '', 'media_name' => $p['media']['name'] ?? '',
                'media_legend' => $p['media']['legend'] ?? '', 'theme' => $p['theme'],
                'prompteur' => $p['prompteur']['file'], 'speaker' => $p['speaker']['name'] ?? '',
                'speaker_function' => $p['speaker']['function'] ?? '', 'revision' => $p['revision'],
                'view_matches_scene' => $p['view_matches_scene'] === null ? '' : bool_text($p['view_matches_scene']),
            ];
            foreach (JS_OVERLAY_KEYS as $k) $values['overlay_' . $k] = bool_text($p['overlays'][$k]);
            if (!array_key_exists($field, $values)) return T('Champ inconnu.', 400);
            return T(scalar_text($values[$field]));
        }, false, api_param('format') === 'text');

    // ------------------------------------------------------------ overlays (V2)
    case $action === 'overlay_get':
    case $action === 'overlay_show':
    case $action === 'overlay_hide':
    case $action === 'overlay_toggle':
    case $action === 'overlay_reset':
        run($action, function (array &$st) use ($action) {
            $type = api_param('type');
            if ($action === 'overlay_reset' && $type === '') $type = 'all';
            $keys = overlay_keys($type);
            if ($keys === null) return T('Overlay inconnu.', 400);
            $c = js_context(STREAM_ROOT, $st);       // toujours la sélection courante
            if ($c['stream'] === null) return T('Aucun stream disponible.', 404);
            if ($action === 'overlay_get') {
                return count($keys) === 1 ? T(bool_text($c['overlays'][$keys[0]])) : J(['success' => true, 'overlays' => $c['overlays']]);
            }
            $anyVisible = (bool)array_filter(array_intersect_key($c['overlays'], array_flip($keys)));
            foreach ($keys as $k) {
                if ($action === 'overlay_reset') {
                    unset($st['overlay_overrides'][$k]);
                    continue;
                }
                $v = match ($action) {
                    'overlay_show' => true,
                    'overlay_hide' => false,
                    default => count($keys) === 1 ? !$c['overlays'][$k] : !$anyVisible,
                };
                $st['overlay_overrides'][$k] = $v;
            }
            $c = js_context(STREAM_ROOT, $st);
            if (count($keys) === 1) return T(bool_text($c['overlays'][$keys[0]]));
            return T(bool_text((bool)array_filter($c['overlays'])));
        }, $action !== 'overlay_get', true);

    // ------------------------------------------------------------ données JSON d'origine
    case $action === 'streams':
        if (!streamRootExists()) {
            respond(['success' => false, 'error' => 'Dossier des streams introuvable.', 'configured_path' => STREAM_ROOT, 'streams' => []], 404);
        }
        $streams = getStreams();
        foreach ($streams as &$stream) {
            unset($stream['path']);
            foreach ($stream['phases'] as &$phase) {
                unset($phase['file'], $phase['data']);
            }
            unset($phase);
        }
        unset($stream);
        respond(['success' => true, 'count' => count($streams), 'streams' => $streams]);

    case $action === 'phase':
        $streamName = api_param('stream');
        $phaseId = api_param('phase');
        if (!preg_match('/^[a-zA-Z0-9_-]+$/', $streamName) || !preg_match('/^[a-zA-Z0-9_-]+$/', $phaseId)) {
            respond(['success' => false, 'error' => 'Parametres invalides.'], 400);
        }
        $phasePath = getPhaseFilePath($streamName, $phaseId);   // même règle que toutes les autres actions
        if ($phasePath === '') {
            respond(['success' => false, 'error' => 'Phase introuvable.'], 404);
        }
        $content = (string)file_get_contents($phasePath);
        if (strncmp($content, "\xEF\xBB\xBF", 3) === 0) $content = substr($content, 3);
        $data = json_decode($content, true);
        if (!is_array($data)) {
            respond(['success' => false, 'error' => 'Le JSON de cette phase est invalide.'], 422);
        }
        respond(['success' => true, 'stream' => $streamName, 'phase' => $phaseId, 'data' => $data]);

    case $action === 'phase_validate':
        $streamName = api_param('stream');
        $phaseId = api_param('phase');
        if (!in_array($streamName, getAllStreams(), true)) {
            respond(['success' => false, 'error' => 'Stream introuvable.'], 404);
        }
        $ids = $phaseId !== '' ? [$phaseId] : getAllPhases($streamName);
        $report = [];
        $errors = 0;
        foreach ($ids as $pid) {
            if (!in_array($pid, getAllPhases($streamName), true)) {
                respond(['success' => false, 'error' => 'Phase introuvable.'], 404);
            }
            $issues = js_validate_phase(STREAM_ROOT, $streamName, $pid);
            $errors += count(array_filter($issues, fn($i) => $i['level'] === 'error'));
            $report[$pid] = $issues;
        }
        respond(['success' => true, 'valid' => $errors === 0, 'errors' => $errors, 'stream' => $streamName, 'phases' => $report]);

    case $action === 'imports':
        respond(['success' => true, 'imports' => getImports()]);

    default:
        respond(['success' => false, 'error' => 'Action inconnue.'], 400);
}
