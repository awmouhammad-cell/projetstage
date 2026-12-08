# JustStream V2 — liste exhaustive des appels HTTP (Companion)

Notation :

- `<API>` = URL de votre API principale, par exemple `http://<IP_DU_PI>/tout/api.php`.
- `<OVL>` = URL du dossier des overlays, `<PRO>` = URL du dossier du prompteur.
- **Texte** = réponse en texte brut (à mettre dans une variable Companion).
  **JSON** = réponse JSON.
- **Écrit** = l'appel modifie l'état central `state_current.json` (sous verrou).

## Règles générales de `api.php`

- **Méthodes** : GET et POST sont acceptés (formulaire ou corps JSON).
- **Paramètres vides** : un paramètre vide est ignoré, comme avant.
- **Paramètres facultatifs** : `&stream=` et `&phase=` sont acceptés par les appels de
  vue, de média, de box et de scène.
  - Ils agissent sur ce stream ou cette phase sans changer la sélection en cours
    (comportement d'origine).
  - Sans eux, l'appel agit sur la sélection en cours.
- **Codes d'erreur** : 404 si l'élément n'existe pas ; 400 pour une action, un overlay ou
  un champ inconnu ; 500 si l'état n'a pas pu être enregistré.
  - Les messages d'erreur sont ceux d'origine (« Aucun stream disponible. », « Vue introuvable. »…).

---

## 1. API principale — appels d'origine (61, réponses identiques)

### Streams

| Appel | Méthode | Paramètres | Réponse | Écrit |
|---|---|---|---|---|
| `<API>?action=stream_get_current` | GET | — | Texte : nom du stream | non |
| `<API>?action=stream_get_next` | GET/POST | — | Texte : nouveau stream | oui |
| `<API>?action=stream_get_previous` | GET/POST | — | Texte | oui |

### Phases

| Appel | Méthode | Paramètres | Réponse | Écrit |
|---|---|---|---|---|
| `<API>?action=phase_get_current` | GET | `stream` (facultatif) | Texte : `p01` | non |
| `<API>?action=phase_get_next` | GET/POST | `stream` (facultatif) | Texte | oui |
| `<API>?action=phase_get_previous` | GET/POST | `stream` (facultatif) | Texte | oui |

### Médias

| Appel | Méthode | Paramètres | Réponse | Écrit |
|---|---|---|---|---|
| `<API>?action=media_get_current` | GET | `stream` | Texte : nom de fichier (`pdf.pdf`) | non |
| `<API>?action=media_get_next` | GET/POST | `stream` | Texte | oui |
| `<API>?action=media_get_previous` | GET/POST | `stream` | Texte | oui |
| `<API>?action=media_open_current` | GET/POST | `stream` | JSON ; écrit le chemin Windows dans `command.txt` | `command.txt` |
| `<API>?action=media_get_unc` | GET | `stream` | Texte : `\\10.1.1.94\Stream\stream1\medias\pdf.pdf` | non |
| `<API>?action=media_get_command` | GET | `stream` | Texte : `Start-Process -FilePath '…'` | non |

### Vues SuperSource

| Appel | Méthode | Paramètres | Réponse | Écrit |
|---|---|---|---|---|
| `<API>?action=view_get_current` | GET | `stream`, `phase` | Texte : nom de vue | non |
| `<API>?action=view_next` | GET/POST | `stream`, `phase` | Texte | oui |
| `<API>?action=view_previous` | GET/POST | `stream`, `phase` | Texte | oui |
| `<API>?action=view_load_current` | GET | `stream`, `phase` | JSON : vue complète, 4 boxes | non |
| `<API>?action=view_get_transition_rate_ms` | GET | `stream`, `phase` | Texte : `500` | non |
| `<API>?action=view_get_transition_easing` | GET | `stream`, `phase` | Texte : `Linear` | non |
| `<API>?action=view_get_boxN_FIELD` | GET | `stream`, `phase` | Texte | non |

Les box getters, 40 appels au total :

- `N` = `1` à `4`.
- `FIELD` = `on_air`, `source`, `size`, `x`, `y`, `crop_enable`, `crop_top`, `crop_bottom`,
  `crop_left`, `crop_right`.
- `on_air` et `crop_enable` répondent `true` ou `false`.
- Les autres répondent la valeur du JSON (`16`, `17.28`, `"3"` → `3`).

### Données JSON

| Appel | Méthode | Paramètres | Réponse |
|---|---|---|---|
| `<API>?action=streams` | GET | — | JSON : streams et phases (même règle de phase partout) |
| `<API>?action=phase` | GET | `stream`, `phase` (obligatoires) | JSON : contenu de la phase. Trouve maintenant `phase_1.json` (ancienne erreur 404 corrigée). |
| `<API>?action=imports` | GET | — | JSON |

---

## 2. API principale — nouveaux appels V2

### Scènes

| Appel | Méthode | Paramètres | Réponse | Écrit |
|---|---|---|---|---|
| `<API>?action=scene_get_current` | GET | `stream`, `phase` | Texte : id (`scene_02`) | non |
| `<API>?action=scene_get_name` | GET | `stream`, `phase` | Texte : nom de la scène | non |
| `<API>?action=scene_next` | GET/POST | `stream`, `phase` | Texte : id de la scène appliquée (boucle à la fin) | oui |
| `<API>?action=scene_previous` | GET/POST | `stream`, `phase` | Texte : id | oui |
| `<API>?action=scene_set&scene=scene_02` | GET/POST | `scene` : id, numéro (`2`) ou nom | Texte : id ; 404 « Scène introuvable. » | oui |
| `<API>?action=scene_load_current` | GET/POST | `stream`, `phase` | JSON : état complet et vue complète (mêmes clés que `view_load_current`) ; réapplique la scène et efface les forçages manuels | oui |

### Sélection directe

| Appel | Méthode | Paramètres | Réponse | Écrit |
|---|---|---|---|---|
| `<API>?action=stream_set&stream=stream2` | GET/POST | `stream` | Texte | oui |
| `<API>?action=phase_set&phase=p02` | GET/POST | `phase`, `stream` (facultatif) | Texte | oui |
| `<API>?action=view_set&view=intv1_media` | GET/POST | `view` | Texte | oui |
| `<API>?action=media_set&media=bouton` | GET/POST | `media` : nom de fichier ou nom logique | Texte : nom de fichier | oui |

### État

`<API>?action=state_get_current` (GET, en lecture seule) renvoie en JSON :

- stream, phase, scène (id, index, nom, vue, média, thème, prompteur, overlays) et liste des scènes ;
- vue et `view_matches_scene` ;
- média (fichier, nom, légende, page, UNC) et `media_matches_scene` ;
- overlays effectifs et leur origine (`scene` / `manual`) ;
- prompteur, thème, intervenant ;
- `revision` et avertissements.

`<API>?action=state_get_current&format=text&field=NOM` renvoie une seule valeur en texte.
Valeurs de `field` :

| Champ | Exemple |
|---|---|
| `stream` | `stream1` |
| `phase` | `p01` |
| `scene` | `scene_02` |
| `scene_name` | `Présentation du Stream Deck` |
| `scene_index` | `2` |
| `scene_count` | `3` |
| `view` | `intv1_media` |
| `media` | `pdf.pdf` |
| `media_name` | `bouton` |
| `media_legend` | `Fonctionnement du Stream Deck` |
| `theme` | `blue` |
| `prompteur` | `streamdeck.txt` |
| `speaker` | `Momo` |
| `speaker_function` | `Présentateur` |
| `revision` | `12` |
| `view_matches_scene` | `true` / `false` |
| `overlay_intervenant`, `overlay_sujet`, `overlay_media`, `overlay_direct`, `overlay_horloge`, `overlay_logo` | `true` / `false` |

Un champ inconnu répond 400 « Champ inconnu. ».

### Overlays (contrôle depuis Companion)

`type` = `intervenant`, `sujet`, `media`, `direct`, `horloge`, `logo` ou `all`.

| Appel | Méthode | Réponse | Écrit |
|---|---|---|---|
| `<API>?action=overlay_get&type=sujet` | GET | Texte `true`/`false` (`type=all` → JSON) | non |
| `<API>?action=overlay_show&type=sujet` | GET/POST | Texte : nouvel état | oui |
| `<API>?action=overlay_hide&type=sujet` | GET/POST | Texte | oui |
| `<API>?action=overlay_toggle&type=sujet` | GET/POST | Texte | oui |
| `<API>?action=overlay_reset[&type=sujet]` | GET/POST | Texte ; sans `type` : tous (retour aux valeurs de la scène) | oui |

Un forçage manuel dure jusqu'au prochain changement de scène, de phase ou de stream.

### Validation

`<API>?action=phase_validate&stream=stream1[&phase=p01]` (GET) renvoie le rapport JSON
décrit dans `FORMAT_V2.md` § 5.

---

## 3. Overlays — `<OVL>/overlay_api.php` (lecture seule)

| Appel | Méthode | Réponse |
|---|---|---|
| `<OVL>/overlay_api.php` | GET | JSON : intervenant (nom, fonction, couleur), sujet (scène), média (nom, légende), thème, overlays visibles, `revision`, avertissements |

- Un POST répond 405 et indique d'utiliser les actions `overlay_*` de `api.php`.
- Cette API n'écrit **jamais** rien.

Source navigateur OBS (une seule pour les 6 overlays) : `<OVL>/index.html`.

- `?type=intervenant|sujet|media|direct|horloge|logo` affiche un seul overlay (aperçu ou test).
- `?etat=0` ignore la visibilité de l'état.
- `?demo=1` est le mode démonstration, sans appel à l'API.

---

## 4. Prompteur — `<PRO>/prompteur_api.php` (source OBS indépendante : `<PRO>/index.html`)

Les actions qui modifient sont en **POST** : un GET répond 405, sauf si `allow_get_actions`
est activé dans la configuration.

Dans Companion, utilisez l'action « HTTP POST ».

| Appel | Méthode | Paramètres | Effet |
|---|---|---|---|
| `<PRO>/prompteur_api.php?action=prompteur_get_state` | GET | `known` (facultatif) | JSON : état, texte et scène |
| `…?action=prompteur_get_state&format=text&field=F` | GET | `F` = `visible`, `playing`, `speed`, `shown`, `has_text`, `scene`, `scene_id`, `file` | Texte (`1`/`0` pour les booléens) |
| `…?action=prompteur_show` | POST | — | Affiche |
| `…?action=prompteur_hide` | POST | — | Masque |
| `…?action=prompteur_toggle` | POST | — | Affiche / masque |
| `…?action=prompteur_play` | POST | — | Lecture |
| `…?action=prompteur_pause` | POST | — | Pause |
| `…?action=prompteur_toggle_play` | POST | — | Lecture / pause |
| `…?action=prompteur_speed_up` | POST | — | Vitesse + 20 (20 à 600) |
| `…?action=prompteur_speed_down` | POST | — | Vitesse − 20 |
| `…?action=prompteur_set_speed&value=150` | POST | `value` | Vitesse fixe |
| `…?action=prompteur_restart` | POST | — | Recommence le texte |
| `…?action=prompteur_reload` | POST | — | Recharge le texte |
| `…?action=prompteur_scene&scene=scene_03` | POST | `scene` : id, numéro ou nom | Affiche le texte d'une autre scène (forçage) |
| `…?action=prompteur_scene_auto` | POST | — | Revient au texte de la scène active |

- Si `api_token` est configuré, envoyez l'en-tête `X-Prompteur-Token` (ou `&token=`).
- Le texte repart automatiquement du début à chaque changement de scène.

---

## 5. Enchaînements conseillés pour les boutons

| Bouton | Appels |
|---|---|
| Scène suivante | `scene_next`, puis lire les 40 variables de box (ou `view_load_current`), puis déclencher l'ATEM |
| Scène précédente | `scene_previous`, puis comme ci-dessus |
| Aller à une scène | `scene_set&scene=scene_02`, puis comme ci-dessus |
| Recharger la scène | `scene_load_current` (une seule réponse JSON qui contient la vue complète) |
| Ouvrir le média de la scène | `media_open_current` |
| Variable « scène » | `state_get_current&format=text&field=scene_name` |

Les overlays et le prompteur se mettent à jour seuls (interrogation périodique de l'état central).
