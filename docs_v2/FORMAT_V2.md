# JustStream — format JSON V2

Ce document décrit le format V2 tel qu'il est **réellement lu et validé** par les API
(`tout/api.php`, `overlays/overlay_api.php`, `prompteur/prompteur_api.php`, toutes basées
sur la même bibliothèque `juststream_state.php`).

Un exemple complet et fonctionnel se trouve dans `integration_extras/exemple_v2/Stream/`.

---

## 1. Fichier de phase : `<stream>/phases/<phase>/phase_N.json`

### Règle de recherche du fichier (identique partout)

1. Le premier `phase_*.json` du dossier, en ordre naturel (`phase_1.json` avant `phase_10.json`).
2. Sinon, `phase.json`.

Si un dossier contient plusieurs `phase_*.json`, `phase_validate` le signale.

### Structure

```json
{
  "version": "2.0",
  "template": "run_1people_1media",
  "name": "Présentation de JustStream",
  "intv1": { "name": "Momo", "function": "Présentateur", "bgccolor": "336699", "box": 1 },
  "media": [
    { "name": "bouton", "path": "\\\\10.1.1.94\\Stream\\stream1\\medias\\pdf.pdf",
      "legend": "Fonctionnement du Stream Deck", "page": 3, "focus_top": [100, 20, 400, 250] }
  ],
  "scenes": [
    { "id": "scene_01", "name": "Introduction", "view": "intv1_only", "media": "",
      "theme": "blue", "prompteur": "introduction.txt",
      "overlays": { "intervenant": true, "sujet": true, "media": false,
                    "direct": true, "horloge": true, "logo": true } }
  ],
  "views": {
    "intv1_only": {
      "transition_rate_ms": 500,
      "transition_easing": "Linear",
      "boxes": [
        { "box": 1, "on_air": true,  "source": "3", "size": 1, "x": 16,  "y": 0,
          "crop_enable": false, "crop_top": 0, "crop_bottom": 0, "crop_left": 0, "crop_right": 0 },
        { "box": 2, "on_air": false, "source": "3", "size": 1, "x": -16, "y": 0, "...": "..." },
        { "box": 3, "on_air": false, "source": "3", "size": 1, "x": 0,   "y": 0, "...": "..." },
        { "box": 4, "on_air": false, "source": "7", "size": 1, "x": -16, "y": 0, "...": "..." }
      ]
    }
  },
  "themes": ["red", "blue"]
}
```

### Champs

| Champ | Obligatoire | Règle |
|---|---|---|
| `version` | oui (V2) | `"2.0"`. Un fichier sans `version` est lu comme **V1** (voir § 4). |
| `template` | oui | Inchangé par rapport à V1. |
| `name` | non | Nom lisible de la phase. |
| `intvN` | oui (`intv1`) | `name`, `function` (**nouveau**, chaîne, peut être vide), `bgccolor` (6 hexadécimaux), `box` (1 à 4). |
| `media[]` | non | `name` (nom logique, unique), `path` (chemin UNC du fichier dans `<stream>/medias/`), `legend`. `page` et `focus_top` sont facultatifs. |
| `scenes[]` | **oui, au moins une** | Voir ci-dessous. |
| `views{}` | oui | Une entrée par vue SuperSource. **Chaque vue a exactement 4 boxes complètes.** |
| `themes[]` | oui | Liste des thèmes autorisés. |

### Scène

| Champ | Règle |
|---|---|
| `id` | **Unique dans la phase.** Lettres, chiffres, `_` et `-` (64 caractères maximum). C'est ce qu'utilise Companion (`scene_set&scene=scene_02`). |
| `name` | Libellé affiché (overlay « Sujet »). Un doublon est un simple avertissement. |
| `view` | Nom d'une clé de `views`, **obligatoire et existante**. |
| `media` | Nom logique d'un élément de `media[]`, ou `""` (pas de média). Le fichier doit exister dans `<stream>/medias/`. |
| `theme` | Une valeur de `themes[]`. |
| `prompteur` | Nom d'un fichier texte, ou `""`. Cherché dans `<stream>/prompteur/`, puis `<stream>/phases/<phase>/`, puis `<stream>/`. |
| `overlays` | Les 6 clés `intervenant`, `sujet`, `media`, `direct`, `horloge`, `logo`, valeurs `true`/`false`. Une clé absente vaut `true`, sauf `media` qui vaut « la scène a un média ». |

### Boxes SuperSource — différence avec l'exemple proposé

Dans l'exemple proposé, les boxes 2 à 4 n'avaient que `box` et `on_air`. **Ce n'est pas
retenu** : les 40 variables Companion `view_get_boxN_*` renverraient une chaîne vide pour
`source`, `x`, `y`, `size` et les recadrages, et l'ATEM recevrait des valeurs vides.
En V2, les **11 propriétés** sont obligatoires sur les **4 boxes** :

`box, on_air, source, size, x, y, crop_enable, crop_top, crop_bottom, crop_left, crop_right`

Les valeurs de l'exemple livré sont **celles de votre fichier de référence** (par exemple
`intv1_only` : box 1 à l'antenne, source `"3"`, x 16 ; box 4 source `"7"` ; `intv1_media` :
box 3 à l'antenne, x 17.28). `source` reste une **chaîne** comme dans vos fichiers actuels.

---

## 2. État central : `<STREAM_ROOT>/state_current.json`

Il n'y a **qu'une seule source de vérité** pour la sélection : ce fichier. Il est écrit
**uniquement par les API** : ne le modifiez pas à la main et ne le générez pas.

Exemple réel, produit par l'API après `scene_set&scene=scene_02` puis `overlay_hide&type=horloge` :

```json
{
    "format": "juststream-state",
    "version": 2,
    "current_stream": "stream1",
    "current_phase": "p01",
    "current_scene": "scene_02",
    "current_view": "intv1_media",
    "current_media": "pdf.pdf",
    "overlay_overrides": { "horloge": false },
    "prompteur_override": null,
    "scene_seq": 1,
    "revision": 2,
    "updated_at": "2026-12-08T14:12:05+00:00",
    "updated_by": "api:overlay_hide",
    "memory": {
        "stream1": {
            "phase": "p01",
            "media": "pdf.pdf",
            "phases": { "p01": { "scene": "scene_02", "view": "intv1_media" } }
        }
    }
}
```

Différences avec l'exemple proposé :

- `current_media` contient le **nom de fichier** (`pdf.pdf`) et non le nom logique
  (`bouton`). C'est ce que renvoie déjà `media_get_current` et ce que lisent
  `media_open_current` et le script Windows (`command.txt`). Le nom logique et la légende
  sont donnés par `state_get_current`.
- `overlay_overrides` et `prompteur_override` contiennent les **forçages manuels** (§ 3).
- `scene_seq` augmente à chaque application d'une scène : le prompteur s'en sert pour
  repartir du début.
- `revision` augmente à **chaque écriture réelle** : une lecture ne modifie jamais le fichier.
- `memory` garde la position de chaque stream et de chaque phase, comme les anciens
  `state.json`, `state_media.json` et `state_view.json`.

### Protection

- Toutes les écritures se font sous **verrou exclusif** (`.state_current.lock`, 5 s maximum).
  Les appels Companion simultanés sont donc traités l'un après l'autre.
- Le fichier est écrit dans un fichier temporaire, puis **renommé** : il n'est jamais lu
  à moitié écrit.
- Un fichier illisible est sauvegardé en `state_current.json.corrompu-<date>`, puis
  reconstruit ; un avertissement est renvoyé.

### Anciens fichiers d'état (miroirs)

`state.json` (racine et stream), `state_media.json` et `state_view.json` sont **toujours
écrits**, avec les mêmes valeurs, pour les outils qui les liraient encore
(`LEGACY_STATE_MIRROR = true`). Ils ne sont **plus jamais relus** dès que
`state_current.json` existe : ils ne peuvent donc pas contredire l'état central.

---

## 3. Règles d'interaction scène / commandes manuelles

| Action | Effet |
|---|---|
| `scene_next`, `scene_previous`, `scene_set`, `scene_load_current` | La scène devient active : **vue = vue de la scène**, **média = média de la scène** (s'il y en a un ; sinon le média courant est conservé), forçages d'overlays et de prompteur **effacés**, `scene_seq` + 1. |
| `view_next`, `view_previous`, `view_set` | Change **seulement la vue**. La scène reste active ; `state_get_current` indique `view_matches_scene: false`. |
| `media_get_next`, `media_get_previous`, `media_set` | Change **seulement le média** (`media_matches_scene` indique l'écart). |
| `overlay_show`, `overlay_hide`, `overlay_toggle` | Forçage manuel d'un overlay, prioritaire sur la scène **jusqu'au prochain changement de scène** ou `overlay_reset`. |
| `prompteur_scene&scene=…` | Le prompteur affiche le texte d'une autre scène, jusqu'au prochain changement de scène ou `prompteur_scene_auto`. |
| Changement de phase ou de stream | Forçages effacés ; on retrouve la scène et la vue mémorisées pour cette phase (ou la première scène). |
| Paramètres explicites `&stream=` / `&phase=` | Agissent sur la mémoire de ce stream ou de cette phase, **sans changer** la sélection en cours (comportement d'origine). |

Pour revenir à l'état exact de la scène après des réglages manuels : `scene_load_current`.

---

## 4. Compatibilité et migration automatique

- **Fichiers de phase V1** (sans `version`) : lus tels quels, rien n'est réécrit.
  - Les scènes reçoivent un identifiant calculé `scene_01`, `scene_02`… d'après leur position
    (même règle dans les trois API).
  - Les overlays sans bloc `overlays` suivent les valeurs par défaut du § 1.
  - Vue et média gardent le comportement d'origine : la scène active est seulement
    **déduite** de la vue et du média, et n'est fixée qu'au premier appel `scene_*`.
  - Si la déduction est ambiguë, un avertissement « scène active indéterminée » est renvoyé.
- **Fichiers V2** : l'ancienne API les lit sans erreur (elle ignore les nouveaux champs) ;
  c'est vérifié par un test.
- **État** : si `state_current.json` n'existe pas, il est construit au premier appel de
  l'API principale à partir des anciens fichiers d'état.
  - Les overlays et le prompteur (en lecture seule) font la même migration **en mémoire**,
    sans rien écrire.
- **Appels Companion** : les 61 appels d'origine donnent les mêmes réponses.
  - C'est vérifié par un test différentiel contre votre `api.php` d'origine.
  - Seule exception : une action inconnue répond maintenant HTTP 400, au lieu de 200,
    avec le même message.

---

## 5. Validation : `api.php?action=phase_validate&stream=stream1[&phase=p01]`

Contrôles effectués :

- **JSON** : JSON lisible ; BOM signalé.
- **Fichiers de phase** : plusieurs fichiers de phase, ou `phase.json` ignoré.
- **Vues** : 4 boxes ; 11 propriétés de type correct ; numéros 1 à 4.
- **Intervenant** : `name`, `function`, couleur et box.
- **Médias** :
  - fichier présent dans `<stream>/medias/` ;
  - extension autorisée ;
  - noms logiques uniques.
- **Scènes** :
  - `id` valide et unique ;
  - `view`, `media` et `theme` existants ;
  - fichier de prompteur présent ;
  - `overlays` booléens, clés inconnues signalées ;
  - bandeau média actif sans média signalé.

Réponse : `{"success":true,"valid":true|false,"errors":N,"phases":{"p01":[{"level":"error|warning|info","where":"…","message":"…"}]}}`.
