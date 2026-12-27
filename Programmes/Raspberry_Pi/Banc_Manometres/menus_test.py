from luma.core.interface.serial import spi
from luma.lcd.device import ili9341
from PIL import Image, ImageDraw, ImageFont

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# TEST DES MENUS - VERSION 0.5
# ==========================================

serial = spi(
    port=0,
    device=0,
    gpio_DC=24,
    gpio_RST=25,
    bus_speed_hz=500000
)

ecran = ili9341(serial, rotate=2)

W, H = ecran.size

# Couleurs
FOND = "#101820"
BLEU = "#163A59"
VERT = "#00FF88"
BLANC = "#FFFFFF"
GRIS = "#AAB8C2"
JAUNE = "#FFD700"

# Navigation
menus = {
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

police = ImageFont.load_default()


def texte_centre(d, y, texte, couleur=BLANC):
    bbox = d.textbbox((0, 0), texte, font=police)
    largeur = bbox[2] - bbox[0]
    x = (W - largeur) // 2

    d.text((x, y), texte, font=police, fill=couleur)


def nouvel_ecran(titre):
    image = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(image)

    d.rectangle((0, 0, W, 35), fill=BLEU)
    texte_centre(d, 12, titre)

    return image, d


def afficher_menu():
    image, d = nouvel_ecran(menu_actuel)

    options = menus[menu_actuel]

    for i, option in enumerate(options):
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
            font=police,
            fill=couleur
        )

    d.rectangle((0, H - 27, W, H), fill=BLEU)
    texte_centre(d, H - 19, "H/B: NAVIGUER   O: OK   R: RETOUR")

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

    else:
        texte_centre(d, 85, page_detail.upper(), JAUNE)
        texte_centre(d, 120, "FONCTION EN DEVELOPPEMENT", GRIS)

    d.rectangle((0, H - 27, W, H), fill=BLEU)
    texte_centre(d, H - 19, "R : RETOUR")

    ecran.display(image)


def ouvrir_selection():
    global menu_actuel, selection, page_detail

    choix = menus[menu_actuel][selection]

    correspondance = {
        "Mode travail": "MODE TRAVAIL",
        "Mode pedagogique": "MODE PEDAGOGIQUE",
        "Parametres": "PARAMETRES"
    }

    if choix in correspondance:
        menu_actuel = correspondance[choix]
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


# ==========================================
# BOUCLE PRINCIPALE
# ==========================================

print("TEST DES MENUS - BANC MANOMETRES")
print("H = Haut | B = Bas | O = OK | R = Retour")
print("Q = Quitter")

try:
    while True:
        if page_detail is None:
            afficher_menu()
        else:
            afficher_detail()

        commande = input("Commande : ").strip().lower()

        if commande == "q":
            break

        if commande == "r":
            retour()
            continue

        if page_detail is not None:
            continue

        if commande == "h":
            selection = (selection - 1) % len(menus[menu_actuel])

        elif commande == "b":
            selection = (selection + 1) % len(menus[menu_actuel])

        elif commande == "o":
            ouvrir_selection()

except KeyboardInterrupt:
    pass

print("Test termine.")
