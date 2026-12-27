#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# PROTOCOLE DE VERIFICATION MULTIPOINTS
# VERSION 0.1 - SIMULATION
# ==========================================

from datetime import datetime


# ==========================================
# CONFIGURATION
# ==========================================

POINTS_PRESSION = [
    0,
    50,
    100,
    150,
    200,
    250,
    300
]


# ==========================================
# GESTION D'UNE VERIFICATION
# ==========================================

class VerificationManometre:

    def __init__(self, reference):

        self.reference = reference

        self.points = POINTS_PRESSION.copy()

        self.index = 0

        self.etat = "PREPARATION"

        self.resultats = []

        self.date_debut = datetime.now().isoformat(
            timespec="seconds"
        )

    # ======================================
    # POINT ACTUEL
    # ======================================

    def point_actuel(self):

        if self.index >= len(self.points):
            return None

        return self.points[self.index]

    # ======================================
    # NUMERO DU POINT
    # ======================================

    def numero_point(self):

        return self.index + 1

    # ======================================
    # NOMBRE TOTAL DE POINTS
    # ======================================

    def nombre_points(self):

        return len(self.points)

    # ======================================
    # DEMARRER
    # ======================================

    def demarrer(self):

        if self.etat != "PREPARATION":
            return False

        self.etat = "EN_COURS"

        return True

    # ======================================
    # VALIDER UNE COMPARAISON MANUELLE
    # ======================================

    def valider_point(self):

        if self.etat != "EN_COURS":
            return False

        pression = self.point_actuel()

        if pression is None:
            return False

        # L'utilisateur confirme uniquement
        # avoir termine sa comparaison.
        #
        # Aucune decision de conformite.
        # Aucune pression reelle mesuree.

        resultat = {

            "numero": self.numero_point(),

            "consigne_mbar": pression,

            "comparaison_effectuee": True,

            "date_heure": datetime.now().isoformat(
                timespec="seconds"
            )

        }

        self.resultats.append(resultat)

        self.index += 1

        # Dernier point termine

        if self.index >= len(self.points):

            self.etat = "TERMINE"

        return True

    # ======================================
    # INTERRUPTION
    # ======================================

    def interrompre(self):

        if self.etat != "EN_COURS":
            return False

        self.etat = "INTERROMPU"

        return True

    # ======================================
    # RESUME
    # ======================================

    def resume(self):

        return {

            "reference_manometre": self.reference,

            "date_debut": self.date_debut,

            "etat": self.etat,

            "nombre_points": len(self.points),

            "points_effectues": len(self.resultats),

            "resultats": self.resultats

        }


# ==========================================
# TEST INDEPENDANT
# ==========================================

if __name__ == "__main__":

    verification = VerificationManometre(
        "MANO-012"
    )

    verification.demarrer()

    print()
    print("=====================================")
    print("BANC DE MANOMETRES")
    print("VERIFICATION MULTIPOINTS - SIMULATION")
    print("=====================================")
    print()

    print("Manometre :", verification.reference)
    print()

    while verification.etat == "EN_COURS":

        numero = verification.numero_point()

        total = verification.nombre_points()

        pression = verification.point_actuel()

        print("-------------------------------------")

        print(
            f"POINT {numero} / {total}"
        )

        print(
            f"Consigne : {pression} mbar"
        )

        print()
        print("Comparer les manometres physiques.")
        print("Aucune pression reelle appliquee.")
        print()

        # Attendre la confirmation de
        # l'utilisateur avant de continuer.

        commande = input(
            "ENTREE = suivant | S = interrompre : "
        ).strip().lower()

        if commande == "s":

            verification.interrompre()

            break

        if commande == "":

            verification.valider_point()

        else:

            print("Commande inconnue.")

    print()
    print("=====================================")
    print("RESULTAT DE LA PROCEDURE")
    print("=====================================")
    print()

    print(
        "Etat :",
        verification.etat
    )

    print(
        "Points effectues :",
        len(verification.resultats)
    )

    print(
        "Points prevus :",
        verification.nombre_points()
    )

    print()
    print("AUCUNE DECISION DE CONFORMITE")
    print("AUCUNE COMMANDE DE PRESSION")
    print()
