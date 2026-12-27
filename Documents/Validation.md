# Routine de validation
1. Contrôle hors tension du câblage, alimentations, masse, niveaux logiques et protection des circuits.
2. Banc dépressurisé et actionneurs débranchés : vérifier les services et l'état UART, puis les mesures à l'atmosphère et la version firmware.
3. Vérifier les fonctions virtuelles, refus de consigne, arrêt, perte de communication et récupération explicite. Les essais à vide ne prouvent pas la sécurité sous charge.
4. Vérifier l'enregistrement CSV et PDF et la synchronisation TFT/Web sans actionneurs. Ne jamais lancer des scripts de test matériel en parallèle du service UART.
5. Avant tout essai en pression : confirmer la référence de la pompe, la pression admissible de chaque élément, les soupapes, l'étanchéité et les moyens de coupure. Réaliser les essais sous supervision compétente.
6. Caractériser les capteurs avec une référence connue et traçable, aux points du cahier des charges, dans les limites autorisées. Évaluer les erreurs, l'hystérésis, la répétabilité, la stabilité et le temps de montée. Les objectifs ±1 mbar et ±2 mbar ne sont pas validés par les essais à zéro.

Protocole et résultats détaillés : rapport académique V10. Aucun essai physique n'est exécuté par la préparation de ce dépôt.
