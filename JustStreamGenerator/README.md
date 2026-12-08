# JustStream Generator — V1

Logiciel Windows pour **préparer graphiquement** les fichiers JSON de configuration de la
régie JustStream (Companion + Stream Deck + ATEM SuperSource + OBS + Raspberry Pi/Samba +
API PHP), sans écrire de JSON.

Il prépare les configurations : il **ne pilote pas** OBS, l'ATEM, Companion, WLED ni le
prompteur, et il ne remplace pas Companion.

![Accueil](docs/captures/home.png)

---

## 1. Installation (Windows)

Prérequis : **Python 3.10 ou plus récent** ([python.org](https://www.python.org/downloads/)),
installé en cochant « Add python.exe to PATH ».

1. Copiez le dossier `JustStreamGenerator` sur le PC (ex. `C:\JustStreamGenerator`).
2. Double-cliquez sur **`install.bat`** : il crée un environnement `.venv` local et installe
   PySide6 (aucun compte, aucun abonnement, aucune base de données externe).
3. Lancez le logiciel avec **`launch.bat`**.

Sans les scripts :

```bash
py -3 -m venv .venv
```

```bash
.venv\Scripts\python -m pip install -r requirements.txt
```

```bash
.venv\Scripts\python main.py
```

## 2. Générer l'exécutable Windows

Double-cliquez sur **`build.bat`**. Il installe PyInstaller, **exécute les tests** (la
compilation est annulée si un test échoue), compile, puis vérifie l'exécutable obtenu :

```
dist\JustStreamGenerator\JustStreamGenerator.exe
```

Copiez le **dossier complet** `dist\JustStreamGenerator` pour installer le logiciel sur un
autre PC : Python n'y est alors plus nécessaire.

> L'exécutable doit être compilé **sur Windows** (PyInstaller ne fait pas de compilation
> croisée). La spécification `JustStreamGenerator.spec` a été validée par une compilation
> Linux équivalente, dont le binaire passe l'autotest `--check`.

## 3. Prise en main : préparer un stream complet

| Étape | Où | Action |
|---|---|---|
| 1. Créer un stream | Accueil → **Nouveau stream** | Nom en lettres, chiffres, `_` ou `-` (ex. `stream1`). La phase `p01` est créée à partir de votre `phase_1.json` de référence (template, vues, thèmes). |
| 2. Ajouter des phases | **Phases** | Ajouter, Dupliquer, Supprimer (avec confirmation) ; réorganiser par glisser-déposer ou ↑ ↓. |
| 3. Configurer l'intervenant | **Intervenant** | Nom, couleur (sélecteur → valeur hexadécimale sans `#`), box SuperSource. |
| 4. Ajouter des médias | **Médias** | **Importer…** ou glisser-déposer. Aperçu (image, PDF page par page, vidéo, texte), nom logique, légende, page, `focus_top`. |
| 5. Composer les vues | **SuperSource** | Déplacer et redimensionner les boxes à la souris, ou saisir les valeurs exactes ; source, antenne, crop, grille, réinitialisation. |
| 6. Créer les scènes | **Scènes** | Listes déroulantes alimentées par les vues, médias, thèmes et textes existants. |
| 7. Écrire le prompteur | **Prompteur** | Rédiger ou importer un `.txt`, puis l'associer à une scène. |
| 8. Vérifier | Panneau **JSON** (F4) | Aperçu coloré en temps réel ; onglet **Validation** (F5). |
| 9. Enregistrer / exporter | **Enregistrer** (Ctrl+S) puis **Exporter** (Ctrl+E) | Voir ci-dessous. |

La liste déroulante **Phase**, dans la barre du haut, choisit la phase éditée par les pages
Intervenant, Médias, Scènes, SuperSource et Thèmes.

**Annuler / rétablir** : Ctrl+Z / Ctrl+Y (toutes les modifications, y compris les
déplacements de boxes). Raccourcis : Ctrl+1 à Ctrl+9 pour les pages, Ctrl+N, Ctrl+O, Ctrl+S,
Ctrl+Shift+S, Ctrl+E, F4 (panneau JSON), F5 (validation).

![SuperSource](docs/captures/supersource.png)

## 4. Exporter vers votre système existant

1. **Paramètres** : vérifiez l'IP (`10.1.1.94`), le partage (`Stream`), le chemin sur le
   Raspberry Pi (`/home/juststream/Stream`) et le lecteur Windows (`Z:\Stream`). Choisissez
   la destination : **partage UNC** (recommandé, identique à l'API), lecteur réseau ou
   dossier personnalisé. Utilisez **Tester la connexion** et **Tester l'écriture**.
2. Cliquez sur **Exporter** :
   - la disponibilité du partage et le droit d'écriture sont vérifiés ;
   - une **analyse** (simulation, rien n'est écrit) liste les fichiers à écrire, à
     sauvegarder et à retirer ;
   - l'export est **bloqué** tant que la validation signale des erreurs ;
   - après l'export, un **contrôle de compatibilité** relit le dossier exactement comme
     l'API PHP (`getPhases`, `getAllViews`, `getViewDetails`, `getAllMedias`).

Résultat sur le partage :

```
Stream\
    stream1\
        medias\            fichiers copiés automatiquement (pdf.pdf, …)
        phases\
            p01\phase_1.json
            p02\phase_2.json
        prompteur\         textes .txt (convention du générateur)
        _backups\          copies horodatées des fichiers remplacés
```

### Garanties de sécurité

- **Fichiers d'état jamais modifiés** : `state.json`, `state_media.json`,
  `state_view.json` et `command.txt` ne sont jamais écrits, déplacés ni supprimés (verrou
  dans le code et tests dédiés, y compris après une navigation réelle de l'API PHP).
- **Sauvegarde avant tout remplacement** dans `<stream>\_backups\<date_heure>\` (les 30
  dernières sont conservées, réglable). Un fichier identique n'est pas réécrit.
- **Écriture atomique** (fichier temporaire puis remplacement) : un fichier n'est jamais
  laissé à moitié écrit en cas de coupure réseau.
- **Aucune action de navigation de l'API** n'est appelée. Le test d'API facultatif utilise
  uniquement l'action en lecture seule `streams`.
- Un partage non monté n'est **jamais recréé** sur le disque local : l'export échoue avec
  un message clair.
- **Phase supprimée du projet** : à l'export, son JSON est sauvegardé puis retiré du partage
  pour que l'API ne la voie plus ; son dossier et son `state_view.json` restent en place
  (option désactivable).
- **Mode hors ligne** : aucun accès réseau ; l'export reste possible vers un dossier local.

## 5. Enregistrement local et import

- **Enregistrer** crée `Documents\JustStream Generator\Projets\<stream>\` avec la même
  arborescence que sur le partage, plus `.juststream\project.json`, qui contient les
  métadonnées locales et n'est jamais exporté. Les médias y sont copiés : le projet est
  autonome.
- **Ouvrir un stream** : choisir un dossier de projet. Les derniers projets ouverts sont
  listés sur l'Accueil.
- **Importer un dossier existant** : par exemple `\\10.1.1.94\Stream\stream1`. Les phases
  sont détectées comme le fait `getPhases()` et une copie locale modifiable est créée ; le
  partage n'est pas modifié.
- **Importer un JSON de phase** : un `phase_*.json` isolé (panneau JSON → Importer…).
- **Dupliquer** : copie du stream sous un nouveau nom ; les chemins UNC des médias sont
  recalculés.
- Les **champs inconnus** du JSON sont conservés à l'import comme à l'export, de même que
  l'ordre des clés.

## 6. Exemple fourni

`examples\Stream\stream1` contient un stream complet, généré par le logiciel :

- `p01` : votre `phase_1.json`, réexporté **octet pour octet identique** ;
- `p02` : une image de titre, un PDF de 4 pages, 3 scènes et 2 textes de prompteur.

Ouvrez-le via **Streams → Importer un dossier existant**.

## 7. Tests automatisés

```bash
.venv\Scripts\python -m pytest -v tests
```

ou `run_tests.bat`. Les 40 tests travaillent dans des dossiers temporaires : ils ne touchent
jamais au dossier de production.

| Fichier | Contenu |
|---|---|
| `tests/test_core.py` | Import/réexport sans perte de `phase_1.json` (octet pour octet), champs inconnus, création de stream, phases multiples, média PDF, chemins UNC, boxes, références scènes ↔ vues/médias/thèmes, export local, simulation, partage inaccessible, protection des fichiers d'état, sauvegardes, import de dossier (BOM, tri, renumérotation) |
| `tests/test_php_integration.py` | Exécute **votre vrai `api.php`** (PHP CLI) sur les exports : détection des streams et phases, lecture des boxes par indice, chemin UNC et commande PowerShell, réexport lu à l'identique, fichiers d'état écrits par PHP préservés. Ignoré si PHP n'est pas installé. |
| `tests/test_ui.py` | Interface hors écran : toutes les pages, phases, import média → scène, renommages, SuperSource (glisser à la souris, annuler/rétablir), export |

## 8. Architecture du code

```
main.py                      lanceur
juststream/
    app.py                   démarrage Qt, thème, gestion des erreurs, --check
    core/                    logique métier (aucune dépendance graphique, testable)
        constants.py         contraintes de compatibilité tirées du code PHP
        model.py             Stream / Phase / Intervenant / Média / Scène / Vue / Box
        jsonio.py            JSON UTF-8 sans BOM, indentation 2, écriture atomique
        paths.py             chemins UNC/Windows/Linux, noms sûrs, tri naturel
        supersource.py       conversion unités ATEM <-> pixels (module isolé)
        validation.py        types, références, doublons, ordre des boxes…
        exporter.py          écriture du stream, sauvegardes, fichiers protégés
        project_store.py     créer / ouvrir / importer / enregistrer / dupliquer
        compat.py            portage lecture seule des fonctions PHP (contrôle post-export)
        network.py           tests réseau non intrusifs avec délai maximum
        settings.py          paramètres locaux (%APPDATA%\JustStreamGenerator)
        undo.py              historique annuler/rétablir
    ui/                      interface PySide6
        main_window.py, controller.py, dialogs.py, theme.py, icons.py,
        supersource_canvas.py, pages/ (10 rubriques), widgets/
    resources/               phase_1.json de référence, icônes
```

**Évolutivité** : le modèle gère déjà plusieurs intervenants (`intv2`, `intv3`… sont
conservés) ; seule l'interface V1 se limite à `intv1`.

## 9. Limites connues et points non vérifiés

Voir **[docs/ANALYSE_COMPATIBILITE.md](docs/ANALYSE_COMPATIBILITE.md)**, qui détaille
l'analyse des fichiers et 13 incohérences relevées. En résumé :

- L'**aperçu SuperSource est approximatif** : les unités ATEM ne sont pas documentées dans
  vos fichiers. Les valeurs numériques font foi et sont enregistrées telles quelles.
- La signification de **`focus_top`** n'est pas documentée : édition numérique uniquement.
- Seule la transition **`Linear`** est proposée, car c'est la seule valeur vérifiée.
- L'**action API `phase`** ne lit que `phase.json`, alors que la détection des phases exige
  `phase_*.json` : une option d'export écrit les deux si nécessaire.
- L'emplacement des fichiers du **prompteur** n'est pas défini par l'API : par défaut
  `<stream>\prompteur\` (modifiable).
- `media_get_unc` contient l'IP `10.1.1.94` **en dur** : changer l'IP dans le logiciel ne
  modifie pas l'API.

## 10. Dépannage

| Message | Cause probable / solution |
|---|---|
| « Le dossier de destination est inaccessible » | Raspberry Pi éteint, Samba arrêté, lecteur `Z:` non monté. Testez dans Paramètres, ou exportez vers un dossier local. |
| « Écriture refusée » | Droits Samba insuffisants pour l'utilisateur Windows. |
| « Export annulé : le projet contient des erreurs » | Consultez l'onglet Validation (F5) : une scène pointe vers une vue, un média ou un thème inexistant, un nom n'est pas compatible… |
| Phase invisible dans Companion | Le fichier doit s'appeler `phase_*.json` (c'est automatique à l'export). Utilisez le contrôle de compatibilité affiché après l'export. |
| Fichier source introuvable (média en rouge) | Le fichier d'origine a été déplacé : Médias → Remplacer… |
