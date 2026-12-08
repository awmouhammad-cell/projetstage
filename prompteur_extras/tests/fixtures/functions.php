<?php

require_once __DIR__ . '/config.php';

/**
 * Vérifie que le dossier des streams existe.
 */
function streamRootExists(): bool
{
    return is_dir(STREAM_ROOT);
}

/**
 * Retourne les dossiers de streams (tous les dossiers sauf state.json).
 */
function getStreams(): array
{
    if (!streamRootExists()) {
        return [];
    }

    $streams = [];

    foreach (scandir(STREAM_ROOT) as $entry) {
        if ($entry === '.' || $entry === '..') {
            continue;
        }

        // Exclure le fichier d'état
        if ($entry === 'state.json') {
            continue;
        }

        $path = STREAM_ROOT . '/' . $entry;

        if (is_dir($path)) {
            $streams[] = [
                'name' => $entry,
                'path' => $path,
                'phases' => getPhases($path),
            ];
        }
    }

    usort($streams, fn($a, $b) => strnatcasecmp($a['name'], $b['name']));

    return $streams;
}

/**
 * Recherche les fichiers phase.json dans phases/p01, phases/p02...
 */
function getPhases(string $streamPath): array
{
    $phasesPath = $streamPath . '/phases';

    if (!is_dir($phasesPath)) {
        return [];
    }

    $phases = [];

    foreach (scandir($phasesPath) as $entry) {
        if ($entry === '.' || $entry === '..') {
            continue;
        }

        $phaseDir = $phasesPath . '/' . $entry;

        if (!is_dir($phaseDir)) {
            continue;
        }

        // Cherche les fichiers phase*.json dans le dossier de phase
        $jsonPath = '';
        foreach (scandir($phaseDir) as $file) {
            if (preg_match('/^phase_.*\.json$/i', $file)) {
                $jsonPath = $phaseDir . '/' . $file;
                break;
            }
        }

        if (empty($jsonPath) || !is_file($jsonPath)) {
            continue;
        }

        $content = file_get_contents($jsonPath);
        $data = json_decode($content, true);

        $phases[] = [
            'id' => $entry,
            'file' => $jsonPath,
            'valid' => is_array($data),
            'data' => is_array($data) ? $data : [],
            'error' => json_last_error() === JSON_ERROR_NONE
                ? null
                : json_last_error_msg(),
        ];
    }

    usort($phases, fn($a, $b) => strnatcasecmp($a['id'], $b['id']));

    return $phases;
}

/**
 * Lit la liste des imports enregistrés par le site.
 */
function getImports(): array
{
    if (!is_file(IMPORTS_FILE)) {
        return [];
    }

    $data = json_decode(file_get_contents(IMPORTS_FILE), true);

    return is_array($data) && isset($data['imports'])
        && is_array($data['imports'])
        ? $data['imports']
        : [];
}

/**
 * Retourne le chemin du fichier d'état.
 */
function getStateFilePath(): string
{
    return STREAM_ROOT . '/state.json';
}

/**
 * Lit l'état actuel depuis le fichier d'état.
 * Retourne un tableau avec 'current_stream' ou null si inexistant.
 */
function getCurrentState(): ?array
{
    $statePath = getStateFilePath();
    
    if (!is_file($statePath)) {
        return null;
    }
    
    $content = file_get_contents($statePath);
    $data = json_decode($content, true);
    
    return is_array($data) ? $data : null;
}

/**
 * Sauvegarde le stream actuel dans le fichier d'état.
 */
function saveCurrentState(string $streamName): void
{
    $statePath = getStateFilePath();
    $data = ['current_stream' => $streamName];
    file_put_contents($statePath, json_encode($data, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT));
}

/**
 * Retourne la liste dynamique de tous les streams (noms triés).
 */
function getAllStreams(): array
{
    $streams = getStreams();
    return array_column($streams, 'name');
}

/**
 * Retourne le nom du stream suivant (boucle au début si fin de liste).
 */
function getNextStreamName(): string
{
    $streams = getAllStreams();
    if (empty($streams)) {
        return '';
    }
    
    $state = getCurrentState();
    $current = $state['current_stream'] ?? $streams[0];
    $index = array_search($current, $streams, true);
    
    // Si le stream actuel n'est plus dans la liste, prendre le premier
    if ($index === false) {
        $index = 0;
    } else {
        $index++;
    }
    
    // Boucle au début si fin de liste
    if ($index >= count($streams)) {
        $index = 0;
    }
    
    return $streams[$index];
}

/**
 * Retourne le nom du stream précédent (boucle à la fin si début de liste).
 */
function getPreviousStreamName(): string
{
    $streams = getAllStreams();
    if (empty($streams)) {
        return '';
    }
    
    $state = getCurrentState();
    $current = $state['current_stream'] ?? $streams[0];
    $index = array_search($current, $streams, true);
    
    // Si le stream actuel n'est plus dans la liste, prendre le dernier
    if ($index === false) {
        $index = count($streams) - 1;
    } else {
        $index--;
    }
    
    // Boucle à la fin si début de liste
    if ($index < 0) {
        $index = count($streams) - 1;
    }
    
    return $streams[$index];
}

/**
 * Retourne la liste dynamique de toutes les phases pour un stream donné (IDs triés).
 */
function getAllPhases(string $streamName): array
{
    $streams = getStreams();
    $stream = null;
    
    foreach ($streams as $s) {
        if ($s['name'] === $streamName) {
            $stream = $s;
            break;
        }
    }
    
    if ($stream === null) {
        return [];
    }
    
    return array_column($stream['phases'], 'id');
}

/**
 * Retourne le nom de la phase suivante (boucle au début si fin de liste).
 */
function getNextPhaseName(string $streamName): string
{
    $phases = getAllPhases($streamName);
    if (empty($phases)) {
        return '';
    }
    
    $state = getCurrentPhaseState($streamName);
    $current = $state['current_phase'] ?? $phases[0];
    $index = array_search($current, $phases, true);
    
    // Si la phase actuelle n'est plus dans la liste, prendre la première
    if ($index === false) {
        $index = 0;
    } else {
        $index++;
    }
    
    // Boucle au début si fin de liste
    if ($index >= count($phases)) {
        $index = 0;
    }
    
    return $phases[$index];
}

/**
 * Retourne le nom de la phase précédente (boucle à la fin si début de liste).
 */
function getPreviousPhaseName(string $streamName): string
{
    $phases = getAllPhases($streamName);
    if (empty($phases)) {
        return '';
    }
    
    $state = getCurrentPhaseState($streamName);
    $current = $state['current_phase'] ?? $phases[0];
    $index = array_search($current, $phases, true);
    
    // Si la phase actuelle n'est plus dans la liste, prendre la dernière
    if ($index === false) {
        $index = count($phases) - 1;
    } else {
        $index--;
    }
    
    // Boucle à la fin si début de liste
    if ($index < 0) {
        $index = count($phases) - 1;
    }
    
    return $phases[$index];
}

/**
 * Retourne le chemin du fichier d'état des phases pour un stream donné.
 */
function getPhaseStateFilePath(string $streamName): string
{
    return STREAM_ROOT . '/' . $streamName . '/state.json';
}

/**
 * Lit l'état actuel des phases depuis le fichier d'état du stream.
 */
function getCurrentPhaseState(string $streamName): ?array
{
    $statePath = getPhaseStateFilePath($streamName);
    
    if (!is_file($statePath)) {
        return null;
    }
    
    $content = file_get_contents($statePath);
    $data = json_decode($content, true);
    
    return is_array($data) ? $data : null;
}

/**
 * Sauvegarde la phase actuelle dans le fichier d'état du stream.
 */
function saveCurrentPhaseState(string $streamName, string $phaseName): void
{
    $statePath = getPhaseStateFilePath($streamName);
    $data = ['current_phase' => $phaseName];
    file_put_contents($statePath, json_encode($data, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT));
}

/**
 * Retourne la liste dynamique de tous les médias pour un stream donné (noms triés).
 */
function getAllMedias(string $streamName): array
{
    $mediaPath = STREAM_ROOT . '/' . $streamName . '/medias';
    
    if (!is_dir($mediaPath)) {
        return [];
    }
    
    $medias = [];
    
    foreach (scandir($mediaPath) as $entry) {
        if ($entry === '.' || $entry === '..') {
            continue;
        }
        
        $path = $mediaPath . '/' . $entry;
        
        if (is_file($path)) {
            $medias[] = $entry;
        }
    }
    
    usort($medias, fn($a, $b) => strnatcasecmp($a, $b));
    
    return $medias;
}

/**
 * Retourne le nom du média suivant (boucle au début si fin de liste).
 */
function getNextMediaName(string $streamName): string
{
    $medias = getAllMedias($streamName);
    if (empty($medias)) {
        return '';
    }
    
    $state = getCurrentMediaState($streamName);
    $current = $state['current_media'] ?? $medias[0];
    $index = array_search($current, $medias, true);
    
    // Si le média actuel n'est plus dans la liste, prendre le premier
    if ($index === false) {
        $index = 0;
    } else {
        $index++;
    }
    
    // Boucle au début si fin de liste
    if ($index >= count($medias)) {
        $index = 0;
    }
    
    return $medias[$index];
}

/**
 * Retourne le nom du média précédent (boucle à la fin si début de liste).
 */
function getPreviousMediaName(string $streamName): string
{
    $medias = getAllMedias($streamName);
    if (empty($medias)) {
        return '';
    }
    
    $state = getCurrentMediaState($streamName);
    $current = $state['current_media'] ?? $medias[0];
    $index = array_search($current, $medias, true);
    
    // Si le média actuel n'est plus dans la liste, prendre le dernier
    if ($index === false) {
        $index = count($medias) - 1;
    } else {
        $index--;
    }
    
    // Boucle à la fin si début de liste
    if ($index < 0) {
        $index = count($medias) - 1;
    }
    
    return $medias[$index];
}

/**
 * Retourne le chemin du fichier d'état des médias pour un stream donné.
 */
function getMediaStateFilePath(string $streamName): string
{
    return STREAM_ROOT . '/' . $streamName . '/state_media.json';
}

/**
 * Lit l'état actuel des médias depuis le fichier d'état du stream.
 */
function getCurrentMediaState(string $streamName): ?array
{
    $statePath = getMediaStateFilePath($streamName);
    
    if (!is_file($statePath)) {
        return null;
    }
    
    $content = file_get_contents($statePath);
    $data = json_decode($content, true);
    
    return is_array($data) ? $data : null;
}

/**
 * Sauvegarde le média actuel dans le fichier d'état du stream.
 */
function saveCurrentMediaState(string $streamName, string $mediaName): void
{
    $statePath = getMediaStateFilePath($streamName);
    $data = ['current_media' => $mediaName];
    file_put_contents($statePath, json_encode($data, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT));
}

/**
 * Retourne le chemin du fichier de phase dans un dossier de phase.
 * Cherche les fichiers phase*.json.
 */
function getPhaseFilePath(string $streamName, string $phaseId): string
{
    $phaseDir = STREAM_ROOT . '/' . $streamName . '/phases/' . $phaseId;
    
    if (!is_dir($phaseDir)) {
        return '';
    }
    
    // Cherche d'abord phase.json
    $phasePath = $phaseDir . '/' . PHASE_FILENAME;
    if (is_file($phasePath)) {
        return $phasePath;
    }
    
    // Cherche les fichiers phase_*.json
    foreach (scandir($phaseDir) as $entry) {
        if (preg_match('/^phase_.*\.json$/i', $entry)) {
            return $phaseDir . '/' . $entry;
        }
    }
    
    return '';
}


/**
 * Retourne le chemin du fichier d'état des vues pour un stream et une phase donnés.
 */
function getViewStateFilePath(string $streamName, string $phaseId = ''): string
{
    if (!empty($phaseId)) {
        return STREAM_ROOT . '/' . $streamName . '/phases/' . $phaseId . '/state_view.json';
    }
    return STREAM_ROOT . '/' . $streamName . '/state_view.json';
}

/**
 * Lit l'état actuel des vues depuis le fichier d'état de la phase.
 */
function getCurrentViewState(string $streamName, string $phaseId = ''): ?array
{
    $statePath = getViewStateFilePath($streamName, $phaseId);
    
    if (!is_file($statePath)) {
        return null;
    }
    
    $content = file_get_contents($statePath);
    $data = json_decode($content, true);
    
    return is_array($data) ? $data : null;
}

/**
 * Sauvegarde la vue actuelle dans le fichier d'état de la phase.
 */
function saveCurrentViewState(string $streamName, string $viewName, string $phaseId = ''): void
{
    $statePath = getViewStateFilePath($streamName, $phaseId);
    $data = ['current_view' => $viewName];
    file_put_contents($statePath, json_encode($data, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT));
}

/**
 * Retourne la liste des vues disponibles pour une phase donnée.
 */
function getAllViews(string $streamName, string $phaseId): array
{
    $phasePath = getPhaseFilePath($streamName, $phaseId);
    
    if (empty($phasePath) || !is_file($phasePath)) {
        return [];
    }
    
    $content = file_get_contents($phasePath);
    $data = json_decode($content, true);
    
    if (!is_array($data) || !isset($data['views'])) {
        return [];
    }
    
    // Les views peuvent être un tableau de noms ou un tableau associatif
    if (array_is_list($data['views'])) {
        return $data['views'];
    }
    
    return array_keys($data['views']);
}

/**
 * Retourne le nom de la vue suivante (boucle au début si fin de liste).
 */
function getNextViewName(string $streamName, string $phaseId): string
{
    $views = getAllViews($streamName, $phaseId);
    if (empty($views)) {
        return '';
    }
    
    $state = getCurrentViewState($streamName, $phaseId);
    $current = $state['current_view'] ?? $views[0];
    $index = array_search($current, $views, true);
    
    // Si la vue actuelle n'est plus dans la liste, prendre la première
    if ($index === false) {
        $index = 0;
    } else {
        $index++;
    }
    
    // Boucle au début si fin de liste
    if ($index >= count($views)) {
        $index = 0;
    }
    
    return $views[$index];
}

/**
 * Retourne le nom de la vue précédente (boucle à la fin si début de liste).
 */
function getPreviousViewName(string $streamName, string $phaseId): string
{
    $views = getAllViews($streamName, $phaseId);
    if (empty($views)) {
        return '';
    }
    
    $state = getCurrentViewState($streamName, $phaseId);
    $current = $state['current_view'] ?? $views[0];
    $index = array_search($current, $views, true);
    
    // Si la vue actuelle n'est plus dans la liste, prendre la dernière
    if ($index === false) {
        $index = count($views) - 1;
    } else {
        $index--;
    }
    
    // Boucle à la fin si début de liste
    if ($index < 0) {
        $index = count($views) - 1;
    }
    
    return $views[$index];
}

/**
 * Retourne les détails d'une vue spécifique.
 */
function getViewDetails(string $streamName, string $phaseId, string $viewName): ?array
{
    $phasePath = getPhaseFilePath($streamName, $phaseId);
    
    if (empty($phasePath) || !is_file($phasePath)) {
        return null;
    }
    
    $content = file_get_contents($phasePath);
    $data = json_decode($content, true);
    
    if (!is_array($data) || !isset($data['views'])) {
        return null;
    }
    
    // Les views peuvent être un tableau de noms ou un tableau associatif
    if (array_is_list($data['views'])) {
        return null; // Pas de détails disponibles
    }
    
    return $data['views'][$viewName] ?? null;
}