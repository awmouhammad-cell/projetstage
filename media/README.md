# JustStream — lecteur de médias intégré à OBS (module `media`)

Le module affiche dans OBS le **véritable média courant de JustStream** : PDF, vidéos et
images. Il remplace l'ouverture des médias par commandes Shell sur le PC Windows.

- Le lecteur tient dans **une seule source navigateur**, `JUSTSTREAM_MEDIA`.
- Le Raspberry Pi ne fait que fournir les fichiers.
- Le décodage et le rendu sont faits par OBS sur le PC Windows : PDF.js pour les PDF,
  le décodeur HTML5 pour les vidéos.

**L'existant n'est pas modifié.**

- L'API principale, les overlays, le prompteur, les JSON, le générateur et les fichiers
  d'état ne changent pas.
- L'ancien système Shell (`media_open_current`, `media_get_command`, `command.txt`)
  continue de fonctionner. Ne le retirez qu'après validation du lecteur.

---

## 1. Fonctionnement

### Où le module lit ses informations

| Information | Source | Remarque |
|---|---|---|
| Stream actif | `api.php?action=stream_get_current` | Réponse texte, par HTTP |
| Phase active | `api.php?action=phase_get_current&stream=<stream>` | Réponse texte |
| Média courant | `api.php?action=media_get_current&stream=<stream>` | Nom de fichier dans `<stream>/medias/` |
| Page, `focus_top`, légende | Entrée `media[]` du JSON de la phase active dont le `path` UNC désigne ce fichier | Lecture seule, même règle de fichier que `getPhases()` : premier `phase_*.json` |

- **L'API principale reste la source de vérité** : le module ne lit jamais directement
  `state.json` ou `state_media.json`.
- Pour ne pas solliciter l'API sans arrêt, le module surveille seulement la **date de
  modification** des fichiers d'état. Il ne rappelle l'API que s'ils ont changé, et au
  moins toutes les 5 s.

### Commandes

| Commande | Effet |
|---|---|
| **Run Media** | Demande à l'API le média courant **à cet instant**, puis l'affiche. |
| **Next / Previous Media** | Inchangés : ce sont les appels existants de l'API principale. Le média affiché reste à l'antenne jusqu'au prochain Run Media, comme avec l'ancien système ; le média suivant est **préchargé** pour s'afficher aussitôt. Le réglage `on_selection_change` permet aussi `follow` (remplacement immédiat) ou `hide`. |
| **Changement de phase ou de stream** | Le média affiché est **masqué automatiquement** et ne réapparaît pas si l'on revient à l'ancienne phase : il faut un nouveau Run Media. Un média d'une ancienne phase ne peut donc pas s'afficher par accident. |
| **Kill Media** | Arrête la lecture, masque le média et libère le décodeur vidéo. |
| **Blank** | Masque temporairement, sans rien décharger. Une vidéo est mise en pause puis reprend. |
| **Pages, zoom, déplacements** | Enregistrés côté serveur. Le lecteur les rejoue : la vue est identique si OBS recharge la source, et un appui au bord du document ne s'accumule pas. |

### Formats

| Type | Extensions | Rendu |
|---|---|---|
| PDF | `pdf` | PDF.js 4.10 hébergé dans `vendor/pdfjs/`. La page du JSON est ouverte, affichée en entier. Pages, zoom et déplacements fonctionnent. Le rendu est net à chaque niveau de zoom. |
| Images | `png`, `jpg`, `jpeg`, `webp`, `gif`, `bmp` | Proportions respectées. Zoom et déplacements possibles. |
| Vidéos | `mp4`, `m4v`, `webm`, `mov`, `mkv`, `ogv` | Lecteur HTML5 avec le son. Play, Pause, Stop, Restart, Avancer et Reculer (bornés au début et à la fin ; en pause, la vidéo reste en pause). Après un rechargement de la source, la lecture reprend à la bonne position. |
| Autres | `avi`, `wmv`, `flv`, `doc(x)`, `xls(x)`, `ppt(x)`, `txt` | Non affichables par un navigateur. Run Media répond 415 et n'affiche rien. Utilisez l'ancien système Shell pour ces fichiers. |

Dans OBS, `mp4` et `mov` fonctionnent en H.264 et AAC. `mkv` dépend des codecs du fichier.

### `focus_top` — désactivé par défaut

Aucun code du projet n'utilise `focus_top` : son sens n'est documenté nulle part.
Lors du premier essai sur le matériel, l'appliquer agrandissait fortement un coin du
média à chaque Run Media. Il est donc **ignoré par défaut** (`'focus_top_format' => 'off'`) :
le média s'affiche toujours en entier, puis Zoom et déplacements depuis Companion.

Pour l'activer, réglez `focus_top_format` :

- `xywh` : rectangle `[x, y, largeur, hauteur]`, en points PDF (1/72 de pouce) ou en
  pixels pour une image, origine en haut à gauche, agrandi au maximum à l'écran ;
- `x1y1x2y2` : rectangle `[gauche, haut, droite, bas]`, mêmes unités.

`[0, 0, 0, 0]` signifie toujours aucun cadrage.

### Sécurité des fichiers (`media_api.php?action=file`)

- Seuls les fichiers **directement dans `<STREAM_ROOT>/<stream>/medias/`** sont servis.
  - Les noms contenant `/`, `\`, `..`, un octet nul ou commençant par `.` sont refusés.
  - Le chemin réel est vérifié avec `realpath`. Un lien symbolique qui sort du dossier
    `medias` est refusé.
- Seuls les types affichables sont servis, avec le bon type MIME et `nosniff`.
- Les **requêtes HTTP Range** sont prises en charge (avance rapide dans une vidéo),
  ainsi que HEAD et 304.
- Les fichiers sont lus par blocs de 256 Ko. Un fichier de plusieurs Go n'est jamais
  chargé en mémoire.
- Les chemins UNC du JSON sont acceptés (`&unc=\\10.1.1.94\Stream\stream1\medias\xx.pdf`)
  et convertis vers `STREAM_ROOT`. Les JSON ne sont pas modifiés.
- Les commandes sont protégées :
  - **POST uniquement** ;
  - réseaux locaux uniquement (`allowed_networks`) ;
  - refus des requêtes venant d'un autre site ;
  - jeton facultatif (`api_token`).

---

## 2. Fichiers

```
media/
├── index.html            lecteur OBS (source JUSTSTREAM_MEDIA) — aucun bouton, aucun texte
├── media_api.php         état, commandes Companion, service des fichiers, diagnostic
├── README.md             ce document
├── data/                 état du module (créé et écrit par PHP ; accès web refusé)
│   ├── .htaccess
│   └── .gitignore
└── vendor/pdfjs/         PDF.js 4.10.38, build « legacy » (Apache-2.0), local
    ├── pdf.min.js, pdf.worker.min.js
    ├── standard_fonts/, cmaps/
    └── LICENSE, VERSION.txt
```

Le module crée lui-même `data/media_state.json`, `data/selection_cache.json` et
`data/media_state.lock`. Il n'écrit **nulle part ailleurs**.

---

## 3. Installation sur le Raspberry Pi (10.1.1.94)

1. Copiez le dossier `media/` dans la racine du site web, à côté de `overlays/` et
   `prompteur/`. L'URL sera `http://10.1.1.94/media/`. Comme pour les autres modules,
   zippez le dossier `media` et copiez `media.zip` dans `\\10.1.1.94\Stream\`, puis
   lancez sur le Pi :

   ```bash
   sudo python3 -m zipfile -e /home/juststream/Stream/media.zip /var/www/html/
   ```

   ```bash
   rm /home/juststream/Stream/media.zip
   ```

   Adaptez `/var/www/html` si votre site est ailleurs.
2. Donnez le droit d'écriture sur `data/` au serveur web :

   ```bash
   sudo chown -R www-data:www-data /var/www/html/media/data
   ```

3. Trouvez l'adresse de votre API principale **vue depuis le Pi**. Cette commande doit
   afficher le nom du stream actif :

   ```bash
   curl 'http://127.0.0.1/preset-stream/api.php?action=stream_get_current'
   ```

   Si `api.php` est dans un sous-dossier, adaptez le chemin, par exemple
   `http://127.0.0.1/tout/api.php`. Reportez l'adresse dans `api_url`, en tête de
   `media_api.php`.
4. Vérifiez en tête de `media_api.php` les réglages `stream_root` (`/home/juststream/Stream`)
   et `unc_roots`.
5. Lancez le diagnostic :

   ```bash
   curl 'http://10.1.1.94/media/media_api.php?action=diagnostic'
   ```

   Il doit répondre `"ok": true`. Il affiche le stream, la phase et le média courants
   tels que le module les voit.

**Prérequis**

- PHP 7.4 ou plus récent.
- `curl` ou `allow_url_fopen` activé : c'est le cas par défaut. Aucune autre extension
  n'est nécessaire.
- Le serveur web doit pouvoir lire `STREAM_ROOT`, ce qui est déjà le cas pour l'API.

**Avec nginx**, `.htaccess` n'est pas lu. Ajoutez
`location /media/data/ { deny all; }`, ou laissez tel quel : ce dossier ne contient que
l'état d'affichage.

---

## 4. OBS — source navigateur `JUSTSTREAM_MEDIA`

| Paramètre | Valeur |
|---|---|
| Nom | `JUSTSTREAM_MEDIA` |
| URL | `http://10.1.1.94/media/` |
| Largeur / Hauteur | `1920` / `1080` |
| Fréquence d'images | `30`, ou `60` pour les vidéos à 60 i/s |
| Contrôler l'audio via OBS | **coché** (le son des vidéos passe par le mixeur OBS) |
| CSS personnalisé | vide : supprimez le CSS proposé par défaut |
| Arrêter la source quand elle n'est pas visible | **décoché** |
| Actualiser le navigateur quand la scène devient active | **décoché** |

**Fond**

- Quand rien n'est affiché, le fond est **transparent**.
- Autour d'un média qui n'a pas le format 16/9, le fond est **noir**. Pour un fond
  transparent, mettez `'letterbox' => 'transparent'` dans `media_api.php`.

**Diagnostic**

- `http://10.1.1.94/media/?debug=1` affiche un petit bandeau de diagnostic.
- **Ne l'utilisez jamais dans la source d'antenne.**

---

## 5. Companion — requêtes HTTP

Dans le module « Generic HTTP » de Companion, utilisez l'action **POST**, sans corps.
L'adresse de base est `http://10.1.1.94/media/media_api.php`.

| Bouton | Méthode | URL |
|---|---|---|
| Run Media | POST | `http://10.1.1.94/media/media_api.php?action=media_run` |
| Kill Media | POST | `http://10.1.1.94/media/media_api.php?action=media_kill` |
| Next Media | GET (**inchangé**) | `http://10.1.1.94/preset-stream/api.php?action=media_get_next` |
| Previous Media | GET (**inchangé**) | `http://10.1.1.94/preset-stream/api.php?action=media_get_previous` |
| Blank (bascule) | POST | `http://10.1.1.94/media/media_api.php?action=media_blank` |
| Blank on / off | POST | `…?action=media_blank_on`, `…?action=media_blank_off` |
| Next Page | POST | `http://10.1.1.94/media/media_api.php?action=media_page_next` |
| Previous Page | POST | `http://10.1.1.94/media/media_api.php?action=media_page_previous` |
| Zoom In | POST | `http://10.1.1.94/media/media_api.php?action=media_zoom_in` |
| Zoom Out | POST | `http://10.1.1.94/media/media_api.php?action=media_zoom_out` |
| Up | POST | `http://10.1.1.94/media/media_api.php?action=media_up` |
| Down | POST | `http://10.1.1.94/media/media_api.php?action=media_down` |
| Left | POST | `http://10.1.1.94/media/media_api.php?action=media_left` |
| Right | POST | `http://10.1.1.94/media/media_api.php?action=media_right` |
| Vue entière (nouveau) | POST | `http://10.1.1.94/media/media_api.php?action=media_view_reset` |
| Play/Pause (nouveau) | POST | `http://10.1.1.94/media/media_api.php?action=media_play_pause` |
| Play / Pause séparés | POST | `…?action=media_play`, `…?action=media_pause` |
| Restart (nouveau) | POST | `http://10.1.1.94/media/media_api.php?action=media_restart` |
| Stop (nouveau) | POST | `http://10.1.1.94/media/media_api.php?action=media_stop` (vidéo à l'arrêt au début, reste visible) |
| Avancer (nouveau) | POST | `http://10.1.1.94/media/media_api.php?action=media_forward` (10 s ; `&seconds=30` pour un autre pas) |
| Reculer (nouveau) | POST | `http://10.1.1.94/media/media_api.php?action=media_backward` (10 s ; `&seconds=30` pour un autre pas) |
| Aller à une position (nouveau) | POST | `http://10.1.1.94/media/media_api.php?action=media_seek&position=90` (en secondes) |

`<API>` est l'adresse actuelle de votre API principale, déjà utilisée par vos boutons.

**Sens des déplacements.** Up montre la partie **haute** du document, comme un défilement
vers le haut. Down, Left et Right suivent le même principe.

**Next Media puis Run Media sur le même bouton.** Ajoutez un délai d'environ 300 ms avant
`media_run`, pour que la sélection soit enregistrée avant le lancement.

**Réponses.** Elles sont en JSON. Ajoutez `&format=text` pour recevoir un simple texte.

**Codes d'erreur** :

- 405 : appel en GET ;
- 409 : commande sans objet, par exemple une page sur une image ;
- 415 : format non pris en charge ;
- 503 : API principale injoignable. L'antenne n'est pas modifiée.

**Variables et retours d'état (GET)** :
`http://10.1.1.94/media/media_api.php?action=media_get_state&format=text&field=CHAMP`

| `field` | Réponse |
|---|---|
| `shown` | `1` si un média est à l'antenne |
| `visible` | `1` après Run, `0` après Kill |
| `blank` | `1` pendant un Blank |
| `playing` | `1` si une vidéo est en lecture |
| `position` | Position de la vidéo, en secondes |
| `duration` | Durée de la vidéo, en secondes (connue une fois la vidéo chargée par OBS) |
| `remaining` | Temps restant, en secondes |
| `file` | Fichier affiché |
| `kind` | `pdf`, `image` ou `video` |
| `name` | Nom logique de l'entrée du JSON |
| `legend` | Légende de l'entrée du JSON (également affichée par l'overlay `overlays/index.html?type=media` tant que le média est à l'antenne) |
| `stream` | Stream du média affiché |
| `phase` | Phase du média affiché |
| `selection` | Média sélectionné dans l'API |
| `selection_changed` | `1` si la sélection diffère du média affiché |
| `event` | Dernier événement, par exemple « masqué automatiquement : phase changée » |

**Configuration Companion.** Le module ne modifie pas la configuration de Companion :
ces requêtes sont à saisir par vous.

---

## 6. Réglages (en tête de `media_api.php`)

| Réglage | Défaut | Rôle |
|---|---|---|
| `stream_root` | `/home/juststream/Stream` | Dossier des streams (lecture seule) |
| `api_url` | `http://127.0.0.1/preset-stream/api.php` | API principale vue depuis le Pi |
| `api_refresh_s` | `5` | Relecture minimale de l'API |
| `unc_roots` | `\\10.1.1.94\Stream`, `Z:\Stream` | Préfixes des chemins du JSON |
| `on_selection_change` | `keep` | Valeurs possibles : `keep`, `follow`, `hide` |
| `require_in_phase` | `false` | Refuser un fichier absent de `media[]` de la phase |
| `focus_top_format` | `off` | Valeurs possibles : `xywh`, `x1y1x2y2`, `off` |
| `poll_ms` | `300` | Délai de réaction du lecteur |
| `fade_ms` | `250` | Durée des fondus d'apparition et de disparition |
| `letterbox` | `#000000` | Couleur autour du média (`transparent` possible) |
| `zoom_step` | `1.25` | Pas du zoom |
| `zoom_max` | `8` | Zoom maximal |
| `pan_step` | `0.10` | Pas des déplacements |
| `video_end` | `hold` | Fin de vidéo : `hold`, `hide` ou `loop` |
| `seek_step` | `10` | Pas d'Avancer et Reculer, en secondes |
| `allowed_networks` | réseaux locaux | Adresses autorisées |
| `api_token` | vide | Jeton facultatif |
| `allow_get_actions` | `false` | Accepter les commandes en GET |

---

## 7. Limitations connues

- **`focus_top`** : son sens d'origine n'est pas connu (voir § 1). Il est ignoré par défaut.
- **Formats** :
  - `avi`, `wmv`, `flv` et les documents Office ne sont pas lisibles dans OBS ;
  - un `mkv` ou un `mov` dont le codec n'est pas H.264/VP8/VP9 ne s'affichera pas.
    Le média reste alors masqué, sans message à l'antenne.
- **Position de la vidéo** : elle est calculée par le serveur à partir des commandes.
  Après un rechargement de la source, la reprise est précise à quelques dixièmes de
  seconde.
- **Délai de réaction** : environ 0,3 s, réglable avec `poll_ms`.
- **Masquage sur changement de phase** : le lecteur doit être ouvert dans OBS ou ailleurs
  pour qu'il s'applique. Sans lecteur ouvert, il s'applique au premier affichage suivant.
- **Version d'OBS** : la source navigateur d'OBS doit accepter les modules JavaScript,
  ce qui est le cas d'OBS 28 et suivants. À vérifier sur votre poste.
