# JustStream V2 — rapport de tests

Tous les tests tournent sur des **copies temporaires**. Aucun fichier de production n'est lu
ni modifié, et aucune diffusion réelle n'est déclenchée.

- **Serveur** : `php -S` lance chaque module dans un dossier web temporaire, avec
  `display_errors`. Un test échoue au moindre avertissement PHP.
- **PHP** : chaque suite PHP est lancée deux fois, avec `php` (PHP 8.3) puis avec `php -n`
  (sans mbstring, iconv ni ctype), comme un Pi sans extension.

## Résultats

| Suite | Tests | Réussis | Échecs |
|---|---|---|---|
| Intégration Companion (`integration_extras/tests/test_integration.py`), `php` | 40 | 40 | 0 |
| Même suite, `php -n` | 40 | 40 | 0 |
| API overlays (`overlays_extras/tests/test_overlay_api.py`), `php` et `php -n` | 38 + 38 | 76 | 0 |
| API prompteur (`prompteur_extras/tests/test_prompteur_api.py`), `php` et `php -n` | 53 + 53 | 106 | 0 |
| Navigateur, overlays (Chromium) | 22 | 22 | 0 |
| Navigateur, prompteur (Chromium) | 16 | 16 | 0 |
| **Total (tests distincts)** | **169** | **169** | **0** |

Le générateur JSON est mis de côté pour l'instant. Ses suites (Windows : 44, web : 19)
passent mais ne sont pas comptées ici.

## Ce que vérifie la suite d'intégration (40 tests)

Chaque test vérifie les **valeurs** renvoyées et le **contenu de `state_current.json`**, pas
seulement le code HTTP.

- **Appels individuels** :
  - tous les getters texte ;
  - les **40 box getters** sur 2 vues, comparés au JSON ;
  - `view_load_current` comparé aux getters ;
  - les médias, dont le contenu exact de `command.txt` ;
  - la navigation stream et phase ;
  - les 6 appels de scène ;
  - `state_get_current`, en JSON et pour chaque champ texte ;
  - les 5 actions d'overlay ;
  - `streams`, `phase` et `imports` ;
  - action inconnue → 400 ;
  - POST traité comme GET.
- **Enchaînements** :
  - stream → phase → scène → vue → 40 boxes → média → overlays → prompteur ;
  - réglages manuels puis `scene_load_current` ;
  - changement de phase (forçages effacés, mémoire restaurée) ;
  - mémoire par stream ;
  - paramètres `&stream=` sans effet sur la sélection en cours ;
  - comportement V1 conservé ;
  - overlays et prompteur qui suivent **chaque** scène ;
  - le prompteur repart du début à chaque scène.
- **Compatibilité** :
  - **test différentiel** : la même suite d'appels Companion est rejouée sur votre `api.php`
    d'origine et sur la V2, avec des fichiers V1. Les réponses sont identiques, et les
    anciens fichiers d'état sont identiques à ceux de l'API d'origine ;
  - messages d'erreur identiques ;
  - format texte brut conservé.
- **Corrections** : les bogues d'origine sont reproduits sur l'API d'origine, puis vérifiés
  corrigés sur la V2.
- **Robustesse** :
  - 30 `scene_next` simultanés donnent `revision` + 30, jamais de fichier incomplet ;
  - écritures simultanées de l'API, du prompteur et des overlays ;
  - une lecture n'incrémente jamais `revision` ;
  - migration depuis les anciens fichiers ;
  - fichier d'état corrompu sauvegardé puis reconstruit ;
  - propriété de box manquante sans erreur PHP.
- **Cohérence entre modules** :
  - même fichier de phase trouvé partout ;
  - bibliothèque `juststream_state.php` identique dans les 3 dossiers ;
  - aucune fonction `mb_*`, `iconv` ou `ctype_*` utilisée.

## Bogues corrigés

1. **`view_load_current`** lisait une autre vue que `view_next` et les getters. Toutes les
   actions lisent maintenant le même état central.
2. **Action `phase`** : erreur 404 avec `phase_1.json`. La règle de recherche est maintenant
   la même partout (§ 1 de `FORMAT_V2.md`).
3. **Overlays** : ils n'étaient pas pilotables depuis Companion. Ajout de `overlay_show`,
   `overlay_hide`, `overlay_toggle`, `overlay_reset` et `overlay_get` dans `api.php` ;
   `overlay_api.php` reste en lecture seule.
4. **Prompteur** :
   - erreur HTTP 500 sans mbstring : toutes les fonctions `mb_*` sont remplacées ;
   - les actions qui modifient sont en POST seulement.
5. **Sources de vérité multiples** :
   - avant, chaque module relisait ses propres fichiers d'état, qui pouvaient se contredire ;
   - maintenant, `state_current.json` est l'état unique, et les anciens fichiers ne sont
     plus que des miroirs.
6. **Écritures non atomiques et non verrouillées** des fichiers d'état : un fichier pouvait
   être lu vide ou à moitié écrit. Les écritures passent par un verrou et un renommage.
7. **BOM UTF-8** dans un JSON de phase : la phase était refusée. Il est maintenant ignoré.
8. **Action inconnue** : elle répondait HTTP 200. Elle répond maintenant 400, avec le même
   message.

## Fichiers modifiés ou ajoutés (branche `v2`)

- `tout/`, nouvelle copie de travail de l'API principale :
  - `api.php` et `functions.php` réécrits ;
  - `juststream_state.php` nouveau ;
  - `config.php`, `index.php` et `assets` inchangés.
- `overlays/` :
  - `overlay_api.php` réécrit (lecture seule, V2) ;
  - `index.html` : visibilité par état, fonction de l'intervenant ;
  - `juststream_state.php`.
- `prompteur/` :
  - `prompteur_api.php` : état central, `prompteur_scene` et `prompteur_scene_auto`,
    sans mbstring ;
  - `juststream_state.php`.
- Tests :
  - `integration_extras/` (nouveau) : suite d'intégration, API d'origine pour le test
    différentiel, exemple V2 complet ;
  - tests adaptés dans `overlays_extras/` et `prompteur_extras/`.
- Documentation : `docs_v2/`.

## Limites : ce qui n'a pas pu être testé ici

Voir `MIGRATION_INSTALLATION.md` § 7. Cela concerne le Pi réel (PHP, droits), Samba et le
script Windows, l'ATEM, OBS et Companion.
