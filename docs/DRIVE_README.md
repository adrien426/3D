# Collection de modèles 3D

Ouvrir `index.html` ou `catalogue-3d.html` après téléchargement pour consulter toute la collection. Les images du catalogue sont intégrées au HTML. La vue détaillée des personnages et animations reste accessible dans `Characters/index.html`.

## Structure

| Dossier | Contenu |
|---|---|
| Characters | Male, Female, Robots, Creatures, Packs, Unclassified |
| Vehicles | Cars, Motorcycles, Bicycles, Scooters, Military, Aircraft, Watercraft, Packs |
| Environments | Cities, Arenas, Stadiums, Interiors, Nature |
| Weapons | Firearms, Melee : Bats, Katanas, Knives |
| Props | Urban, Sports : Balls et Trophies |
| Animations | Mouvements, football, arts martiaux, armes |
| Packs | Packs mixtes et kits de jeu |
| Inbox | Nouveaux fichiers à intégrer lors de la prochaine mise à jour |
| _catalog | Inventaire, classement, anciens chemins, audit et sauvegardes |

Le type de modèle détermine son emplacement. Pour les personnages individuels, le genre est le premier niveau ; le site d’origine vient ensuite lorsqu’il est connu. La source et la licence restent des métadonnées distinctes. Aucun genre ou site inconnu n’est inventé.

## Règles

- Conserver ensemble les modèles, textures, matériaux et fichiers liés d’un pack. Un pack mixte reste dans Packs ; le catalogue peut préciser le genre des personnages qu’il contient.
- Utiliser un aperçu portant le nom du modèle ou du pack. L’image d’un pack peut être représentative ; son contenu est listé lorsqu’il a été inspecté.
- Les identifiants et liens Drive restent stables pendant les déplacements. Les chemins sont relatifs à la racine 3D ; `_catalog/path-map.json` donne la correspondance avec les anciens chemins.
- `catalogue-3d.json` est le catalogue général. `catalog.json` conserve les champs nécessaires à l’ancienne vue détaillée. Les deux pages HTML générales sont synchronisées.
- Déposer les nouveaux fichiers dans Inbox, idéalement avec leurs textures dans une archive. L’ajout à Drive ne met pas automatiquement à jour le catalogue : demander ensuite une mise à jour.
- Les modèles natifs Maya ou Cinema 4D sans aperçu exploitable sont conservés et signalés dans `_catalog/needs-export.json`. Un export FBX/GLB avec textures permettra de créer leurs aperçus.

Le ZIP contient les catalogues, les images et les informations de structure ; les fichiers 3D lourds restent dans Drive.
