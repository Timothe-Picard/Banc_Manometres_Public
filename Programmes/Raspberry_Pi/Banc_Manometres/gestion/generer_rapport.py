import csv
import json
import math
import os
import sys
import tempfile

from datetime import datetime
from pathlib import Path
from statistics import mean

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# GENERATEUR DE RAPPORTS PDF - V1.0
# ==========================================

RACINE = Path.home() / "Banc_Manometres"

DOSSIER_ESSAIS = RACINE / "essais"
DOSSIER_DONNEES = RACINE / "donnees"
DOSSIER_RAPPORTS = RACINE / "rapports"

DOSSIER_RAPPORTS.mkdir(
    parents=True,
    exist_ok=True
)

# Couleurs du rapport
BLEU_FONCE = HexColor("#10283C")
CYAN = HexColor("#00A9C7")
GRIS = HexColor("#526477")
BLEU = HexColor("#008BD2")
VERT = HexColor("#00A878")
JAUNE = HexColor("#E0A000")
ROUGE = HexColor("#C62828")

LARGEUR, HAUTEUR = A4


# ==========================================
# RECHERCHE DE L'ESSAI
# ==========================================

def trouver_essai(reference):

    fichiers = sorted(
        DOSSIER_ESSAIS.glob("ESSAI-*.json"),
        reverse=True
    )

    for fichier in fichiers:

        try:
            essai = json.loads(
                fichier.read_text(encoding="utf-8")
            )

            if (
                essai.get("identifiant") == reference
                or essai.get("reference_manometre") == reference
                and not reference.startswith("ESSAI-")
            ):
                return essai

        except (OSError, ValueError, TypeError):
            continue

    raise RuntimeError(
        f"Aucun essai trouve pour {reference}"
    )


# ==========================================
# LECTURE DES MESURES CSV
# ==========================================

def lire_mesures(essai):

    nom = essai.get("acquisition_csv")

    if not isinstance(nom, str):
        raise RuntimeError("Nom du CSV manquant")

    # Interdire la lecture hors du dossier donnees
    if (
        Path(nom).name != nom
        or not nom.startswith("SIMULATION_ACQUISITION_")
        or not nom.endswith(".csv")
    ):
        raise RuntimeError("Nom CSV invalide")

    fichier = DOSSIER_DONNEES / nom

    if not fichier.is_file():
        raise RuntimeError("Fichier CSV introuvable")

    mesures = []

    with open(
        fichier,
        "r",
        encoding="utf-8",
        newline=""
    ) as f:

        lecteur = csv.DictReader(f)

        for ligne in lecteur:

            mesure = {
                "temps": float(ligne["temps_s"]),
                "p1": float(ligne["capteur_1_mbar"]),
                "p2": float(ligne["capteur_2_mbar"]),
                "moyenne": float(ligne["moyenne_mbar"])
            }

            if not all(
                math.isfinite(v)
                for v in mesure.values()
            ):
                raise RuntimeError(
                    "Une mesure CSV est invalide"
                )

            mesures.append(mesure)

    if not mesures:
        raise RuntimeError("Aucune mesure disponible")

    return mesures, nom


# ==========================================
# CALCUL DES STATISTIQUES
# ==========================================

def calculer_statistiques(mesures):

    p1 = [m["p1"] for m in mesures]
    p2 = [m["p2"] for m in mesures]
    moyennes = [m["moyenne"] for m in mesures]

    ecarts = [
        abs(m["p1"] - m["p2"])
        for m in mesures
    ]

    return {
        "p1_min": min(p1),
        "p1_max": max(p1),
        "p1_moy": mean(p1),

        "p2_min": min(p2),
        "p2_max": max(p2),
        "p2_moy": mean(p2),

        "pm_min": min(moyennes),
        "pm_max": max(moyennes),
        "pm_moy": mean(moyennes),

        "ecart_max": max(ecarts),
        "ecart_moy": mean(ecarts)
    }


# ==========================================
# FONCTIONS GRAPHIQUES PDF
# ==========================================

def texte(pdf, x, y, contenu, taille=10,
          couleur=BLEU_FONCE, police="Helvetica"):

    pdf.setFillColor(couleur)
    pdf.setFont(police, taille)
    pdf.drawString(x, y, str(contenu))


def ligne_statistique(pdf, y, nom, minimum,
                      maximum, moyenne, couleur):

    pdf.setStrokeColor(HexColor("#D7E1E9"))
    pdf.line(45, y - 10, LARGEUR - 45, y - 10)

    texte(pdf, 52, y, nom, 9, couleur, "Helvetica-Bold")

    pdf.setFillColor(BLEU_FONCE)
    pdf.setFont("Helvetica", 9)

    pdf.drawRightString(
        320, y, f"{minimum:.2f}"
    )

    pdf.drawRightString(
        415, y, f"{maximum:.2f}"
    )

    pdf.drawRightString(
        530, y, f"{moyenne:.2f}"
    )


# ==========================================
# GRAPHIQUE DE PRESSION
# ==========================================

def tracer_graphique(pdf, mesures):

    x0 = 70
    y0 = 182

    largeur = 460
    hauteur = 195

    temps = [m["temps"] for m in mesures]

    t_min = min(temps)
    t_max = max(temps)

    if t_max <= t_min:
        t_max = t_min + 1

    p_max = max(
        max(m["p1"], m["p2"], m["moyenne"])
        for m in mesures
    )

    # Graduation superieure arrondie
    limite_p = max(
        10,
        math.ceil(p_max / 50) * 50
    )

    def position_x(t):
        return (
            x0
            + (t - t_min)
            / (t_max - t_min)
            * largeur
        )

    def position_y(p):
        return y0 + p / limite_p * hauteur

    # Fond du graphique
    pdf.setFillColor(HexColor("#F6FAFD"))
    pdf.rect(
        x0,
        y0,
        largeur,
        hauteur,
        fill=1,
        stroke=0
    )

    # Grille horizontale
    pdf.setStrokeColor(HexColor("#D8E3EB"))
    pdf.setLineWidth(0.5)

    for i in range(6):

        pression = limite_p * i / 5
        yy = position_y(pression)

        pdf.line(x0, yy, x0 + largeur, yy)

        pdf.setFillColor(GRIS)
        pdf.setFont("Helvetica", 8)

        pdf.drawRightString(
            x0 - 8,
            yy - 3,
            f"{pression:.0f}"
        )

    # Grille verticale
    for i in range(7):

        t = t_min + (t_max - t_min) * i / 6
        xx = position_x(t)

        pdf.line(xx, y0, xx, y0 + hauteur)

        pdf.drawCentredString(
            xx,
            y0 - 15,
            f"{t:.1f}"
        )

    # Axes
    pdf.setStrokeColor(BLEU_FONCE)
    pdf.setLineWidth(1)

    pdf.line(x0, y0, x0 + largeur, y0)
    pdf.line(x0, y0, x0, y0 + hauteur)

    # Tracer les trois series
    series = [
        ("p1", BLEU),
        ("p2", VERT),
        ("moyenne", JAUNE)
    ]

    for champ, couleur in series:

        pdf.setStrokeColor(couleur)
        pdf.setLineWidth(1.5)

        chemin = pdf.beginPath()

        for i, mesure in enumerate(mesures):

            xx = position_x(mesure["temps"])
            yy = position_y(mesure[champ])

            if i == 0:
                chemin.moveTo(xx, yy)
            else:
                chemin.lineTo(xx, yy)

        pdf.drawPath(chemin, stroke=1)

    # Legende
    legendes = [
        (85, BLEU, "Capteur 1 - MPX2050DP"),
        (260, VERT, "Capteur 2 - Honeywell"),
        (440, JAUNE, "Moyenne")
    ]

    for x, couleur, nom in legendes:

        pdf.setStrokeColor(couleur)
        pdf.setLineWidth(3)

        pdf.line(x, 399, x + 17, 399)

        texte(
            pdf,
            x + 23,
            395,
            nom,
            8,
            BLEU_FONCE
        )

    pdf.setFillColor(GRIS)
    pdf.setFont("Helvetica", 9)

    pdf.drawCentredString(
        LARGEUR / 2,
        148,
        "Temps (s)"
    )

    pdf.saveState()
    pdf.translate(28, 270)
    pdf.rotate(90)
    pdf.drawCentredString(
        0,
        0,
        "Pression (mbar)"
    )
    pdf.restoreState()


# ==========================================
# GENERATION DU RAPPORT PDF
# ==========================================

def generer_rapport(reference):

    essai = trouver_essai(reference)

    statut = essai.get("statut", "")

    if not str(statut).startswith("SIMULATION"):
        raise RuntimeError(
            "Ce generateur accepte uniquement "
            "les essais de simulation."
        )

    mesures, nom_csv = lire_mesures(essai)

    stats = calculer_statistiques(mesures)

    identifiant = essai["identifiant"]

    if (
        not isinstance(identifiant, str)
        or not identifiant.startswith("ESSAI-")
        or not all(
            c.isalnum() or c == "-"
            for c in identifiant
        )
    ):
        raise RuntimeError("Identifiant invalide")

    nom_pdf = f"RAPPORT_{identifiant}.pdf"

    destination = DOSSIER_RAPPORTS / nom_pdf

    # Generation temporaire pour eviter
    # de laisser un PDF incomplet.

    fd, nom_temporaire = tempfile.mkstemp(
        prefix="rapport_",
        suffix=".pdf",
        dir=DOSSIER_RAPPORTS
    )

    os.close(fd)

    try:

        pdf = canvas.Canvas(
            nom_temporaire,
            pagesize=A4
        )

        pdf.setTitle(
            f"Rapport de simulation {identifiant}"
        )

        pdf.setAuthor(
            "Banc de verification des manometres"
        )

        # ==================================
        # EN-TETE
        # ==================================

        pdf.setFillColor(BLEU_FONCE)
        pdf.rect(
            0,
            HAUTEUR - 105,
            LARGEUR,
            105,
            fill=1,
            stroke=0
        )

        texte(
            pdf,
            45,
            HAUTEUR - 45,
            "BANC DE VERIFICATION DES MANOMETRES",
            16,
            HexColor("#FFFFFF"),
            "Helvetica-Bold"
        )

        texte(
            pdf,
            45,
            HAUTEUR - 68,
            "RAPPORT TECHNIQUE - ACQUISITION SIMULEE",
            11,
            HexColor("#8BE4F2")
        )

        # ==================================
        # AVERTISSEMENT
        # ==================================

        y = HAUTEUR - 132

        texte(
            pdf,
            45,
            y,
            "SIMULATION - DOCUMENT DE DEMONSTRATION",
            11,
            ROUGE,
            "Helvetica-Bold"
        )

        texte(
            pdf,
            45,
            y - 17,
            "Aucune verification metrologique realisee.",
            9,
            ROUGE
        )

        # ==================================
        # IDENTIFICATION
        # ==================================

        y -= 53

        texte(
            pdf,
            45,
            y,
            "1. IDENTIFICATION DE L'ESSAI",
            12,
            CYAN,
            "Helvetica-Bold"
        )

        informations = [
            ("Numero d'essai", identifiant),
            ("Manometre", essai.get("reference_manometre", "---")),
            ("Operateur", essai.get("operateur", "---")),
            ("Date", essai.get("date_creation", "---")),
            ("Type", essai.get("type_essai", "---"))
        ]

        y -= 22

        for nom, valeur in informations:

            texte(
                pdf, 52, y,
                f"{nom} :",
                9, GRIS
            )

            texte(
                pdf, 165, y,
                str(valeur)[:70],
                9, BLEU_FONCE
            )

            y -= 17

        # ==================================
        # PARAMETRES
        # ==================================

        y -= 10

        texte(
            pdf,
            45,
            y,
            "2. PARAMETRES D'ACQUISITION",
            12,
            CYAN,
            "Helvetica-Bold"
        )

        y -= 21

        consigne = essai.get("consigne_mbar")
        duree = essai.get("duree_s")
        frequence = essai.get("frequence_hz")

        def afficher_nombre(valeur, unite):
            if isinstance(valeur, (int, float)):
                return f"{valeur:g} {unite}"
            return "Non renseigne"

        texte(
            pdf, 52, y,
            "Consigne : "
            + afficher_nombre(consigne, "mbar"),
            9
        )

        texte(
            pdf, 245, y,
            "Duree prevue : "
            + afficher_nombre(duree, "s"),
            9
        )

        y -= 17

        texte(
            pdf, 52, y,
            f"Mesures : {len(mesures)} points",
            9
        )

        texte(
            pdf, 245, y,
            "Frequence prevue : "
            + afficher_nombre(frequence, "Hz"),
            9
        )

        # ==================================
        # RESULTATS
        # ==================================

        y -= 35

        texte(
            pdf,
            45,
            y,
            "3. RESULTATS STATISTIQUES",
            12,
            CYAN,
            "Helvetica-Bold"
        )

        y -= 25

        texte(pdf, 270, y, "MIN", 9, GRIS)
        texte(pdf, 370, y, "MAX", 9, GRIS)
        texte(pdf, 475, y, "MOYENNE", 9, GRIS)

        y -= 24

        ligne_statistique(
            pdf, y,
            "Capteur 1",
            stats["p1_min"],
            stats["p1_max"],
            stats["p1_moy"],
            BLEU
        )

        y -= 22

        ligne_statistique(
            pdf, y,
            "Capteur 2",
            stats["p2_min"],
            stats["p2_max"],
            stats["p2_moy"],
            VERT
        )

        y -= 22

        ligne_statistique(
            pdf, y,
            "Moyenne",
            stats["pm_min"],
            stats["pm_max"],
            stats["pm_moy"],
            JAUNE
        )

        y -= 32

        texte(
            pdf,
            52,
            y,
            f"Ecart maximal entre capteurs : "
            f"{stats['ecart_max']:.3f} mbar",
            10,
            BLEU_FONCE,
            "Helvetica-Bold"
        )


        # ==================================
        # PAGE 1 - CONCLUSION
        # ==================================

        pdf.setStrokeColor(HexColor("#C8D6E0"))
        pdf.line(45, 295, LARGEUR - 45, 295)

        texte(
            pdf, 45, 273,
            "4. TRACABILITE ET CONCLUSION",
            12, CYAN, "Helvetica-Bold"
        )

        texte(
            pdf, 45, 250,
            "Fichier CSV associe :",
            9, GRIS
        )

        texte(
            pdf, 45, 234,
            nom_csv[:100],
            7, BLEU_FONCE
        )

        texte(
            pdf, 45, 205,
            "RESULTAT : NON EVALUE",
            11, ROUGE, "Helvetica-Bold"
        )

        texte(
            pdf, 45, 187,
            "Acquisition simulee - aucune verification metrologique realisee.",
            9, ROUGE
        )

        pdf.setStrokeColor(HexColor("#D7E1E9"))
        pdf.line(45, 65, LARGEUR - 45, 65)

        texte(
            pdf, 45, 48,
            "Rapport genere automatiquement par le Raspberry Pi.",
            8, GRIS
        )

        pdf.setFont("Helvetica", 8)
        pdf.setFillColor(GRIS)
        pdf.drawRightString(
            LARGEUR - 45, 48, "Page 1 / 2"
        )

        # Fin de la premiere page
        pdf.showPage()

        # ==================================
        # PAGE 2 - EN-TETE
        # ==================================

        pdf.setFillColor(BLEU_FONCE)
        pdf.rect(
            0, HAUTEUR - 105,
            LARGEUR, 105,
            fill=1, stroke=0
        )

        texte(
            pdf, 45, HAUTEUR - 45,
            "BANC DE VERIFICATION DES MANOMETRES",
            16, HexColor("#FFFFFF"), "Helvetica-Bold"
        )

        texte(
            pdf, 45, HAUTEUR - 68,
            "ANNEXE GRAPHIQUE - ACQUISITION SIMULEE",
            11, HexColor("#8BE4F2")
        )

        texte(
            pdf, 45, 705,
            "EVOLUTION DE LA PRESSION",
            13, CYAN, "Helvetica-Bold"
        )

        # ==================================
        # PAGE 2 - GRAPHIQUE
        # ==================================

        # La fonction existante est conservee.
        # On deplace tout son dessin vers
        # le haut de la seconde page.

        pdf.saveState()
        pdf.translate(0, 250)
        tracer_graphique(pdf, mesures)
        pdf.restoreState()

        # ==================================
        # PAGE 2 - INFORMATIONS
        # ==================================

        pdf.setStrokeColor(HexColor("#C8D6E0"))
        pdf.line(45, 310, LARGEUR - 45, 310)

        texte(
            pdf, 45, 287,
            "INFORMATIONS SUR L'ACQUISITION",
            12, CYAN, "Helvetica-Bold"
        )

        texte(
            pdf, 52, 261,
            f"Nombre de points : {len(mesures)}",
            10
        )

        texte(
            pdf, 52, 240,
            f"Duree enregistree : {mesures[-1]['temps']:.2f} s",
            10
        )

        texte(
            pdf, 52, 219,
            f"Ecart maximal entre capteurs : {stats['ecart_max']:.3f} mbar",
            10
        )

        texte(
            pdf, 45, 167,
            "SIMULATION - DOCUMENT DE DEMONSTRATION",
            11, ROUGE, "Helvetica-Bold"
        )

        texte(
            pdf, 45, 147,
            "Ces courbes ne proviennent pas de capteurs physiques.",
            9, ROUGE
        )

        # Pied de page
        pdf.setStrokeColor(HexColor("#D7E1E9"))
        pdf.line(45, 65, LARGEUR - 45, 65)

        texte(
            pdf, 45, 48,
            "Banc de verification des manometres",
            8, GRIS
        )

        pdf.setFont("Helvetica", 8)
        pdf.setFillColor(GRIS)
        pdf.drawRightString(
            LARGEUR - 45, 48, "Page 2 / 2"
        )

        pdf.showPage()
        pdf.save()

        os.replace(nom_temporaire, destination)

    finally:

        if os.path.exists(nom_temporaire):
            os.remove(nom_temporaire)

    print()
    print("=====================================")
    print("RAPPORT PDF GENERE AVEC SUCCES")
    print("=====================================")

    print("Essai      :", identifiant)
    print("Manometre  :", reference)
    print("Mesures    :", len(mesures))
    print("Rapport    :", destination)
    print()

    print("STATISTIQUES")
    print(
        f"Capteur 1 : "
        f"{stats['p1_moy']:.2f} mbar"
    )
    print(
        f"Capteur 2 : "
        f"{stats['p2_moy']:.2f} mbar"
    )
    print(
        f"Ecart max : "
        f"{stats['ecart_max']:.3f} mbar"
    )

    print()
    print("Mode : SIMULATION")
    print("Conformite : NON EVALUEE")


# ==========================================
# EXECUTION
# ==========================================

if __name__ == "__main__":

    reference = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "MANO-002"
    )

    try:
        generer_rapport(reference)

    except Exception as erreur:
        print()
        print("ERREUR :", erreur)
        sys.exit(1)
