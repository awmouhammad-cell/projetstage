# JustStream — Régie

Outils pour la régie JustStream (Companion, Stream Deck, ATEM, OBS, Raspberry Pi).

| Dossier | Contenu |
|---|---|
| `generateur/` | **Générateur de JSON en version site web** (un seul fichier `index.html`, rien à installer) |
| `JustStreamGenerator/` | Le même générateur en logiciel Windows (PySide6, `.exe`) |
| `overlays/` | Module overlay OBS (4 fichiers) : intervenant, sujet, média, direct, horloge, logo |
| `prompteur/` | Module prompteur OBS (3 fichiers) : bandeau défilant + `prompteur_api.php` |
| `media/` | **Lecteur de médias OBS** (PDF, vidéos, images) piloté par Companion : `media_api.php` + PDF.js local |
| `telechargement/` | Page web locale pour télécharger l'exécutable et les modules |
| `*_extras/` | Documentation et tests des modules (à ne pas copier sur le Pi) |

## Générateur en site web (recommandé)

Ouvrez **https://awmouhammad-cell.github.io/projetstage/generateur/** dans Chrome ou Edge, ou
double-cliquez sur `generateur/index.html` copié sur le PC. Il n'y a rien à installer, ni sur le PC
ni sur le Raspberry Pi.

Accueil → **Choisir le dossier Stream…** → `\\10.1.1.94\Stream`. Le site exporte directement
dans ce dossier, avec les mêmes garanties que l'exe (analyse avant export, sauvegardes, fichiers
d'état jamais modifiés). Détails : `generateur_extras/README.md`.

## Télécharger l'exécutable Windows

L'exécutable est compilé automatiquement par GitHub Actions :

- Onglet **Actions** → « Compiler JustStream Generator (.exe) » → dernier run → artefact **JustStreamGenerator-Windows**.
- Pour une release téléchargeable sans compte : **Actions** → « Compiler JustStream Generator (.exe) » → **Run workflow**, saisir une version (ex. `v1.0.0`) → le zip apparaît dans **Releases**.

Décompressez le zip puis lancez `JustStreamGenerator\JustStreamGenerator.exe`.

Compilation manuelle sur Windows : `JustStreamGenerator\build.bat`.

## Installer un module sur le Raspberry Pi

1. Zippez le dossier (`overlays`, `prompteur` ou `media`) et copiez le zip dans `\\10.1.1.94\Stream\`.
2. Sur le Pi :

```bash
sudo python3 -m zipfile -e /home/juststream/Stream/prompteur.zip /var/www/html/
sudo chown -R www-data:www-data /var/www/html/prompteur
rm /home/juststream/Stream/prompteur.zip
```

3. Dans OBS, source navigateur : `http://10.1.1.94/prompteur/index.html` (1920×60)
   ou `http://10.1.1.94/overlays/index.html?type=intervenant`,
   ou `http://10.1.1.94/media/` (source `JUSTSTREAM_MEDIA`, 1920×1080 — voir `media/README.md`).

Détails : `media/README.md`, `generateur_extras/README.md`, `overlays_extras/README.md`, `prompteur_extras/README.md`, `JustStreamGenerator/README.md`.

## Tests

```bash
cd JustStreamGenerator && python -m pytest -q tests
cd generateur_extras && node tests/test_generateur_browser.js
cd overlays_extras && python -m pytest -q tests
cd prompteur_extras && python -m pytest -q tests
cd media_extras/tests && python -m pytest -q test_media_api.py && node test_media_browser.js
```
