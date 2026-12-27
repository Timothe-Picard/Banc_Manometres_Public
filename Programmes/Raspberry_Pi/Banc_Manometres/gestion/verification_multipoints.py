#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# MODULE DE VERIFICATION MULTIPOINTS V0.1
# ==========================================

from datetime import datetime

# Points de verification par defaut
POINTS_CONTROLE = [
    0,
    50,
    100,
    150,
    200,
    250,
    300
]


def calculer_erreur(pression_reference, lecture_manometre):
    """
    Erreur d'indication du manometre.

    E = P_manometre - P_reference
    """

    return round(
        lecture_manometre - pression_reference,
        3
    )


def creer_point(
    numero,
    pression_cible,
    pression_reference,
    lecture_manometre
):
    """
    Cree un point de verification.
    """

    erreur = calculer_erreur(
        pression_reference,
        lecture_manometre
    )

    return {
        "numero": numero,
        "pression_cible_mbar": pression_cible,
        "pression_reference_mbar": pression_reference,
        "lecture_manometre_mbar": lecture_manometre,
        "erreur_mbar": erreur,
        "date_heure": datetime.now().isoformat(
            timespec="seconds"
        )
    }


def calculer_bilan(points):
    """
    Calcule le bilan des erreurs.
    Aucune decision de conformite.
    """

    if not points:
        return None

    erreurs = [
        point["erreur_mbar"]
        for point in points
    ]

    return {
        "nombre_points": len(points),
        "erreur_min_mbar": min(erreurs),
        "erreur_max_mbar": max(erreurs),
        "erreur_absolue_max_mbar": max(
            abs(erreur)
            for erreur in erreurs
        )
    }


if __name__ == "__main__":

    print()
    print("BANC DE MANOMETRES")
    print("TEST DU MODULE MULTIPOINTS")
    print()

    # Jeu de donnees fictif
    lectures = [
        0,
        51,
        103,
        151,
        199,
        250,
        302
    ]

    resultats = []

    for numero, (cible, lecture) in enumerate(
        zip(POINTS_CONTROLE, lectures),
        start=1
    ):

        # Pour ce test, la reference est supposee
        # egale a la cible.
        # Ce sera remplace par les vraies mesures.

        point = creer_point(
            numero,
            cible,
            cible,
            lecture
        )

        resultats.append(point)

        print(
            f"Point {numero} : "
            f"Reference = {cible:3d} mbar | "
            f"Manometre = {lecture:3d} mbar | "
            f"Erreur = {point['erreur_mbar']:+.1f} mbar"
        )

    bilan = calculer_bilan(resultats)

    print()
    print("BILAN")
    print("-------------------------------")
    print(
        "Nombre de points :",
        bilan["nombre_points"]
    )

    print(
        "Erreur absolue maximale :",
        bilan["erreur_absolue_max_mbar"],
        "mbar"
    )

    print()
    print("TEST TERMINE - DONNEES FICTIVES")
