<?php

define('APP_NAME', 'Preset Stream');

// Dossier partagé Samba du Raspberry Pi
define('STREAM_ROOT', '/home/juststream/Stream');

// Fichier local qui mémorise les imports du site
define('IMPORTS_FILE', __DIR__ . '/data/imports.json');

define('PHASE_FILENAME', 'phase.json');

// Script pour ouvrir un média sur Windows
define('OPEN_MEDIA_SCRIPT', __DIR__ . '/open_media.bat');

// Mapping du chemin Linux vers Windows
define('LINUX_PATH_PREFIX', '/home/juststream/Stream');
define('WINDOWS_PATH_PREFIX', 'Z:\Stream');
