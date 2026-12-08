# JustStream Generator — version site web

Le logiciel Windows JustStream Generator, transformé en **site web** hébergé sur le Raspberry Pi.
Plus besoin d'installer un `.exe` : on ouvre `http://10.1.1.94/generateur/` depuis n'importe quel PC
de la régie.

Le module tient en **2 fichiers** :

| Fichier | Rôle |
|---|---|
| `generateur/index.html` | L'interface (HTML, CSS et JavaScript natifs, aucune dépendance externe) |
| `generateur/generateur_api.php` | Lecture et export directs dans `/home/juststream/Stream` |

Le dossier `generateur/data/` est créé automatiquement : il contient les médias envoyés en attente
d'export (supprimés au bout de 7 jours) et un verrou d'export.

## Installation sur le Raspberry Pi

1. Zippez le dossier `generateur` et copiez `generateur.zip` dans `\\10.1.1.94\Stream\`.
2. Sur le Pi :

```bash
sudo python3 -m zipfile -e /home/juststream/Stream/generateur.zip /var/www/html/
```

```bash
sudo chown -R www-data:www-data /var/www/html/generateur
```

```bash
rm /home/juststream/Stream/generateur.zip
```

3. **Droit d'écriture** : le serveur web (`www-data`) doit pouvoir écrire dans le dossier des streams,
   et vos utilisateurs Samba doivent pouvoir modifier ce qu'il écrit. Le plus simple est d'utiliser
   des ACL :

```bash
sudo apt install -y acl
```

```bash
sudo setfacl -m u:www-data:x /home/juststream
```

```bash
sudo setfacl -R -m u:www-data:rwX -m d:u:www-data:rwX -m d:u:juststream:rwX /home/juststream/Stream
```

   Remplacez `juststream` par l'utilisateur Samba si c'est un autre.

4. Ouvrez `http://10.1.1.94/generateur/` : le point en haut à droite doit être **vert**.
   - **Orange** : lecture seule (étape 3 à refaire) ;
   - **rouge** : dossier des streams introuvable (vérifiez `stream_root` en tête de
     `generateur_api.php`).

**Gros médias (vidéos)** : ils sont envoyés par morceaux de 2 Mo. La limite PHP
`upload_max_filesize` ne s'applique donc pas. La limite est réglée par `upload_max_bytes` (4 Go).

## Utilisation

Le site reprend les rubriques du logiciel Windows :

| Rubrique | Ce qu'on y fait |
|---|---|
| **Accueil** | Ouvrir un stream du Pi, créer un stream, importer un `phase_*.json`, reprendre le brouillon |
| **Phases** | Ajouter, dupliquer, réordonner ou supprimer des phases |
| **Intervenant** | Nom, couleur (`bgccolor`), box |
| **Médias** | Importer des fichiers (glisser-déposer), avec aperçu image / PDF / vidéo / texte ; renseigner la légende, la page et `focus_top` |
| **SuperSource** | Déplacer et redimensionner les 4 boxes à la souris, ou saisir les valeurs exactes ; crop, grille et magnétisme |
| **Scènes** | Choisir vue, média, thème et prompteur dans des listes |
| **Thèmes** | Ajouter, renommer ou supprimer des thèmes ; les scènes sont mises à jour |
| **Prompteur** | Écrire ou importer des `.txt` et les associer à une scène |
| **JSON et validation** | Aperçu coloré, copie et téléchargement de la phase, liste des erreurs |
| **Exporter** | Analyse (simulation), puis export avec rapport et contrôle de compatibilité |

**Raccourcis** :
- Ctrl+Z / Ctrl+Y : annuler / rétablir (déplacements de boxes compris) ;
- Ctrl+1 à Ctrl+9 : changer de rubrique ;
- Ctrl+E : exporter.

**Brouillon** : chaque modification est enregistrée dans le navigateur (`localStorage`). Si vous
fermez l'onglet, retrouvez votre travail via Accueil → **Reprendre**. Rien n'est écrit sur le Pi
avant **Exporter**.

## Garanties (identiques au logiciel Windows)

- `state.json`, `state_media.json`, `state_view.json` et `command.txt` ne sont **jamais** écrits,
  déplacés ni supprimés. Le code le vérifie et des tests le contrôlent.
- Tout fichier remplacé ou retiré est d'abord copié dans `<stream>/_backups/<date_heure>/`.
  Les 30 dernières sauvegardes sont conservées.
- L'écriture est atomique (fichier temporaire, puis renommage). Un fichier identique n'est pas
  réécrit.
- L'export est **bloqué** tant que la validation signale des erreurs.
- Une phase supprimée du projet : son JSON est sauvegardé puis retiré. Son dossier et son
  `state_view.json` restent en place.
- Le dossier des streams n'est jamais créé : s'il est absent, l'export échoue.
- Votre `api.php` n'est ni inclus ni modifié, et aucune action de navigation n'est appelée.
- L'API n'accepte que les réseaux locaux (`allowed_networks`) et refuse les requêtes venant d'un
  autre site (contrôle CSRF). Un jeton facultatif est disponible (`api_token`, en-tête
  `X-Generateur-Token`).

Le JSON produit est **identique octet pour octet** à celui du logiciel Windows : même format
(UTF-8 sans BOM, indentation de 2 espaces), ordre des clés et champs inconnus conservés.

## Tests

```bash
cd generateur_extras && python -m pytest -q tests
```

```bash
cd generateur_extras && node tests/test_generateur_browser.js
```

Les tests travaillent sur des copies temporaires et ne touchent jamais au dossier de production.

- `test_generateur_api.py` (15 tests) : lecture, envoi par morceaux, export, sauvegardes, phases
  orphelines, fichiers d'état protégés, noms refusés, CSRF, réseaux autorisés.
- `test_generateur_browser.js` (12 tests, Chromium) : ouverture de l'exemple `stream1`, JSON
  identique octet pour octet, édition, box déplacée à la souris avec annuler / rétablir, médias,
  validation, export réel, relecture par votre vrai `api.php`, duplication, brouillon.
