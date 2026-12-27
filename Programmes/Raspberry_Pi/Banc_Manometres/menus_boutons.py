from luma.core.interface.serial import spi
from luma.lcd.device import ili9341
from PIL import Image, ImageDraw, ImageFont
import RPi.GPIO as GPIO
import time

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# TEST NAVIGATION BOUTONS - VERSION 0.6
# ==========================================

# Configuration de l'ecran
serial = spi(
    port=0,
    device=0,
    gpio_DC=24,
    gpio_RST=25,
    bus_speed_hz=500000
)

ecran = ili9341(serial, rotate=2)
W, H = ecran.size

# Configuration des boutons
BOUTONS = {
    "HAUT": 5,
    "BAS": 6,
    "OK": 13,
    "RETOUR": 19,
    "STOP": 26
}

GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

for pin in BOUTONS.values():
    GPIO.setup(pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)

# Couleurs
FOND = "#101820"
BLEU = "#163A59"
VERT = "#00FF88"
BLANC = "#FFFFFF"
GRIS = "#AAB8C2"
JAUNE = "#FFD700"
ROUGE = "#FF5555"

police = ImageFont.load_default()

# Menus
MENUS = {
    "MENU PRINCIPAL": [
        "Accueil",
        "Mode travail",
        "Mode pedagogique",
        "Parametres"
    ],
    "MODE TRAVAIL": [
        "Reglage pression",
        "Verification",
        "Test etancheite",
        "Historique"
    ],
    "MODE PEDAGOGIQUE": [
        "Valeurs ADC",
        "Tensions capteurs",
        "Regulation",
        "Etats sorties"
    ],
    "PARAMETRES": [
        "Calibration",
        "Configuration",
        "Informations"
    ]
}

menu_actuel = "MENU PRINCIPAL"
selection = 0
page_detail = None


def texte_centre(d, y, texte, couleur=BLANC):
    bbox = d.textbbox((0, 0), texte, font=police)
    largeur = bbox[2] - bbox[0]

    d.text(
        ((W - largeur) // 2, y),
        texte,
        font=police,
        fill=couleur
    )


def nouvel_ecran(titre):
    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    d.rectangle((0, 0, W, 35), fill=BLEU)
    texte_centre(d, 12, titre)

    return image, d


def afficher_menu():
    image, d = nouvel_ecran(menu_actuel)

    for i, option in enumerate(MENUS[menu_actuel]):
        y = 48 + i * 36

        if i == selection:
            d.rounded_rectangle(
                (12, y - 5, W - 12, y + 25),
                radius=5,
                fill="#245477"
            )
            couleur = VERT
            prefixe = "> "
        else:
            couleur = BLANC
            prefixe = "  "

        d.text(
            (25, y + 4),
            prefixe + option,
            fill=couleur,
            font=police
        )

    d.rectangle((0, H - 27, W, H), fill=BLEU)
    texte_centre(d, H - 19, "HAUT/BAS   OK   RETOUR")

    ecran.display(image)


def afficher_detail():
    image, d = nouvel_ecran(page_detail.upper())

    if page_detail == "Accueil":

        d.text((20, 55), "PRESSION ACTUELLE", fill=GRIS)
        d.text((20, 80), "0.0 mbar", fill=VERT)

        d.text((180, 55), "CONSIGNE", fill=GRIS)
        d.text((180, 80), "200.0 mbar", fill=JAUNE)

        d.line((15, 120, W - 15, 120), fill=BLEU, width=2)

        d.text((20, 145), "POMPE : ARRET", fill=BLANC)
        d.text((20, 170), "SYSTEME : PRET", fill=VERT)

    elif page_detail == "STOP":

        texte_centre(d, 85, "ARRET DEMANDE", ROUGE)
        texte_centre(d, 120, "MODE SIMULATION", JAUNE)

    else:

        texte_centre(d, 85, page_detail.upper(), JAUNE)
        texte_centre(d, 120, "FONCTION EN DEVELOPPEMENT", GRIS)

    d.rectangle((0, H - 27, W, H), fill=BLEU)
    texte_centre(d, H - 19, "RETOUR : MENU")

    ecran.display(image)


def ouvrir_selection():
    global menu_actuel, selection, page_detail

    choix = MENUS[menu_actuel][selection]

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


def retour():
    global menu_actuel, selection, page_detail

    if page_detail is not None:
        page_detail = None

    elif menu_actuel != "MENU PRINCIPAL":
        menu_actuel = "MENU PRINCIPAL"
        selection = 0


def traiter_bouton(nom):
    global selection, page_detail

    print("Bouton :", nom, flush=True)

    if nom == "STOP":
        page_detail = "STOP"
        return

    if nom == "RETOUR":
        retour()
        return

    if page_detail is not None:
        return

    if nom == "HAUT":
        selection = (selection - 1) % len(MENUS[menu_actuel])

    elif nom == "BAS":
        selection = (selection + 1) % len(MENUS[menu_actuel])

    elif nom == "OK":
        ouvrir_selection()


# ==========================================
# PROGRAMME PRINCIPAL
# ==========================================

print("Navigation avec les boutons active !")
print("CTRL+C pour quitter.")

try:
    afficher_menu()

    # Detection avec anti-rebond logiciel
    precedents = {
        nom: GPIO.input(pin)
        for nom, pin in BOUTONS.items()
    }

    while True:
        for nom, pin in BOUTONS.items():

            etat = GPIO.input(pin)

            if etat != precedents[nom]:

                time.sleep(0.03)
                etat = GPIO.input(pin)

                if etat != precedents[nom]:

                    precedents[nom] = etat

                    if etat == GPIO.LOW:
                        traiter_bouton(nom)

                        if page_detail is None:
                            afficher_menu()
                        else:
                            afficher_detail()

        time.sleep(0.01)

except KeyboardInterrupt:
    print("Arret du test.")

finally:
    GPIO.cleanup()
