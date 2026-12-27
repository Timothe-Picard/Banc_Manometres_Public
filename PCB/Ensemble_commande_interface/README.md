# PCB — ensemble commande et interface TFT

## Fichiers Fusion et fabrication
- `Projet_Multi_Manometre_PCB(1).fsch` : schéma exporté le 27 décembre 2026 ; conservé sans modification.
- `Projet_Multi_Manometre_PCB.fbrd` : routage 2D natif modifiable Fusion Electronics.
- `Projet_Multi_Manometre_PCB.f3z` : archive complète contenant le projet électronique, le schéma, le routage et le modèle 3D. À privilégier pour réimporter le projet dans Fusion.
- `Projet_Multi_Manometre_PCB.f3d` : modèle 3D Fusion ; conservé sans modification.
- `Projet_Multi_Manometre_PCB_Manufacturing_Output.zip` : export CAM contenant 14 fichiers (champ Owner du Gerber Job neutralisé pour la diffusion) : 9 Gerber, un fichier de description Gerber (.gbrjob), un fichier de perçage Excellon et 3 fichiers d'assemblage (nomenclature et placements).
- `Versions_anterieures/` : schéma transmis le 24 décembre, conservé pour traçabilité.

L'export CAM contient les composants de commande (ATmega1284, IRLZ44N, capteurs, relais) et ceux de l'interface (TFT et six boutons). Il est déclaré bicouche et constitue un seul travail Gerber Fusion, d'encombrement approximatif 183,75 × 196,00 mm. Il faut vérifier dans Fusion le contour et la séparation mécanique avant toute fabrication. Le routage natif et l’archive électronique sont fournis.

Les archives Gerber, schéma, routage et projet complet ont passé le contrôle d’intégrité ZIP. Les données EAGLE internes du schéma et du routage sont identiques entre les fichiers séparés et l’archive complète. R5 est indiquée à 560 Ω dans le fichier de routage et le fichier de placement CAM. Le projet complet n’a pas été réimporté dans Fusion pour valider ses liens. Le fichier 3D n'a pas été ouvert dans Fusion. Les Gerber ne sont pas déclarés validés électriquement ; vérifier la correspondance avec le prototype corrigé (notamment les relais, R5 = 560 ohms et la chaîne analogique), les ERC/DRC et les corrections physiques. Dans cette copie du CAM, le champ Owner du fichier .gbrjob a été neutralisé. Les autres fichiers de fabrication sont strictement identiques aux originaux. Les fichiers Fusion natifs restent inchangés ; leur revue dans Fusion et l'accord des auteurs sont nécessaires avant diffusion publique.
