<?php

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

$action = $_GET['action'] ?? '';

switch ($action) {
    case 'stream_get_current':
        $streams = getAllStreams();
        if (empty($streams)) {
            respondText('Aucun stream disponible.', 404);
        }
        $state = getCurrentState();
        $current = $state['current_stream'] ?? $streams[0];
        if (!in_array($current, $streams, true)) {
            $current = $streams[0];
            saveCurrentState($current);
        }
        respondText($current);
        break;

    case 'stream_get_next':
        $streams = getAllStreams();
        if (empty($streams)) {
            respondText('Aucun stream disponible.', 404);
        }
        $next = getNextStreamName();
        saveCurrentState($next);
        respondText($next);
        break;

    case 'stream_get_previous':
        $streams = getAllStreams();
        if (empty($streams)) {
            respondText('Aucun stream disponible.', 404);
        }
        $previous = getPreviousStreamName();
        saveCurrentState($previous);
        respondText($previous);
        break;

    case 'phase_get_current':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phases = getAllPhases($streamName);
        if (empty($phases)) {
            respondText('Aucune phase disponible.', 404);
        }
        $phaseState = getCurrentPhaseState($streamName);
        $current = $phaseState['current_phase'] ?? $phases[0];
        if (!in_array($current, $phases, true)) {
            $current = $phases[0];
            saveCurrentPhaseState($streamName, $current);
        }
        respondText($current);
        break;

    case 'phase_get_next':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phases = getAllPhases($streamName);
        if (empty($phases)) {
            respondText('Aucune phase disponible.', 404);
        }
        $next = getNextPhaseName($streamName);
        saveCurrentPhaseState($streamName, $next);
        respondText($next);
        break;

    case 'phase_get_previous':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phases = getAllPhases($streamName);
        if (empty($phases)) {
            respondText('Aucune phase disponible.', 404);
        }
        $previous = getPreviousPhaseName($streamName);
        saveCurrentPhaseState($streamName, $previous);
        respondText($previous);
        break;

    case 'media_get_current':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $medias = getAllMedias($streamName);
        if (empty($medias)) {
            respondText('Aucun media disponible.', 404);
        }
        $mediaState = getCurrentMediaState($streamName);
        $current = $mediaState['current_media'] ?? $medias[0];
        if (!in_array($current, $medias, true)) {
            $current = $medias[0];
            saveCurrentMediaState($streamName, $current);
        }
        respondText($current);
        break;

    case 'media_get_next':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $medias = getAllMedias($streamName);
        if (empty($medias)) {
            respondText('Aucun media disponible.', 404);
        }
        $next = getNextMediaName($streamName);
        saveCurrentMediaState($streamName, $next);
        respondText($next);
        break;

    case 'media_get_previous':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $medias = getAllMedias($streamName);
        if (empty($medias)) {
            respondText('Aucun media disponible.', 404);
        }
        $previous = getPreviousMediaName($streamName);
        saveCurrentMediaState($streamName, $previous);
        respondText($previous);
        break;

    case 'media_open_current':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respond(['success' => false, 'error' => 'Aucun stream disponible.'], 404);
        }
        $medias = getAllMedias($streamName);
        if (empty($medias)) {
            respond(['success' => false, 'error' => 'Aucun media disponible.'], 404);
        }
        $mediaState = getCurrentMediaState($streamName);
        $current = $mediaState['current_media'] ?? $medias[0];
        if (!in_array($current, $medias, true)) {
            $current = $medias[0];
            saveCurrentMediaState($streamName, $current);
        }
        $mediaPath = STREAM_ROOT . '/' . $streamName . '/medias/' . $current;
        if (!is_file($mediaPath)) {
            respond(['success' => false, 'error' => 'Le fichier media n existe pas.'], 404);
        }
        $realPath = realpath($mediaPath);
        $mediaDir = realpath(STREAM_ROOT . '/' . $streamName . '/medias');
        if ($realPath === false || strpos($realPath, $mediaDir) !== 0) {
            respond(['success' => false, 'error' => 'Chemin non autorise.'], 403);
        }
        $extension = strtolower(pathinfo($current, PATHINFO_EXTENSION));
        $allowedExtensions = ['mp4', 'avi', 'mov', 'mkv', 'wmv', 'flv', 'webm', 'jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp', 'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt'];
        if (!in_array($extension, $allowedExtensions)) {
            respond(['success' => false, 'error' => 'Extension non prise en charge.', 'extension' => $extension], 400);
        }
        $windowsPath = str_replace(LINUX_PATH_PREFIX, WINDOWS_PATH_PREFIX, $realPath);
        $windowsPath = str_replace('/', '\\', $windowsPath);
        
        // Écrire le chemin dans command.txt sur le partage Samba
        $commandFile = STREAM_ROOT . '/command.txt';
        file_put_contents($commandFile, $windowsPath);
        
        $result = [
            'success' => true,
            'stream' => $streamName,
            'media' => $current,
            'path_linux' => $realPath,
            'path_windows' => $windowsPath,
            'extension' => $extension,
            'command_file' => $commandFile,
            'message' => 'Chemin ecrit dans command.txt. Le script PowerShell sur Windows va ouvrir le fichier.'
        ];
        
        respond($result);
        break;

    case 'media_get_unc':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $medias = getAllMedias($streamName);
        if (empty($medias)) {
            respondText('Aucun media disponible.', 404);
        }
        $mediaState = getCurrentMediaState($streamName);
        $current = $mediaState['current_media'] ?? $medias[0];
        if (!in_array($current, $medias, true)) {
            $current = $medias[0];
            saveCurrentMediaState($streamName, $current);
        }
        $mediaPath = STREAM_ROOT . '/' . $streamName . '/medias/' . $current;
        if (!is_file($mediaPath)) {
            respondText('Le fichier media n existe pas.', 404);
        }
        $realPath = realpath($mediaPath);
        $mediaDir = realpath(STREAM_ROOT . '/' . $streamName . '/medias');
        if ($realPath === false || strpos($realPath, $mediaDir) !== 0) {
            respondText('Chemin non autorise.', 403);
        }
        $extension = strtolower(pathinfo($current, PATHINFO_EXTENSION));
        $allowedExtensions = ['mp4', 'avi', 'mov', 'mkv', 'wmv', 'flv', 'webm', 'jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp', 'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt'];
        if (!in_array($extension, $allowedExtensions)) {
            respondText('Extension non prise en charge.', 400);
        }
        
        // Construire le chemin UNC et renvoyer en texte brut
        $uncPath = "\\\\10.1.1.94\\Stream\\$streamName\\medias\\$current";
        respondText($uncPath);
        break;

    case 'media_get_command':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $medias = getAllMedias($streamName);
        if (empty($medias)) {
            respondText('Aucun media disponible.', 404);
        }
        $mediaState = getCurrentMediaState($streamName);
        $current = $mediaState['current_media'] ?? $medias[0];
        if (!in_array($current, $medias, true)) {
            $current = $medias[0];
            saveCurrentMediaState($streamName, $current);
        }
        $mediaPath = STREAM_ROOT . '/' . $streamName . '/medias/' . $current;
        if (!is_file($mediaPath)) {
            respondText('Le fichier media n existe pas.', 404);
        }
        $realPath = realpath($mediaPath);
        $mediaDir = realpath(STREAM_ROOT . '/' . $streamName . '/medias');
        if ($realPath === false || strpos($realPath, $mediaDir) !== 0) {
            respondText('Chemin non autorise.', 403);
        }
        $extension = strtolower(pathinfo($current, PATHINFO_EXTENSION));
        $allowedExtensions = ['mp4', 'avi', 'mov', 'mkv', 'wmv', 'flv', 'webm', 'jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp', 'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt'];
        if (!in_array($extension, $allowedExtensions)) {
            respondText('Extension non prise en charge.', 400);
        }
        
        // Construire le chemin UNC et la commande PowerShell complete
        $uncPath = "\\\\10.1.1.94\\Stream\\$streamName\\medias\\$current";
        $powerShellCommand = "Start-Process -FilePath '$uncPath'";
        respondText($powerShellCommand);
        break;

    case 'view_get_current':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respond(['success' => false, 'error' => 'Aucun stream disponible.'], 404);
        }
        
        // Obtenir la phase courante
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respond(['success' => false, 'error' => 'Aucune phase disponible.'], 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        
        respondText($currentView);
        break;

    case 'view_next':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respond(['success' => false, 'error' => 'Aucun stream disponible.'], 404);
        }
        
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respond(['success' => false, 'error' => 'Aucune phase disponible.'], 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        
        $nextView = getNextViewName($streamName, $phaseId);
        saveCurrentViewState($streamName, $nextView, $phaseId);
        
        respondText($nextView);
        break;

    case 'view_previous':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respond(['success' => false, 'error' => 'Aucun stream disponible.'], 404);
        }
        
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respond(['success' => false, 'error' => 'Aucune phase disponible.'], 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        
        $prevView = getPreviousViewName($streamName, $phaseId);
        saveCurrentViewState($streamName, $prevView, $phaseId);
        
        respondText($prevView);
        break;

    case 'view_load_current':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respond(['success' => false, 'error' => 'Aucun stream disponible.'], 404);
        }
        
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respond(['success' => false, 'error' => 'Aucune phase disponible.'], 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respond(['success' => false, 'error' => 'Aucune vue disponible.'], 404);
        }
        
        $viewState = getCurrentViewState($streamName);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null) {
            respond(['success' => false, 'error' => 'Vue introuvable.'], 404);
        }
        
        respond([
            'success' => true,
            'view_id' => $currentView,
            'view_name' => $currentView,
            'transition_rate_ms' => $viewDetails['transition_rate_ms'] ?? null,
            'transition_easing' => $viewDetails['transition_easing'] ?? null,
            'boxes' => $viewDetails['boxes'] ?? [],
            'view' => $viewDetails
        ]);
        break;

    case 'view_get_box1_x':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][0])) {
            respondText('Box 1 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][0]['x'] ?? '');
        break;

    case 'view_get_box1_y':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][0])) {
            respondText('Box 1 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][0]['y'] ?? '');
        break;

    case 'view_get_box1_source':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][0])) {
            respondText('Box 1 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][0]['source'] ?? '');
        break;

    case 'view_get_box1_on_air':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][0])) {
            respondText('Box 1 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][0]['on_air'] ? 'true' : 'false');
        break;

    case 'view_get_box1_crop_enable':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][0])) {
            respondText('Box 1 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][0]['crop_enable'] ? 'true' : 'false');
        break;

    case 'view_get_box1_crop_top':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][0])) {
            respondText('Box 1 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][0]['crop_top'] ?? '');
        break;

    case 'view_get_box1_crop_bottom':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][0])) {
            respondText('Box 1 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][0]['crop_bottom'] ?? '');
        break;

    case 'view_get_box1_crop_left':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][0])) {
            respondText('Box 1 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][0]['crop_left'] ?? '');
        break;

    case 'view_get_box1_crop_right':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][0])) {
            respondText('Box 1 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][0]['crop_right'] ?? '');
        break;


    case 'view_get_box2_size':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][1])) {
            respondText('Box 2 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][1]['size'] ?? '');
        break;

    case 'view_get_box2_x':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][1])) {
            respondText('Box 2 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][1]['x'] ?? '');
        break;

    case 'view_get_box2_y':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][1])) {
            respondText('Box 2 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][1]['y'] ?? '');
        break;

    case 'view_get_box2_source':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][1])) {
            respondText('Box 2 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][1]['source'] ?? '');
        break;

    case 'view_get_box2_on_air':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][1])) {
            respondText('Box 2 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][1]['on_air'] ? 'true' : 'false');
        break;

    case 'view_get_box2_crop_enable':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][1])) {
            respondText('Box 2 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][1]['crop_enable'] ? 'true' : 'false');
        break;

    case 'view_get_box2_crop_top':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][1])) {
            respondText('Box 2 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][1]['crop_top'] ?? '');
        break;

    case 'view_get_box2_crop_bottom':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][1])) {
            respondText('Box 2 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][1]['crop_bottom'] ?? '');
        break;

    case 'view_get_box2_crop_left':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][1])) {
            respondText('Box 2 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][1]['crop_left'] ?? '');
        break;

    case 'view_get_box2_crop_right':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][1])) {
            respondText('Box 2 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][1]['crop_right'] ?? '');
        break;


    case 'view_get_box3_size':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][2])) {
            respondText('Box 3 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][2]['size'] ?? '');
        break;

    case 'view_get_box3_x':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][2])) {
            respondText('Box 3 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][2]['x'] ?? '');
        break;

    case 'view_get_box3_y':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][2])) {
            respondText('Box 3 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][2]['y'] ?? '');
        break;

    case 'view_get_box3_source':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][2])) {
            respondText('Box 3 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][2]['source'] ?? '');
        break;

    case 'view_get_box3_on_air':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][2])) {
            respondText('Box 3 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][2]['on_air'] ? 'true' : 'false');
        break;

    case 'view_get_box3_crop_enable':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][2])) {
            respondText('Box 3 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][2]['crop_enable'] ? 'true' : 'false');
        break;

    case 'view_get_box3_crop_top':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][2])) {
            respondText('Box 3 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][2]['crop_top'] ?? '');
        break;

    case 'view_get_box3_crop_bottom':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][2])) {
            respondText('Box 3 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][2]['crop_bottom'] ?? '');
        break;

    case 'view_get_box3_crop_left':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][2])) {
            respondText('Box 3 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][2]['crop_left'] ?? '');
        break;

    case 'view_get_box3_crop_right':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][2])) {
            respondText('Box 3 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][2]['crop_right'] ?? '');
        break;


    case 'view_get_box4_size':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][3])) {
            respondText('Box 4 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][3]['size'] ?? '');
        break;

    case 'view_get_box4_x':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][3])) {
            respondText('Box 4 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][3]['x'] ?? '');
        break;

    case 'view_get_box4_y':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][3])) {
            respondText('Box 4 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][3]['y'] ?? '');
        break;

    case 'view_get_box4_source':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][3])) {
            respondText('Box 4 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][3]['source'] ?? '');
        break;

    case 'view_get_box4_on_air':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][3])) {
            respondText('Box 4 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][3]['on_air'] ? 'true' : 'false');
        break;

    case 'view_get_box4_crop_enable':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][3])) {
            respondText('Box 4 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][3]['crop_enable'] ? 'true' : 'false');
        break;

    case 'view_get_box4_crop_top':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][3])) {
            respondText('Box 4 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][3]['crop_top'] ?? '');
        break;

    case 'view_get_box4_crop_bottom':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][3])) {
            respondText('Box 4 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][3]['crop_bottom'] ?? '');
        break;

    case 'view_get_box4_crop_left':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][3])) {
            respondText('Box 4 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][3]['crop_left'] ?? '');
        break;

    case 'view_get_box4_crop_right':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][3])) {
            respondText('Box 4 introuvable.', 404);
        }
        respondText($viewDetails['boxes'][3]['crop_right'] ?? '');
        break;

    case 'view_get_transition_rate_ms':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null) {
            respondText('Vue introuvable.', 404);
        }
        respondText($viewDetails['transition_rate_ms'] ?? '');
        break;

    case 'view_get_transition_easing':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null) {
            respondText('Vue introuvable.', 404);
        }
        respondText($viewDetails['transition_easing'] ?? '');
        break;


    case 'view_get_box1_size':
        $streamName = $_GET['stream'] ?? '';
        if (empty($streamName)) {
            $streams = getAllStreams();
            $state = getCurrentState();
            $streamName = $state['current_stream'] ?? ($streams[0] ?? '');
        }
        if (empty($streamName)) {
            respondText('Aucun stream disponible.', 404);
        }
        
        $phaseId = $_GET['phase'] ?? '';
        if (empty($phaseId)) {
            $phases = getPhases(STREAM_ROOT . '/' . $streamName);
            if (empty($phases)) {
                respondText('Aucune phase disponible.', 404);
            }
            $phaseState = getCurrentPhaseState($streamName);
            $phaseId = $phaseState['current_phase'] ?? $phases[0]['id'];
        }
        
        $views = getAllViews($streamName, $phaseId);
        if (empty($views)) {
            respondText('Aucune vue disponible.', 404);
        }
        
        $viewState = getCurrentViewState($streamName, $phaseId);
        $currentView = $viewState['current_view'] ?? $views[0];
        if (!in_array($currentView, $views, true)) {
            $currentView = $views[0];
            saveCurrentViewState($streamName, $currentView, $phaseId);
        }
        
        $viewDetails = getViewDetails($streamName, $phaseId, $currentView);
        if ($viewDetails === null || !isset($viewDetails['boxes'][0])) {
            respondText('Box 1 introuvable.', 404);
        }
        
        respondText($viewDetails['boxes'][0]['size'] ?? '');
        break;


    case 'streams':
        if (!streamRootExists()) {
            respond(['success' => false, 'error' => 'Dossier des streams introuvable.', 'configured_path' => STREAM_ROOT, 'streams' => []], 404);
        }
        $streams = getStreams();
        foreach ($streams as &$stream) {
            unset($stream['path']);
            foreach ($stream['phases'] as &$phase) {
                unset($phase['file']);
                unset($phase['data']);
            }
            unset($phase);
        }
        unset($stream);
        respond(['success' => true, 'count' => count($streams), 'streams' => $streams]);
        break;

    case 'phase':
        $streamName = $_GET['stream'] ?? '';
        $phaseId = $_GET['phase'] ?? '';
        if (!preg_match('/^[a-zA-Z0-9_-]+$/i', $streamName) || !preg_match('/^[a-zA-Z0-9_-]+$/', $phaseId)) {
            respond(['success' => false, 'error' => 'Parametres invalides.'], 400);
        }
        $streamPath = STREAM_ROOT . '/' . $streamName;
        $phasePath = $streamPath . '/phases/' . $phaseId . '/' . PHASE_FILENAME;
        if (!is_file($phasePath)) {
            respond(['success' => false, 'error' => 'Phase introuvable.'], 404);
        }
        $content = file_get_contents($phasePath);
        $data = json_decode($content, true);
        if (!is_array($data)) {
            respond(['success' => false, 'error' => 'Le JSON de cette phase est invalide.'], 422);
        }
        respond(['success' => true, 'stream' => $streamName, 'phase' => $phaseId, 'data' => $data]);
        break;

    case 'imports':
        respond(['success' => true, 'imports' => getImports()]);
        break;

    default:
        respond(['success' => false, 'error' => 'Action inconnue.']);
}
