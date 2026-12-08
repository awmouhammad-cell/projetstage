# JustStream V2 — migration et installation

Rien n'a été installé sur le Raspberry Pi. Toutes les modifications sont dans la branche `v2`
du dépôt ; la production n'est pas touchée tant que vous ne copiez pas les fichiers.

## 0. Contenu à installer

| Dossier du dépôt | Rôle | Fichiers |
|---|---|---|
| `tout/` | API principale | `api.php`, `functions.php`, `juststream_state.php`, **votre `config.php` actuel** (inchangé) |
| `overlays/` | Overlays (une source OBS) | `index.html`, `overlay_api.php`, `juststream_state.php` |
| `prompteur/` | Prompteur (source OBS séparée) | `index.html`, `preview.html`, `prompteur_api.php`, `juststream_state.php` |

`juststream_state.php` est **le même fichier** dans les trois dossiers. Un test vérifie
qu'ils sont identiques. Gardez-les identiques lors des mises à jour.

## 1. Avant de commencer (sur le Pi)

1. Sauvegardez l'existant (web et état) :

   ```bash
   sudo tar czf ~/sauvegarde-juststream-$(date +%F).tgz /var/www/html /home/juststream/Stream/state.json /home/juststream/Stream/*/state*.json /home/juststream/Stream/*/phases/*/state_view.json
   ```

   Adaptez `/var/www/html` au dossier réel de votre serveur web.
2. Vérifiez la version de PHP (8.0 minimum) :

   ```bash
   php -v
   ```

3. L'extension **mbstring n'est plus nécessaire**. Pour information :

   ```bash
   php -m | grep -i mbstring
   ```

   Les trois API ont été testées avec `php -n`, c'est-à-dire sans mbstring, iconv ni ctype.
4. Le serveur web doit pouvoir **écrire** à la racine des streams :
   `state_current.json` et `.state_current.lock` y sont créés.

   ```bash
   sudo -u www-data test -w /home/juststream/Stream && echo OK
   ```

   Si la commande n'affiche rien, donnez le droit d'écriture au groupe `www-data` sur ce
   dossier et sur les fichiers `state*.json` existants.

## 2. Installation

1. Ne faites pas l'installation pendant une diffusion.
2. Copiez `tout/api.php`, `tout/functions.php` et `tout/juststream_state.php` à la place
   des fichiers actuels de l'API principale.
   - **Ne remplacez pas `config.php`** : il est inchangé.
   - Les constantes facultatives `MEDIA_UNC_HOST`, `MEDIA_UNC_SHARE`,
     `LEGACY_STATE_MIRROR` et `PROMPTEUR_TEXT_DIRS` ont des valeurs par défaut
     correctes : `10.1.1.94`, `Stream`, `true`, et les dossiers du prompteur.
3. Copiez le dossier `overlays/`.
   - Vérifiez `stream_root` en tête de `overlay_api.php` : par défaut `/home/juststream/Stream`.
4. Copiez le dossier `prompteur/`.
   - Vérifiez `stream_root`, `allowed_networks` et `api_token` en tête de `prompteur_api.php`.
   - Le fichier `prompteur_state.json` est créé à côté de l'API : le dossier doit être
     accessible en écriture par `www-data`.
5. Premier appel :

   ```bash
   curl 'http://<IP_DU_PI>/<chemin>/api.php?action=state_get_current'
   ```

   - `state_current.json` est créé à partir des anciens fichiers d'état : même stream,
     même phase, même vue, même média.
   - Aucun fichier de phase n'est modifié.
6. Vérifiez vos phases :

   ```bash
   curl 'http://<IP_DU_PI>/<chemin>/api.php?action=phase_validate&stream=stream1'
   ```

   Corrigez chaque ligne `"level": "error"`.

## 3. Passage des phases en V2

Ce passage n'est pas obligatoire. Les phases V1 continuent de fonctionner : identifiants
`scene_01`, `scene_02`… calculés d'après la position, overlays par défaut.

Pour passer une phase en V2 :

1. Ajoutez `"version": "2.0"`.
2. Pour chaque scène, ajoutez un `id` et un bloc `overlays`.
3. Pour chaque intervenant, ajoutez `function`.
4. Vérifiez que les **4 boxes** de chaque vue ont leurs **11 propriétés**.
5. Pour garder les mêmes boutons Companion, gardez les identifiants `scene_01`,
   `scene_02`… dans le même ordre.
6. Relancez `phase_validate`.

L'exemple complet `integration_extras/exemple_v2/Stream/stream1/phases/p01/phase_1.json` peut
servir de modèle. Ses valeurs SuperSource sont celles de votre fichier de référence.

## 4. OBS

- **Overlays** : une seule source navigateur, `http://<IP_DU_PI>/<chemin>/overlays/index.html`,
  en 1920×1080, fond transparent. Elle contient les 6 overlays.
- **Prompteur** : une source navigateur séparée, `http://<IP_DU_PI>/<chemin>/prompteur/index.html`.

## 5. Companion

- Les boutons existants continuent de fonctionner sans changement.
- Ajoutez les nouveaux boutons et variables décrits dans `COMPANION.md` : scènes, overlays,
  `state_get_current`.
- Les actions du **prompteur** (afficher, lecture, vitesse…) sont des **HTTP POST** vers
  `prompteur/prompteur_api.php`. Un bouton en GET reçoit l'erreur 405.

## 6. Retour arrière

1. Remettez les anciens fichiers depuis la sauvegarde de l'étape 1.
2. Les anciens fichiers d'état (`state.json`, `state_media.json`, `state_view.json`) ont été
   tenus à jour en miroir pendant toute l'utilisation de la V2. L'ancienne API repart donc
   de la dernière position.
3. `state_current.json` peut rester en place : l'ancienne API l'ignore. Supprimez-le si vous
   réinstallez ensuite la V2 et voulez repartir des anciens fichiers.
4. Les phases au format V2 restent lisibles par l'ancienne API, qui ignore les nouveaux champs.

## 7. Tests à faire sur le matériel réel (non réalisables ici)

- **Pi** :
  - version de PHP ;
  - droits de `www-data` sur `/home/juststream/Stream` et sur `prompteur/` ;
  - premier appel et migration de l'état réel.
- **Samba et Windows** :
  - ouverture d'un média via `media_open_current` et le script PowerShell qui surveille
    `command.txt` (lettre `Z:\Stream`) ;
  - accès UNC `\\10.1.1.94\Stream`.
- **ATEM** : positions SuperSource réelles des vues (`x`, `y`, `size`, recadrages) et sources.
- **OBS** :
  - affichage des deux sources navigateur ;
  - transparence ;
  - mise à jour lors d'un `scene_next` ;
  - masquage d'un overlay avec `overlay_hide`.
- **Companion** :
  - chaque bouton et chaque variable ;
  - action HTTP POST du prompteur ;
  - plusieurs appuis rapides (verrou).
