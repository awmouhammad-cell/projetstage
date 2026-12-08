<?php
/**
 * Fonctions de l'API principale JustStream (V2).
 *
 * Les noms et signatures des fonctions d'origine sont conservés (index.php et
 * tout script existant continuent de fonctionner), mais :
 *  - la recherche du fichier de phase suit une règle unique
 *    (js_find_phase_file : premier phase_*.json, sinon PHASE_FILENAME) ;
 *  - l'état de sélection est lu et écrit dans state_current.json (source
 *    unique, verrouillée, écriture atomique). Les anciens fichiers d'état ne
 *    sont plus que des copies de compatibilité.
 */

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/juststream_state.php';

// Valeurs par défaut des réglages ajoutés en V2 (modifiables dans config.php).
defined('MEDIA_UNC_HOST') || define('MEDIA_UNC_HOST', '10.1.1.94');
defined('MEDIA_UNC_SHARE') || define('MEDIA_UNC_SHARE', 'Stream');
defined('LEGACY_STATE_MIRROR') || define('LEGACY_STATE_MIRROR', true);
defined('PROMPTEUR_TEXT_DIRS') || define('PROMPTEUR_TEXT_DIRS', ['{stream}/prompteur', '{stream}/phases/{phase}', '{stream}']);

js_config([
    'phase_filename' => PHASE_FILENAME,
    'legacy_mirror' => LEGACY_STATE_MIRROR,
    'text_dirs' => PROMPTEUR_TEXT_DIRS,
]);

function streamRootExists(): bool
{
    return is_dir(STREAM_ROOT);
}

function getStreams(): array
{
    if (!streamRootExists()) {
        return [];
    }
    $streams = [];
    foreach (js_streams(STREAM_ROOT) as $name) {
        $path = STREAM_ROOT . '/' . $name;
        $streams[] = ['name' => $name, 'path' => $path, 'phases' => getPhases($path)];
    }
    return $streams;
}

/** Phases d'un stream (règle de recherche unique : phase_*.json puis PHASE_FILENAME). */
function getPhases(string $streamPath): array
{
    $phasesPath = $streamPath . '/phases';
    $phases = [];
    foreach (js_list($phasesPath) as $entry) {
        $phaseDir = $phasesPath . '/' . $entry;
        if (!is_dir($phaseDir)) {
            continue;
        }
        $jsonPath = js_find_phase_file($phaseDir);
        if ($jsonPath === '') {
            continue;
        }
        $content = @file_get_contents($jsonPath);
        if (is_string($content) && strncmp($content, "\xEF\xBB\xBF", 3) === 0) {
            $content = substr($content, 3);
        }
        $data = json_decode((string)$content, true);
        $phases[] = [
            'id' => $entry,
            'file' => $jsonPath,
            'valid' => is_array($data),
            'data' => is_array($data) ? $data : [],
            'error' => json_last_error() === JSON_ERROR_NONE ? null : json_last_error_msg(),
        ];
    }
    usort($phases, fn($a, $b) => strnatcasecmp($a['id'], $b['id']));
    return $phases;
}

function getImports(): array
{
    if (!is_file(IMPORTS_FILE)) {
        return [];
    }
    $data = json_decode(file_get_contents(IMPORTS_FILE), true);
    return is_array($data) && isset($data['imports']) && is_array($data['imports']) ? $data['imports'] : [];
}

/* ---------------------------------------------------------------- état central */

/** Chemin du fichier d'état central (V2). */
function getStateFilePath(): string
{
    return STREAM_ROOT . '/' . JS_STATE_FILE;
}

function centralState(): array
{
    return js_state_load(STREAM_ROOT);
}

function updateCentralState(callable $fn, string $by): array
{
    return js_state_update(STREAM_ROOT, $fn, $by);
}

function getCurrentState(): ?array
{
    $st = centralState();
    return $st['current_stream'] !== null ? ['current_stream' => $st['current_stream']] : null;
}

function saveCurrentState(string $streamName): void
{
    updateCentralState(function (array &$st) use ($streamName) {
        if ($st['current_stream'] !== $streamName) {
            $st['current_stream'] = $streamName;
            js_reset_manual($st);
        }
    }, 'functions:saveCurrentState');
}

function getAllStreams(): array
{
    return js_streams(STREAM_ROOT);
}

/** Élément suivant / précédent (comportement d'origine : valeur inconnue -> premier / dernier). */
function cycleName(array $list, ?string $current, int $dir): string
{
    if (!$list) {
        return '';
    }
    $current = $current ?? $list[0];
    $i = array_search($current, $list, true);
    if ($i === false) {
        $i = $dir > 0 ? 0 : count($list) - 1;
    } else {
        $i = ($i + $dir + count($list)) % count($list);
    }
    return $list[$i];
}

function getNextStreamName(): string
{
    return cycleName(getAllStreams(), centralState()['current_stream'], 1);
}

function getPreviousStreamName(): string
{
    return cycleName(getAllStreams(), centralState()['current_stream'], -1);
}

function getAllPhases(string $streamName): array
{
    return in_array($streamName, getAllStreams(), true)
        ? array_map('strval', array_keys(js_phases(STREAM_ROOT, $streamName))) : [];
}

function getNextPhaseName(string $streamName): string
{
    return cycleName(getAllPhases($streamName), centralState()['mem'][$streamName]['phase'] ?? null, 1);
}

function getPreviousPhaseName(string $streamName): string
{
    return cycleName(getAllPhases($streamName), centralState()['mem'][$streamName]['phase'] ?? null, -1);
}

function getPhaseStateFilePath(string $streamName): string
{
    return getStateFilePath();
}

function getCurrentPhaseState(string $streamName): ?array
{
    $p = centralState()['mem'][$streamName]['phase'] ?? null;
    return $p !== null ? ['current_phase' => $p] : null;
}

function saveCurrentPhaseState(string $streamName, string $phaseName): void
{
    updateCentralState(function (array &$st) use ($streamName, $phaseName) {
        $st['mem'][$streamName] = $st['mem'][$streamName] ?? js_mem_entry();
        if ($st['mem'][$streamName]['phase'] !== $phaseName) {
            $st['mem'][$streamName]['phase'] = $phaseName;
            if ($st['current_stream'] === $streamName) js_reset_manual($st);
        }
    }, 'functions:saveCurrentPhaseState');
}

function getAllMedias(string $streamName): array
{
    return in_array($streamName, getAllStreams(), true) ? js_medias(STREAM_ROOT, $streamName) : [];
}

function getNextMediaName(string $streamName): string
{
    return cycleName(getAllMedias($streamName), centralState()['mem'][$streamName]['media'] ?? null, 1);
}

function getPreviousMediaName(string $streamName): string
{
    return cycleName(getAllMedias($streamName), centralState()['mem'][$streamName]['media'] ?? null, -1);
}

function getMediaStateFilePath(string $streamName): string
{
    return getStateFilePath();
}

function getCurrentMediaState(string $streamName): ?array
{
    $m = centralState()['mem'][$streamName]['media'] ?? null;
    return $m !== null ? ['current_media' => $m] : null;
}

function saveCurrentMediaState(string $streamName, string $mediaName): void
{
    updateCentralState(function (array &$st) use ($streamName, $mediaName) {
        $st['mem'][$streamName] = $st['mem'][$streamName] ?? js_mem_entry();
        $st['mem'][$streamName]['media'] = $mediaName;
    }, 'functions:saveCurrentMediaState');
}

/** Fichier de la phase (règle unique, identique pour toutes les actions et tous les modules). */
function getPhaseFilePath(string $streamName, string $phaseId): string
{
    if (!js_is_entry_name($streamName) || !js_is_entry_name($phaseId)) {
        return '';
    }
    $phaseDir = STREAM_ROOT . '/' . $streamName . '/phases/' . $phaseId;
    return is_dir($phaseDir) ? js_find_phase_file($phaseDir) : '';
}

/** Phase utilisée quand $phaseId est vide : la phase courante du stream (corrige l'ancien state_view.json du stream). */
function resolvePhaseId(string $streamName, string $phaseId): string
{
    if ($phaseId !== '') {
        return $phaseId;
    }
    $p = centralState()['mem'][$streamName]['phase'] ?? null;
    $phases = getAllPhases($streamName);
    return ($p !== null && in_array($p, $phases, true)) ? $p : ($phases[0] ?? '');
}

function getViewStateFilePath(string $streamName, string $phaseId = ''): string
{
    return getStateFilePath();
}

function getCurrentViewState(string $streamName, string $phaseId = ''): ?array
{
    $phaseId = resolvePhaseId($streamName, $phaseId);
    $v = centralState()['mem'][$streamName]['phases'][$phaseId]['view'] ?? null;
    return $v !== null ? ['current_view' => $v] : null;
}

function saveCurrentViewState(string $streamName, string $viewName, string $phaseId = ''): void
{
    $phaseId = resolvePhaseId($streamName, $phaseId);
    if ($phaseId === '') {
        return;
    }
    updateCentralState(function (array &$st) use ($streamName, $viewName, $phaseId) {
        $st['mem'][$streamName] = $st['mem'][$streamName] ?? js_mem_entry();
        $pm = $st['mem'][$streamName]['phases'][$phaseId] ?? ['scene' => null, 'view' => null];
        $pm['view'] = $viewName;
        $st['mem'][$streamName]['phases'][$phaseId] = $pm;
    }, 'functions:saveCurrentViewState');
}

function getAllViews(string $streamName, string $phaseId): array
{
    $file = getPhaseFilePath($streamName, $phaseId);
    $m = $file !== '' ? js_phase_model($file) : null;
    return $m ? $m['view_names'] : [];
}

function getNextViewName(string $streamName, string $phaseId): string
{
    $st = getCurrentViewState($streamName, $phaseId);
    return cycleName(getAllViews($streamName, $phaseId), $st['current_view'] ?? null, 1);
}

function getPreviousViewName(string $streamName, string $phaseId): string
{
    $st = getCurrentViewState($streamName, $phaseId);
    return cycleName(getAllViews($streamName, $phaseId), $st['current_view'] ?? null, -1);
}

function getViewDetails(string $streamName, string $phaseId, string $viewName): ?array
{
    $file = getPhaseFilePath($streamName, $phaseId);
    $m = $file !== '' ? js_phase_model($file) : null;
    return $m['views'][$viewName] ?? null;
}

/** Chemin UNC d'un média (hôte et partage configurables, mêmes valeurs par défaut qu'avant). */
function mediaUncPath(string $streamName, string $file): string
{
    return '\\\\' . MEDIA_UNC_HOST . '\\' . MEDIA_UNC_SHARE . '\\' . $streamName . '\\medias\\' . $file;
}
