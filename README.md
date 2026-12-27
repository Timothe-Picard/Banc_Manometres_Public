# Banc automatisé de vérification des manomètres

Projet multidisciplinaire — Bachelier en électronique, HELHa, 2026–2027.
Timothé Picard et Alex Crosnier.

## Objectif
Banc à basse pression relative (0–300 mbar), destiné à la comparaison d'un manomètre de référence et de manomètres à vérifier. L'ATmega1284 commande les sorties et acquiert deux capteurs (Honeywell ABP et MPX2050DP) ; le Raspberry Pi 2 supervise le système.

## Fonctionnalités
- Mesures réelles, mise à zéro, diagnostic pédagogique et cycles virtuels séparés.
- Régulation, maintien, étanchéité sans durée imposée, essais multipaliers automatiques ou manuels.
- Interfaces TFT et Web synchronisées, registre des instruments, relevés manuels sur le Web.
- Enregistrement CSV, historique, synthèse PDF, commande manuelle temporisée et protections embarquées.

## Concept d'intégration mécanique

Proposition de mallette de transport regroupant les circuits de commande, l'interface et les raccordements pneumatiques. Illustrations 3D de conception, non photographies du prototype final.

| Implantation électrique | Implantation pneumatique |
| --- | --- |
| ![Vue de principe électrique de la mallette](Plans/Mallette_3D/mallette-electrique.png) | ![Vue de principe pneumatique de la mallette](Plans/Mallette_3D/mallette-pneumatique.png) |

[Architecture du banc (PDF)](Plans/architecture.pdf) · [Schéma pneumatique révisé (PDF)](Plans/pid-revise.pdf) · [Logigramme du cycle (PDF)](Plans/logigramme-cycle.pdf)

## État de validation
Sources : firmware V1.7 et sauvegarde Raspberry Pi du 27 décembre 2026. Tests logiciels et commandes électriques à vide réalisés pendant le projet. Montage pneumatique, étalonnage sur plusieurs points, précision, stabilité sous pression et protection physique restent à valider. Le modèle 3D est une proposition d'implantation et non un plan de fabrication coté.

## Organisation
- [Programmes](Programmes/) : firmware, sources Raspberry Pi et modèles systemd.
- [PCB](PCB/) : schéma Fusion Electronics, routage 2D natif, modèle 3D, archive électronique complète, Gerber et perçages de l’ensemble.
- [Simulations](Simulations/) : SIMBA, données CSV, graphiques et script.
- [Plans](Plans/) : architecture, P&ID révisé et concept de mallette.
- [Documents](Documents/) : installation, utilisation, validation et références.

## Démarrage
Lire le [guide d'installation](Documents/Installation.md). Les commandes Web sont réservées à un réseau local de confiance. Ne pas exposer le port de commande à Internet. Ne pas lancer les scripts de test matériel sans vérifier leur contenu.

## Diffusion
Projet réalisé en binôme par Timothé Picard et Alex Crosnier. Les conditions de redistribution et la licence restent à convenir avec les deux auteurs ; aucune licence libre n'est accordée à ce stade. Les documents institutionnels, fichiers de configuration locaux, base d'instruments, données réelles et sauvegardes ne sont pas inclus ici. Les outils et bibliothèques tiers gardent leurs propres licences.

Le fichier Gerber Job a été nettoyé de son adresse étudiante ; les autres fichiers CAM sont inchangés. Les sources Fusion natives sont conservées sans modification. Une revue automatisée des métadonnées ne remplace pas un contrôle dans Fusion avant diffusion.

## Documentation constructeur

Voir [Datasheets/README.md](Datasheets/README.md) pour les fiches constructeur, les références de sélection et les vérifications pneumatiques restant à effectuer. Les PDF tiers sont fournis dans le dossier scolaire privé, pas dans le dépôt de diffusion.
