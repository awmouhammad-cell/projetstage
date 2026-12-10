# JustStream — Overlays V1 (version simplifiée : 4 fichiers)

> **Organisation actuelle** — dossier `overlays/` à copier dans le site web du Raspberry Pi :
>
> | Fichier | Rôle |
> |---|---|
> | `index.html` | les 6 overlays. Choix par l'URL : `index.html?type=intervenant`, `sujet`, `media`, `direct`, `horloge`, `logo`. **Sans `type`**, les 6 overlays sont dans la même source. |
> | `preview.html` | aperçu et mode démonstration |
> | `overlay_api.php` | API en lecture seule, configuration en tête du fichier |
> | `logo.png` | logo remplaçable |
>
> Les paramètres d'URL des sections suivantes s'ajoutent après `type` avec `&` :
> `index.html?type=sujet&scene=2`, `index.html?type=intervenant&fonction=Animateur`.
> La police est celle du PC OBS (Bahnschrift sous Windows 10/11).
> Les anciens dossiers `overlays/`, `css/`, `js/`, `api/`, `config/` et `assets/` cités plus bas
> sont désormais inclus dans ces 4 fichiers.


Habillage graphique dynamique pour OBS, au style « chaîne d'information », avec l'identité
JustStream (bleu `#08278B`, rouge `#DC2626`, blanc, bleu nuit `#101827`, typographie condensée,
bandeaux rectangulaires).

Six overlays, chacun dans sa propre page (1920 × 1080, **fond transparent**), à ajouter dans
OBS comme **sources navigateur** :

| Overlay | Page | Contenu |
|---|---|---|
| Intervenant | `index.html?type=intervenant` | `intv1.name` de la phase courante (bandeau bas gauche, entrée/sortie horizontale) |
| Sujet | `index.html?type=sujet` | Grand bandeau bleu, texte blanc en majuscules (voir §6 : origine du texte) |
| Média | `index.html?type=media` | `legend` du média **affiché par le lecteur media** (`/media/`) : apparaît au Run, disparaît au Kill ou au Blank, quelle que soit la vue. `?source=selection` : ancien comportement (média sélectionné + vue contenant `media`) |
| Direct | `index.html?type=direct` | Boîte rouge « DIRECT » |
| Horloge | `index.html?type=horloge` | HH:MM (heure du PC qui exécute OBS) |
| Logo | `index.html?type=logo` | PNG transparent remplaçable (`logo.png`) |

Tout fonctionne **sur le réseau local, sans Internet** : HTML, CSS et JavaScript natif, une
petite API PHP en lecture seule, police incluse dans le dossier. Pas de framework, pas de base
de données, pas de service cloud.

![Aperçu](docs/apercu.png)

---

## 1. Contenu du dossier

```
juststream_overlays/
    overlays/        les 6 pages à ajouter dans OBS
    css/             overlays.css : couleurs, positions, tailles, animations
    js/              overlay-core.js (connexion, sécurité), overlays.js, preview.js
    assets/          logo.png, fond-test.jpg, fonts/ (Barlow Condensed, licence OFL)
    api/             overlay.php (API en lecture seule) + config.php
    config/          config.js : adresse de l'API, fréquence, options
    preview.html     page d'essai : tous les overlays ensemble, mode démonstration
    tests/           tests automatisés (API PHP et navigateur)
```

## 2. Installation sur le Raspberry Pi

Le module s'installe **à côté** de votre API existante, sans la modifier.

1. Copiez le dossier `juststream_overlays` dans le dossier web servi par le Raspberry Pi,
   au même endroit que votre `api.php` (par exemple `/var/www/html/juststream_overlays`).
   Avec le partage Samba, vous pouvez aussi le copier depuis Windows puis le déplacer.

2. Ouvrez la configuration en tête de `overlay_api.php` et vérifiez **`stream_root`** : il doit être identique à
   `STREAM_ROOT` dans votre `config.php` (par défaut `/home/juststream/Stream`).
   Le fichier `config.php` de votre API n'est ni inclus ni modifié.

3. Vérifiez dans un navigateur :
   `http://10.1.1.94/overlays/overlay_api.php`
   La réponse doit être un texte JSON commençant par `{"ok":true,"api":"juststream-overlay"`.

Le serveur web doit pouvoir **lire** le dossier des streams, ce qui est déjà le cas pour votre
API actuelle. **Aucun droit d'écriture n'est nécessaire.** PHP 8.1 ou plus récent est requis,
comme pour votre API (`array_is_list`).

> Remplacez `10.1.1.94/juststream_overlays` par l'adresse réelle où vous avez copié le dossier,
> dans toutes les adresses de ce document.

### Ce que fait l'API overlay (et ce qu'elle ne fait jamais)

`overlay_api.php` reproduit la lecture de vos fichiers d'état **sans jamais écrire** :

| Information | Lue dans | Si absent ou invalide |
|---|---|---|
| Stream courant | `Stream/state.json` → `current_stream` | premier stream (tri naturel), **non enregistré** |
| Phase courante | `<stream>/state.json` → `current_phase` | première phase, **non enregistrée** |
| Fichier de phase | `phase.json`, sinon premier `phase_*.json` (comme `getPhaseFilePath`) | — |
| Vue courante | `<stream>/phases/<phase>/state_view.json` → `current_view` | première vue, **non enregistrée** |
| Intervenant | `intv1` de la phase | bandeau masqué |
| Média courant | `<stream>/state_media.json` → `current_media` | **aucun média affiché** |
| Légende | entrée de `media` dont le `path` se termine par ce nom de fichier | bandeau masqué |
| Scène / thème | déduits (voir §6) | bandeau Sujet vide, accent rouge |

- Elle n'inclut pas votre `functions.php`, dont les actions `*_get_current` réécrivent les
  fichiers d'état ; elle n'appelle **jamais** `next` ni `previous`.
- Elle n'accepte que `GET` (les autres méthodes reçoivent une erreur 405) et ignore tout
  paramètre : aucune donnée envoyée par un navigateur ne peut influencer un chemin de fichier.
- Les noms lus dans les fichiers d'état sont validés (`^[A-Za-z0-9_-]+$` pour les streams et
  phases, nom de fichier simple pour les médias) et chaque chemin est vérifié **à l'intérieur**
  du dossier des streams (liens symboliques compris).
- Les textes sont nettoyés (caractères de contrôle supprimés, 200 caractères maximum) ; les
  fichiers JSON de plus de 2 Mo sont ignorés.
- Chaque valeur indique sa provenance : `"source": "state"` (fichier d'état), `"fallback"`
  (valeur par défaut calculée) ou `"inferred"` (scène déduite). Les anomalies sont listées
  dans `warnings`.

## 3. Configurer l'adresse du serveur

Les overlays trouvent l'API grâce à **le bloc `JUSTSTREAM_OVERLAY_CONFIG` au début du script de `index.html`** :

```js
apiUrl: "../api/overlay.php",
```

- **Cas normal** : OBS ouvre les pages depuis le Raspberry Pi
  (`http://10.1.1.94/juststream_overlays/overlays/...`). L'adresse relative fonctionne
  telle quelle : rien à modifier.
- **Pages copiées sur le PC OBS** (sources navigateur en « fichier local ») : indiquez
  l'adresse complète, par exemple
  `apiUrl: "http://10.1.1.94/overlays/overlay_api.php",`.
- **Pour une seule source**, ajoutez `?api=` à son URL :
  `intervenant.html?api=http://10.1.1.94/overlays/overlay_api.php`.

Autres réglages de `config.js` : `pollMs` (intervalle entre deux lectures, 750 ms par défaut,
paramètre d'URL `?poll=`), `timeoutMs`, `maxRetryMs`, textes des étiquettes, couleurs d'accent
par thème, emplacement du logo.

**Connexion** : une seule requête à la fois (la suivante part quand la précédente est
terminée) ; délai maximum de 2,5 s. En cas de coupure, l'overlay **garde les dernières
données valides** à l'écran et réessaie automatiquement en espaçant les tentatives
(jusqu'à 5 s). Une réponse invalide (page d'erreur HTML, JSON inattendu) est ignorée de la
même façon. Une animation ne se rejoue **que si le texte affiché change**.

## 4. Tester dans un navigateur

1. Ouvrez **`http://10.1.1.94/overlays/preview.html`**.
2. **Démonstration** (mode par défaut) : Intervenant « Momo », Sujet « Présentation de
   JustStream », Légende « Bouton du Stream Deck », DIRECT et horloge. Modifiez les champs pour
   voir les animations. **Aucune requête n'est envoyée au serveur** : rien n'est lu ni modifié.
3. **Données réelles** : l'aperçu lit l'API overlay (lecture seule) et affiche stream, phase,
   vue, média et scène, avec leur provenance et les éventuels avertissements. Une seule requête
   est partagée par tous les overlays de l'aperçu.
4. Choisissez le fond : image de test, gris, damier (pour vérifier la transparence), noir, vert.
5. Cochez ou décochez chaque overlay ; « Rejouer les entrées » relance les animations.
6. La rubrique **Adresses pour OBS** donne les URL exactes à copier.

Chaque overlay peut aussi être ouvert seul, en démonstration :
`overlays/intervenant.html?demo=1`. Ajoutez `&debug=1` pour afficher un petit indicateur de
connexion (à ne jamais laisser à l'antenne).

Sans Raspberry Pi, sur un PC disposant de PHP :

```bash
php -S 127.0.0.1:8080 -t juststream_overlays
```

puis ouvrez `http://127.0.0.1:8080/preview.html` (le mode démonstration fonctionne même sans
dossier de streams).

## 5. Ajouter les overlays dans OBS

Pour chaque overlay, dans la scène OBS voulue :

1. **Sources → + → Navigateur**, nommez la source (ex. `OV Intervenant`).
2. **URL** : `http://10.1.1.94/overlays/index.html?type=intervenant`
3. **Largeur** `1920`, **Hauteur** `1080`.
4. Laissez le **CSS personnalisé** par défaut (il rend le fond transparent).
5. **Décochez** « Arrêter la source quand elle n'est pas visible » (*Shutdown source when not
   visible*) : la page reste connectée et réapparaît instantanément.
6. **Décochez** « Actualiser le navigateur quand la scène devient active ».
7. Placez la source **au-dessus** des caméras dans la liste des sources.

| Overlay | URL |
|---|---|
| Intervenant | `http://10.1.1.94/overlays/index.html?type=intervenant` |
| Sujet | `http://10.1.1.94/overlays/index.html?type=sujet` |
| Média | `http://10.1.1.94/overlays/index.html?type=media` |
| Direct | `http://10.1.1.94/overlays/index.html?type=direct` |
| Horloge | `http://10.1.1.94/overlays/index.html?type=horloge` |
| Logo | `http://10.1.1.94/overlays/index.html?type=logo` |

Paramètres d'URL utiles :

| Paramètre | Overlay | Effet |
|---|---|---|
| `?fonction=Animateur` | Intervenant | Deuxième ligne sous le nom |
| `?majuscules=0` | Intervenant | Nom tel qu'écrit dans le JSON |
| `?texte=Mon sujet` | Sujet, Direct | Texte fixe |
| `?scene=2` | Sujet | Nom de la 2ᵉ scène de la phase courante (relu en direct) |
| `?mode=off` | Sujet | N'utilise pas la scène déduite |
| `?label=` | Sujet, Média | Étiquette (vide = masquée) |
| `?theme=blue` | tous | Force la couleur d'accent |
| `?secondes=1`, `?clignote=1` | Horloge | HH:MM:SS, séparateur clignotant |
| `?src=../assets/autre.png` | Logo | Autre image |
| `?api=…`, `?poll=500` | tous | Adresse de l'API, intervalle |
| `?demo=1`, `?debug=1` | tous | Démonstration, indicateur de connexion |

## 6. Contrôler l'affichage depuis Companion

La **visibilité** de chaque overlay se commande dans OBS, donc depuis Companion avec le
module **OBS Studio** (connexion OBS WebSocket) :

1. Dans Companion, ajoutez la connexion **OBS Studio** (adresse du PC OBS, port `4455`, mot de
   passe défini dans OBS → Outils → Paramètres du serveur WebSocket).
2. Sur un bouton du Stream Deck, ajoutez l'action **Set Source Visibility** (afficher /
   masquer / basculer) : choisissez la scène et la source (`OV Intervenant`, `OV Direct`…).
3. Pour un retour lumineux, ajoutez un *feedback* « Source visible » sur le même bouton.

**Animations à l'affichage** : quand OBS réaffiche la source, l'overlay rejoue son animation
d'entrée (événement `obsSourceVisibleChanged`). **À la disparition**, OBS masque la source
instantanément ; pour une sortie douce, définissez dans OBS une transition de masquage
(clic droit sur la source → *Transition de masquage* → Fondu, 300 ms).

Le **contenu**, lui, suit automatiquement la régie : quand Companion change de phase, de vue
ou de média avec vos actions habituelles, l'overlay se met à jour en moins d'une seconde.
Le bandeau Média disparaît de lui-même quand la vue courante n'affiche pas de média.

### Le bandeau Sujet et la « scène active »

Votre système **ne mémorise pas de scène active** : aucun fichier d'état ni aucune action de
l'API ne l'indique. Le module **n'invente pas** cette information :

- **Mode automatique (par défaut)** : la scène est **déduite** uniquement si elle est
  déterminée sans ambiguïté : une seule scène de la phase courante utilise la vue courante
  (ou, s'il y en a plusieurs, une seule utilise aussi le média courant). Avec votre
  `phase_1.json`, chaque vue correspond à une scène : la déduction est fiable. Si plusieurs
  scènes correspondent, le bandeau reste vide et un avertissement est renvoyé. L'API indique
  `"source": "inferred"`.
- **`?scene=N`** : une source OBS par scène (`sujet.html?scene=1`, `sujet.html?scene=2`…), que
  Companion affiche ou masque comme les autres sources. Le texte reste lu en direct dans la
  phase courante.
- **`?texte=…`** : texte fixe, indépendant du JSON.

Le thème de la scène retenue (`red`, `blue`) colore l'accent (étiquette, filets) ; les couleurs
se règlent dans `config.js` → `themeAccents`.

## 7. Remplacer le logo

Remplacez **`logo.png`** par votre image (PNG à fond transparent, environ
600 × 120 px). Elle est affichée au maximum en 300 × 110 px en haut à droite (réglable,
voir §8). Pour utiliser un autre fichier sans écraser celui-ci :
`logo.html?src=../assets/mon-logo.png`, ou modifiez `logo.src` dans `config.js`.
Si l'image est introuvable, rien n'est affiché.

## 8. Modifier les couleurs et les positions

Tout se règle au début de **le bloc `<style>` de `index.html`**, dans le bloc `:root` :

```css
--js-blue: #08278B;      /* bleu principal */
--js-red: #DC2626;       /* rouge */
--js-night: #101827;     /* bleu nuit */
--lt-left: 96px;         /* Intervenant : distance au bord gauche */
--lt-bottom: 216px;      /* Intervenant : distance au bas de l'image */
--sujet-width: 1460px;   /* largeur du bandeau Sujet */
--clock-right: 96px;     /* Horloge */
--js-in: 420ms;          /* durée d'apparition */
```

Les positions sont en pixels sur l'image 1920 × 1080. Rechargez ensuite la source dans OBS
(Propriétés → *Actualiser le cache de la page actuelle*). Vous pouvez aussi déplacer ou
redimensionner une source directement dans OBS.

## 9. Sécurité

- Textes du JSON affichés uniquement avec `textContent` : un nom contenant du HTML
  (`<img onerror=…>`) s'affiche tel quel, sans être interprété (vérifié par test).
- Réponses de l'API vérifiées (format, taille) avant usage ; une réponse invalide est ignorée.
- Mode démonstration et aperçu : aucune écriture, aucune requête en démonstration.
- Aucune commande système, ni côté PHP ni côté navigateur.
- `?src=` du logo : seulement un chemin relatif, `http(s)` ou une image `data:`.

## 10. Tests automatisés

Tous les tests utilisent des **dossiers temporaires**, jamais le dossier de production.

```bash
python -m pytest -v tests/test_overlay_api.py
```

38 tests de l'API PHP :
- lecture des fichiers d'état et valeurs de repli ;
- empreinte de toute l'arborescence (contenu et date) **identique** avant et après chaque
  appel, y compris quand les fichiers d'état manquent ou sont invalides ;
- noms malveillants refusés (`../`, chemins absolus, octet nul, lien symbolique sortant) ;
- JSON invalide, BOM, scène ambiguë ;
- résultats **identiques à votre `api.php`** (`stream_get_current`, `phase_get_current`,
  `view_get_current`, `media_get_current`) quand l'état est valide ;
- en-têtes HTTP et refus de `POST`.

```bash
node tests/test_overlays_browser.js
```

21 tests dans Chromium (Playwright) :
- transparence des 6 pages et absence de requête en démonstration ;
- injection HTML ;
- une seule requête à la fois, même avec une API lente ;
- aucune animation relancée sans changement ;
- conservation des données pendant une coupure puis reprise ;
- bandeau Média, modes du Sujet, thème, texte long ;
- événement OBS, horloge, logo ;
- aperçu : démonstration et données réelles.

Les fichiers `tests/fixtures/` sont des copies de vos `api.php`, `functions.php`,
`config.php` et `phase_1.json`, utilisées uniquement par les tests.

## 11. Limites et points qui demandent une information ou une modification de votre système

1. **Scène active non mémorisée** (voir §6) : la déduction ne fonctionne que si chaque vue
   correspond à une seule scène. Pour un suivi exact, il faudrait que la régie enregistre la
   scène choisie, par exemple dans `<stream>/phases/<phase>/state_scene.json`
   (`{"current_scene": "…"}`) écrit par une nouvelle action Companion. Cette modification
   n'a **pas** été faite ; l'API overlay pourrait la lire en quelques lignes.
2. **« Média sélectionné »** (seulement avec `?source=selection`) : votre API considère toujours qu'un média est courant (le premier
   fichier par défaut). Le module affiche la légende seulement si `state_media.json` existe, si
   le fichier est référencé dans la phase courante **et** si le nom de la vue courante contient
   `media` (règle déduite de vos noms de vues `intv1_media` / `intv1_only`). Si vos futures vues
   ne suivent pas cette convention, modifiez `media_view_marker` dans la configuration en tête de `overlay_api.php`
   (`''` = ignorer la vue). **Par défaut, l'overlay utilise désormais l'information explicite « média à l'antenne »** du lecteur media (`/media/media_api.php?action=media_get_state` : `show` et `shown.legend`). Adresse modifiable avec `?media_api=` ou `media.playerApi` dans la configuration en tête de `index.html`.
3. **Correspondance média ↔ légende** : elle se fait sur le nom de fichier à la fin du `path`
   UNC. Si deux entrées de `media` pointent vers le même fichier, la première est retenue.
4. **`view_load_current`** lit `<stream>/state_view.json` alors que `view_next` / `view_previous`
   écrivent dans le dossier de la phase. L'overlay suit la phase (comme `view_get_current`) ;
   si Companion utilise `view_load_current`, l'ATEM et l'overlay peuvent diverger.
5. **`phase.json` / `phase_*.json`** : comme votre API, l'overlay lit `phase.json` en priorité
   s'il existe. Deux fichiers différents dans une même phase donneraient des informations
   contradictoires.
6. **Horloge** : heure du PC OBS (aucune source d'heure réseau dans votre système).
7. **Intervenants multiples** : seul `intv1` est affiché ; `intv2`… nécessiteraient une
   convention (quel intervenant à quel moment).
8. **Couleur `bgccolor`** de l'intervenant : renvoyée par l'API mais non utilisée, car son rôle
   exact (fond de box ATEM ?) n'est pas documenté.
9. **Emplacement web** : l'adresse exacte du dossier web sur le Raspberry Pi n'apparaît pas dans
   vos fichiers ; `10.1.1.94/juststream_overlays` est un exemple.
10. Compatibilité vérifiée avec Chromium récent (moteur de la source navigateur d'OBS 28+).

## 12. Licences

Police **Barlow Condensed** © The Barlow Project Authors, sous licence SIL Open Font License 1.1
(`assets/fonts/OFL-BarlowCondensed.txt`), incluse localement : aucun accès à Internet n'est
nécessaire.
