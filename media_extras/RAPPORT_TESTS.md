# Module `media` — rapport de tests

## Conditions des tests

Tous les tests ont tourné dans des dossiers temporaires, sur une copie de l'API principale
d'origine (`tests/api_origine/`, identique au `tout.zip` fourni). Aucun fichier de
production n'a été utilisé.

- **Serveurs** : `php -S` lance deux serveurs, l'un pour l'API principale, l'autre pour
  le module. Le serveur du module a `memory_limit=32M`.
- **Erreurs PHP** : chaque test échoue s'il apparaît un avertissement PHP.
- **Fichiers de test** : ils sont générés par `tests/fixtures.py`. On y trouve :
  - un PDF de 3 pages en quarts colorés et un PDF au nom spécial
    (`Mon fichier (été) #1 & co+%.pdf`) ;
  - des images PNG 16/9, JPEG portrait et WebP carrée ;
  - une vidéo WebM avec son, produite par ffmpeg ;
  - des fichiers `.txt` et `.avi`, un lien symbolique vers l'extérieur, et un fichier
    hors de `medias/`.
- **Rendu** : le lecteur est vérifié **au pixel** dans Chromium (1920 × 1080). La capture
  est prise avec un fond transparent, comme dans OBS.

## Résultats (exécutés)

| Suite | Configuration | Résultat |
|---|---|---|
| `test_media_api.py` (API du module) | PHP 8.3 avec curl | **60 / 60** (dont Avancer / Reculer / Seek des vidéos) |
| `test_media_api.py` | `php -n` : aucune extension, ni curl (repli `file_get_contents`) | **58 / 58** |
| `test_media_api.py` | API principale **V2** (branche `v2`) à la place de l'API d'origine | **58 / 58** |
| `test_media_browser.js` (lecteur OBS) | PHP 8.3 | **21 / 21** (dont un PDF de 1500 pages et Avancer / Reculer) |
| `test_media_browser.js` | `php -n` | **19 / 19** |
| `test_media_browser.js` | API principale V2 | **19 / 19** |
| Non-régression, overlays | API 38, navigateur 22 | **60 / 60** |
| Non-régression, prompteur | API 53, navigateur 16 | **69 / 69** |
| Non-régression, générateur | Windows 40, web 16 | **56 / 56** |

Total : **77 tests propres au module media**, joués dans plusieurs configurations, et
**185 tests existants**. Aucun échec.

## Ce qui est vérifié

| Exigence | Tests |
|---|---|
| Affichage du média courant | La sélection est lue auprès de l'API. Run affiche `doc.pdf` avec la page 2 et le `focus_top` du JSON ; c'est vérifié au pixel. |
| PDF | Page du JSON, page suivante et précédente bornées sans accumulation, zoom avant et arrière, 4 déplacements bornés aux bords, retour à la vue entière, aucun rechargement pendant le zoom, rendu net. |
| Vidéos | Lecture avec son (non muet), pause, reprise, arrêt, redémarrage, Blank qui met en pause puis reprend. Kill libère le décodeur. La reprise est à la bonne position après un rechargement de la source. Les requêtes Range sont prises en charge. |
| Images | PNG plein cadre ; JPEG portrait aux proportions exactes (540 × 1080 centré, bandes noires) ; WebP carrée ; zoom sur une image. |
| Changement de média | Le média affiché reste jusqu'au Run et le suivant est préchargé. Les modes `follow` et `hide` sont aussi vérifiés. Le changement est détecté dès l'appel suivant, sans solliciter l'API sans arrêt. |
| Changement de phase | Le média est masqué automatiquement et **ne revient pas** au retour à l'ancienne phase. |
| Changement de stream | Le média est masqué ; Run affiche alors le média du nouveau stream. |
| Run, Kill, Blank | Effets attendus, idempotence, Run qui efface un Blank. |
| Fichiers inexistants ou illisibles | Fichier supprimé après Run : masqué. PDF abîmé : rien à l'antenne et aucun texte visible. `.txt` et `.avi` : réponse 415, rien affiché. |
| Sécurité des chemins | 17 tentatives sont refusées : `..`, `\`, chemin absolu, octet nul, fichier caché, lien symbolique sortant, fichier hors de `medias/`, UNC d'un autre serveur ou hors de `medias/`, extension non servie. Commandes en POST seulement, refus d'un autre site, jeton. |
| Gros fichiers | Un fichier de 160 Mo est servi en entier et par plage avec `memory_limit=32M`. |
| Requêtes HTTP | Types MIME, Range (plage simple, ouverte, suffixe, hors limites → 416, plusieurs plages → fichier entier), If-Range, HEAD, 304. |
| Robustesse | API principale arrêtée : Run répond 503 sans couper l'antenne, et Kill fonctionne toujours. 20 commandes simultanées sont toutes enregistrées. Un fichier d'état corrompu est ignoré. Un dossier d'état non inscriptible donne une erreur claire. |
| Interface OBS | Fond transparent quand rien n'est affiché. Aucun texte, bouton ou menu. Pas de défilement : la page fait exactement 1920 × 1080. Aucune erreur JavaScript. |
| Non-régression | Le module **n'écrit rien** dans le dossier Stream ni dans l'API : c'est comparé fichier par fichier. Les réponses de l'API principale sont identiques avant et après. L'ancien système Shell (`media_open_current`, `media_get_command`) fonctionne toujours. |

## Tests qui nécessitent votre matériel (non réalisés)

1. **OBS sur le PC Windows** :
   - source `JUSTSTREAM_MEDIA` à l'adresse `http://10.1.1.94/media/` ;
   - chargement des modules JavaScript (PDF.js) par la version de CEF de votre OBS ;
   - fluidité ;
   - son dans le mixeur OBS ;
   - lecture des **MP4 H.264 et AAC**, et des MOV ou MKV réels. Chromium de test ne lit
     pas le H.264 ; OBS si.
2. **Raspberry Pi** :
   - serveur web réel (Apache ou nginx) et version de PHP ;
   - droits d'écriture de `www-data` sur `media/data/` ;
   - adresse exacte de `api.php`, à vérifier avec `?action=diagnostic` ;
   - débit des vidéos lourdes sur le réseau.
3. **Companion**, sur les deux instances : saisie des requêtes POST, chaînage Next Media
   puis Run Media avec délai, et retours d'état (`format=text`).
4. **Stream Deck et ATEM** : rendu de la source OBS dans la box SuperSource, et cadrage
   des PDF avec vos vrais documents.
5. **`focus_top`** : comparaison avec le cadrage obtenu par l'ancien système, dont le
   sens n'est pas documenté dans le projet.
6. **Cohabitation avec l'ancien système Shell** pendant la période de validation.
