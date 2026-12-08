# Analyse de l'existant et contraintes de compatibilité

Analyse des quatre fichiers fournis : `function.txt` (= `functions.php`), `config.txt`
(= `config.php`), `api.txt` (= `api.php`, 2 029 lignes, 61 actions) et `phase_1.json`.
**Aucun de ces fichiers n'a été modifié.** Les incohérences sont signalées, pas corrigées.

Les tests automatisés exécutent votre vrai code PHP (PHP 8.3 CLI) sur des dossiers
temporaires ; seul `STREAM_ROOT` y est redirigé.

## 1. Format de `phase_1.json` (référence)

| Clé | Type | Remarques |
|---|---|---|
| `template` | chaîne | `run_1people_1media` (valeur par défaut conservée) |
| `intv1` | objet | `name` (chaîne), `bgccolor` (6 hexa **sans `#`**), `box` (entier 1–4) |
| `media` | liste d'objets | `name` (nom logique), `path` (UNC Windows), `legend` (chaîne), `page` (entier), `focus_top` (4 nombres) |
| `scenes` | liste d'objets | `name`, `view` (clé de `views`), `media` (`name` d'un média ou `""`), `theme` (élément de `themes`), `prompteur` (nom de fichier ou `""`) |
| `views` | **objet** nom → vue | `transition_rate_ms` (entier, 600), `transition_easing` (`"Linear"`), `boxes` (liste de **4** objets) |
| `boxes[i]` | objet | `box` (entier), `on_air` (booléen), `source` (**chaîne**, ex. `"3"`), `size`, `x`, `y` (nombres ; entier ou décimal, ex. `17.28`), `crop_enable` (booléen), `crop_top/bottom/left/right` (nombres) |
| `themes` | liste de chaînes | `red`, `blue` |

Format physique : UTF-8 **sans BOM**, indentation 2 espaces, saut de ligne final.
Le générateur réécrit ce fichier **octet pour octet identique** (vérifié par test).

## 2. Contraintes déduites du code PHP

| Contrainte | Origine | Prise en compte |
|---|---|---|
| Un stream = un **dossier** directement sous `STREAM_ROOT` ; tout autre dossier y serait pris pour un stream | `getStreams()` | Rien n'est créé à la racine du partage à part le dossier du stream ; sauvegardes rangées **dans** le stream (`_backups/`) |
| Phases = dossiers de `phases/` contenant un fichier `^phase_.*\.json$` (insensible à la casse) ; le **premier** par ordre alphabétique est retenu | `getPhases()` | Écriture de `phases/pNN/phase_N.json` ; les autres `phase_*.json` du dossier sont sauvegardés puis retirés |
| Tri naturel insensible à la casse (`strnatcasecmp`) des streams et phases | `usort` | Identifiants `p01`, `p02`… ; vérifié contre PHP (`stream1 < stream2 < stream10`) |
| Les boxes sont lues **par indice** `boxes[0..3]` | 40 actions `view_get_boxN_*` | 4 boxes toujours présentes, dans l'ordre 1→4, même hors antenne ; validation bloquante sinon |
| `views` doit être un objet (sinon `getViewDetails()` renvoie `null`) | `getViewDetails()` | Toujours un objet |
| Nom de stream / phase : `^[a-zA-Z0-9_-]+$` | action `phase` | Validation bloquante + bouton « Corriger » |
| Extensions de médias autorisées : mp4, avi, mov, mkv, wmv, flv, webm, jpg, jpeg, png, gif, bmp, webp, pdf, doc, docx, xls, xlsx, ppt, pptx, txt | `$allowedExtensions` | Seuls ces formats sont importables |
| Chemin UNC `\\10.1.1.94\Stream\<stream>\medias\<fichier>` | `media_get_unc` | Généré par la bibliothèque JSON (antislashs échappés automatiquement) ; vérifié contre PHP |
| Commande `Start-Process -FilePath '<chemin>'` : une apostrophe dans le nom casse la commande | `media_get_command` | Noms de fichiers normalisés (sans apostrophe, accents ni espaces) |
| Fichiers d'état écrits par la régie : `state.json` (racine et stream), `state_media.json`, `state_view.json` (stream et phase), `command.txt` | `save*State()`, `media_open_current` | **Jamais écrits, déplacés ni supprimés** (verrou dans le code + tests, y compris après navigation PHP réelle) |
| `array_is_list()` | `getAllViews()` | Nécessite PHP ≥ 8.1 côté Raspberry Pi |

## 3. Incohérences relevées dans l'existant (non corrigées)

1. **`phase.json` contre `phase_*.json`** — l'action API `phase` ne lit que `phase.json`
   (`PHASE_FILENAME`), alors que `getPhases()` ne détecte que `phase_*.json` (l'expression
   exige le `_` : `phase.json` ne correspond pas). Avec votre convention actuelle
   (`phase_1.json`), l'action `phase` répond **404 « Phase introuvable »** (vérifié avec PHP).
   → Option **« Écrire aussi phase.json »** (désactivée par défaut) : écrit une copie
   identique. Elle est désactivée par défaut car `getPhaseFilePath()` lit `phase.json` **en
   priorité** : si quelqu'un modifiait ensuite `phase_1.json` à la main sur le partage, les
   vues seraient lues dans l'ancienne copie.
2. **Deux fichiers lus selon l'action** — `getPhases()` (validation de l'action `streams`)
   lit `phase_*.json`, mais `getAllViews()`/`getViewDetails()` lisent `phase.json` s'il
   existe. Si les deux diffèrent, l'API affiche une phase « valide » en lisant d'autres vues.
   → Le contrôle de compatibilité post-export le signale.
3. **`view_load_current`** appelle `getCurrentViewState($streamName)` **sans** `$phaseId` :
   il lit `<stream>/state_view.json`, alors que `view_next`/`view_previous` écrivent
   `<stream>/phases/<phase>/state_view.json`. Cette action peut donc charger une autre vue
   que celle renvoyée par `view_get_current`.
4. **Adresse codée en dur** — `media_get_unc` et `media_get_command` utilisent
   `\\10.1.1.94\Stream` en dur au lieu de `config.php`. Changer l'IP dans le générateur ne
   suffit pas : il faudra aussi modifier `api.php`.
5. **Correspondance des chemins** — `config.php` associe `/home/juststream/Stream` à
   `Z:\Stream`, alors que le partage `\\10.1.1.94\Stream` correspond déjà à
   `/home/juststream/Stream`. Si `Z:` est mappé sur le partage « Stream », le bon préfixe
   serait `Z:` et non `Z:\Stream`. À vérifier sur le PC Windows.
6. **Navigation des médias indépendante du JSON** — `media_get_next/previous/current`
   parcourent **tous les fichiers** de `medias/`, sans tenir compte de la liste `media` des
   phases ni de la phase courante. Un fichier non référencé reste accessible au Stream Deck.
   → Signalé dans le rapport d'export.
7. **Champs non exploités par l'API fournie** — `template`, `intv1`, `scenes`, `themes`,
   `legend`, `page`, `focus_top` et `prompteur` ne sont lus par **aucune** action dédiée ;
   ils ne sont accessibles que via l'action `phase`… qui ne lit que `phase.json` (point 1).
   Leur consommateur réel (Companion, script, autre outil) n'est pas dans les fichiers fournis.
8. **Des actions « get » écrivent des fichiers d'état** — `stream_get_current`,
   `phase_get_current`, `media_get_current`, `view_get_current`, etc. réécrivent l'état si la
   valeur courante n'existe plus, et `media_open_current` écrit `command.txt`. Le
   générateur n'appelle donc **que** l'action `streams` (lecture seule), et seulement si
   une URL d'API est renseignée.
9. **`phase_1.json`, vue `intv1_media`** — les boxes 1 et 3 sont toutes deux à l'antenne
   avec la **même source `"3"`**, en plein cadre (`size` 1) et quasiment superposées
   (`x` 16 et 17,28). On s'attendrait à une source différente pour le média. Les vues
   `intv1_only` et `intv1_media` ne diffèrent que par la box 3. Valeurs conservées telles quelles.
10. **Emplacement du prompteur non défini** — la scène référence `"test.txt"`, mais aucun
    code ne précise où se trouve ce fichier. Convention retenue : `<stream>/prompteur/`
    (modifiable dans les Paramètres). Le dossier `medias/` est volontairement évité, sinon le
    texte serait proposé par `media_get_next`.
11. **Unités SuperSource non documentées** — ni les plages ni les unités de `x`, `y`, `size`
    et `crop_*` ne figurent dans les fichiers. L'aperçu suppose le modèle ATEM usuel
    (cadre 32 × 18 unités, origine au centre, `size` 1 = plein cadre) et l'indique comme
    **approximatif** ; les valeurs numériques sont enregistrées telles quelles. Les plages
    ATEM usuelles ne produisent que des **avertissements**.
12. **`focus_top`** — la signification des 4 valeurs n'est pas documentée : édition
    numérique uniquement.
13. **BOM UTF-8** — `json_decode()` refuse un fichier commençant par un BOM (fréquent avec
    certains éditeurs Windows). Le générateur n'en écrit jamais et le signale à l'import.

## 4. Points à confirmer de votre côté

- Qui lit `scenes`, `themes`, `intv1` et `prompteur` (point 7) ? Si c'est via l'action
  `phase`, activez « Écrire aussi phase.json ».
- Le mappage réel du lecteur `Z:` (point 5).
- Les unités et l'ordre de superposition des boxes SuperSource sur votre ATEM (point 11).
- Le sens des 4 valeurs de `focus_top` (point 12).
- L'emplacement attendu pour les fichiers du prompteur (point 10).
