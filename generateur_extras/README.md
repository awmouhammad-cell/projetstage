# JustStream Generator — version site web

Le logiciel Windows JustStream Generator, transformé en **page web autonome** : un seul fichier,
`generateur/index.html` (HTML, CSS et JavaScript natifs). Il n'y a ni serveur, ni PHP, ni rien à
installer sur le Raspberry Pi.

## Ouvrir le générateur

Deux possibilités, au choix :

- **En ligne** : https://awmouhammad-cell.github.io/projetstage/generateur/
- **Hors ligne** : copiez `index.html` sur le PC de la régie et double-cliquez dessus.

Utilisez **Google Chrome** ou **Microsoft Edge** : ce sont eux qui permettent d'écrire directement
dans un dossier. Avec un autre navigateur, tout fonctionne sauf l'export dans le dossier ;
l'export en `.zip` reste possible.

## Organisation des fichiers (nouveau modèle)

```
Stream/<stream>/
├── medias/                       fichiers des médias
└── phases/
    ├── phase01/
    │   ├── phase_d51efc.json     JSON de la phase (« phase_ » + 6 caractères)
    │   └── text.txt              texte du prompteur de la phase
    └── phase02/ …
```

- **Dossiers `phaseNN`** numérotés dans l'ordre des phases (`phase01`, `phase02`…).
- **Fichier `phase_xxxxxx.json`** : nom conservé pour une phase existante, nom aléatoire pour une nouvelle phase.
- **Un seul prompteur par phase** : `text.txt`, à côté du JSON. Toutes les scènes ont `"prompteur": "text.txt"`.
- **Modèle de référence** : 2 intervenants, vues `intv1_only`, `intv2_only`, `intv1_intv2`, `intv1_media`, thèmes `red` et `blue`.
  Jusqu'à 4 intervenants (`intv1` à `intv4`).
- **`template`** : `run_<N>people_<M>media` est recalculé automatiquement (N = nombre d'intervenants,
  M = 1 si la phase a au moins un média, sinon 0). Un template d'un autre format n'est pas modifié.
- **Ancien rangement** (`p01/phase_1.json`, textes dans `<stream>/prompteur/`) : à l'ouverture, les phases
  passent en `phaseNN` et le texte de la première scène qui en a un devient le `text.txt` de la phase. À l'export,
  l'ancien JSON est sauvegardé puis retiré, et un ancien `<stream>/prompteur/text.txt` aussi (le prompteur le lirait
  avant celui de la phase). Pensez à resélectionner la phase dans la régie : son dossier a changé de nom.

## Connecter le dossier des streams

1. Accueil → **Choisir le dossier Stream…**
2. Dans la fenêtre Windows, tapez `\\10.1.1.94\Stream` dans la barre d'adresse (ou choisissez le
   lecteur `Z:\Stream`), puis **Sélectionner le dossier**.
3. Acceptez l'accès en modification demandé par le navigateur.

Le dossier est mémorisé : aux visites suivantes, un clic sur **Reconnecter** suffit.

Le point en haut à droite indique l'état :
- **vert** : dossier connecté ;
- **orange** : dossier mémorisé, accès à réautoriser ;
- **gris** : aucun dossier (l'export `.zip` reste possible).

L'écriture passe par le partage Samba, avec **vos** droits Windows, exactement comme l'exe.

## Utilisation

| Rubrique | Ce qu'on y fait |
|---|---|
| **Accueil** | Connecter le dossier Stream, ouvrir un stream, créer un stream, importer un `phase_*.json`, reprendre le brouillon, paramètres (IP, partage, ancien dossier du prompteur) |
| **Phases** | Ajouter, dupliquer, réordonner ou supprimer des phases |
| **Intervenants** | `intv1` à `intv4` : nom, couleur (`bgccolor`), box. Ajouter un intervenant crée sa vue `intvN_only` |
| **Médias** | Importer des fichiers (glisser-déposer), avec aperçu image / PDF / vidéo / texte ; légende, page, `focus_top` |
| **SuperSource** | Déplacer et redimensionner les 4 boxes à la souris, ou saisir les valeurs exactes ; crop, grille et magnétisme |
| **Scènes** | Choisir vue, média et thème dans des listes (prompteur : toujours `text.txt`) |
| **Thèmes** | Ajouter, renommer ou supprimer des thèmes ; les scènes sont mises à jour |
| **Prompteur** | Le texte de la phase (un seul par phase), écrit ou importé d'un `.txt` |
| **JSON et validation** | Aperçu coloré, copie et téléchargement de la phase, liste des erreurs |
| **Exporter** | Analyse (simulation), export dans le dossier avec rapport, ou téléchargement `.zip` |

**Raccourcis** :
- Ctrl+Z / Ctrl+Y : annuler / rétablir (déplacements de boxes compris) ;
- Ctrl+1 à Ctrl+9 : changer de rubrique ;
- Ctrl+E : exporter.

**Brouillon** : le projet et les médias importés sont enregistrés dans le navigateur. Si vous
fermez l'onglet, retrouvez votre travail via Accueil → **Reprendre**. Rien n'est écrit dans le
dossier Stream avant **Exporter**.

## Garanties de l'export dans le dossier (identiques à l'exe)

- `state.json`, `state_media.json`, `state_view.json` et `command.txt` ne sont **jamais** écrits,
  déplacés ni supprimés.
- Tout fichier remplacé ou retiré est d'abord copié dans `<stream>/_backups/<date_heure>/`.
  Les 30 dernières sauvegardes sont conservées.
- L'écriture est atomique (le navigateur écrit un fichier temporaire, puis le remplace). Un
  fichier identique n'est pas réécrit.
- L'export est **bloqué** tant que la validation signale des erreurs.
- Une phase supprimée du projet : son JSON est sauvegardé puis retiré. Son dossier et son
  `state_view.json` restent en place.
- Aucune action de votre API n'est appelée, et `api.php` n'est pas modifié.

Le JSON produit est **identique octet pour octet** à celui de l'exe : UTF-8 sans BOM,
indentation de 2 espaces, ordre des clés et champs inconnus conservés.

**Export `.zip`** : il contient les phases, les médias et les textes. Il est à décompresser dans
`\\10.1.1.94\Stream`. Attention : la décompression remplace les fichiers **sans sauvegarde** et
ne retire pas les phases supprimées. Préférez l'export dans le dossier.

## Tests

```bash
cd generateur_extras && node tests/test_generateur_browser.js
```

16 tests dans Chromium. Le dossier Stream y est simulé dans le stockage privé du navigateur
(même API que le dossier choisi par l'utilisateur) : aucun dossier réel n'est touché. Ils
vérifient notamment :
- que la page ne fait aucun appel réseau ;
- que l'ouverture de l'exemple `stream1` redonne un JSON identique octet pour octet ;
- l'édition, dont une box déplacée à la souris avec annuler / rétablir ;
- les médias et leur aperçu, et la validation qui bloque l'export ;
- l'export dans le dossier, avec sauvegardes et fichiers d'état intacts ;
- la relecture de l'export par votre vrai `api.php` (si PHP est installé) ;
- la suppression d'une phase, la duplication et l'export `.zip` ;
- le brouillon, et l'ouverture directe du fichier (`file://`).
