# JustStream — Prompteur V1

Bandeau de texte défilant **intégré à la vidéo diffusée**, comme sur une chaîne d'information.
Ce n'est pas un téléprompteur pour le présentateur. C'est une **source navigateur OBS
indépendante** des autres overlays, pilotée depuis Companion.

- Bandeau de 1920 × 60 px, texte blanc de 28 px sur fond noir semi-transparent (60 %).
- Une seule ligne, défilement fluide de droite à gauche à vitesse constante.
- Aucun bouton, contour ou titre : seul le bandeau apparaît, le reste de la page est
  transparent.
- Le texte vient du fichier indiqué par la propriété `prompteur` de la scène active
  (ex. `test.txt`). Le bandeau se masque tout seul s'il n'y a pas de texte.
- Une API PHP dédiée offre show, hide, play, pause, vitesse, restart, reload et état ; elle
  écrit uniquement son propre fichier `prompteur_state.json`.
- Le module fonctionne sur le réseau local, sans Internet, sans base de données et sans
  framework.

![Prévisualisation](docs/apercu.png)

---

## 1. Ce que l'analyse de l'existant a montré

| Question | Constat dans vos fichiers | Solution retenue |
|---|---|---|
| Stream courant | `Stream/state.json` → `current_stream` | lu tel quel, avec le même repli que votre API (premier stream), **jamais enregistré** |
| Phase courante | `<stream>/state.json` → `current_phase` | idem |
| Vue courante | `<stream>/phases/<phase>/state_view.json` → `current_view` | idem (comme `view_get_current`) |
| **Configuration active (scène)** | **Aucun fichier ni aucune action ne la mémorise.** `scenes` n'est lu par aucune action de votre `api.php`. | Déduite de la vue courante si c'est sans ambiguïté, **ou** choisie depuis Companion (`prompteur_scene`), voir §6 |
| Propriété `prompteur` | dans chaque scène : nom de fichier (`"test.txt"`) ou `""` | utilisée telle quelle ; **le JSON n'est pas modifié** |
| **Emplacement des fichiers texte** | **Non défini** par votre API ; le JustStream Generator utilise `<stream>/prompteur/` | recherche dans `<stream>/prompteur/`, puis dans le dossier de la phase, puis à la racine du stream (configurable) |

L'API du prompteur **n'inclut pas** votre `functions.php`, car ses actions `*_get_current`
réécrivent les fichiers d'état. Elle n'appelle jamais `next` ni `previous` et n'écrit **rien**
dans le dossier des streams (vérifié par les tests).

## 2. Organisation des fichiers

Le module tient en **3 fichiers**, à copier dans un dossier `prompteur/` du site web :

```
prompteur/
    index.html            source OBS (style et script inclus, aucune commande visible)
    preview.html          prévisualisation avec commandes de test
    prompteur_api.php     API + configuration (en tête du fichier) + lecture de vos JSON
    prompteur_state.json  état : créé automatiquement par prompteur_api.php à la première commande
```

Les tests automatisés et cette documentation sont dans un dossier séparé
(`prompteur_extras/`), inutile sur le Raspberry Pi. La police du texte est celle du PC OBS
(Bahnschrift sous Windows 10/11, sinon Arial Narrow ou Arial).

## 3. Installation sur le Raspberry Pi

Voir aussi la procédure pas à pas donnée avec le fichier `prompteur.zip`.

1. Copiez `prompteur.zip` dans le partage `\\10.1.1.94\Stream\` depuis Windows (un **fichier**
   zip à la racine du partage n'est pas pris pour un stream ; un **dossier** le serait).
2. Sur le Raspberry Pi (clavier/écran ou `ssh`), décompressez-le dans le site web et donnez
   l'écriture au serveur web :

   ```bash
   sudo python3 -m zipfile -e /home/juststream/Stream/prompteur.zip /var/www/html/
   ```

   ```bash
   sudo chown -R www-data:www-data /var/www/html/prompteur && rm /home/juststream/Stream/prompteur.zip
   ```

3. Vérifiez en tête de `prompteur_api.php` la ligne `stream_root` : même valeur que `STREAM_ROOT` dans
   votre `config.php` (par défaut `/home/juststream/Stream`).
4. PHP 8.1 ou plus et l'extension **mbstring** sont nécessaires :

   ```bash
   php -v && php -m | grep -i mbstring
   ```

5. Ouvrez `http://10.1.1.94/prompteur/preview.html` depuis un PC du réseau.

### Permissions nécessaires

| Chemin | Droit pour `www-data` | Pourquoi |
|---|---|---|
| `/var/www/html/prompteur/` | **lecture + écriture** | création de `prompteur_state.json`, de son verrou `.prompteur.lock` et écriture atomique (fichier temporaire puis renommage) |
| `/home/juststream/Stream` et ses sous-dossiers | **lecture seule** | fichiers d'état, JSON des phases, fichiers texte : déjà nécessaire pour votre API actuelle |

Vérification :

```bash
sudo -u www-data cat /home/juststream/Stream/stream1/prompteur/test.txt
```

Si la commande échoue, `www-data` ne peut pas lire le dossier des streams.

## 4. Configuration réseau

- Le Raspberry Pi (10.1.1.94) sert les pages et l'API sur le port **80**. Le PC OBS et le
  PC Companion doivent pouvoir l'atteindre (`http://10.1.1.94/prompteur/preview.html`
  depuis chacun).
- **Adresses autorisées** (`allowed_networks` dans la configuration en tête de `prompteur_api.php`) : par défaut les
  réseaux privés (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) et la machine locale.
  Toute autre adresse reçoit une erreur 403. Vous pouvez restreindre la liste, par exemple
  `['10.1.1.0/24']`.
- **Jeton facultatif** (`api_token`) : s'il est renseigné, les actions qui modifient l'état
  exigent l'en-tête `X-Prompteur-Token: <jeton>`. La lecture de l'état reste libre pour OBS.
- Les actions qui modifient l'état exigent **POST**. Elles sont refusées si elles
  proviennent d'une page web d'un autre site (protection contre les requêtes intersites).
- Si les pages sont copiées sur le PC OBS au lieu d'être servies par le Pi, indiquez l'API
  complète dans l'URL :
  `index.html?api=http://10.1.1.94/prompteur/prompteur_api.php`.

## 5. Les fichiers texte

Emplacement recommandé (convention du JustStream Generator) :

```
/home/juststream/Stream/<stream>/prompteur/<fichier>.txt
\\10.1.1.94\Stream\<stream>\prompteur\<fichier>.txt        (depuis Windows)
```

Si le fichier n'y est pas, il est cherché dans `<stream>/phases/<phase>/`, puis dans
`<stream>/`. L'ordre se règle avec `text_dirs`.

- **Une ligne du fichier = un segment** : les lignes sont mises bout à bout, séparées par
  `   •   ` (réglable avec `line_separator`). Les lignes vides sont ignorées.
- **Encodage** : UTF-8 (avec ou sans BOM), « Unicode » du Bloc-notes (UTF-16) ou ANSI
  Windows. Les accents s'affichent correctement dans tous les cas.
- **Limites** : 64 Ko par fichier, 10 000 caractères affichés.
- **Nom du fichier** : un nom simple en `.txt`, sans dossier (`../`, `/`, `\` sont refusés).
  Un lien symbolique qui sort du dossier des streams est ignoré.
- **Mise à jour automatique** : le fichier est relu à chaque interrogation (toutes les
  400 ms). Si vous l'enregistrez avec un autre texte, le bandeau redémarre proprement avec
  le nouveau texte, sans action à faire.
- Le texte est affiché comme du **texte brut** : une balise HTML s'affiche telle quelle et
  n'est jamais interprétée.

## 6. Configuration active (scène) : fonctionnement et choix depuis Companion

Votre système ne mémorise pas la scène active ; le prompteur n'invente pas cette
information. Il retient la scène ainsi :

1. **Scène choisie depuis Companion** avec `prompteur_scene` (numéro ou nom). Ce choix
   ne vaut que pour le stream et la phase en cours : dès que la phase change, le
   prompteur revient en mode automatique.
2. **Sinon, mode automatique** :
   - la scène est celle de la phase courante qui utilise la **vue courante** ;
   - si plusieurs scènes utilisent cette vue, il garde celle qui utilise aussi le **média
     courant** ;
   - si elles ont toutes le même fichier `prompteur`, il n'y a pas d'ambiguïté réelle.

   Avec votre `phase_1.json`, chaque vue a sa scène : `intv1_only` donne `test.txt`, et
   `intv1_media` donne un prompteur vide (bandeau masqué).
3. **Si la scène reste indéterminée**, le bandeau est masqué et l'avertissement
   « choisissez-la avec prompteur_scene » apparaît dans `prompteur_get_state` et dans la
   prévisualisation.

Le prompteur suit automatiquement les changements faits avec vos actions Companion
habituelles (phase, vue, média), en moins d'une demi-seconde.

> **Pour un suivi exact**, il faudrait que la régie enregistre la scène réellement choisie.
> C'est ce que fait `prompteur_scene` (dans l'état du prompteur, pas dans vos JSON). Placez
> cette action sur le même bouton Companion que les actions qui changent de vue, ATEM, etc.

## 7. Ajouter la source dans OBS

1. **Sources → + → Navigateur**, nom : `Prompteur`.
2. **URL** : `http://10.1.1.94/prompteur/index.html`
3. **Largeur** `1920`, **Hauteur** `60`.
4. Cochez **« Utiliser une fréquence d'images personnalisée »** et réglez **60** FPS.
5. Laissez le **CSS personnalisé** par défaut (fond transparent).
6. Décochez **« Arrêter la source quand elle n'est pas visible »** et **« Actualiser le
   navigateur quand la scène devient active »** : le texte garde sa position.
7. Placez la source où vous voulez (glisser dans l'aperçu, ou clic droit → Transformer →
   Modifier la transformation, ex. position Y = 1020 pour le bas de l'image). Placez-la
   au-dessus des caméras dans la liste.

Le bandeau peut aussi être masqué ou affiché par l'œil d'OBS. Pour l'animation, préférez
`prompteur_show` / `prompteur_hide` : le bandeau apparaît et disparaît en fondu.

### Changer l'apparence

Pour tous les postes, modifiez la configuration en tête de `prompteur_api.php`, section `display` :

| Réglage | Défaut | Rôle |
|---|---|---|
| `height` | 60 | hauteur du bandeau (px) |
| `font_size` | 28 | taille du texte (px) |
| `font_weight` | 600 | graisse : 500 ou 600 |
| `text_color` | `#FFFFFF` | couleur du texte |
| `background_color` | `#000000` | couleur du fond |
| `background_opacity` | 0.6 | transparence du fond (0 = invisible, 1 = opaque) |
| `edge_fade` | 48 | fondu du texte aux deux extrémités (px) |
| `position` | `bottom` | place du bandeau si la source OBS est plus haute que le bandeau |
| `hide_animation_ms` | 300 | durée d'apparition / disparition |
| `scroll_when_hidden` | false | continuer à défiler quand le bandeau est masqué |

Les changements sont pris en compte en moins d'une seconde, sans recharger OBS.

La **vitesse par défaut** (`speed_default`, 120 px/s), le **pas** (`speed_step`, 20) et les
**limites** (20 à 600 px/s) sont aussi dans `config.php`.

Pour **une seule source**, ajoutez des paramètres d'URL (prioritaires), par exemple :
`index.html?taille=32&couleur=FFD400&fond=08278B&opacite=0.8&hauteur=70`
(paramètres possibles : `taille`, `hauteur`, `couleur`, `fond`, `opacite`, `graisse`,
`fondu`, `position`).

## 8. Commandes Companion

Utilisez le module **Generic HTTP** (*HTTP Requests*) de Companion, action **POST**.
L'URL de base est `http://10.1.1.94/prompteur/prompteur_api.php`.

| Commande | Méthode | URL |
|---|---|---|
| Afficher | POST | `http://10.1.1.94/prompteur/prompteur_api.php?action=prompteur_show` |
| Masquer | POST | `…/prompteur_api.php?action=prompteur_hide` |
| Alterner la visibilité | POST | `…/prompteur_api.php?action=prompteur_toggle` |
| Lancer / reprendre | POST | `…/prompteur_api.php?action=prompteur_play` |
| Pause | POST | `…/prompteur_api.php?action=prompteur_pause` |
| Alterner lecture / pause | POST | `…/prompteur_api.php?action=prompteur_toggle_play` |
| Accélérer (+20 px/s) | POST | `…/prompteur_api.php?action=prompteur_speed_up` |
| Ralentir (−20 px/s) | POST | `…/prompteur_api.php?action=prompteur_speed_down` |
| Recommencer le texte | POST | `…/prompteur_api.php?action=prompteur_restart` |
| Recharger le fichier | POST | `…/prompteur_api.php?action=prompteur_reload` |
| Récupérer l'état | **GET** | `…/prompteur_api.php?action=prompteur_get_state` |
| *Vitesse précise* | POST | `…/prompteur_api.php?action=prompteur_set_speed&value=150` |
| *Choisir la scène* | POST | `…/prompteur_api.php?action=prompteur_scene&scene=2` (numéro ou nom) |
| *Revenir à la scène automatique* | POST | `…/prompteur_api.php?action=prompteur_scene_auto` |

Dans l'action POST de Companion :
- **URL** : celle du tableau ;
- **Body** : vide (ou `{"action":"prompteur_pause"}` avec le type `application/json`) ;
- **Header** : `X-Prompteur-Token: votre-jeton`, seulement si vous avez défini `api_token`.

Chaque réponse est un JSON, par exemple :
`{"ok":true,"action":"prompteur_pause","state":{"visible":true,"playing":false,"speed":120,…}}`.
Une erreur renvoie `"ok": false` et un message `error`, avec le code HTTP 400, 401, 403,
405 ou 500.

`prompteur_reload` relit le fichier et **reprend le texte au début**. Une simple
modification du fichier est de toute façon détectée automatiquement (§5).

### Feedbacks Companion (récupérer l'état)

**Méthode simple (texte brut).** L'API renvoie une seule valeur, sans JSON :

| URL (GET) | Réponse |
|---|---|
| `…/prompteur_api.php?action=prompteur_get_state&format=text&field=playing` | `1` en lecture, `0` en pause |
| `…&format=text&field=visible` | `1` / `0` (visibilité demandée) |
| `…&format=text&field=shown` | `1` si le bandeau est réellement affiché (visible **et** texte présent) |
| `…&format=text&field=speed` | vitesse en px/s, ex. `120` |
| `…&format=text&field=has_text` | `1` si un texte est configuré |
| `…&format=text&field=scene`, `…&field=file` | nom de la scène, nom du fichier |

**Méthode JSON.** `GET …/prompteur_api.php?action=prompteur_get_state` renvoie notamment :
- `state.visible`, `state.playing`, `state.speed` ;
- `shown` (bandeau réellement affiché) ;
- `content.scene.name`, `content.file` ;
- `warnings` (anomalies).

Mise en place dans Companion 3 (les noms exacts des options dépendent de la version du
module Generic HTTP) :

1. Créez un **déclencheur** (Triggers) « toutes les 1 seconde ». Son action **GET** vers
   l'URL d'état enregistre la réponse dans une **variable personnalisée**, par exemple
   `prompteur_playing` avec `format=text&field=playing`.
2. Sur le bouton, ajoutez le feedback **Internal → Variable: Check value** :
   `$(custom:prompteur_playing)` égal à `1` → fond vert.
3. Avec la réponse JSON complète dans une variable, l'expression
   `jsonpath($(custom:prompteur_state), '$.state.playing')` donne la même information.

## 9. Prévisualisation (sans OBS, sans caméra, sans ATEM)

`http://10.1.1.94/prompteur/preview.html`

- **Démonstration** (par défaut) : modifiez le texte, puis utilisez lecture/pause,
  accélérer/ralentir, recommencer, recharger, afficher/masquer, la taille, la hauteur,
  l'opacité, les couleurs et le placement dans l'image.
  L'état de démonstration n'existe que dans la page : **aucune requête n'est envoyée** et
  `prompteur_state.json` n'est jamais modifié (vérifié par test).
- **Production (lecture seule)** : affiche le vrai bandeau avec le contexte détecté
  (stream, phase, vue, scène, fichier, état, avertissements). Cette vue n'envoie que des
  requêtes `GET`.
- Les commandes n'existent que dans `preview.html` ; `index.html` n'en contient aucune.
- `index.html?demo=1` affiche aussi un texte de démonstration, sans réseau, utile pour régler
  la source dans OBS avant la mise en production.

## 10. Comportement du défilement

- Le texte entre par la droite et sort par la gauche. Quand il a **entièrement** quitté
  l'écran, il repart du bord droit.
- La vitesse est en **pixels par seconde** : elle est donc la même pour un texte court ou
  long (le temps de passage dépend de la longueur, pas la vitesse).
- **Pause** : le texte s'arrête à sa position exacte. **Reprise** : il repart de cette
  position.
- **Changement de vitesse** : transition progressive d'environ 0,3 s, sans saut.
- Les **actualisations** de l'API ne touchent ni au texte ni à sa position. Le texte n'est
  même renvoyé que s'il a changé ; sinon, seule son empreinte circule.
- Un **changement réel de texte** fait disparaître l'ancien texte en fondu ; le nouveau
  entre ensuite par la droite.
- **Coupure réseau** : le dernier texte continue de défiler et l'état reste le dernier
  connu. La page réessaie automatiquement, toutes les 0,4 s puis en espaçant jusqu'à 5 s.
- Le défilement utilise `requestAnimationFrame`, un déplacement accéléré par la carte
  graphique (`translate3d`) et un temps réel mesuré : il reste fluide à 60 FPS dans OBS.
- Quand le bandeau est masqué, le texte reste figé et repart d'où il était à l'affichage.

## 11. Tests

### Tests automatisés réalisés (dans mon environnement)

Tous travaillent sur des **copies temporaires** du module et du dossier des streams.

```bash
python -m pytest -v prompteur_extras/tests/test_prompteur_api.py
```

**53 tests de l'API PHP** :
- texte de la scène déduite ;
- ordre de recherche des dossiers ;
- noms de fichiers dangereux refusés (`../`, chemins absolus, `.php`, octet nul) ;
- lien symbolique sortant ;
- encodages (BOM, ANSI, UTF-16) ;
- limites de taille ;
- scène ambiguë ou départagée par le média ;
- choix manuel et retour automatique au changement de phase ;
- toutes les actions et les bornes de vitesse ;
- GET refusé pour les actions ;
- adresses autorisées (IPv4/IPv6), jeton, requêtes intersites ;
- état corrompu ou hostile, dossier `data` non inscriptible ;
- contexte identique à **votre `api.php`** ;
- requêtes HTTP réelles, dont **40 commandes simultanées sans perte** ;
- **dossier des streams inchangé** après chaque test.

```bash
node prompteur_extras/tests/test_prompteur_browser.js
```

**16 tests dans Chromium (Playwright)** :
- apparence par défaut et transparence en dehors du bandeau ;
- vitesse mesurée identique (120 px/s) pour un texte court et un texte très long ;
- aucun redémarrage lors des actualisations ;
- pause et reprise à la position exacte ;
- changement de vitesse sans saut ;
- redémarrage propre quand le texte change ;
- boucle après sortie complète ;
- restart / reload / show / hide / toggle ;
- masquage sans texte ;
- injection HTML ;
- coupure réseau puis reprise ;
- une seule requête à la fois ;
- paramètres d'URL ;
- démonstration sans réseau ni écriture.

### Tests à faire sur votre installation (non réalisables ici)

| Test | Comment | Résultat attendu |
|---|---|---|
| Installation et droits | `http://10.1.1.94/prompteur/prompteur_api.php?action=prompteur_get_state` depuis le PC OBS | JSON avec `"ok":true`, votre stream, `"file":"test.txt"`, sans avertissement |
| Écriture de l'état | depuis le PC Companion, la commande ci-dessous | `"ok":true` ; sinon voir §12 (droits du dossier `prompteur/`) |
| Source OBS | ajout selon §7, 60 FPS | bandeau en bas, défilement fluide, aucun fond autour |
| Boutons Companion | un bouton par commande du §8 | réaction en moins d'une demi-seconde |
| Feedbacks | déclencheur + variable (§8) | bouton vert en lecture, autre couleur en pause |
| Changement de phase / vue | vos boutons habituels | le texte change tout seul ; bandeau masqué pour une scène sans prompteur |
| Fichier modifié sur le partage | modifier `test.txt` depuis Windows | nouveau texte en moins d'une seconde |
| Coupure | débrancher le Pi quelques secondes | le texte continue, puis tout reprend |
| Charge | OBS en direct pendant 30 min | aucune saccade, aucune erreur dans les journaux OBS |

```bash
curl -X POST "http://10.1.1.94/prompteur/prompteur_api.php?action=prompteur_pause"
```

## 12. Erreurs courantes

| Symptôme / message | Cause probable | Solution |
|---|---|---|
| `Le dossier d'état n'est pas accessible en écriture` (500) | `www-data` ne peut pas écrire dans le dossier `prompteur/` | commandes `chown` / `chmod` du §3 |
| `Adresse non autorisée` (403) | IP du PC hors de `allowed_networks` | ajouter son réseau dans la configuration en tête de `prompteur_api.php` |
| `Utilisez POST pour cette action` (405) | Companion envoie un GET | choisir l'action **POST** du module Generic HTTP |
| `Requête envoyée depuis un autre site` (403) | commande envoyée depuis une page web | utiliser Companion, `curl` ou la prévisualisation |
| `Jeton absent ou incorrect` (401) | `api_token` défini | ajouter l'en-tête `X-Prompteur-Token` dans Companion |
| Bandeau invisible, `reason` = `aucun prompteur pour cette scène` | la scène active a `"prompteur": ""` | normal ; sinon renseigner le fichier dans le JSON |
| `Fichier prompteur introuvable : test.txt` | fichier absent des dossiers de recherche | le placer dans `Stream/<stream>/prompteur/` |
| `plusieurs scènes utilisent la vue courante…` | scène indéterminée | ajouter `prompteur_scene&scene=N` aux boutons de scène |
| `Dossier des streams inaccessible` | `stream_root` faux, ou droits de lecture | vérifier `config.php` et `sudo -u www-data ls /home/juststream/Stream` |
| Accents illisibles | encodage inhabituel | enregistrer le `.txt` en UTF-8 |
| Page blanche dans OBS | URL fausse ou Pi injoignable | ouvrir l'URL dans un navigateur du PC OBS ; ajouter `?debug=1` pour voir l'état de connexion |
| Erreur 500 sans message, `Call to undefined function mb_…` dans les journaux | extension mbstring absente | `sudo apt install php-mbstring` |
| Saccades | source à 30 FPS, ou PC OBS chargé | fréquence personnalisée 60 FPS (§7), accélération matérielle du navigateur OBS activée |

## 13. Limites et informations à confirmer

1. **Scène active** : pas mémorisée par votre système (voir §6). La déduction est fiable
   avec votre `phase_1.json` ; pour des phases où plusieurs scènes partagent une vue avec des
   prompteurs différents, ajoutez `prompteur_scene` à vos boutons.
2. **Emplacement des `.txt`** : non défini par votre API. Le choix `<stream>/prompteur/`
   (convention du Generator) est à confirmer.
3. **Pause** : chaque source (OBS, prévisualisation) s'arrête à sa propre position, au plus
   400 ms après la commande (intervalle de lecture, réglable avec `poll_ms`).
4. `view_load_current` de votre API lit `<stream>/state_view.json` au lieu de celui de la
   phase. Le prompteur suit la phase, comme `view_get_current`.
5. L'adresse du site web sur le Pi (`/var/www/html`) n'apparaît pas dans vos fichiers ; elle
   est supposée d'après l'URL `http://10.1.1.94/prompteur/index.html`.
6. **Réglages des postes OBS et Companion** : noms d'options, version du module Generic HTTP,
   performance réelle à 60 FPS. Ils n'ont pas pu être vérifiés ici (§11, « Tests à faire »).
