# Documentation constructeur — banc de vérification des manomètres

Inventaire arrêté au 27 décembre 2026 à partir du PCB Fusion exporté, de la nomenclature (deuxième tableau pneumatique) et du rapport V10. Les sources constructeur restent la propriété de leurs ayants droit. Le contrôle porte sur l’intégrité des PDF et la présence de la référence ou de la famille ; il ne valide pas les montages.

16 PDF récupérés et contrôlés (1093 pages au total). Ce dépôt contient les liens plutôt que des copies de documents tiers ; télécharger les documents depuis leurs sources.

## Électronique, alimentation, interface et collecteur Festo

| Repère | Référence | Document | Précisions |
|---|---|---|---|
| U1 | ATmega1284-PU | [PDF source](https://ww1.microchip.com/downloads/en/DeviceDoc/ATmega164A_PA-324A_PA-644A_PA-1284_P_Data-Sheet-40002070B.pdf) | Microcontrôleur ; fiche commune ATmega164A à ATmega1284/P. |
| U2 | ABPDANT005PGAA5 | [PDF source](https://automation.honeywell.com/content/dam/honeywell-edam/sps/common/en-us/industries/healthcare-and-life-sciences/medical-equipment/documents/sps-medical-abp-series.pdf) | Fiche de famille ABP ; code 005PG = 0–5 psi relatifs selon assistance Honeywell. Référence du PCB. |
| U3 | MPX2050DP | [PDF source](https://www.st.com/resource/en/datasheet/mpx2050d.pdf) | Fiche STMicroelectronics ; cohérente avec l'entrée Mouser de la nomenclature. |
| U4 | IRLZ44NPBF | [PDF source](https://www.infineon.com/assets/row/public/documents/24/49/infineon-irlz44n-datasheet-en.pdf) | MOSFET de commande de pompe. |
| U5 | OPA4197ID | [PDF source](https://www.ti.com/lit/ds/symlink/opa197.pdf) | Amplificateur quadruple ; fiche commune OPA197/2197/4197. |
| U6 | TMUX1072DGSR | [PDF source](https://www.ti.com/lit/ds/symlink/tmux1072.pdf) | Commutateur analogique ; ne valide pas le câblage corrigé. |
| U7 | BAV199Q-7-F | [PDF source](https://www.diodes.com/datasheet/download/BAV199.pdf) | Double diode à faible courant de fuite ; version Q incluse dans la fiche. |
| Q1 | MC1413DR2G | [PDF source](https://www.onsemi.com/download/data-sheet/pdf/mc1413-d.pdf) | Pilote Darlington exact du PCB ; ne pas le remplacer dans la nomenclature par ULN2003. |
| K1–K3 | SR5-5V-200-1C | [PDF source](https://www.sameskydevices.com/product/resource/sr5.pdf) | Relais de signal ; vérifier la correspondance avec le câblage corrigé. |
| D1–D3 | 1N4007 | [PDF source](https://www.vishay.com/docs/88503/1n4001.pdf) | Fiche de famille 1N4001–1N4007 ; fabricant des diodes montées non confirmé. |
| CR1 | SS54BF-HF | [PDF source](https://xonstorage.z8.web.core.windows.net/pdf/comchip_ss54bfhf_apr22_xonlink.pdf) | Diode Schottky ; fiche série 5 A, pas la série SS34BF 3 A. Copie constructeur distribuée par X-ON, URL constructeur alternative dans la bibliographie V10. |
| Alimentation | RD-85A | [PDF source](https://www.meanwell.com/Upload/PDF/RD-85/RD-85-spec.pdf) | Alimentation double sortie ; document série RD-85. |
| SC1 | ILI9341 | [PDF source](https://cdn-shop.adafruit.com/datasheets/ILI9341.pdf) | Driver utilisé par interface.py et empreinte PCB ILI9341. Marquage TPM408-2.8 ; documentation du contrôleur uniquement, pas du module complet. |
| Supervision | Raspberry Pi 2 Model B | [PDF source](https://pip-assets.raspberrypi.com/categories/506-raspberry-pi-2-model-b/documents/RP-008327-DS-1-raspberry-pi-2-b-reduced-schematics.pdf) | Schéma électrique réduit officiel ; révision physique à confirmer. |
| Supervision | BCM2836 | [PDF source](https://pip-assets.raspberrypi.com/categories/506-raspberry-pi-2-model-b/documents/RP-008250-DS-1-bcm2836-peripherals.pdf) | Documentation des périphériques ; applicable à la version BCM2836 du Pi 2, révision à confirmer. |
| XTAL1 | LFXTAL003074 | [PDF source](https://www.farnell.com/datasheets/2306754.pdf) — non récupéré | Fiche IQD diffusée par Farnell ; référence schématique 4 MHz, composant effectivement monté à confirmer. |
| Pneumatique | QSLV2-G1/4-6 (186225) | [PDF source](https://docs.rs-online.com/8924/A700000006936337.pdf) | Référence Festo retrouvée via code ESSKA 973024871003. Tube Ø extérieur 6 mm ; vérifier compatibilité dimensions réelles. Fiche Festo distribuée par RS ; édition 2020. |

### Sources complémentaires

- [Honeywell — identification du code 005PG](https://sps-support.honeywell.com/s/article/AST-What-is-the-Pmin-and-Pmax-pressure-for-the-ABP-Series-Pressure-Sensor-part-number-ABPDANT005PGAA5).
- [IQD — référence LFXTAL003074, catalogue Farnell](https://cpc.farnell.com/iqd-frequency-products/lfxtal003074/crystal-4mhz/dp/SC18347). PDF IQD non récupéré automatiquement ; lien fournisseur conservé.
- [Raspberry Pi — portail de documentation Pi 2](https://pip.raspberrypi.com/categories/506-raspberry-pi-2-model-b).
- [Festo — fiche officielle 186225](https://ftp.festo.com/Public/PNEUMATIC/SOFTWARE_SERVICE/Datasheet/EN_US/186225.pdf).
- [NXP — document historique MPX2050](https://www.nxp.com/docs/en/data-sheet/MPX2050.pdf) (lien bibliographique V10, téléchargement direct non abouti ; la fiche ST est disponible).
- [Références logiciel, métrologie et conception](../Documents/References.md).

## Pneumatique — catalogue et vérifications à effectuer

Le matériel pneumatique est basé sur la sélection du deuxième tableau Excel et les modifications ultérieures du P&ID. Les liens commerciaux documentent la sélection, pas la réception ni la conformité du matériel. Les références non confirmées restent signalées.

| Élément | Référence sélectionnée | Source | État / point à vérifier |
|---|---|---|---|
| Électrovannes | MO2X17091036 | [Catalogue](https://www.esska.de/shop/Magnetventil-2-2-Wege-Messing-Druckluft-Wasser-Oel-IG-G-1-8-bis-G-2-stromlos-geoeffnet-PN-0-bis-16--MO2X1709xxxx-28450) | Catalogue : variante 12 V DC, G1/8 ; le classeur mentionne G1/4. Vérifier marquage et filetages des électrovannes réelles. |
| Filtre | 202522100200 | [Catalogue](https://www.esska.fr/shop/Schneider-FWA-Filtre-separateur-d-eau-avec-20-um--202548512685-10570) | Lien du classeur vers une autre référence Schneider FWA 202548512685 : ne pas assimiler les deux sans confirmation. |
| Coupleurs | kdsX20741006 | [Catalogue](https://www.esska.it/shop/Raccordo-rapido-DN-2-7-con-raccordo-portagomma--kdsX2074xxxx-10070) | Catalogue : embout pour tube de Ø intérieur 5 mm ; à comparer aux dimensions des tubes réellement utilisés. |
| Clapet anti-retour | iqsd19191004 | [Catalogue](https://www.esska.se/shop/Strypbackventil-rak-form--iqsd1919xxxx-17670) | Référence catalogue retrouvée, Ø tuyau 6 mm ; sens de montage et caractéristiques réelles à vérifier. |
| Collecteur principal | 973010972100 | [Catalogue](https://www.esska.fr/shop/Distributeur-multiple-en-L-Serie-bleue-6-voies-pivotant-filetage-male-R-1-8-a-R-1-2-Ø-exterieur-du-tuyau-6-a-12-mm-pression-de-service-0-95-a-10-bars-pression-de-service-max-temporaire-15-bars-plastique-laiton-nickele-prix-a-l-unite--973010971901-6450) | Lien familial du classeur, référence exacte non retrouvée séparément ; nombre de sorties et dimensions à confirmer. |
| Collecteur 2 sorties | 973024871003 | [Catalogue](https://www.esska.de/shop/FESTO-QSLV-Mehrfachverteiler-PBT-Gehaeuse-2-bis-6-Abgaenge-AG-G-1-8-bis-1-2-Schlauch-%C3%98-4-bis-12-mm-Preis-per-Stueck--97302487xxxx-6450) | Identifié comme Festo QSLV2-G1/4-6 réf. 186225 ; tube extérieur 6 mm. Fiche technique listée ci-dessus. |
| Réglage de débit | GRLA15081000 | [Catalogue](https://www.esska.fr/shop/Etrangleur-de-debit-coude-nickele-1-8-ou-1-4-alimentation-en-air-reglable--GRLA1508xxxx-10270) | Lien familial du classeur ; variante exacte non retrouvée. |
| Tube pneumatique | 703510511028 | [Catalogue](https://www.esska-dk.com/shop/Polyamid-slange-bla-indvendig-%C3%98-1-7-til-12-mm-udvendig-%C3%98-3-til-15-mm-12-til-44-bar-pris-pr-meter-og-pr-rulle--70351051xxxx-27570) | Famille de tubes polyamide ; lien Amazon différent dans le classeur, dimensions intérieures/extérieures à vérifier. |
| Silencieux | 202622491002 | [Catalogue](https://www.esska.fr/shop/Silencieux-en-bronze-fritte-avec-filetage-en-laiton--20262249xxxx-10530) | Catalogue : G1/4 extérieur. |
| Raccords et bouchons | Ubric / ANGEEK / Nasxkji | Non identifié / voir classeur | Références commerciales du classeur, voir liens individuels ci-dessous ; pas de datasheet constructeur certifiée. |
| Pompe | DEWIN mini-pompe 12 V | Non identifié / voir classeur | Aucun modèle exact confirmé. Courbe débit–pression, intensité, pression maximale inconnues ; ne pas assimiler à l’ancienne pompe du classeur. |
| Réservoir | Réservoir de chaudière 1 L | Non identifié / voir classeur | Référence et pression admissible inconnues ; identification et aptitude à l’usage avec air comprimé à vérifier avant mise en pression. |
| Soupape VS1 | CNCTEC, 300 mbar nominal | [Catalogue](https://www.amazon.com.be/dp/B0B21HCD4S) | Lien commercial du classeur ; tarage effectif, débit d’évacuation et conformité non prouvés. Ne pas considérer la protection validée. |
| Collecteur / soupape 200 mbar | 973010973600 / CNCTEC | Non identifié / voir classeur | Éléments supprimés de la version révisée du circuit. |
| Distributeur amovible 8 raccords | Référence inconnue | Non identifié / voir classeur | Accessoire extérieur ajouté ; référence et caractéristiques à obtenir. |

Liens des raccords dans le classeur (fiches commerciales, non datasheets) :
- [Ubric](https://www.amazon.com.be/dp/B0GGBWTGXJ)
- [Nasxkji](https://www.amazon.com.be/dp/B0FS1V3SFR)
- [ANGEEK](https://www.amazon.com.be/dp/B0DQNPV7RQ)

**Important :** diamètre intérieur et extérieur ne sont pas interchangeables. Les dispositions pneumatiques de sécurité et la pression admissible des composants ne sont pas validées par cet inventaire. Ne pas lancer un essai sous pression tant que ces points ne sont pas vérifiés.
