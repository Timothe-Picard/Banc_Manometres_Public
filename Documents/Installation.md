# Installation et mise en service

## Matériel
ATmega1284, Raspberry Pi 2 avec Raspberry Pi OS, UART, écran ILI9341 SPI et boutons GPIO. Alimentation RD-85A ; vérifier les rails, masses, niveaux logiques (GPIO Pi 3,3 V) et circuits de puissance avant raccordement.
- Firmware : Arduino IDE + MightyCore, ATmega1284, horloge externe 16 MHz, USBasp. Contrôler le quartz et la configuration de la carte avant programmation.
- Pi : Python 3, pyserial, Pillow, luma.lcd, RPi.GPIO, ReportLab, polices DejaVu Sans. Les versions installées sur le Pi d'origine ne sont pas consignées dans l'archive.
- UART /dev/serial0, 4800 bauds, 8N1 ; activer UART et désactiver la console série sur ce port. Vérifier les niveaux électriques aux deux extrémités.
- SPI 0, CE0, DC GPIO24, RESET GPIO25, 4 MHz ; boutons BCM 6 (haut), 16 (bas), 13 (OK), 19 (retour), 5 (droite), 26 (STOP), entrées avec pull-down. Vérifier le câblage réel.

## Déploiement
Copier le dossier Programmes/Raspberry_Pi/Banc_Manometres sur le Pi, dans le répertoire choisi. Ne pas écraser une installation existante sans sauvegarde. Installer les modules de requirements.txt dans un environnement Python adapté au système. Copier configuration.exemple.json en configuration.json et dernier_manometre.exemple.json en dernier_manometre.json (consigne 0 mbar et numéro 1 pour le départ). Le programme crée ses fichiers d'état, registre et enregistrements à l'utilisation.

Les quatre modèles systemd/*.service.in sont des modèles à adapter, pas les fichiers extraits de /etc/systemd/system sur le banc. Remplacer @UTILISATEUR@, @RACINE@ (chemin absolu du dossier Banc_Manometres) et @PYTHON@ (interpréteur avec les modules installés). Installer les unités sous leur nom .service dans /etc/systemd/system/. Vérifier avec systemd-analyze verify et recharger par systemctl daemon-reload. Ne pas réintroduire After=multi-user.target pour les unités rattachées à cette cible (cycle de dépendance constaté sur le prototype).

Sur un banc hors pression, sorties débranchées, lancer le service communication puis enregistreur, TFT et Web. Contrôler les journaux, les états au repos et l'absence de défaut avant toute activation. Se reporter à Validation.md. Ne pas activer automatiquement ces unités sur un matériel non validé. Le serveur écoute sur le port 8080 sur les interfaces réseau du Pi ; isoler le banc sur un LAN de confiance. Les protections logicielles ne remplacent ni un arrêt matériel ni une limitation pneumatique indépendante.

## Limites
Installation neuve et versions exactes des dépendances restent à confirmer sur le Raspberry Pi.
