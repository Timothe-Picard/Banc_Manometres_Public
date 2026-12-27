
import csv
import math
from io import BytesIO
from statistics import mean
from pathlib import Path

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor

from communication.lecture_acquisition import (
    lire_acquisition,
    statistiques
)

W, H = A4

FONCE = HexColor("#10283C")
CYAN = HexColor("#00D9F5")
VERT = HexColor("#32E69C")
JAUNE = HexColor("#FFCE45")
GRIS = HexColor("#526477")
BLANC = HexColor("#FFFFFF")
ROUGE = HexColor("#C62828")

SERIES = [
    ("Honeywell", "h", VERT),
    ("MPX2050DP", "m", CYAN),
    ("Moyenne", "p", JAUNE)
]





def fmt(valeur, decimales=2):
    if valeur is None:
        return "---"

    return f"{valeur:.{decimales}f}"








def texte(pdf, x, y, contenu, taille=10,
          couleur=FONCE, gras=False):

    pdf.setFillColor(couleur)

    pdf.setFont(
        "Helvetica-Bold" if gras else "Helvetica",
        taille
    )

    pdf.drawString(x, y, str(contenu))


def entete(pdf, sous_titre):

    pdf.setFillColor(FONCE)

    pdf.rect(
        0, H - 105, W, 105,
        fill=1, stroke=0
    )

    texte(
        pdf, 40, H - 42,
        "BANC DE VÉRIFICATION DES MANOMÈTRES",
        16, BLANC, True
    )

    texte(
        pdf, 40, H - 70,
        sous_titre,
        12, CYAN
    )


def pied(pdf, page):

    pdf.setStrokeColor(HexColor("#D7E1E9"))
    pdf.line(40, 55, W - 40, 55)

    texte(
        pdf, 40, 38,
        "Rapport généré automatiquement par le banc.",
        8, GRIS
    )

    texte(pdf, W - 95, 38, f"Page {page}/2", 8, GRIS)


def graphique(pdf, points):

    x0, y0 = 78, 290
    largeur, hauteur = W - 125, 320

    temps = [
        p["t"] for p in points
        if p["t"] is not None
    ]

    valeurs = [
        p[cle]
        for p in points
        for cle in ("h", "m", "p")
        if p[cle] is not None
        and p["t"] is not None
    ]

    pdf.setFillColor(FONCE)
    pdf.rect(x0, y0, largeur, hauteur, fill=1, stroke=0)

    if not temps or not valeurs:

        texte(
            pdf, x0 + 20, y0 + 150,
            "Aucune mesure exploitable",
            12, BLANC
        )

        return

    tmax = max(1.0, max(temps))

    mini = min(valeurs)
    maxi = max(valeurs)

    marge = max(0.05, (maxi - mini) * 0.1)

    mini -= marge
    maxi += marge

    def px(t):
        return x0 + t / tmax * largeur

    def py(p):
        return y0 + (p - mini) / (maxi - mini) * hauteur

    pdf.setLineWidth(0.5)
    pdf.setStrokeColor(HexColor("#345064"))

    for i in range(6):

        v = mini + (maxi - mini) * i / 5
        yy = py(v)

        pdf.line(x0, yy, x0 + largeur, yy)
        texte(pdf, 35, yy - 3, fmt(v), 8, GRIS)

    for i in range(7):

        t = tmax * i / 6
        xx = px(t)

        pdf.line(xx, y0, xx, y0 + hauteur)

        pdf.setFillColor(GRIS)
        pdf.setFont("Helvetica", 8)
        pdf.drawCentredString(xx, y0 - 16, fmt(t, 1))

    for nom, cle, couleur in SERIES:

        pdf.setStrokeColor(couleur)
        pdf.setFillColor(couleur)
        pdf.setLineWidth(1.5)

        precedent = None

        for p in points:

            t = p["t"]
            v = p[cle]

            if t is None or v is None:
                precedent = None
                continue

            xx, yy = px(t), py(v)

            # Ne pas relier artificiellement
            # deux mesures separees par une lacune.
            if precedent is not None:

                pt, pxx, pyy = precedent

                if 0 < t - pt <= 1.5:
                    pdf.line(pxx, pyy, xx, yy)

            pdf.circle(xx, yy, 1, fill=1, stroke=0)

            precedent = (t, xx, yy)

    texte(pdf, 35, y0 + hauteur + 12, "mbar", 9, GRIS)

    texte(pdf, W / 2 - 25, y0 - 35, "Temps (s)", 10, GRIS)

    for x, serie in zip((75, 235, 405), SERIES):

        nom, cle, couleur = serie

        pdf.setStrokeColor(couleur)
        pdf.setLineWidth(3)
        pdf.line(x, 650, x + 24, 650)

        texte(pdf, x + 30, 646, nom, 10, FONCE, True)


def generer_pdf_reel(chemin, identifiant):

    chemin = Path(chemin)

    points, date, consigne = lire_acquisition(chemin)

    duree = max(
        (p["t"] for p in points if p["t"] is not None),
        default=0.0
    )

    reference = chemin.stem.rsplit("_", 1)[-1]

    tampon = BytesIO()

    pdf = canvas.Canvas(
        tampon,
        pagesize=A4,
        pageCompression=1
    )

    pdf.setTitle("Rapport réel " + identifiant)

    # ======================================
    # PAGE 1 : RESULTATS
    # ======================================

    entete(pdf, "RAPPORT TECHNIQUE - ACQUISITION RÉELLE")

    texte(pdf, 40, 710, "1. Identification", 14, FONCE, True)

    informations = [
        ("Identifiant", identifiant),
        ("Manomètre", reference),
        ("Date", date or "Non renseignée"),
        ("Consigne", fmt(consigne) + " mbar"
         if consigne is not None else "Non enregistrée"),
        ("Temps enregistré", fmt(duree) + " s"),
        ("Fréquence nominale", "1 Hz"),
        ("Nombre de points", str(len(points)))
    ]

    y = 686

    for nom, valeur in informations:

        texte(pdf, 45, y, nom + " :", 10, GRIS)
        texte(pdf, 170, y, valeur, 10)

        y -= 22

    texte(pdf, 40, 510, "2. Statistiques (mbar)", 14, FONCE, True)

    titres = [
        (45, "Mesure"),
        (165, "Min."),
        (235, "Max."),
        (300, "Moy."),
        (380, "Valides"),
        (460, "Invalides")
    ]

    for x, titre in titres:
        texte(pdf, x, 480, titre, 9, GRIS, True)

    y = 454

    for nom, cle, couleur in SERIES:

        st = statistiques(points, cle)

        pdf.setStrokeColor(couleur)
        pdf.setLineWidth(3)
        pdf.line(45, y + 3, 59, y + 3)

        texte(pdf, 65, y, nom, 9, FONCE, True)

        for x, val in (
            (165, fmt(st["min"])),
            (235, fmt(st["max"])),
            (300, fmt(st["moy"])),
            (380, st["valides"]),
            (460, st["invalides"])
        ):
            texte(pdf, x, y, val, 9)

        y -= 28

    ecart = statistiques(points, "e")

    texte(
        pdf, 45, 350,
        "Écart moyen entre capteurs : "
        + fmt(ecart["moy"], 3) + " mbar",
        10
    )

    texte(
        pdf, 45, 330,
        "Écart maximal entre capteurs : "
        + fmt(ecart["max"], 3) + " mbar",
        10
    )

    texte(pdf, 40, 295, "3. Étalonnage et conclusion", 14, FONCE, True)

    for y, nom, cle, flag in (
        (270, "Honeywell", "h", "he"),
        (250, "MPX2050DP", "m", "me")
    ):

        valides = [p for p in points if p[cle] is not None]

        statut = (
            "Aucune mesure valide" if not valides
            else "Étalonnage déclaré" if all(p[flag] for p in valides)
            else "Non étalonné"
        )

        texte(pdf, 45, y, nom + " : " + statut, 10)

    texte(pdf, 45, 215, "Conformité : NON ÉVALUÉE", 12, ROUGE, True)

    texte(
        pdf, 45, 195,
        "La précision métrologique n'est pas validée par cet essai.",
        10
    )

    texte(pdf, 45, 175, "Pompe et électrovannes non commandées.", 10)

    texte(pdf, 45, 135, "Fichier source :", 9, GRIS)
    texte(pdf, 45, 118, chemin.name, 8)

    pied(pdf, 1)
    pdf.showPage()

    # ======================================
    # PAGE 2 : GRAPHIQUES
    # ======================================

    entete(pdf, "ANNEXE GRAPHIQUE - ACQUISITION RÉELLE")

    texte(
        pdf, 40, 705,
        "Évolution de la pression",
        14, FONCE, True
    )

    graphique(pdf, points)

    texte(pdf, 40, 205, "Informations", 13, FONCE, True)

    texte(
        pdf, 45, 180,
        f"Moyennes valides : {statistiques(points, 'p')['valides']}"
        f" / {len(points)}",
        10
    )

    texte(
        pdf, 45, 160,
        "Les interruptions de courbe signalent des données manquantes.",
        9
    )

    texte(
        pdf, 45, 140,
        "Les mesures ne constituent pas un certificat d'étalonnage.",
        9, ROUGE
    )

    pied(pdf, 2)

    pdf.showPage()
    pdf.save()

    return tampon.getvalue()
