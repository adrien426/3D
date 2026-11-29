# Catalogue 3D sur GitHub

## Première importation

Le workflow **Catalogue and GitHub Pages** copie les 841 fichiers recensés le 29 novembre 2026 dans le dossier Drive 3D. Les chemins et catégories sont conservés. Le document Google natif est exporté en DOCX. Drive reste intact.

Les 78 sous-dossiers sont également conservés ; les dossiers vides reçoivent un fichier `.gitkeep` pour pouvoir exister dans Git.

Les binaires et archives sont suivis par Git LFS. Le rapport `_migration/import-report.json` donne pour chaque copie son chemin, sa taille et son SHA-256 calculé après téléchargement. La taille est contrôlée par rapport aux métadonnées Drive. Un échec conserve les fichiers déjà copiés ; relancer le workflow reprend les fichiers manquants. L'import utilise les fichiers Drive partagés accessibles sans connexion ; aucun jeton Drive n'est publié.

L'import du workflow utilise huit téléchargements en parallèle, borne les temps de connexion et d'inactivité réseau, et pousse un point de reprise tous les 100 fichiers traités. Le catalogue n'est publié que lorsque le rapport confirme une copie complète. Le README Drive est conservé dans `docs/DRIVE_README.md`, afin de garder l'introduction GitHub à la racine.

Pour redémarrer volontairement un import actif, utiliser un commit contenant `[restart-import]` dans son message. Cette commande annule l'exécution précédente et reprend les fichiers restant à copier d'après le dernier point de reprise enregistré. Les publications ordinaires restent sérialisées.

Drive permet plusieurs fichiers de même nom dans un dossier. Pour préserver les six collisions détectées, les copies supplémentaires portent le suffixe `__drive_<identifiant>`. Le manifeste garde leur nom d'origine et leur identifiant Drive ; aucun fichier n'est écrasé ou supprimé.

Dans **Settings → Pages → Build and deployment → Source**, sélectionner **GitHub Actions**, puis relancer le workflow si la première publication s'est arrêtée à Configure Pages.

## Ajouter ou modifier un modèle

1. Créer une branche depuis `main`.
2. Ajouter le modèle et ses dépendances dans la catégorie appropriée ; ajouter une image JPG/PNG/WebP avec le même nom de base. Utiliser Git LFS pour les formats définis dans `.gitattributes`.
3. Ouvrir une pull request dans ce dépôt. Les contributions provenant de forks ne sont pas publiées automatiquement.
4. Le workflow crée une URL de prévisualisation dans `pr-preview/pr-N/`. Elle apparaît dans le résumé du workflow et les déploiements de la PR.
5. Présenter le lien de prévisualisation à Adrien et attendre sa validation explicite avant toute fusion dans `main` : la version principale est ensuite publiée et la prévisualisation est supprimée.

Le catalogue associe les nouveaux modèles à l'image de même nom et les indexe automatiquement. Les métadonnées détaillées, sources, licences et regroupements de formats restent éditables dans `catalogue-3d.json`. Les formats natifs sans aperçu sont signalés ; aucune image inventée n'est présentée comme un rendu du modèle.

Les scripts de construction sont pris dans `main`. Le workflow de prévisualisation lit les fichiers de la PR comme des données et n'exécute pas ses scripts. Les publications sont sérialisées afin de conserver le catalogue principal et les prévisualisations ouvertes.

## Organisation

- `Characters` : Male, Female, Robots, Creatures, Packs, Unclassified.
- `Vehicles` : Cars, Motorcycles, Bicycles, Scooters, Military, Aircraft, Watercraft, Packs.
- `Environments`, `Weapons`, `Props`, `Animations`, `Packs` : catégories existantes conservées.
- `Inbox` : fichiers à classer.
- `_catalog` : métadonnées, audits et sauvegardes Drive d'origine.
- `_migration` : inventaire et rapport de transfert.
- `gh-pages` : sortie générée ; ne pas la modifier manuellement.

Le site Pages contient les pages, les images et les métadonnées. Les liens de téléchargement des modèles pointent vers GitHub/LFS et conservent un lien vers leur source Drive. La somme du site principal et des prévisualisations doit rester sous 1 Go ; la construction s'arrête avant 900 Mo. Les usages Git LFS restent soumis au quota du compte GitHub.

Cette importation est un instantané : ajouter un fichier dans Drive après le 29 novembre 2026 ne le synchronise pas automatiquement. Pour les prochaines mises à jour du catalogue, utiliser les branches et pull requests GitHub.

Les imports Drive supplémentaires utilisent une branche `imports/<lot>` et un manifeste `_imports/<lot>/manifest.json`. Le workflow d’import vérifie les tailles et SHA-256, puis pousse les modèles avec Git LFS uniquement dans cette branche. Ouvrir la PR après cet import permet de prévisualiser aussi les nouveaux fichiers binaires. Les doublons identiques sont réutilisés et les aperçus de packs précisent les animations représentées.

### Publication après une fusion

La fermeture d’une PR fusionnée ne crée plus un second déploiement concurrent : le push sur `main` publie la production et nettoie les previews des PR fermées. Une PR fermée sans fusion conserve son nettoyage habituel. Chaque tentative utilise un nom d’artefact Pages distinct, afin qu’une relance ne confonde pas deux artefacts du même run.

Les aperçus USDZ peuvent être préparés avec `scripts/prepare_usd_preview.py` (Pixar `usd-core`) si Blender ne fournit pas l’import USD. Pour un FBX dont le skin ne s’importe pas correctement, `scripts/prepare_fbx_bind_preview.py` crée une copie temporaire du maillage en pose de référence. Les originaux restent intacts et le catalogue indique la représentation utilisée.
