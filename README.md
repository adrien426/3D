# Collection 3D

Une base de modèles 3D classés par catégorie, avec leurs images et un catalogue consultable dans GitHub Pages.

**[Ouvrir le catalogue 3D](https://adrien426.github.io/3D/)**

| Dossier | Contenu |
| --- | --- |
| `Characters` | Personnages : hommes, femmes, robots, créatures et packs |
| `Animations` | Mouvements, actions, sports et combat |
| `Vehicles` | Voitures, motos, vélos, avions, hélicoptères et bateaux |
| `Environments` | Villes, stades, arènes, intérieurs et nature |
| `Weapons` | Armes à feu, battes, couteaux et katanas |
| `Props` | Accessoires urbains et sportifs |
| `Packs` | Packs mixtes et kits de jeu |
| `Inbox` | Nouveaux modèles à classer |

## Ajouter un modèle

Créer une nouvelle branche depuis `main`, ajouter le modèle avec ses textures et une image portant le même nom de base, puis ouvrir une pull request. Le workflow crée une prévisualisation du catalogue ; son lien apparaît dans le résumé GitHub Actions et les déploiements de la PR. Attendre la validation explicite d’Adrien avant de fusionner dans `main`. Après cette fusion, le catalogue principal est republié.

Les nouveaux modèles sont indexés automatiquement. Les métadonnées détaillées, les licences, les sources et les regroupements restent modifiables dans `catalogue-3d.json`. Un modèle sans image est signalé dans le catalogue et dans `catalogue-audit.json`.

## Télécharger les modèles

Les binaires et archives utilisent **Git LFS**. Pour récupérer la collection complète :

```sh
git lfs install
git clone https://github.com/adrien426/3D.git
```

Dans un clone déjà existant, lancer `git lfs pull`. Le catalogue propose également des liens de téléchargement individuels. Une archive ZIP GitHub peut contenir des pointeurs LFS selon les réglages du dépôt.

## Publication

Dans **Settings → Pages**, sélectionner **GitHub Actions** comme source. Le workflow **Catalogue and GitHub Pages** gère ensuite la version principale et les prévisualisations. Les fichiers 3D restent dans GitHub/LFS ; Pages publie les pages, les images et les métadonnées.

L'import initial copie le dossier Google Drive sans modifier ses fichiers d'origine. Le manifeste et le rapport de copie se trouvent dans `_migration`. Les fichiers homonymes sont conservés séparément. L'ancien README Drive est conservé dans [docs/DRIVE_README.md](docs/DRIVE_README.md).

Voir [le fonctionnement et les règles de contribution](docs/GITHUB_WORKFLOW.md).
