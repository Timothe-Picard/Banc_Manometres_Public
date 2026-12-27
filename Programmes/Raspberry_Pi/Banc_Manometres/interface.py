from pathlib import Path
import json
import csv
import os
from luma.core.interface.serial import spi
from luma.lcd.device import ili9341
from PIL import Image, ImageDraw, ImageFont
import time
from communication.etat_partage import lire_mesures
from communication.etat_uart import lire_etat_uart
from communication import gestionnaire_simulation as sim
from communication.calibration_tft import (
    CalibrationHoneywell,
    CalibrationMPX
)
from communication.etat_mesures_reelles import lire_mesures_reelles
import subprocess
import signal
import sys

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# INTERFACE GRAPHIQUE V1.0
# ==========================================

# CONFIGURATION TFT
serial = spi(
    port=0,
    device=0,
    gpio_DC=24,
    gpio_RST=25,
    bus_speed_hz=4000000
)

ecran = ili9341(serial, rotate=2)

W, H = ecran.size

# ==========================================
# COULEURS
# ==========================================

FOND = "#071421"
PANNEAU = "#10283B"
BLEU = "#123954"
CYAN = "#00D9FF"
VERT = "#00E69A"
JAUNE = "#FFD447"
ROUGE = "#FF5263"
BLANC = "#F5FAFF"
GRIS = "#91A8B8"

# ==========================================
# POLICES
# ==========================================

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def police(taille, gras=False):
    chemin = FONT_BOLD if gras else FONT_PATH
    try:
        return ImageFont.truetype(chemin, taille)
    except OSError:
        return ImageFont.load_default()

F_TITRE = police(14, True)
F_NORMAL = police(11)
F_PETIT = police(9)
F_VALEUR = police(25, True)
F_ETAT = police(10, True)

# ==========================================
# DONNEES DU SYSTEME
# ==========================================

pression = None
consigne = 200.0

atmega_connecte = False
pompe_active = False

# ==========================================
# FONCTIONS GRAPHIQUES
# ==========================================

def texte_centre(d, y, texte, font, couleur):
    bbox = d.textbbox((0, 0), texte, font=font)
    largeur = bbox[2] - bbox[0]

    d.text(
        ((W - largeur) // 2, y),
        texte,
        font=font,
        fill=couleur
    )


def panneau(d, x1, y1, x2, y2, couleur=CYAN):
    d.rounded_rectangle(
        (x1, y1, x2, y2),
        radius=7,
        fill=PANNEAU,
        outline=couleur,
        width=1
    )


def dessiner_interface():

    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    # ======================================
    # SELECTION DE LA PRESSION
    # ======================================

    # Conserver la simulation lors
    # d'un essai TFT deja en cours.

    essai_tft_actif = (
        processus_essai is not None
        and processus_essai.poll() is None
    )

    reception_simulee_active = False
    erreur_pression = False

    if essai_tft_actif:

        # Comportement existant de l'essai.

        pression_affichee = pression

    else:

        # Accueil normal :
        # lecture de la pression reelle.

        pression_affichee = None

        if lire_etat_uart():

            mesures_reelles = (
                lire_mesures_reelles()
            )

            if mesures_reelles is not None:

                capteurs = (
                    mesures_reelles
                )

                erreur_pression = not capteurs["moyenne_valide"]
                if capteurs["moyenne_valide"]:

                    pression_affichee = (
                        capteurs["pression_moyenne_mbar"]
                    )

    # ======================================

    # BANDEAU SUPERIEUR
    # ======================================

    d.rectangle((0, 0, W, 30), fill=BLEU)

    # Titre centre
    texte_centre(
        d,
        9,
        "BANC DE MANOMETRES",
        F_NORMAL,
        BLANC
    )

    # Icone manometre en haut a gauche
    d.arc(
        (7, 5, 28, 26),
        start=180,
        end=360,
        fill=CYAN,
        width=2
    )

    d.ellipse(
        (16, 16, 20, 20),
        fill=CYAN
    )

    d.line(
        (18, 18, 24, 10),
        fill=BLANC,
        width=2
    )

    # Graduation du manometre
    d.line((10, 15, 13, 16), fill=CYAN)
    d.line((18, 7, 18, 10), fill=CYAN)
    d.line((24, 15, 27, 16), fill=CYAN)

    # Engrenage principal en haut a droite
    def engrenage(cx, cy, rayon, couleur):
        from math import cos, sin, pi

        for i in range(8):
            angle = i * pi / 4

            x1 = cx + (rayon - 2) * cos(angle)
            y1 = cy + (rayon - 2) * sin(angle)

            x2 = cx + (rayon + 3) * cos(angle)
            y2 = cy + (rayon + 3) * sin(angle)

            d.line(
                (x1, y1, x2, y2),
                fill=couleur,
                width=3
            )

        d.ellipse(
            (cx - rayon, cy - rayon,
             cx + rayon, cy + rayon),
            outline=couleur,
            width=2
        )

        d.ellipse(
            (cx - 2, cy - 2, cx + 2, cy + 2),
            fill=FOND
        )

    engrenage(299, 11, 6, CYAN)
    engrenage(288, 21, 5, CYAN)

    d.line(
        (0, 29, W, 29),
        fill=CYAN,
        width=1
    )

    # ======================================
    # COMMUNICATION ATMEGA
    # ======================================

    # Lecture de l'etat UART reel
    # Le service de communication est independant du TFT.
    etat_uart_actuel = lire_etat_uart()

    couleur_etat = VERT if etat_uart_actuel else ROUGE
    etat = "CONNECTE" if etat_uart_actuel else "HORS LIGNE"

    texte_atmega = "ATmega1284 : " + etat

    bbox = d.textbbox((0, 0), texte_atmega, font=F_ETAT)
    largeur_texte = bbox[2] - bbox[0]

    x_texte = (W - largeur_texte) // 2

    # Voyant place a gauche du texte
    d.ellipse(
        (x_texte - 15, 37, x_texte - 7, 45),
        fill=couleur_etat
    )

    d.text(
        (x_texte, 35),
        texte_atmega,
        font=F_ETAT,
        fill=couleur_etat
    )

    # ======================================
    # PANNEAU PRESSION
    # ======================================

    panneau(d, 8, 55, 156, 125)

    d.text(
        (21, 64),
        "PRESSION REELLE" if essai_tft_actif else "PRESSION MOYENNE",
        font=F_NORMAL,
        fill=GRIS
    )

    if pression_affichee is None:
        valeur_pression = "---"
    else:
        valeur_pression = f"{pression_affichee:.2f}"

    d.text(
        (20, 84),
        valeur_pression,
        font=F_VALEUR,
        fill=CYAN
    )

    d.text(
        (115, 104),
        "mbar",
        font=F_PETIT,
        fill=BLANC
    )

    # ======================================
    # PANNEAU CONSIGNE
    # ======================================

    panneau(d, 164, 55, 312, 125)

    d.text(
        (178, 64),
        "CONSIGNE",
        font=F_NORMAL,
        fill=GRIS
    )

    d.text(
        (175, 84),
        f"{consigne:.1f}",
        font=F_VALEUR,
        fill=JAUNE
    )

    d.text(
        (268, 104),
        "mbar",
        font=F_PETIT,
        fill=BLANC
    )

    # ======================================
    # JAUGE DE PRESSION
    # ======================================

    d.text(
        (12, 134),
        "PRESSION DU CIRCUIT",
        font=F_PETIT,
        fill=GRIS
    )

    x1, y1 = 14, 150
    x2, y2 = 306, 163

    d.rounded_rectangle(
        (x1, y1, x2, y2),
        radius=5,
        outline=CYAN,
        width=1
    )

    if pression_affichee is not None:

        proportion = max(
            0.0,
            min(pression_affichee / 300.0, 1.0)
        )

        largeur_barre = int(286 * proportion)

        if largeur_barre > 0:
            d.rectangle(
                (x1 + 3, y1 + 3,
                 x1 + 3 + largeur_barre, y2 - 3),
                fill=VERT
            )

    # Graduations
    for valeur in (0, 100, 200, 300):

        x = x1 + int((x2 - x1) * valeur / 300)

        d.line(
            (x, 165, x, 170),
            fill=GRIS
        )

        position = x - 8

        if valeur == 300:
            position = x - 22

        d.text(
            (position, 171),
            str(valeur),
            font=F_PETIT,
            fill=BLANC
        )

    # ======================================
    # ETATS POMPE ET SYSTEME
    # ======================================

    d.rounded_rectangle(
        (8, 190, 312, 214),
        radius=5,
        fill=PANNEAU,
        outline=BLEU
    )

    etat_pompe = "MARCHE" if pompe_active else "ARRET"
    couleur_pompe = VERT if pompe_active else ROUGE

    d.text(
        (18, 197),
        "POMPE :",
        font=F_ETAT,
        fill=BLANC
    )

    d.text(
        (78, 197),
        etat_pompe,
        font=F_ETAT,
        fill=couleur_pompe
    )

    d.line(
        (157, 194, 157, 210),
        fill=CYAN
    )

    d.text(
        (168, 197),
        (
            "MODE : REEL"
            if essai_tft_actif
            else (
                "MODE : HORS LIGNE"
                if not etat_uart_actuel
                else (
                    ("MODE : ERREUR" if erreur_pression else "MODE : ATTENTE")
                    if pression_affichee is None
                    else "MODE : REEL"
                )
            )
        ),
        font=F_ETAT,
        fill=ROUGE if erreur_pression else JAUNE
    )

    # ======================================
    # BANDEAU INFERIEUR
    # ======================================

    d.rectangle(
        (0, 220, W, H),
        fill=BLEU
    )

    texte_centre(
        d,
        225,
        "HAUT/BAS   OK   RETOUR   STOP",
        F_PETIT,
        BLANC
    )

    ecran.display(image)



def dessiner_personnage(d, phase):
    """
    Dessine un personnage qui actionne
    une pompe manuelle.

    phase varie entre 0 et 1.
    """

    # Position du personnage
    x = 115
    y = 115

    # Tete
    d.ellipse(
        (x - 9, y - 34, x + 9, y - 16),
        outline=BLANC,
        width=2
    )

    # Corps
    d.line(
        (x, y - 16, x, y + 20),
        fill=BLANC,
        width=3
    )

    # Jambes
    d.line(
        (x, y + 20, x - 15, y + 43),
        fill=BLANC,
        width=3
    )

    d.line(
        (x, y + 20, x + 15, y + 43),
        fill=BLANC,
        width=3
    )

    # Pompe manuelle
    pompe_x = 170
    pompe_y = 140

    # Corps de la pompe
    d.rectangle(
        (pompe_x - 8, pompe_y - 10,
         pompe_x + 8, pompe_y + 25),
        outline=GRIS,
        width=2
    )

    # Base
    d.line(
        (pompe_x - 18, pompe_y + 25,
         pompe_x + 18, pompe_y + 25),
        fill=GRIS,
        width=3
    )

    # Mouvement vertical du piston
    mouvement = int(12 * math.sin(phase * 2 * math.pi))

    piston_y = pompe_y - 22 + mouvement

    # Tige
    d.line(
        (pompe_x, pompe_y - 10,
         pompe_x, piston_y),
        fill=JAUNE,
        width=3
    )

    # Poignee
    d.line(
        (pompe_x - 18, piston_y,
         pompe_x + 18, piston_y),
        fill=JAUNE,
        width=3
    )

    # Bras du personnage vers la poignee
    d.line(
        (x, y - 8, x + 18, y),
        fill=BLANC,
        width=3
    )

    d.line(
        (x + 18, y,
         pompe_x - 18, piston_y),
        fill=BLANC,
        width=3
    )

    # Tuyau
    d.line(
        (pompe_x + 8, pompe_y + 15,
         pompe_x + 35, pompe_y + 15),
        fill=VERT,
        width=2
    )

def animation_chargement(
    duree=5,
    message="INITIALISATION..."
):
    """
    Animation reutilisable pour les attentes.

    duree : temps en secondes
    message : texte affiche
    """

    debut = time.monotonic()
    duree = max(0.1, duree)

    while True:
        ecoule = time.monotonic() - debut
        progression = min(ecoule / duree, 1.0)

        image = Image.new(
            "RGB",
            (LARGEUR, HAUTEUR),
            FOND
        )

        d = ImageDraw.Draw(image)

        # Bandeau superieur
        d.rectangle(
            (0, 0, LARGEUR, 35),
            fill=BLEU
        )

        texte_centre_animation(
            d,
            12,
            "BANC DE MANOMETRES",
            BLANC
        )

        # Message
        texte_centre_animation(
            d,
            48,
            message,
            JAUNE
        )

        # Animation du personnage
        phase = (ecoule * 1.5) % 1.0

        dessiner_personnage(d, phase)

        # Barre de progression
        x1 = 40
        x2 = LARGEUR - 40
        y1 = 190
        y2 = 204

        d.rectangle(
            (x1, y1, x2, y2),
            outline=GRIS,
            width=2
        )

        remplissage = int(
            (x2 - x1 - 4) * progression
        )

        d.rectangle(
            (x1 + 2, y1 + 2,
             x1 + 2 + remplissage, y2 - 2),
            fill=VERT
        )

        # Pourcentage
        texte_centre_animation(
            d,
            214,
            f"{int(progression * 100)} %",
            BLANC
        )

        # Envoyer vers le TFT
        ecran.display(image)

        if progression >= 1.0:
            break

        time.sleep(0.05)

import math
import RPi.GPIO as GPIO

# ==========================================
# CONFIGURATION V0.9
# ==========================================

LARGEUR = W
HAUTEUR = H

BOUTONS = {
    "HAUT": 6,
    "BAS": 16,
    "OK": 13,
    "RETOUR": 19,
    "DROITE": 5,
    "STOP": 26
}

MENUS = {
    "MENU PRINCIPAL": [
        "Accueil",
        "Mode travail",
        "Mode pedagogique",
        "Parametres"
    ],
    "MODE TRAVAIL": [
        "Instruments",
        "Pression des capteurs",
        "Reglage pression",
        "Mise sous pression",
        "Test etancheite",
        "Essai multipaliers",
        "Acquisition passive",
        "Historique"
    ],
    "MODE PEDAGOGIQUE": [
        "Valeurs ADC",
        "Tensions capteurs",
        "Regulation",
        "Etats sorties",
        "Cycles virtuels"
    ],
    "PARAMETRES": [
        "Zero Honeywell",
        "Zero MPX2050DP",
        "Configuration",
        "Informations"
    ]
}

menu_actuel = "MENU PRINCIPAL"
selection = 0
page_detail = None

# INTEGRATION_CALIBRATION_TFT_V1
calibrations_tft = {
    "Zero Honeywell": CalibrationHoneywell(),
    "Zero MPX2050DP": CalibrationMPX()
}

calibration_tft = calibrations_tft["Zero Honeywell"]


# ==========================================
# SAUVEGARDE PERMANENTE DE LA CONSIGNE
# ==========================================

FICHIER_CONFIG = (
    Path(__file__).resolve().parent
    / "configuration.json"
)


def charger_consigne():

    try:
        with open(FICHIER_CONFIG, "r") as f:
            configuration = json.load(f)

        valeur = configuration["consigne_mbar"]

        if type(valeur) not in (int, float):
            raise ValueError("Type de consigne incorrect")

        if not 0 <= valeur <= 300:
            raise ValueError("Consigne hors limites")

        print(
            f"Consigne restauree : {valeur} mbar",
            flush=True
        )

        return float(valeur)

    except (OSError, ValueError, KeyError, TypeError):
        print(
            "Configuration absente ou invalide : "
            "consigne par defaut 200 mbar",
            flush=True
        )

        return 200.0


def sauvegarder_consigne(valeur):

    configuration = {
        "consigne_mbar": valeur
    }

    temporaire = FICHIER_CONFIG.with_suffix(".tmp")

    try:
        with open(temporaire, "w") as f:
            json.dump(configuration, f, indent=4)
            f.flush()
            os.fsync(f.fileno())

        os.replace(temporaire, FICHIER_CONFIG)

        print(
            f"Consigne sauvegardee : {valeur} mbar",
            flush=True
        )

        return True

    except OSError as erreur:
        print(
            f"Erreur de sauvegarde : {erreur}",
            flush=True
        )

        return False


# Initialisation de la consigne
consigne = charger_consigne()
consigne_temp = consigne

F_MENU = police(15, True)
F_INFO = police(11)


def texte_centre_animation(d, y, texte, couleur=BLANC):
    texte_centre(d, y, texte, F_PETIT, couleur)


def dessiner_entete(d, titre):
    d.rectangle((0, 0, W, 30), fill=BLEU)

    texte_centre(d, 7, titre, F_NORMAL, BLANC)

    d.line(
        (0, 29, W, 29),
        fill=CYAN,
        width=1
    )


def dessiner_pied(d, texte):
    d.rectangle(
        (0, 216, W, H),
        fill=BLEU
    )

    texte_centre(
        d, 223, texte, F_PETIT, BLANC
    )


def afficher_menu():
    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)
    dessiner_entete(d, menu_actuel)
    options = MENUS[menu_actuel]
    debut = max(0, min(selection - 5, len(options) - 6))
    for i, option in enumerate(options[debut:debut+6], debut):
        rang = i - debut
        if len(options) >= 6:
            y, h, texte_y = 34+rang*30, 28, 4
        elif len(options) == 5:
            y, h, texte_y = 36+rang*35, 34, 7
        else:
            y, h, texte_y = 44+rang*41, 34, 7
        couleur = BLANC
        if i == selection:
            d.rounded_rectangle((12,y,W-12,y+h),radius=6,fill=PANNEAU,outline=CYAN,width=2)
            d.text((23,y+texte_y),">",font=F_MENU,fill=VERT)
            couleur=VERT
        d.text((45,y+texte_y),option,font=F_MENU,fill=couleur)
    dessiner_pied(d,"HAUT/BAS    OK    RETOUR    STOP")
    ecran.display(image)



def afficher_reglage_pression():

    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    dessiner_entete(d, "REGLAGE PRESSION")

    texte_centre(
        d, 43,
        "CONSIGNE DE PRESSION",
        F_INFO, GRIS
    )

    # Panneau principal
    panneau(d, 24, 67, 296, 177)

    # Fleche augmentation
    texte_centre(
        d, 73,
        "HAUT : +1 mbar",
        F_INFO, CYAN
    )

    # Grande valeur
    valeur = f"{consigne_temp:.0f}"

    texte_centre(
        d, 101,
        valeur + " mbar",
        police(27, True),
        JAUNE
    )

    # Fleche diminution
    texte_centre(
        d, 148,
        "BAS : -1 mbar",
        F_INFO, CYAN
    )

    texte_centre(
        d, 188,
        "PLAGE : 0 - 300 mbar",
        F_INFO, GRIS
    )

    dessiner_pied(
        d,
        "OK : VALIDER   RETOUR : ANNULER"
    )

    ecran.display(image)



# ==========================================
# ECRAN DE VERIFICATION - SIMULATION
# ==========================================


# ==========================================
# ACQUISITION SIMULEE DEPUIS LE TFT
# ==========================================

processus_essai = None
debut_essai = None
etat_essai = "PRET"
message_essai = ""
dernier_affichage_essai = -1

DUREE_ESSAI = 30

# ==========================================
# MEMORISATION DU MANOMETRE SELECTIONNE
# ==========================================

FICHIER_MANOMETRE = (
    Path(__file__).resolve().parent
    / "dernier_manometre.json"
)


def charger_numero_manometre():

    try:
        with open(FICHIER_MANOMETRE, "r") as f:
            donnees = json.load(f)

        numero = donnees["numero_manometre"]

        if type(numero) is not int:
            raise ValueError("Numero invalide")

        if not 1 <= numero <= 999:
            raise ValueError("Numero hors limites")

        return numero

    except (OSError, ValueError, KeyError, TypeError):
        return 1


def sauvegarder_numero_manometre(numero):

    temporaire = FICHIER_MANOMETRE.with_suffix(".tmp")

    try:
        with open(temporaire, "w") as f:

            json.dump(
                {"numero_manometre": numero},
                f,
                indent=4
            )

            f.flush()
            os.fsync(f.fileno())

        os.replace(temporaire, FICHIER_MANOMETRE)

    except OSError as erreur:

        print(
            "Erreur sauvegarde manometre :",
            erreur,
            flush=True
        )


# Reference selectionnee depuis les boutons TFT.
numero_manometre = charger_numero_manometre()

# Reference figee au lancement de l'essai.
reference_essai_tft = None


def reference_manometre_tft():
    return f"MANO-{numero_manometre:03d}"


def lancer_essai_tft():

    global reference_essai_tft
    global pression
    global processus_essai
    global debut_essai
    global etat_essai
    global message_essai
    global dernier_affichage_essai

    if (
        processus_essai is not None
        and processus_essai.poll() is None
    ):
        return

    # Interdire un lancement sans mesure reelle.

    mesures = lire_mesures_reelles()

    if (
        not lire_etat_uart()
        or mesures is None
        or not mesures["honeywell"]["valide"]
    ):
        etat_essai = "ERREUR"
        message_essai = "HONEYWELL INDISPONIBLE"
        pression = None
        return

    programme = (
        Path(__file__).resolve().parent
        / "gestion"
        / "acquisition_reelle.py"
    )

    if not programme.is_file():
        etat_essai = "ERREUR"
        message_essai = "PROGRAMME INTROUVABLE"
        return

    dossier_logs = (
        Path(__file__).resolve().parent
        / "logs"
    )

    dossier_logs.mkdir(
        parents=True,
        exist_ok=True
    )

    nom_log = (
        "acquisition_reelle_tft_"
        + time.strftime("%Y%m%d_%H%M%S")
        + ".log"
    )

    chemin_log = dossier_logs / nom_log

    reference = reference_manometre_tft()

    try:

        with open(
            chemin_log,
            "w",
            encoding="utf-8"
        ) as journal:

            processus = subprocess.Popen(
                [
                    sys.executable,
                    str(programme),
                    "--reference",
                    reference
                ],
                stdin=subprocess.DEVNULL,
                stdout=journal,
                stderr=subprocess.STDOUT,
                start_new_session=True
            )

        processus_essai = processus
        reference_essai_tft = reference

        debut_essai = time.monotonic()

        pression = (
            mesures["honeywell"]["pression_mbar"]
        )

        etat_essai = "EN_COURS"
        message_essai = "ACQUISITION REELLE"
        dernier_affichage_essai = -1

        print(
            "Acquisition reelle demarree, PID :",
            processus.pid,
            flush=True
        )

    except OSError as erreur:

        processus_essai = None
        debut_essai = None
        pression = None

        etat_essai = "ERREUR"
        message_essai = str(erreur)[:45]

        print(
            "Erreur lancement acquisition :",
            erreur,
            flush=True
        )

def interrompre_essai_tft():

    global etat_essai
    global message_essai

    if (
        processus_essai is None
        or processus_essai.poll() is not None
    ):
        return

    try:
        # SIGINT permet au programme d'acquisition
        # de traiter une interruption proprement.
        #
        # Cela concerne uniquement la simulation.

        import os

        if isinstance(processus_essai, AcquisitionExterne):
            suivi_global.demander_arret()
        else:
            os.killpg(processus_essai.pid, signal.SIGINT)

        etat_essai = "ARRET_DEMANDE"
        message_essai = "INTERRUPTION DEMANDEE"

    except (OSError, ProcessLookupError) as erreur:

        print(
            "Erreur interruption :",
            erreur,
            flush=True
        )



# ==========================================
# PRESSION INDICATIVE POUR LE TABLEAU DE BORD
# ==========================================

def calculer_pression_demo(ecoule):

    # Modele theorique de montee en pression.
    # Il ne s'agit pas d'une mesure des capteurs.

    if ecoule < 0:
        return 0.0

    return consigne * (
        1.0 - math.exp(-ecoule / 7.0)
    )


from communication import suivi_acquisition as suivi_global

class AcquisitionExterne:
    def __init__(self, identifiant):
        self.identifiant = identifiant

    def poll(self):
        etat = suivi_global.lire()
        return None if etat and etat["id"] == self.identifiant else 0


def verifier_essai_tft():
    global reference_essai_tft
    global dernier_affichage_essai

    global processus_essai
    global debut_essai
    global etat_essai
    global message_essai
    global dernier_affichage_essai
    global pression

    if processus_essai is None:
        externe = suivi_global.lire()
        if externe:
            processus_essai = AcquisitionExterne(externe["id"])
            debut_essai = externe["debut"]
            reference_essai_tft = externe["reference"]
            etat_essai = "EN_COURS"
            message_essai = "ACQUISITION WEB"
            dernier_affichage_essai = -1
        else:
            return

    code_retour = processus_essai.poll()

    if code_retour is not None:

        processus_essai = None
        debut_essai = None
        pression = None

        if (
            etat_essai == "ARRET_DEMANDE"
            and code_retour == 0
        ):
            # Acquisition terminee correctement.
            # Revenir a l'ecran de preparation.
            etat_essai = "PRET"
            message_essai = "ACQUISITION ENREGISTREE"

        elif code_retour == 0:
            etat_essai = "TERMINE"
            message_essai = "ACQUISITION ENREGISTREE"

        else:
            etat_essai = "ERREUR"
            message_essai = "ERREUR - VOIR JOURNAL"

        if page_detail == "Acquisition passive":
            afficher_verification()

        elif page_detail == "Accueil":
            dessiner_interface()

        return

    # Actualisation TFT chaque seconde.

    if debut_essai is not None:

        seconde = int(
            time.monotonic() - debut_essai
        )

        if seconde != dernier_affichage_essai:

            dernier_affichage_essai = seconde

            mesures = (
                lire_mesures_reelles()
                if lire_etat_uart()
                else None
            )

            if (
                mesures is not None
                and mesures["honeywell"]["valide"]
            ):
                pression = (
                    mesures["honeywell"]["pression_mbar"]
                )
            else:
                pression = None

            if page_detail == "Acquisition passive":
                afficher_verification()

            elif page_detail == "Accueil":
                dessiner_interface()

def dessiner_etat_essai():

    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    dessiner_entete(d, "MESURE DE PRESSION")

    actif = etat_essai in (
        "EN_COURS",
        "ARRET_DEMANDE"
    )

    if actif:

        titre = (
            "ACQUISITION REELLE"
            if etat_essai == "EN_COURS"
            else "ARRET EN COURS..."
        )

        texte_centre(
            d, 37,
            titre,
            F_INFO, CYAN
        )

        panneau(d, 12, 59, 308, 199)

        reference = (
            reference_essai_tft
            or reference_manometre_tft()
        )

        texte_centre(
            d, 69,
            reference,
            F_INFO, VERT
        )

        texte_centre(
            d, 92,
            f"CONSIGNE : {consigne:.0f} mbar",
            F_INFO, JAUNE
        )

        if pression is None:
            affichage_pression = "--- mbar"
            couleur_pression = ROUGE
        else:
            affichage_pression = (
                f"{pression:.2f} mbar"
            )
            couleur_pression = CYAN

        texte_centre(
            d, 117,
            affichage_pression,
            F_VALEUR,
            couleur_pression
        )

        ecoule = 0

        if debut_essai is not None:
            ecoule = int(
                time.monotonic() - debut_essai
            )

        minutes, secondes = divmod(ecoule, 60)

        texte_centre(
            d, 155,
            f"TEMPS : {minutes:02d}:{secondes:02d}",
            F_INFO, BLANC
        )

        texte_centre(
            d, 179,
            "ENREGISTREMENT - SORTIES INACTIVES",
            F_PETIT, JAUNE
        )

        dessiner_pied(
            d,
            "STOP : TERMINER   RETOUR : MENU"
        )

    else:

        couleur = (
            VERT
            if etat_essai in ("TERMINE", "INTERROMPU")
            else ROUGE
        )

        panneau(d, 12, 60, 308, 182)

        texte_centre(
            d, 81,
            etat_essai,
            F_MENU, couleur
        )

        texte_centre(
            d, 122,
            message_essai,
            F_INFO, BLANC
        )

        texte_centre(
            d, 157,
            "ACQUISITION REELLE",
            F_PETIT, CYAN
        )

        dessiner_pied(
            d,
            "OK : NOUVEL ESSAI  RETOUR : MENU"
        )

    ecran.display(image)

def afficher_verification():

    if etat_essai != "PRET":
        dessiner_etat_essai()
        return

    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    dessiner_entete(d, "MESURE DE PRESSION")

    texte_centre(
        d, 38,
        "PREPARATION DE L'ACQUISITION",
        F_INFO, CYAN
    )

    panneau(d, 12, 61, 308, 177)

    d.text(
        (26, 65),
        "MANOMETRE",
        font=F_INFO,
        fill=GRIS
    )

    d.text(
        (170, 65),
        reference_manometre_tft(),
        font=F_INFO,
        fill=VERT
    )

    d.text(
        (26, 88),
        "CONSIGNE",
        font=F_INFO,
        fill=GRIS
    )

    d.text(
        (170, 85),
        f"{consigne:.0f} mbar",
        font=police(18, True),
        fill=JAUNE
    )

    d.line(
        (26, 117, 294, 117),
        fill=BLEU,
        width=2
    )

    d.text(
        (26, 125),
        "DUREE",
        font=F_INFO,
        fill=GRIS
    )

    d.text(
        (174, 125),
        "JUSQU'A STOP",
        font=F_INFO,
        fill=BLANC
    )

    d.text(
        (26, 151),
        "ACQUISITION",
        font=F_INFO,
        fill=GRIS
    )

    d.text(
        (174, 151),
        "1 Hz",
        font=F_INFO,
        fill=VERT
    )

    texte_centre(
        d, 181,
        "HAUT/BAS : CHOISIR MANOMETRE",
        F_PETIT, CYAN
    )

    texte_centre(
        d, 195,
        "MESURES REELLES - POMPE INACTIVE",
        F_PETIT, JAUNE
    )

    dessiner_pied(
        d,
        "OK : DEMARRER   RETOUR : MENU"
    )

    ecran.display(image)


# ==========================================
# HISTORIQUE DES ACQUISITIONS REELLES
# ==========================================

selection_historique = 0

DOSSIER_HISTORIQUE = (
    Path(__file__).resolve().parent
    / "donnees"
)


def fichiers_historique():
    import re
    if not DOSSIER_HISTORIQUE.is_dir():
        return []
    fichiers = []
    for dossier, motif in (
        (DOSSIER_HISTORIQUE, "REEL_ACQUISITION_*.csv"),
        (DOSSIER_HISTORIQUE / "cycles_reels", "REEL_CYCLE_*.csv")
    ):
        if dossier.is_symlink():
            continue
        for f in dossier.glob(motif):
            if f.is_symlink() or not f.is_file():
                continue
            try:
                informations_fichier(f)
            except ValueError:
                continue
            fichiers.append(f)
    # Les deux familles sont triees chronologiquement, sans leur prefixe.
    def cle(f):
        return re.search(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}", f.name).group(), f.name
    return sorted(fichiers, key=cle, reverse=True)[:200]


def informations_fichier(chemin):
    import re
    from datetime import datetime
    nom = chemin.name
    if nom.startswith("REEL_CYCLE_"):
        motif = r"REEL_CYCLE_(\d{4}-\d{2}-\d{2})_(\d{2}-\d{2}-\d{2})_(MANO-(?:\d{3}|INCONNU))_[0-9A-F]{8}\.csv"
    else:
        motif = r"REEL_ACQUISITION_(\d{4}-\d{2}-\d{2})_(\d{2}-\d{2}-\d{2})_(MANO-\d{3})\.csv"
    m = re.fullmatch(motif, nom)
    if m is None:
        raise ValueError("Nom invalide")
    date, heure, reference = m.groups()
    horodatage = datetime.strptime(date+"_"+heure, "%Y-%m-%d_%H-%M-%S")
    return reference, horodatage.strftime("%d/%m/%Y"), horodatage.strftime("%H:%M:%S")

def type_historique(chemin):
    import csv
    if not chemin.name.startswith("REEL_CYCLE_"):
        return "ACQ"
    try:
        with chemin.open(encoding="utf-8", newline="") as f:
            ligne = next(csv.DictReader(f), {})
        return {"REGULATION":"REG", "ETANCHEITE":"ETA"}.get(ligne.get("mode_cycle"), "CYC")
    except (OSError, ValueError, csv.Error):
        return "CYC"


def statistiques_acquisition(chemin):

    from communication.lecture_acquisition import (
        resume_acquisition
    )

    r = resume_acquisition(chemin)
    moyenne = r["moyenne"]

    return {
        "nombre": r["nombre"],
        "valides": moyenne["valides"],
        "invalides": moyenne["invalides"],
        "duree": r["duree"],
        "minimum": moyenne["min"],
        "maximum": moyenne["max"],
        "moyenne": moyenne["moy"],
        "consigne": r["consigne"],
        "issue_cycle": r["issue_cycle"],
        "type_cycle": r["type_cycle"]
    }


def afficher_historique():

    global selection_historique

    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    dessiner_entete(d, "HISTORIQUE")

    fichiers = fichiers_historique()

    if not fichiers:

        texte_centre(
            d, 90,
            "AUCUNE ACQUISITION REELLE",
            F_INFO, JAUNE
        )

        dessiner_pied(
            d, "RETOUR : MENU"
        )

        ecran.display(image)
        return

    selection_historique = max(
        0,
        min(selection_historique, len(fichiers) - 1)
    )

    texte_centre(
        d, 35,
        f"{len(fichiers)} ACQUISITION(S)",
        F_INFO, CYAN
    )

    panneau(d, 9, 58, 311, 205)

    # Afficher cinq acquisitions par page.

    debut = (
        selection_historique // 5
    ) * 5

    visibles = fichiers[debut:debut + 5]

    for index_local, chemin in enumerate(visibles):

        index = debut + index_local

        y = 69 + index_local * 26

        try:
            reference, date, heure = (
                informations_fichier(chemin)
            )

            libelle = (
                f"{type_historique(chemin)} {reference}  "
                f"{date[:5]} {heure[:5]}"
            )

        except ValueError:
            libelle = "FICHIER INVALIDE"

        selectionne = (
            index == selection_historique
        )

        if selectionne:

            d.rounded_rectangle(
                (16, y - 3, 304, y + 20),
                radius=4,
                fill=BLEU
            )

        d.text(
            (23, y),
            ">" if selectionne else " ",
            font=F_INFO,
            fill=CYAN
        )

        d.text(
            (43, y),
            libelle,
            font=F_INFO,
            fill=VERT if selectionne else BLANC
        )

    dessiner_pied(
        d,
        "HAUT/BAS  OK : VOIR  RETOUR"
    )

    ecran.display(image)


def afficher_detail_historique():

    fichiers = fichiers_historique()

    if not fichiers:

        afficher_historique()
        return

    index = min(
        selection_historique,
        len(fichiers) - 1
    )

    chemin = fichiers[index]

    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    dessiner_entete(d, {"REG":"REGULATION", "ETA":"ETANCHEITE", "CYC":"CYCLE REEL"}.get(type_historique(chemin), "DETAIL ACQUISITION"))

    panneau(d, 9, 35, 311, 205)

    try:

        reference, date, heure = (
            informations_fichier(chemin)
        )

        stats = statistiques_acquisition(chemin)

        lignes = [
            ("MANOMETRE", reference),
            ("DATE", date),
            ("HEURE", heure[:5]),
            ("DUREE", f"{stats['duree']:.1f} s"),
            ("MESURES", str(stats["nombre"])),
            ("MOY. VALIDES", str(stats["valides"])),
            ("CONSIGNE",
             f"{stats['consigne']:.1f} mbar"
             if stats["consigne"] is not None else "---"),
        ]

        if stats["type_cycle"]:
            lignes.insert(3, ("STATUT", { "TERMINE":"TERMINE", "DEFAUT":"DEFAUT", "FIN_NON_CONFIRMEE":"FIN NON CONFIRMEE" }.get(stats["issue_cycle"], "---")))

        for i, (titre, valeur) in enumerate(lignes):

            y = 43 + i * (16 if stats["type_cycle"] else 19)

            d.text(
                (20, y),
                titre,
                font=F_PETIT,
                fill=GRIS
            )

            d.text(
                (135, y),
                valeur,
                font=F_INFO,
                fill=BLANC
            )

        def format_pression(valeur):

            if valeur is None:
                return "---"

            return f"{valeur:.2f}"

        texte_centre(
            d, 180,
            "MIN "
            + format_pression(stats["minimum"])
            + "  MAX "
            + format_pression(stats["maximum"])
            + " mbar",
            F_PETIT, CYAN
        )

        texte_centre(
            d, 194,
            "MOYENNE : "
            + format_pression(stats["moyenne"])
            + " mbar",
            F_PETIT, JAUNE
        )

    except (OSError, ValueError) as erreur:

        texte_centre(
            d, 95,
            "LECTURE IMPOSSIBLE",
            F_INFO, ROUGE
        )

        print(
            "Erreur historique :",
            erreur,
            flush=True
        )

    dessiner_pied(
        d, "RETOUR : HISTORIQUE"
    )

    ecran.display(image)


def afficher_calibration_tft():

    """
    Affichage de la calibration Honeywell.

    Cette fonction ne communique jamais
    directement avec le port UART.
    """

    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    titre = (
        "ZERO HONEYWELL"
        if calibration_tft.capteur == "honeywell"
        else "ZERO MPX2050DP"
    )

    dessiner_entete(d, titre)

    panneau(d, 9, 35, W - 9, 205)

    etat = calibration_tft.etat

    pression = calibration_tft.pression_actuelle()

    if pression is None:
        texte_pression = "REF. HONEYWELL : ---"
    else:
        texte_pression = (
            f"REF. HONEYWELL : {pression:.2f} mbar"
        )

    if etat == "CONFIRMATION":

        texte_centre(
            d, 62,
            "CAPTEUR A L'ATMOSPHERE ?",
            F_INFO,
            CYAN
        )

        texte_centre(
            d, 105,
            texte_pression,
            F_INFO,
            BLANC
        )

        texte_centre(
            d, 150,
            "OK : CONFIRMER",
            F_INFO,
            VERT
        )

        texte_centre(
            d, 175,
            "RETOUR : ANNULER",
            F_PETIT,
            GRIS
        )

        dessiner_pied(
            d,
            "ZERO UNIQUEMENT A L'AIR LIBRE"
        )

    elif etat == "EN_COURS":

        texte_centre(
            d, 72,
            "CALIBRATION EN COURS",
            F_INFO,
            JAUNE
        )

        texte_centre(
            d, 120,
            "ATTENTE DE L'ATMEGA...",
            F_INFO,
            BLANC
        )

        texte_centre(
            d, 155,
            "NE PAS MODIFIER LA PRESSION",
            F_PETIT,
            GRIS
        )

        dessiner_pied(
            d,
            "RETOUR : QUITTER L'AFFICHAGE"
        )

    elif etat == "SUCCES":

        texte_centre(
            d, 65,
            "ZERO ENREGISTRE",
            F_MENU,
            VERT
        )

        texte_centre(
            d, 113,
            calibration_tft.message[:32],
            F_INFO,
            BLANC
        )

        texte_centre(
            d, 157,
            texte_pression,
            F_INFO,
            CYAN
        )

        dessiner_pied(
            d,
            "RETOUR : PARAMETRES"
        )

    else:

        texte_centre(
            d, 65,
            "CALIBRATION IMPOSSIBLE",
            F_INFO,
            ROUGE
        )

        texte_centre(
            d, 120,
            calibration_tft.message[:36],
            F_PETIT,
            BLANC
        )

        dessiner_pied(
            d,
            "RETOUR : PARAMETRES"
        )

    ecran.display(image)


def afficher_mesures_capteurs(tensions=False):
    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    titre = "TENSIONS CAPTEURS" if tensions else "PRESSION DES CAPTEURS"
    dessiner_entete(d, titre)

    mesures = lire_mesures_reelles() if lire_etat_uart() else None

    if mesures is None:
        texte_centre(d, 90, "MESURES INDISPONIBLES", F_NORMAL, ROUGE)

    elif tensions:
        # Reference ADC nominale utilisee par le firmware
        reference_adc = 5.08

        for y, nom, cle in (
            (38, "Honeywell", "honeywell"),
            (122, "MPX2050DP", "mpx2050dp")
        ):
            capteur = mesures[cle]
            panneau(d, 8, y, W - 8, y + 78)
            d.text((18, y + 5), nom, font=F_NORMAL, fill=CYAN)

            tension = capteur["adc"] * reference_adc / 1023.0
            d.text(
                (18, y + 24),
                f"Tension estimee : {tension:.3f} V",
                font=F_NORMAL, fill=BLANC
            )

            if capteur["valide"]:
                texte = f'Pression : {capteur["pression_mbar"]:.2f} mbar'
                couleur = VERT
            else:
                texte = "Pression indisponible"
                couleur = ROUGE

            d.text((18, y + 48), texte, font=F_NORMAL, fill=couleur)

    else:
        lignes = [
            ("Honeywell", mesures["honeywell"]["pression_mbar"]
             if mesures["honeywell"]["valide"] else None),
            ("MPX2050DP", mesures["mpx2050dp"]["pression_mbar"]
             if mesures["mpx2050dp"]["valide"] else None),
            ("Moyenne", mesures["pression_moyenne_mbar"]
             if mesures["moyenne_valide"] else None),
            ("Ecart", mesures["ecart_capteurs_mbar"]
             if mesures["moyenne_valide"] else None)
        ]

        for i, (nom, valeur) in enumerate(lignes):
            y = 38 + i * 42
            panneau(d, 8, y, W - 8, y + 35)
            d.text((18, y + 9), nom, font=F_NORMAL, fill=BLANC)

            texte = f"{valeur:.2f} mbar" if valeur is not None else "INDISP."
            couleur = CYAN if valeur is not None else ROUGE
            bbox = d.textbbox((0, 0), texte, font=F_NORMAL)
            d.text(
                (W - 18 - (bbox[2] - bbox[0]), y + 9),
                texte, font=F_NORMAL, fill=couleur
            )

    dessiner_pied(d, "RETOUR : MENU")
    ecran.display(image)


def afficher_adc_capteurs():
    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    dessiner_entete(d, "VALEURS ADC")

    mesures = lire_mesures_reelles() if lire_etat_uart() else None

    if mesures is None:
        texte_centre(d, 90, "MESURES INDISPONIBLES", F_NORMAL, ROUGE)

    else:
        for y, nom, cle in (
            (38, "Honeywell", "honeywell"),
            (122, "MPX2050DP", "mpx2050dp")
        ):
            capteur = mesures[cle]
            adc = capteur["adc"]

            panneau(d, 8, y, W - 8, y + 78)

            d.text((18, y + 5), nom, font=F_NORMAL, fill=CYAN)

            d.text(
                (18, y + 21),
                f"ADC : {adc} / 1023",
                font=F_NORMAL, fill=BLANC
            )

            d.rounded_rectangle(
                (18, y + 40, W - 18, y + 49),
                radius=3, outline=GRIS
            )

            largeur = int((W - 40) * adc / 1023)
            if largeur > 0:
                d.rectangle(
                    (20, y + 42, 20 + largeur, y + 47),
                    fill=CYAN
                )

            if capteur["valide"]:
                texte = f'Pression : {capteur["pression_mbar"]:.2f} mbar'
                couleur = VERT
            else:
                texte = "Pression indisponible"
                couleur = ROUGE

            d.text(
                (18, y + 57), texte,
                font=F_NORMAL, fill=couleur
            )

    dessiner_pied(d, "RETOUR : MENU")
    ecran.display(image)


def afficher_diagnostic_pedagogique(sorties=False):
    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    dessiner_entete(d, "ETATS SORTIES" if sorties else "REGULATION")

    mesures = lire_mesures_reelles() if lire_etat_uart() else None
    moyenne = (
        mesures["pression_moyenne_mbar"]
        if mesures and mesures.get("moyenne_valide")
        else None
    )

    if sorties:
        lignes = [
            ("Pompe", "INACTIVE"),
            ("Electrovannes", "NON COMMANDEES"),
            ("Commande automatique", "INACTIVE"),
            ("Retour physique", "NON DISPONIBLE")
        ]
    else:
        lignes = [
            ("Consigne", f"{consigne:.1f} mbar"),
            ("Pression moyenne",
             f"{moyenne:.2f} mbar" if moyenne is not None else "---"),
            ("Erreur consigne - P",
             f"{consigne - moyenne:+.2f} mbar"
             if moyenne is not None else "---"),
            ("Regulation", "INACTIVE")
        ]

    for i, (nom, valeur) in enumerate(lignes):
        y = 38 + i * 42
        panneau(d, 8, y, W - 8, y + 35)
        d.text((16, y + 9), nom, font=F_NORMAL, fill=BLANC)
        boite = d.textbbox((0, 0), valeur, font=F_NORMAL)
        d.text(
            (W - 16 - (boite[2] - boite[0]), y + 9),
            valeur, font=F_NORMAL, fill=CYAN
        )

    dessiner_pied(d, "RETOUR : MENU")
    ecran.display(image)



# ==========================================
# CYCLES VIRTUELS TFT
# ==========================================

cycle_mode = "R"
cycle_numero = 1
cycle_consigne = 200
cycle_duree = 20
cycle_selection = 0

cycle_message = ""
cycle_commande = None
cycle_operation_vue = None


def preparer_cycle(mode="R"):

    global cycle_mode, cycle_numero
    global cycle_consigne, cycle_selection, cycle_message

    cycle_mode = mode
    cycle_numero = numero_manometre
    cycle_consigne = int(round(consigne))
    cycle_selection = 0
    cycle_message = ""


def envoyer_cycle(nom, *parametres, reference=None):

    global cycle_commande, cycle_message

    try:

        cycle_commande = sim.deposer(
            nom, *parametres, reference=reference
        )

        cycle_message = "COMMANDE EN COURS"

    except (ValueError, RuntimeError, OSError) as erreur:

        cycle_message = str(erreur)


def suivre_commande_cycle():

    global cycle_commande, cycle_message

    if cycle_commande is None:
        return

    r = sim.lire_json(sim.FICHIER_COMMANDE)

    if not r or r.get("id") != cycle_commande:
        return

    if r.get("etat") in ("SUCCES", "ERREUR"):

        cycle_message = r.get("message", r["etat"])
        cycle_commande = None


def afficher_cycle_virtuel():

    suivre_commande_cycle()

    etat = sim.lire_etat()

    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    dessiner_entete(d, "CYCLES VIRTUELS")

    if etat is None:

        texte_centre(
            d, 80, "SIMULATION INDISPONIBLE",
            F_MENU, ROUGE
        )

        dessiner_pied(d, "RETOUR : MENU")

        ecran.display(image)
        return

    phase = etat["etat"]

    if phase == "ATTENTE":

        options = [
            ("MODE", "REGULATION" if cycle_mode == "R" else "ETANCHEITE"),
            ("MANOMETRE", f"MANO-{cycle_numero:03d}"),
            ("CONSIGNE", f"{cycle_consigne} mbar"),
            ("DUREE", f"{cycle_duree} s"),
            ("DEMARRER", "")
        ]

        for i, (titre, valeur) in enumerate(options):

            y = 35 + i * 31

            couleur = VERT if i == cycle_selection else BLANC

            if i == cycle_selection:

                panneau(d, 9, y, 311, y + 28)

            d.text(
                (18, y + 7),
                titre,
                font=F_INFO,
                fill=couleur
            )

            d.text(
                (155, y + 7),
                valeur,
                font=F_INFO,
                fill=couleur
            )

        texte_centre(
            d, 195,
            cycle_message[:42] or "SIMULATION - SORTIES INACTIVES",
            F_PETIT, JAUNE
        )

        dessiner_pied(
            d, "HAUT/BAS : MODIFIER   OK : SUIVANT"
        )

    else:

        couleur = ROUGE if phase == "DEFAUT" else VERT

        texte_centre(
            d, 36, etat.get("mode") or "SIMULATION",
            F_INFO, CYAN
        )

        panneau(d, 9, 55, 311, 205)

        texte_centre(
            d, 61, phase,
            F_MENU, couleur
        )

        texte_centre(
            d, 83,
            etat.get("reference") or "REFERENCE NON RENSEIGNEE",
            F_INFO, BLANC
        )

        texte_centre(
            d, 100,
            f'{etat["pression_virtuelle_mbar"]:.2f} mbar',
            F_VALEUR, CYAN
        )

        texte_centre(
            d, 135,
            f'CONSIGNE : {etat["consigne_mbar"]:.0f} mbar',
            F_INFO, JAUNE
        )

        texte_centre(
            d, 153,
            f'TEMPS : {etat["temps_s"]} s',
            F_INFO, BLANC
        )

        perte = etat.get("perte_mbar")
        defaut = etat.get("defaut")
        duree = etat.get("duree_programmee_s")

        if defaut:
            info = "DEFAUT : " + defaut
        elif perte is not None:
            info = f"PERTE : {perte:.2f} mbar"
        elif duree is not None:
            info = f"DUREE PROGRAMMEE : {duree} s"
        else:
            info = ""

        texte_centre(
            d, 171, info,
            F_INFO, ROUGE if defaut else BLANC
        )

        texte_centre(
            d, 189, "SIMULATION - SORTIES INACTIVES",
            F_PETIT, JAUNE
        )

        dessiner_pied(
            d,
            "OK : RESET   RETOUR : MENU"
            if phase in sim.TERMINAUX
            else "STOP : ARRET   RETOUR : MENU"
        )

    ecran.display(image)


def bouton_cycle(nom):

    global cycle_mode, cycle_numero
    global cycle_consigne, cycle_duree, cycle_selection

    etat = sim.lire_etat()

    if etat is None:
        return

    phase = etat["etat"]

    if phase in sim.TERMINAUX:

        if nom == "OK":
            envoyer_cycle("SIM_RESET")

        return

    if phase != "ATTENTE" or cycle_commande is not None:
        return

    if nom in ("HAUT", "BAS"):

        delta = 1 if nom == "HAUT" else -1

        if cycle_selection == 0:
            cycle_mode = "E" if cycle_mode == "R" else "R"

        elif cycle_selection == 1:
            cycle_numero = max(1, min(999, cycle_numero + delta))

        elif cycle_selection == 2:
            cycle_consigne = max(0, min(300, cycle_consigne + delta))

        elif cycle_selection == 3:
            cycle_duree = max(1, min(3600, cycle_duree + delta))

        elif cycle_selection == 4:
            cycle_selection = 0

    elif nom == "DROITE":

        cycle_selection = (cycle_selection + 1) % 5

    elif nom == "OK":

        if cycle_selection < 4:

            cycle_selection += 1

        else:

            envoyer_cycle(
                "SIM_START" if cycle_mode == "R" else "SIM_ETANCHEITE_START",
                cycle_consigne * 100,
                cycle_duree,
                reference=f"MANO-{cycle_numero:03d}"
            )



# MODE_MANUEL_TFT_V1
from communication import gestionnaire_manuel as manuel
import atexit

MANUEL_SORTIES = (
    ("Pompe", "MAN_POMPE", 1),
    ("EV1", "MAN_EV1", 2),
    ("EV2", "MAN_EV2", 4),
    ("EV3", "MAN_EV3", 8),
)
manuel_selection = 0
manuel_confirmation = False
manuel_message = ""
manuel_identifiant = None
manuel_session_possible = False
manuel_sortie_attendue = False
manuel_stop_date = None


def manuel_demande():
    return manuel.lire_json(manuel.FICHIER_COMMANDE) or {}


def manuel_en_cours():
    return manuel_demande().get("etat") in ("EN_ATTENTE", "EN_COURS")


def manuel_risque():
    e = manuel.lire_etat()
    demande = manuel_demande()
    return (
        manuel_session_possible
        or bool(e and (e.get("autorise") or e.get("actif")))
        or (
            demande.get("commande") == "MAN_ARM"
            and demande.get("etat") in ("EN_ATTENTE", "EN_COURS")
        )
    )


def manuel_ouvrir():
    global manuel_selection, manuel_confirmation, manuel_message
    manuel_selection = 0
    manuel_confirmation = False
    manuel_message = ""


def manuel_envoyer(nom):
    global manuel_identifiant, manuel_message
    global manuel_session_possible, manuel_stop_date
    try:
        # Noter le risque avant le depot; ne pas le lever sur un ACK seul.
        if nom == "MAN_ARM":
            manuel_session_possible = True
            manuel_identifiant = manuel.autoriser_tft()
        elif nom == "MAN_RESET":
            manuel_identifiant = manuel.reinitialiser_tft()
        else:
            manuel_identifiant = manuel.deposer(nom, source="TFT")
        if nom == "MAN_STOP":
            manuel_stop_date = time.time()
            manuel_message = "ARRET DEMANDE"
        else:
            manuel_message = "COMMANDE EN COURS"
        return True
    except (OSError, RuntimeError, ValueError) as erreur:
        manuel_message = str(erreur)
        return False


def manuel_suivre():
    global manuel_identifiant, manuel_message, manuel_session_possible
    global manuel_stop_date, manuel_sortie_attendue, page_detail
    e = manuel.lire_etat()
    r = manuel_demande()
    attente = r.get("etat") in ("EN_ATTENTE", "EN_COURS")
    if manuel_identifiant is not None:
        if r.get("id") != manuel_identifiant:
            manuel_identifiant = None
            manuel_message = "SUIVI COMMANDE PARTAGE"
        elif not attente:
            manuel_identifiant = None
            if r.get("etat") == "SUCCES":
                manuel_message = "COMMANDE ACCEPTEE"
            else:
                manuel_message = str(r.get("message", "COMMANDE REFUSEE"))

    if e and (e.get("autorise") or e.get("actif")):
        manuel_session_possible = True
    verrouille = (
        e is not None and not attente
        and e.get("etat") in ("VERROUILLE", "DEFAUT")
        and e.get("applique") == 0
        and not e.get("autorise")
    )
    if verrouille:
        if manuel_stop_date is None or e["date_reception"] >= manuel_stop_date:
            manuel_session_possible = False
            if manuel_stop_date is not None:
                manuel_stop_date = None
                manuel_message = (
                    "SORTIES OFF - DEFAUT" if e["etat"] == "DEFAUT"
                    else "ARRET CONFIRME"
                )
                if manuel_sortie_attendue:
                    manuel_sortie_attendue = False
                    if page_detail == "Etats sorties":
                        page_detail = None
                        actualiser()


def manuel_texte(d, x, y, valeur, font, couleur, largeur):
    valeur = str(valeur)
    while valeur and d.textlength(valeur, font=font) > largeur:
        valeur = valeur[:-1]
    d.text((x, y), valeur, font=font, fill=couleur)


def afficher_sorties_manuelles():
    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)
    dessiner_entete(d, "SORTIES MANUELLES")

    e = manuel.lire_etat()
    etat = e.get("etat") if e else "INDISPONIBLE"
    masque = e.get("applique") if e else None
    autorise = bool(e and e.get("autorise"))

    if manuel_confirmation:
        texte_centre(d, 46, "AUTORISATION LOCALE", F_MENU, JAUNE)
        texte_centre(d, 80, "Essai electrique uniquement", F_NORMAL, BLANC)
        texte_centre(d, 101, "Circuit pneumatique hors pression", F_NORMAL, BLANC)
        texte_centre(d, 122, "Actionneurs debranches / isoles", F_NORMAL, BLANC)
        texte_centre(d, 152, "Verifier avant de confirmer", F_NORMAL, JAUNE)
        texte_centre(d, 183, "OK : autoriser   RETOUR : annuler", F_PETIT, CYAN)
        dessiner_pied(d, "STOP : VERROUILLER")
        ecran.display(image)
        return

    couleur = VERT if etat == "AUTORISE" else JAUNE if etat == "ACTIF" else ROUGE
    texte_centre(d, 35, etat, F_ETAT, couleur)
    if e and e.get("mesure_valide") and e.get("pression_mbar") is not None:
        seconde = f"P : {e['pression_mbar']:.2f} mbar"
    else:
        seconde = "Pression : ---"
    if etat == "ACTIF":
        seconde += f"  |  {e['reste_ms']/1000:.1f} s"
    texte_centre(d, 49, seconde, F_PETIT, GRIS)

    for i, (nom, commande, bit) in enumerate(MANUEL_SORTIES):
        y = 65 + i * 22
        panneau(d, 8, y, W - 8, y + 20,
                CYAN if manuel_selection == i else BLEU)
        d.text((15, y + 3), ("> " if manuel_selection == i else "  ") + nom,
               font=F_NORMAL, fill=VERT if manuel_selection == i else BLANC)
        valeur = "---" if masque is None else "ON" if masque & bit else "OFF"
        d.text((W - 55, y + 3), valeur, font=F_ETAT,
               fill=JAUNE if valeur == "ON" else GRIS if valeur == "---" else BLANC)

    y = 153
    panneau(d, 8, y, W - 8, y + 25,
            CYAN if manuel_selection == 4 else BLEU)
    action = (
        "Verrouiller" if autorise else
        "Reinitialiser defaut" if etat == "DEFAUT" else
        "Autoriser (TFT)"
    )
    d.text((15, y + 5), ("> " if manuel_selection == 4 else "  ") + action,
           font=F_NORMAL, fill=VERT if manuel_selection == 4 else BLANC)
    message = (
        "ARRET : ATTENTE CONFIRMATION"
        if manuel_stop_date is not None else
        str(e.get("defaut")) if e and e.get("defaut") else
        "COMMANDE EN COURS" if manuel_en_cours() else
        manuel_message
    )
    manuel_texte(d, 10, 184, message, F_PETIT, JAUNE, W - 20)
    texte_centre(d, 201, "Commande logique - pas de retour physique", F_PETIT, GRIS)
    dessiner_pied(d, "HAUT/BAS   OK   RETOUR   STOP")
    ecran.display(image)


def bouton_manuel(nom):
    global manuel_selection, manuel_confirmation, manuel_message
    global manuel_sortie_attendue, page_detail
    if nom == "STOP":
        manuel_confirmation = False
        manuel_sortie_attendue = False
        manuel_envoyer("MAN_STOP")
        return
    if nom == "RETOUR":
        if manuel_confirmation:
            manuel_confirmation = False
            return
        if manuel_risque() or manuel_stop_date is not None:
            manuel_sortie_attendue = manuel_envoyer("MAN_STOP")
        else:
            page_detail = None
        return
    if manuel_stop_date is not None:
        return
    if manuel_confirmation:
        manuel_confirmation = False
        if nom == "OK":
            e = manuel.lire_etat()
            if e and e.get("etat") == "VERROUILLE" and not manuel_en_cours():
                manuel_envoyer("MAN_ARM")
            else:
                manuel_message = "ETAT NON DISPONIBLE"
        return
    if nom in ("HAUT", "BAS"):
        manuel_selection = (manuel_selection + (-1 if nom == "HAUT" else 1)) % 5
        return
    if nom != "OK":
        return
    e = manuel.lire_etat()
    if not e:
        manuel_message = "ETAT NON DISPONIBLE"
        return
    if manuel_en_cours():
        manuel_message = "COMMANDE EN COURS"
        return
    if manuel_selection == 4:
        if e.get("autorise"):
            manuel_envoyer("MAN_STOP")
        elif e.get("etat") == "DEFAUT":
            manuel_envoyer("MAN_RESET")
        elif e.get("etat") == "VERROUILLE":
            manuel_confirmation = True
        return
    if not e.get("autorise"):
        manuel_message = "AUTORISATION TFT REQUISE"
        return
    _, commande, bit = MANUEL_SORTIES[manuel_selection]
    applique = e.get("applique")
    if applique == bit:
        manuel_envoyer("MAN_OFF")
    elif applique == 0:
        manuel_envoyer(commande)
    else:
        manuel_message = "UNE AUTRE SORTIE EST ACTIVE"


def manuel_fermeture():
    # Meilleur effort lors d'une fermeture normale, pas un arret materiel.
    try:
        if manuel_risque():
            manuel.deposer("MAN_STOP", source="TFT")
    except (OSError, RuntimeError, ValueError):
        pass


atexit.register(manuel_fermeture)


# REGULATION_PHYSIQUE_TFT_V1
from communication import gestionnaire_regulation as reg_phys
from communication.verrou_operations import VerrouOperation, OperationOccupee

PAGES_PHYS = ("Mise sous pression", "Test etancheite", "Essai multipaliers")
phys_numero = 1
phys_consigne = 0.0
phys_branche = 200
phys_selection = 0
phys_confirmation = None
phys_message = ""
phys_commande = None
phys_operation_vue = None
phys_risque_memo = False
phys_instruments_confirmation = None


# PREPARATION_REGULATION_WEB_TFT_V1
from communication import preparation_regulation as prep_reg_web
phys_web_vue = None


def phys_web_demande_page():
    d=prep_reg_web.lire_demande()
    if d and d.get("etat")=="ATTENTE_TFT":
        choix="Test etancheite" if d.get("mode")=="ETANCHEITE" else "Mise sous pression"
        if page_detail==choix:
            return d
    return None


def phys_web_annuler_local():
    try:
        prep_reg_web.annuler_si_attente(nonbloquant=True)
    except (ValueError,OSError,RuntimeError) as err:
        print("Annulation preparation web :",err,flush=True)


def phys_web_bouton(nom):
    global phys_confirmation, phys_web_vue, phys_message, phys_commande, phys_risque_memo
    if nom in ("STOP","RETOUR"):
        if phys_web_vue:
            try:
                prep_reg_web.annuler(phys_web_vue["id"],nonbloquant=True)
            except (ValueError,OSError,RuntimeError):
                pass
        phys_confirmation=None
        phys_web_vue=None
        phys_message="DEMANDE WEB ANNULEE"
    elif nom=="OK":
        try:
            if not phys_web_vue:
                raise ValueError("DEMANDE ABSENTE")
            phys_commande=prep_reg_web.confirmer_tft(phys_web_vue["id"])
            phys_risque_memo=True
            phys_message="COMMANDE EN COURS"
        except (ValueError,OSError,RuntimeError) as err:
            phys_message=str(err)
        phys_confirmation=None
        phys_web_vue=None

# MULTIPALIERS_TFT_V1
mp_mode="AUTO"
mp_paliers=[[0,10],[0,10]]
mp_index=0
mp_selection=0
mp_confirmation=None
mp_vue=None

def mp_ouvrir():
    global mp_index,mp_selection,mp_confirmation,mp_vue
    mp_index=mp_selection=0
    mp_confirmation=mp_vue=None

def mp_plan():
    return reg_phys.multi.programme([
        {"pression_mbar":p,"duree_s":t if mp_mode=="AUTO" else None}
        for p,t in mp_paliers],mp_mode,phys_branche)

def mp_bouton(nom):
    global mp_mode,mp_index,mp_selection,mp_confirmation,mp_vue
    global phys_branche,phys_confirmation,phys_commande,phys_message,phys_risque_memo,page_detail
    e=reg_phys.lire_etat()
    risque=phys_risque()
    try:
        if nom=="STOP":
            mp_confirmation=mp_vue=None
            if risque: phys_envoyer("REG_RUN_STOP")
            else:
                phys_confirmation=None
                phys_message="DEMARRAGE ANNULE"
            return
        if risque:
            mp_confirmation=None
            if nom=="OK" and mp_vue and phys_commande is None:
                op,n=mp_vue
                m=(e or {}).get("multipaliers") or {}
                if (e and e.get("actif") and e.get("operation")==op and m.get("palier")==n
                    and m.get("mode")=="MANUEL" and m.get("pret") and not m.get("transition")):
                    mp_vue=None
                    phys_commande=reg_phys.deposer("REG_RUN_NEXT",source="TFT",operation_attendue=op,palier_attendu=n)
                    phys_message="VALIDATION EN COURS"
            elif nom=="RETOUR": phys_message="STOP AVANT RETOUR"
            return
        if nom=="RETOUR":
            if mp_confirmation or phys_confirmation:
                mp_confirmation=phys_confirmation=None
            else: page_detail=None
            return
        if not e or phys_commande is not None:return
        if e["etat"] in ("TERMINE","DEFAUT"):
            if nom=="OK":
                if phys_confirmation=="RESET":phys_envoyer("REG_RUN_RESET")
                else:phys_confirmation="RESET"
            return
        if e["etat"]!="ATTENTE":return
        if mp_confirmation:
            if nom=="OK":
                plan,branche,revision=mp_confirmation
                mp_confirmation=None
                with VerrouOperation():pass
                phys_commande=reg_phys.deposer("REG_RUN_MULTI",branche=branche,reference=f"MANO-{phys_numero:03d}",source="TFT",revision_instruments=revision,plan=plan)
                phys_risque_memo=True
                phys_message="COMMANDE EN COURS"
            return
        if nom=="DROITE":mp_selection=(mp_selection+1)%(6 if mp_mode=="AUTO" else 5)
        elif nom in ("HAUT","BAS"):
            pas=1 if nom=="HAUT" else -1
            if mp_selection==0:phys_branche=300 if phys_branche==200 else 200
            elif mp_selection==1:mp_mode="MANUEL" if mp_mode=="AUTO" else "AUTO"
            elif mp_selection==2:
                n=max(1,min(20,len(mp_paliers)+pas))
                while len(mp_paliers)<n:mp_paliers.append([0,10])
                del mp_paliers[n:]
                mp_index=min(mp_index,n-1)
            elif mp_selection==3:mp_index=max(0,min(len(mp_paliers)-1,mp_index+pas))
            elif mp_selection==4:mp_paliers[mp_index][0]=max(0,min(phys_branche,mp_paliers[mp_index][0]+pas))
            elif mp_selection==5:mp_paliers[mp_index][1]=max(1,min(3600,mp_paliers[mp_index][1]+pas))
            phys_message=""
        elif nom=="OK":
            plan=mp_plan()
            v=reg_phys.assoc.resume()
            reg_phys.assoc.capturer(reg_phys.multi.maximum(plan),v.get("revision"))
            mp_confirmation=(plan,phys_branche,v["revision"])
    except (ValueError,RuntimeError,OSError,OperationOccupee) as exc:
        mp_confirmation=None
        phys_message=str(exc)

def mp_afficher(e,risque):
    global mp_vue,mp_confirmation
    mp_vue=None
    image=Image.new("RGB",(W,H),FOND)
    d=ImageDraw.Draw(image)
    dessiner_entete(d,"ESSAI MULTIPALIERS")
    if risque:mp_confirmation=None
    if not e:
        texte_centre(d,65,"ETAT INDISPONIBLE",F_MENU,ROUGE)
        texte_centre(d,110,"Sorties non confirmees",F_NORMAL,JAUNE)
        dessiner_pied(d,"STOP : ARRET   RETOUR")
    elif e["etat"]=="ATTENTE" and not risque:
        if mp_confirmation:
            plan,b,_=mp_confirmation
            texte_centre(d,42,"CONFIRMATION LOCALE",F_MENU,JAUNE)
            texte_centre(d,76,f'{plan["mode"]} | {len(plan["paliers"])} paliers',F_MENU,BLANC)
            texte_centre(d,106,f'Maximum : {reg_phys.multi.maximum(plan):g} mbar',F_NORMAL,BLANC)
            texte_centre(d,132,"SORTIES PHYSIQUES",F_MENU,ROUGE)
            texte_centre(d,158,"Essai a vide : actionneurs isoles",F_PETIT,JAUNE)
            dessiner_pied(d,"OK : DEMARRER    RETOUR : ANNULER")
        else:
            fields=[("Circuit",f"0 - {phys_branche} mbar"),("Mode",mp_mode),
                ("Nombre de paliers",str(len(mp_paliers))),("Palier a regler",f"{mp_index+1}/{len(mp_paliers)}"),
                ("Pression",f"{mp_paliers[mp_index][0]} mbar")]
            if mp_mode=="AUTO":fields.append(("Duree stable",f"{mp_paliers[mp_index][1]} s"))
            debut=max(0,mp_selection-3)
            for i,(label,val) in enumerate(fields[debut:debut+4],debut):
                y=34+(i-debut)*33
                panneau(d,8,y,W-8,y+30,CYAN if i==mp_selection else GRIS)
                d.text((14,y+7),label,font=F_PETIT,fill=BLANC)
                d.text((W-14-d.textlength(val,font=F_NORMAL),y+5),val,font=F_NORMAL,fill=VERT if i==mp_selection else JAUNE)
            v=reg_phys.assoc.resume()
            phys_texte(d,12,168,phys_resume_instruments(v),F_PETIT,CYAN,W-24)
            dessiner_pied(d,"DROITE : CHAMP  HAUT/BAS  OK")
    else:
        m=e.get("multipaliers") or {}
        if phys_confirmation=="RESET" and not risque:
            texte_centre(d,66,"REINITIALISER ?",F_MENU,JAUNE)
            texte_centre(d,109,"Circuit a l'atmosphere",F_NORMAL,BLANC)
            dessiner_pied(d,"OK : CONFIRMER   RETOUR")
        else:
            texte_centre(d,38,f'{m.get("mode") or "-"} | PALIER {m.get("palier") or "-"}/{m.get("nombre") or "-"}',F_MENU,BLANC)
            texte_centre(d,67,f'Cible : {e.get("consigne_mbar",0):g} mbar',F_NORMAL,JAUNE)
            texte_centre(d,89,phys_valeur(e.get("pression_mbar"))+" mbar",F_VALEUR,CYAN)
            texte_centre(d,123,e["etat"],F_ETAT,ROUGE if e.get("defaut") else VERT)
            detail=f'Valides : {m.get("valides",0)}'
            if m.get("mode")=="AUTO" and e.get("actif"):detail+=f' | Reste : {m.get("reste_s")} s'
            elif m.get("mode")=="MANUEL" and e.get("actif"):detail+=" | Stable" if m.get("pret") else " | Stabilisation"
            phys_texte(d,12,147,detail,F_NORMAL,BLANC,W-24)
            phys_texte(d,12,168,e.get("defaut") or m.get("issue") or "",F_PETIT,JAUNE,W-24)
            pending=phys_demande().get("etat") in ("EN_ATTENTE","EN_COURS")
            if risque and e.get("actif") and m.get("mode")=="MANUEL" and m.get("pret") and not m.get("transition") and not pending and phys_commande is None:
                mp_vue=(e["operation"],m["palier"])
                dessiner_pied(d,"OK : TERMINER   STOP" if m["palier"]==m["nombre"] else "OK : PALIER SUIVANT   STOP")
            elif risque:dessiner_pied(d,"STOP : ARRET / PURGE")
            else:dessiner_pied(d,"OK : RESET   RETOUR")
    phys_texte(d,12,188,phys_message,F_PETIT,GRIS,W-24)
    ecran.display(image)


def phys_demande():
    return reg_phys.lire_json(reg_phys.FICHIER_COMMANDE) or {}


def phys_risque():
    global phys_risque_memo
    e = reg_phys.lire_etat()
    d = phys_demande()
    brut = reg_phys.lire_json(reg_phys.FICHIER_ETAT) or {}
    pending = d.get("etat") in ("EN_ATTENTE", "EN_COURS")
    depart = d.get("commande") in reg_phys.DEPARTS
    date = d.get("date_creation", 0)
    if type(date) not in (int, float):
        date = 0
    if pending and depart:
        phys_risque_memo = True
    elif e and e.get("actif") is True:
        phys_risque_memo = True
    elif e and not e.get("actif") and e.get("etat") in reg_phys.REPOS and not pending:
        # Un etat ancien ne confirme pas l'arret d'un depart deja accepte.
        if not depart or e.get("date_reception", 0) >= date:
            if e.get("applique") == 0 and e.get("pwm") == 0:
                phys_risque_memo = False
    elif (not e and brut.get("actif") is False and brut.get("etat") in reg_phys.REPOS
          and brut.get("applique") == 0 and brut.get("pwm") == 0
          and not pending and (not depart or (brut.get("date_reception") or 0) >= date)):
        # Dernier repos connu : ne pas intercepter le STOP d'un autre mode
        # lorsque sa prise de verrou rend l'etat regulation momentanement vieux.
        phys_risque_memo = False
    elif brut.get("actif") is True or (depart and d.get("etat") == "SUCCES" and not e):
        phys_risque_memo = True
    return phys_risque_memo


def phys_ouvrir(choix):
    global phys_numero, phys_consigne, phys_branche, phys_selection
    global phys_confirmation, phys_message, phys_web_vue
    phys_numero = max(1, min(999, int(numero_manometre)))
    phys_consigne = max(0.0, min(300.0, float(consigne)))
    # Ne pas selectionner automatiquement la branche haute pression.
    phys_branche = 200
    phys_selection = 0
    phys_confirmation = None
    phys_web_vue = None
    phys_message = ""
    if choix=="Essai multipaliers":mp_ouvrir()


def phys_envoyer(nom):
    global phys_commande, phys_message, phys_risque_memo, phys_confirmation
    try:
        if nom in reg_phys.DEPARTS:
            if phys_risque():
                raise ValueError("OPERATION EN COURS")
            e = reg_phys.lire_etat()
            if not e or e.get("etat") != "ATTENTE":
                raise ValueError("REGULATION NON PRETE")
            if phys_consigne > phys_branche:
                raise ValueError("CONSIGNE > LIMITE CIRCUIT")
            # Le gestionnaire acquerra lui-meme le verrou a l'envoi.
            # Verification locale uniquement, ne pas maintenir le verrou.
            with VerrouOperation():
                pass
            prep_reg_web.annuler_si_attente()
            phys_commande = reg_phys.deposer(
                nom, phys_consigne, phys_branche,
                f"MANO-{phys_numero:03d}", source="TFT", revision_instruments=phys_instruments_confirmation)
            phys_risque_memo = True
        else:
            phys_commande = reg_phys.deposer(nom, source="TFT")
        phys_confirmation = None
        phys_message = "ARRET DEMANDE" if nom == "REG_RUN_STOP" else "COMMANDE EN COURS"
        return True
    except (OSError, ValueError, RuntimeError, OperationOccupee) as e:
        phys_confirmation = None
        phys_message = "BANC OCCUPE" if isinstance(e, OperationOccupee) else str(e)
        return False


def phys_suivre():
    global phys_commande, phys_message, phys_confirmation, phys_operation_vue
    global page_detail, menu_actuel, selection, phys_web_vue
    d = phys_demande()
    e = reg_phys.lire_etat()
    if phys_commande is not None:
        if d.get("id") != phys_commande:
            phys_commande = None
            phys_message = "COMMANDE PARTAGEE"
        elif d.get("etat") not in ("EN_ATTENTE", "EN_COURS"):
            phys_commande = None
            if d.get("etat") == "SUCCES":
                phys_message = ("ARRET ACCEPTE" if d.get("commande") == "REG_RUN_STOP"
                                else "COMMANDE ACCEPTEE")
                # Memoriser les valeurs de la demande acceptee, sans toucher
                # a la configuration en cas de refus.
                if d.get("commande") in reg_phys.DEPARTS:
                    try:
                        sauvegarder_numero_manometre(int(d["reference"][5:]))
                        sauvegarder_consigne(d["consigne_centi_mbar"] / 100)
                    except (OSError, TypeError, ValueError, KeyError):
                        phys_message = "CYCLE OK - MEMOIRE NON SAUVEE"
            else:
                phys_message = str(d.get("message", "COMMANDE REFUSEE"))
    risque = phys_risque()
    if risque:
        phys_web_annuler_local()
        phys_web_vue = None
    elif phys_confirmation == "WEB":
        d_web = phys_web_demande_page()
        if not d_web or not phys_web_vue or d_web.get("id") != phys_web_vue.get("id"):
            phys_confirmation = None
            phys_web_vue = None
            phys_message = "DEMANDE WEB EXPIREE / ANNULEE"
    if e and e.get("actif") and e.get("operation") != phys_operation_vue:
        phys_operation_vue = e["operation"]
        choix = "Essai multipaliers" if e.get("mode")=="MULTIPALIERS" else "Test etancheite" if e.get("mode") == "ETANCHEITE" else "Mise sous pression"
        if choix=="Essai multipaliers":mp_ouvrir()
        menu_actuel = "MODE TRAVAIL"
        selection = MENUS[menu_actuel].index(choix)
        page_detail = choix
        phys_confirmation = None
    # Si une confirmation etait affichee avant le depart ailleurs,
    # ne jamais conserver une confirmation obsolete.
    if risque:
        phys_confirmation = None


def phys_texte(d, x, y, texte, font, couleur, largeur):
    texte = str(texte)
    while texte and d.textlength(texte, font=font) > largeur:
        texte = texte[:-1]
    d.text((x, y), texte, font=font, fill=couleur)


def phys_temps(s):
    s = max(0, int(s or 0))
    return f"{s // 60:02d}:{s % 60:02d}"


def phys_valeur(v):
    return "---" if v is None else f"{v:.2f}"


def phys_resume_instruments(v):
    if v.get("etat")=="ASSOCIE":
        return f'{len(v["tests"])} TEST + REF'
    if v.get("etat")=="SANS_INSTRUMENT":
        return "SANS INSTR."
    return "A REVALIDER"


def afficher_regulation_physique():
    e = reg_phys.lire_etat()
    risque = phys_risque()
    if page_detail=="Essai multipaliers" or (e and e.get("mode")=="MULTIPALIERS" and risque):
        mp_afficher(e,risque)
        return
    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)
    titre = "TEST ETANCHEITE" if page_detail == "Test etancheite" else "MISE SOUS PRESSION"
    if e and e.get("etat") != "ATTENTE" and e.get("mode"):
        titre = "TEST ETANCHEITE" if e["mode"] == "ETANCHEITE" else "MISE SOUS PRESSION"
    dessiner_entete(d, titre)
    if phys_confirmation and not risque:
        texte_centre(d, 40, "CONFIRMATION LOCALE", F_MENU, JAUNE)
        if phys_confirmation == "RESET":
            texte_centre(d, 73, "Reinitialiser apres verification", F_NORMAL, BLANC)
            texte_centre(d, 98, "Circuit a l'atmosphere", F_NORMAL, BLANC)
            texte_centre(d, 126, "Defaut : " + str((e or {}).get("defaut") or "-"),
                         F_PETIT, JAUNE)
        elif phys_confirmation == "WEB" and phys_web_vue:
            texte_centre(d, 69, "DEMANDE WEB - SORTIES REELLES", F_NORMAL, ROUGE)
            texte_centre(d, 96, f"{phys_web_vue['reference']}  |  {phys_web_vue['consigne']:g} mbar", F_NORMAL, BLANC)
            texte_centre(d, 119, f"Circuit : 0 - {phys_web_vue['branche']} mbar", F_NORMAL, BLANC)
            texte_centre(d, 151, "Essai a vide : actionneurs isoles", F_NORMAL, JAUNE)
        else:
            texte_centre(d, 69, "SORTIES PHYSIQUES", F_MENU, ROUGE)
            v=reg_phys.assoc.resume()
            texte_centre(d, 96, f"{phys_resume_instruments(v)} | {phys_consigne:g} mbar", F_NORMAL, BLANC)
            texte_centre(d, 119, f"Circuit : 0 - {phys_branche} mbar", F_NORMAL, BLANC)
            texte_centre(d, 151, "Essai a vide : actionneurs isoles", F_NORMAL, JAUNE)
        texte_centre(d, 182, "OK : confirmer    RETOUR : annuler", F_PETIT, CYAN)
        dessiner_pied(d, "STOP : ANNULER / ARRETER")
    elif not e:
        texte_centre(d, 55, "REGULATION INDISPONIBLE", F_MENU, ROUGE)
        texte_centre(d, 91, "Etat des sorties non confirme", F_NORMAL, BLANC)
        texte_centre(d, 122, "STOP si une operation est en cours", F_PETIT, JAUNE)
        phys_texte(d, 12, 176, phys_message, F_PETIT, GRIS, W-24)
        dessiner_pied(d, "STOP : ARRET    RETOUR : MENU")
    elif e["etat"] == "ATTENTE" and not risque:
        v=reg_phys.assoc.resume()
        champs = [
            ("INSTRUMENTS", phys_resume_instruments(v)),
            ("CIRCUIT", f"0 - {phys_branche} mbar"),
            ("CONSIGNE", f"{phys_consigne:g} mbar"),
        ]
        for i, (label, valeur) in enumerate(champs):
            y = 35 + i * 36
            couleur = CYAN if phys_selection == i else GRIS
            panneau(d, 8, y, W-8, y+31, couleur)
            d.text((16,y+8), label, font=F_NORMAL, fill=BLANC)
            boite = d.textbbox((0,0), valeur, font=F_MENU)
            d.text((W-16-(boite[2]-boite[0]),y+5),valeur,font=F_MENU,
                   fill=VERT if phys_selection==i else JAUNE)
        mesure = phys_valeur(e.get("pression_mbar"))
        texte_centre(d, 149, f"PRESSION REELLE : {mesure} mbar", F_NORMAL, CYAN)
        if phys_consigne > phys_branche and not phys_web_demande_page():
            texte_centre(d, 172, "CONSIGNE > LIMITE CIRCUIT", F_ETAT, ROUGE)
        else:
            demande_web = phys_web_demande_page()
            message = ("DEMANDE WEB : OK pour voir" if demande_web else
                       phys_message or "OK : preparer le demarrage")
            phys_texte(d, 12, 171, message, F_PETIT, JAUNE if demande_web else GRIS, W-24)
        dessiner_pied(d, "DROITE : CHAMP   HAUT/BAS   OK   RETOUR")
    else:
        etat = e["etat"]
        couleur = ROUGE if etat == "DEFAUT" else JAUNE if etat == "PURGE" else VERT
        v=e.get("instruments") or {}
        d.text((10,36),phys_resume_instruments(v),font=F_PETIT,fill=BLANC)
        droite = f"{e.get('consigne_mbar',0):g} / {e.get('branche_mbar',0):g} mbar"
        b = d.textbbox((0,0),droite,font=F_PETIT)
        d.text((W-10-(b[2]-b[0]),37),droite,font=F_PETIT,fill=JAUNE)
        panneau(d, 8, 55, W-8, 119)
        texte_centre(d, 59, "PRESSION REELLE (mbar)", F_PETIT, GRIS)
        texte_centre(d, 75, phys_valeur(e.get("pression_mbar")), F_VALEUR, CYAN)
        texte_centre(d, 104, etat, F_ETAT, couleur)
        d.text((12,125), f"PWM : {e.get('pwm',0)} %",font=F_NORMAL,fill=BLANC)
        masque = e.get("applique",0)
        vannes = " ".join(f"EV{i+1}:{'ON' if masque & (2<<i) else 'OFF'}" for i in range(3))
        phys_texte(d,12,143,vannes,F_PETIT, CYAN,W-24)
        d.text((12,159), "TEMPS : "+phys_temps(e.get("temps_s")),font=F_PETIT,fill=GRIS)
        if e.get("mode")=="ETANCHEITE" and e.get("perte_mbar") is not None:
            d.text((150,159),f"PERTE : {e['perte_mbar']:+.2f}",font=F_PETIT,fill=JAUNE)
        if e.get("defaut"):
            phys_texte(d,12,178,"DEFAUT : "+str(e["defaut"]),F_NORMAL,ROUGE,W-24)
        else:
            phys_texte(d,12,178,phys_message,F_PETIT,GRIS,W-24)
        if risque:
            dessiner_pied(d,"STOP : ARRETER / DEPRESSURISER")
        elif etat in ("TERMINE","DEFAUT"):
            dessiner_pied(d,"OK : REINITIALISER   RETOUR : MENU")
        else:
            dessiner_pied(d,"ATTENTE CONFIRMATION")
    ecran.display(image)


def afficher_diagnostic_regulation_physique():
    image = Image.new("RGB",(W,H),FOND)
    d = ImageDraw.Draw(image)
    dessiner_entete(d,"REGULATION")
    e = reg_phys.lire_etat()
    if not e:
        lignes = [("Etat","INDISPONIBLE"),("Pression moyenne","---"),("PWM demande","---"),("Defaut","---")]
    else:
        p = e.get("pression_mbar")
        c = e.get("consigne_mbar") if e.get("operation") else consigne
        lignes = [("Etat",e["etat"]),("Pression moyenne",phys_valeur(p)+" mbar" if p is not None else "---"),
                  ("Erreur consigne - P",f"{c-p:+.2f} mbar" if p is not None else "---"),
                  ("PWM commande",f"{e['pwm']} %")]
    for i,(label,valeur) in enumerate(lignes):
        y=38+i*42
        panneau(d,8,y,W-8,y+35)
        d.text((16,y+9),label,font=F_NORMAL,fill=BLANC)
        b=d.textbbox((0,0),valeur,font=F_NORMAL)
        d.text((W-16-(b[2]-b[0]),y+9),valeur,font=F_NORMAL,fill=CYAN)
    dessiner_pied(d,"RETOUR : MENU")
    ecran.display(image)


def bouton_physique(nom):
    global phys_selection, phys_numero, phys_branche, phys_consigne, phys_instruments_confirmation
    global phys_confirmation, phys_message, page_detail, phys_web_vue
    e = reg_phys.lire_etat()
    risque = phys_risque()
    if page_detail=="Essai multipaliers" or (e and e.get("mode")=="MULTIPALIERS" and risque):
        mp_bouton(nom)
        return
    if phys_confirmation == "WEB" and not risque:
        phys_web_bouton(nom)
        return
    if nom == "STOP":
        if risque:
            phys_envoyer("REG_RUN_STOP")
        else:
            phys_confirmation = None
            phys_message = "DEMARRAGE ANNULE"
        return
    if risque:
        if nom == "RETOUR":
            phys_message = "STOP AVANT RETOUR"
        return
    if nom == "RETOUR":
        if phys_confirmation:
            phys_confirmation = None
        else:
            page_detail = None
        return
    if not e:
        return
    if phys_confirmation:
        if nom == "OK":
            if phys_confirmation == "RESET":
                if e["etat"] in ("TERMINE","DEFAUT"):
                    phys_envoyer("REG_RUN_RESET")
            elif e["etat"] == "ATTENTE":
                phys_envoyer("REG_RUN_LEAK" if page_detail=="Test etancheite" else "REG_RUN_START")
        return
    if e["etat"] in ("TERMINE","DEFAUT"):
        if nom == "OK":
            phys_confirmation = "RESET"
        return
    if e["etat"] != "ATTENTE" or phys_commande is not None:
        return
    if nom=="DROITE":
        phys_selection=(phys_selection+1)%3
    elif nom in ("HAUT","BAS"):
        pas = 1 if nom=="HAUT" else -1
        if phys_selection==0:
            phys_message="Choisir via Instruments"
        elif phys_selection==1:
            phys_branche=300 if phys_branche==200 else 200
        else:
            phys_consigne=max(0.0,min(300.0,phys_consigne+pas))
    elif nom=="OK":
        demande_web = phys_web_demande_page()
        if demande_web:
            phys_web_vue = dict(demande_web)
            phys_confirmation = "WEB"
            return
        if phys_consigne > phys_branche:
            phys_message="CONSIGNE > LIMITE CIRCUIT"
        else:
            try:
                v=reg_phys.assoc.capturer(phys_consigne)
                phys_instruments_confirmation=v["revision"]
                phys_confirmation="START"
            except ValueError as exc:
                phys_message=str(exc)


# SELECTION_INSTRUMENTS_TFT_V1
from communication import selection_instruments as sel_instr
si_vue = None
si_ref = None
si_tests = []
si_index = 0
si_message = ""

def si_ouvrir():
    global si_vue, si_ref, si_tests, si_index, si_message
    si_index=0;si_message=""
    try:
        si_vue=sel_instr.lire()
        actifs={f["id"] for f in si_vue["instruments"]}
        s=si_vue["selection"]
        si_ref=s["reference"] if s["reference"] in actifs else None
        si_tests=[t for t in s["tests"] if t in actifs]
        if not si_vue["valide"] and s["revision"]:
            si_message="Verifier puis enregistrer"
    except (OSError,ValueError,RuntimeError,sel_instr.registre.sqlite3.Error):
        si_vue=None;si_ref=None;si_tests=[];si_message="REGISTRE INDISPONIBLE"

def si_afficher():
    image=Image.new("RGB",(W,H),FOND)
    d=ImageDraw.Draw(image)
    dessiner_entete(d,"INSTRUMENTS")
    if si_vue is None:
        texte_centre(d,81,"REGISTRE INDISPONIBLE",F_NORMAL,ROUGE)
    else:
        lignes=si_vue["instruments"]
        texte_centre(d,35,(si_ref or "REF : --")+"  |  TESTS "+str(len(si_tests))+"/7",F_PETIT,CYAN)
        if not lignes:
            texte_centre(d,81,"AUCUN MANOMETRE",F_NORMAL,JAUNE)
            texte_centre(d,107,"Encoder depuis le site Web",F_PETIT,BLANC)
        debut=max(0,min(si_index-3,len(lignes)-4))
        for i,f in enumerate(lignes[debut:debut+4],debut):
            y=55+(i-debut)*30
            choisi=(f["id"]==si_ref or f["id"] in si_tests)
            couleur=CYAN if i==si_index else GRIS
            panneau(d,8,y,W-8,y+28,couleur)
            label=("+" if choisi else "-")+" "+f["id"]+" "+("REF" if f["type"]=="REFERENCE" else "TEST")
            d.text((14,y+3),label,font=F_PETIT,fill=VERT if choisi else BLANC)
            texte=f'{f["min_mbar"]:g} - {f["max_mbar"]:g} mbar'
            boite=d.textbbox((0,0),texte,font=F_PETIT)
            d.text((W-14-(boite[2]-boite[0]),y+3),texte,font=F_PETIT,fill=JAUNE)
        fiches={f["id"]:f for f in lignes if f["id"]==si_ref or f["id"] in si_tests}
        p=sel_instr.plage(fiches)
        info=("PLAGE : "+f'{p["min_mbar"]:g} - {p["max_mbar"]:g} mbar' if p else "PLAGE : ---")
        texte_centre(d,179,info,F_PETIT,CYAN)
    phys_texte(d,10,198,si_message,F_PETIT,JAUNE,W-20)
    dessiner_pied(d,"OK : CHOIX  DROITE : SAUVER  RETOUR")
    ecran.display(image)

def si_bouton(nom):
    global si_ref,si_tests,si_index,si_message,si_vue,page_detail
    if nom=="RETOUR":
        page_detail=None;return
    if si_vue is None: return
    lignes=si_vue["instruments"]
    if nom=="HAUT": si_index=max(0,si_index-1)
    elif nom=="BAS": si_index=max(0,min(len(lignes)-1,si_index+1))
    elif nom=="OK" and lignes:
        f=lignes[si_index];ident=f["id"]
        if f["type"]=="REFERENCE":
            si_ref=None if si_ref==ident else ident
        elif ident in si_tests: si_tests.remove(ident)
        elif len(si_tests)<7: si_tests.append(ident)
        else: si_message="MAXIMUM 7 MANOMETRES";return
        si_message="DROITE : ENREGISTRER"
    elif nom=="DROITE":
        try:
            si_vue=sel_instr.enregistrer(dict(revision=si_vue["selection"]["revision"],
                reference=si_ref,tests=list(si_tests),
                revisions={f["id"]:f["revision"] for f in lignes}))
            si_message="SELECTION ENREGISTREE"
        except (ValueError,sel_instr.Conflit,OSError,RuntimeError,sel_instr.registre.sqlite3.Error) as e:
            si_message=str(e)

def afficher_detail():
    global page_detail
    if page_detail == "Instruments":
        si_afficher()
        return

    if page_detail in PAGES_PHYS:
        afficher_regulation_physique()
        return

    if page_detail == "Cycles virtuels":

        afficher_cycle_virtuel()
        return

    if page_detail == "Pression des capteurs":
        afficher_mesures_capteurs()
        return

    if page_detail == "Etats sorties":
        afficher_sorties_manuelles()
        return

    if page_detail == "Regulation":
        afficher_diagnostic_regulation_physique()
        return

    if page_detail == "Valeurs ADC":
        afficher_adc_capteurs()
        return

    if page_detail == "Tensions capteurs":
        afficher_mesures_capteurs(tensions=True)
        return

    if page_detail in calibrations_tft:
        afficher_calibration_tft()
        return

    if page_detail == "Historique":
        afficher_historique()
        return

    if page_detail == "Detail historique":
        afficher_detail_historique()
        return

    if page_detail == "Accueil":
        dessiner_interface()
        return

    if page_detail == "Reglage pression":
        afficher_reglage_pression()
        return

    if page_detail == "Acquisition passive":
        afficher_verification()
        return

    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    dessiner_entete(d, page_detail.upper())

    if page_detail == "STOP":

        texte_centre(
            d, 83,
            "ARRET DEMANDE",
            F_MENU,
            ROUGE
        )

        texte_centre(
            d, 125,
            "SIMULATION UNIQUEMENT",
            F_INFO,
            JAUNE
        )

    else:

        texte_centre(
            d, 83,
            page_detail.upper(),
            F_MENU,
            CYAN
        )

        texte_centre(
            d, 125,
            "FONCTION EN DEVELOPPEMENT",
            F_INFO,
            GRIS
        )

    dessiner_pied(d, "RETOUR : MENU")

    ecran.display(image)


def actualiser():
    if page_detail is None:
        afficher_menu()
    else:
        afficher_detail()


def ouvrir_selection():
    global menu_actuel
    global selection
    global page_detail
    global consigne_temp

    choix = MENUS[menu_actuel][selection]
    if choix == "Instruments":
        si_ouvrir()
        page_detail = choix
        return
    if choix in PAGES_PHYS:
        phys_ouvrir(choix)
        page_detail = choix
        return
    if choix == "Etats sorties":
        manuel_ouvrir()
        page_detail = choix
        return

    if choix in ("Cycles virtuels", "Etancheite virtuelle"):

        preparer_cycle(
            "E" if choix == "Etancheite virtuelle" else "R"
        )

        page_detail = "Cycles virtuels"
        return

    if choix in calibrations_tft:
        global calibration_tft

        calibration_tft = calibrations_tft[choix]

        if calibration_tft.etat == "EN_COURS":
            calibration_tft.actualiser()
        else:
            calibration_tft.reinitialiser()

    sous_menus = {
        "Mode travail": "MODE TRAVAIL",
        "Mode pedagogique": "MODE PEDAGOGIQUE",
        "Parametres": "PARAMETRES"
    }

    if choix in sous_menus:
        menu_actuel = sous_menus[choix]
        selection = 0
    else:
        page_detail = choix

        if choix == "Reglage pression":
            consigne_temp = consigne


def retour():
    global menu_actuel
    global selection
    global page_detail

    if page_detail is not None:
        page_detail = None

    elif menu_actuel != "MENU PRINCIPAL":
        menu_actuel = "MENU PRINCIPAL"
        selection = 0


def traiter_bouton(nom):
    global selection_historique
    global numero_manometre
    global etat_essai
    global selection
    global page_detail
    global consigne
    global consigne_temp

    print("Bouton :", nom, flush=True)
    if nom == "STOP":
        phys_web_annuler_local()

    if nom == "STOP" and phys_risque():
        e_phys = reg_phys.lire_etat()
        if page_detail not in PAGES_PHYS:
            page_detail = ("Essai multipaliers" if e_phys and e_phys.get("mode")=="MULTIPALIERS"
                           else "Test etancheite" if e_phys and e_phys.get("mode") == "ETANCHEITE"
                           else "Mise sous pression")
        bouton_physique(nom)
        return
    if page_detail in PAGES_PHYS and nom != "STOP":
        bouton_physique(nom)
        return
    if page_detail == "Instruments" and nom != "STOP":
        si_bouton(nom)
        return

    if nom == "STOP" and manuel_risque():
        page_detail = "Etats sorties"
        bouton_manuel(nom)
        return
    if page_detail == "Etats sorties":
        if nom == "STOP":
            etat_sim_stop = sim.lire_etat()
            if etat_sim_stop and etat_sim_stop.get("actif"):
                envoyer_cycle("SIM_STOP")
                page_detail = "Cycles virtuels"
                return
            if processus_essai is not None and processus_essai.poll() is None:
                interrompre_essai_tft()
                page_detail = "Acquisition passive"
                return
        bouton_manuel(nom)
        return

    if nom == "STOP":

        etat_sim = sim.lire_etat()

        if etat_sim and etat_sim.get("actif"):

            envoyer_cycle("SIM_STOP")
            page_detail = "Cycles virtuels"

            return

    if page_detail == "Cycles virtuels" and nom == "DROITE":

        bouton_cycle(nom)
        return

    # Bouton DROITE : reserve pour une fonction future.
    if nom == "DROITE":
        print("Bouton DROITE detecte - aucune action", flush=True)
        return

    if nom == "STOP":

        # STOP est prioritaire depuis tous les menus.

        if (
            processus_essai is not None
            and processus_essai.poll() is None
        ):

            interrompre_essai_tft()

            # Revenir a l'ecran Verification
            # pour afficher l'interruption.

            global menu_actuel
            menu_actuel = "MODE TRAVAIL"
            page_detail = "Acquisition passive"

            return

        if page_detail in PAGES_PHYS:
            bouton_physique(nom)
            return

        # Aucun essai actif : ecran STOP habituel.
        page_detail = "STOP"
        return

    if nom == "RETOUR" and page_detail == "Detail historique":
        page_detail = "Historique"
        return

    if nom == "RETOUR":

        # La navigation ne coupe pas l'acquisition.
        # Le processus d'essai reste independant.

        retour()
        return

    # ======================================
    # CALIBRATION HONEYWELL
    # ======================================

    if page_detail in calibrations_tft:

        if nom == "OK":

            if calibration_tft.etat == "CONFIRMATION":

                essai_actif = (
                    processus_essai is not None
                    and processus_essai.poll() is None
                )

                if essai_actif:

                    calibration_tft.etat = "ERREUR"
                    calibration_tft.message = (
                        "ACQUISITION EN COURS"
                    )

                else:

                    calibration_tft.lancer()

        return

    # ======================================
    # NAVIGATION HISTORIQUE
    # ======================================

    if page_detail == "Historique":

        fichiers = fichiers_historique()

        if not fichiers:
            return

        if nom == "HAUT":

            selection_historique = max(
                0, selection_historique - 1
            )

        elif nom == "BAS":

            selection_historique = min(
                len(fichiers) - 1,
                selection_historique + 1
            )

        elif nom == "OK":

            page_detail = "Detail historique"

        return

    if page_detail == "Detail historique":
        return

    if page_detail == "Cycles virtuels":

        bouton_cycle(nom)
        return

    # Identification et lancement d'un essai
    if page_detail == "Acquisition passive":
        if phys_risque():
            print("Reglage bloque : regulation physique en cours", flush=True)
            return

        # Ne pas modifier la reference pendant
        # une acquisition ou son interruption.
        essai_actif = (
            processus_essai is not None
            and processus_essai.poll() is None
        )

        if essai_actif:
            return

        if nom == "HAUT":

            numero_manometre = min(
                999,
                numero_manometre + 1
            )

            etat_essai = "PRET"
            sauvegarder_numero_manometre(numero_manometre)

        elif nom == "BAS":

            numero_manometre = max(
                1,
                numero_manometre - 1
            )

            etat_essai = "PRET"
            sauvegarder_numero_manometre(numero_manometre)

        elif nom == "OK":

            lancer_essai_tft()

        return

    # Reglage de la consigne
    if page_detail == "Reglage pression":
        if phys_risque():
            print("Reglage bloque : regulation physique en cours", flush=True)
            return

        # Interdire la modification pendant un essai.

        if (
            processus_essai is not None
            and processus_essai.poll() is None
        ):
            print(
                "Reglage bloque : essai en cours",
                flush=True
            )
            return

        if nom == "HAUT":
            consigne_temp = min(
                300.0, consigne_temp + 1.0
            )

        elif nom == "BAS":
            consigne_temp = max(
                0.0, consigne_temp - 1.0
            )

        elif nom == "OK":
            consigne = consigne_temp

            sauvegarder_consigne(consigne)

            print(
                f"Consigne validee : {consigne:.0f} mbar",
                flush=True
            )
            page_detail = None

        return

    if page_detail is not None:
        return

    if nom == "HAUT":
        selection = (
            selection - 1
        ) % len(MENUS[menu_actuel])

    elif nom == "BAS":
        selection = (
            selection + 1
        ) % len(MENUS[menu_actuel])

    elif nom == "OK":
        ouvrir_selection()


# ==========================================
# PROGRAMME PRINCIPAL
# ==========================================

GPIO.setwarnings(False)
GPIO.setmode(GPIO.BCM)

for pin in BOUTONS.values():
    GPIO.setup(
        pin,
        GPIO.IN,
        pull_up_down=GPIO.PUD_DOWN
    )

print("BANC DE MANOMETRES - V1.0")
print("Initialisation de l'interface...")

try:
    animation_chargement(
        duree=6,
        message="INITIALISATION..."
    )

    afficher_menu()

    precedents = {
        nom: GPIO.input(pin)
        for nom, pin in BOUTONS.items()
    }

    derniers_appuis = {
        nom: 0.0
        for nom in BOUTONS
    }

    # Gestion des appuis prolonges
    debut_appui = {
        nom: None
        for nom in BOUTONS
    }

    prochain_repeat = {
        nom: 0.0
        for nom in BOUTONS
    }

    DELAI_REPETITION = 0.45
    INTERVALLE_REPETITION = 0.12

    dernier_rafraichissement_accueil = 0.0
    dernier_rafraichissement_manuel = 0.0
    dernier_rafraichissement_phys = 0.0

    dernier_sync_configuration = 0.0
    dernier_sync_simulation = 0.0

    while True:

        maintenant_sync = time.monotonic()

        if (
            page_detail != "Reglage pression"
            and maintenant_sync - dernier_sync_configuration >= 0.5
            and not (processus_essai is not None
                     and processus_essai.poll() is None)
        ):
            consigne = charger_consigne()
            consigne_temp = consigne
            numero_manometre = charger_numero_manometre()

            dernier_sync_configuration = maintenant_sync

        verifier_essai_tft()

        if maintenant_sync - dernier_sync_simulation >= 0.5:

            dernier_sync_simulation = maintenant_sync

            suivre_commande_cycle()

            etat_sim = sim.lire_etat()

            if etat_sim and etat_sim.get("actif"):

                operation_sim = etat_sim.get("operation")

                if operation_sim != cycle_operation_vue and not (
                    page_detail == "Etats sorties" and manuel_risque()
                ):

                    cycle_operation_vue = operation_sim
                    page_detail = "Cycles virtuels"

            if page_detail == "Cycles virtuels":

                afficher_cycle_virtuel()

        if maintenant_sync - dernier_rafraichissement_phys >= 0.5:
            dernier_rafraichissement_phys = maintenant_sync
            phys_suivre()
            if page_detail in PAGES_PHYS:
                afficher_regulation_physique()

        if page_detail in calibrations_tft:

            changement = calibration_tft.actualiser()

            if changement:
                afficher_calibration_tft()

        maintenant = time.monotonic()

        # Actualiser l'accueil environ
        # deux fois par seconde.
        #
        # Cela permet de suivre le fichier
        # partage et de detecter les donnees
        # devenues perimees.

        if (
            page_detail == "Accueil"
            and maintenant
            - dernier_rafraichissement_accueil >= 0.5
        ):

            dessiner_interface()

            dernier_rafraichissement_accueil = maintenant

        if (
            page_detail in ("Pression des capteurs", "Tensions capteurs", "Valeurs ADC")
            and maintenant - dernier_rafraichissement_accueil >= 0.5
        ):
            afficher_detail()
            dernier_rafraichissement_accueil = maintenant

        if (page_detail == "Etats sorties" or manuel_session_possible) and (
            maintenant - dernier_rafraichissement_manuel >= 0.5
        ):
            dernier_rafraichissement_manuel = maintenant
            manuel_suivre()
            if page_detail == "Etats sorties":
                afficher_sorties_manuelles()

        if (
            page_detail == "Regulation"
            and maintenant - dernier_rafraichissement_accueil >= 1.0
        ):
            afficher_detail()
            dernier_rafraichissement_accueil = maintenant

        for nom, pin in BOUTONS.items():

            etat = GPIO.input(pin)

            if etat != precedents[nom]:

                precedents[nom] = etat

                if etat == GPIO.HIGH:

                    if maintenant - derniers_appuis[nom] > 0.20:

                        derniers_appuis[nom] = maintenant

                        if (
                            page_detail != "Reglage pression"
                            and not (
                                processus_essai is not None
                                and processus_essai.poll() is None
                            )
                        ):
                            consigne = charger_consigne()
                            consigne_temp = consigne
                            numero_manometre = charger_numero_manometre()
                            dernier_sync_configuration = maintenant

                        # Premier appui
                        traiter_bouton(nom)
                        actualiser()

                        debut_appui[nom] = maintenant

                        prochain_repeat[nom] = (
                            maintenant + DELAI_REPETITION
                        )

                else:
                    # Bouton relache
                    debut_appui[nom] = None

        # Repetition uniquement pendant le
        # reglage de la consigne de pression
        if (
            page_detail == "Reglage pression"
            or (page_detail == "Essai multipaliers" and mp_confirmation is None
                and phys_confirmation is None and not phys_risque_memo and mp_selection in (2,3,4,5))
            or (page_detail in PAGES_PHYS and page_detail != "Essai multipaliers" and phys_confirmation is None
                and not phys_risque_memo and phys_selection in (0, 2))
            or (
                page_detail == "Cycles virtuels"
                and cycle_selection in (2, 3)
            )
        ):

            for nom in ("HAUT", "BAS"):

                pin = BOUTONS[nom]

                if (
                    debut_appui[nom] is not None
                    and GPIO.input(pin) == GPIO.HIGH
                    and maintenant >= prochain_repeat[nom]
                ):

                    traiter_bouton(nom)
                    actualiser()

                    prochain_repeat[nom] = (
                        maintenant + INTERVALLE_REPETITION
                    )

        time.sleep(0.01)

except KeyboardInterrupt:
    print("Arret de l'interface V1.0")

finally:
    GPIO.cleanup()
