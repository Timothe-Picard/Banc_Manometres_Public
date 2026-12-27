
#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# SIMULATION REGULATION V1.0
# AUCUNE COMMANDE MATERIELLE
# ==========================================

import math

TOLERANCE = 2.0
PRESSION_MAX = 300.0
SEUIL_APPROCHE = 15.0
TEMPS_STABILISATION = 5
TEMPS_MAINTIEN = 20
TIMEOUT = 60

# Seuil provisoire pour les tests uniquement.
ECART_MAX_VIRTUEL = 3.0

AUCUNE = "AUCUNE"
MONTEE_RAPIDE = "MONTEE_RAPIDE_VIRTUELLE"
MONTEE_LENTE = "MONTEE_LENTE_VIRTUELLE"
PURGE = "PURGE_VIRTUELLE"


class Regulation:

    def __init__(self, consigne):

        if (
            type(consigne) not in (int, float)
            or not math.isfinite(consigne)
            or not 0 <= consigne <= PRESSION_MAX
        ):
            raise ValueError("Consigne invalide")

        self.consigne = consigne
        self.etat = "VERIFICATIONS"
        self.defaut = None

        self.stable = 0
        self.maintien = 0
        self.debut = None
        self.stabilisation_atteinte = None

    def erreur(self, message):

        self.etat = "DEFAUT"
        self.defaut = message

        return AUCUNE

    def actualiser(
        self,
        temps,
        honeywell,
        mpx,
        uart=True,
        age=0,
        stop=False
    ):

        if self.etat in ("DEFAUT", "TERMINE", "ARRET"):
            return AUCUNE

        if stop:

            self.etat = "ARRET"

            return AUCUNE

        if self.debut is None:
            self.debut = temps

        # ==================================
        # VERIFICATIONS
        # ==================================

        if not uart:
            return self.erreur("UART_INDISPONIBLE")

        if age < 0 or age > 3:
            return self.erreur("MESURES_PERIMEES")

        for valeur in (honeywell, mpx):

            if (
                type(valeur) not in (int, float)
                or not math.isfinite(valeur)
            ):
                return self.erreur("CAPTEUR_INDISPONIBLE")

            if valeur > PRESSION_MAX:
                return self.erreur("SURPRESSION_VIRTUELLE")

        if abs(honeywell - mpx) > ECART_MAX_VIRTUEL:
            return self.erreur("ECART_CAPTEURS")

        pression = (honeywell + mpx) / 2

        erreur = self.consigne - pression

        if (
            self.stabilisation_atteinte is None
            and temps - self.debut >= TIMEOUT
        ):
            return self.erreur("TIMEOUT_STABILISATION")

        # ==================================
        # DEPRESSURISATION VIRTUELLE
        # ==================================

        if self.etat == "DEPRESSURISATION":

            if pression <= 0.2:

                self.etat = "TERMINE"

                return AUCUNE

            return PURGE

        # ==================================
        # MONTEE ET APPROCHE
        # ==================================

        if abs(erreur) > TOLERANCE:

            self.stable = 0
            self.maintien = 0

            if erreur > SEUIL_APPROCHE:

                self.etat = "MONTEE_RAPIDE"

                return MONTEE_RAPIDE

            self.etat = "APPROCHE"

            if erreur > 0:
                return MONTEE_LENTE

            return PURGE

        # ==================================
        # STABILISATION
        # ==================================

        if self.etat != "MAINTIEN":

            self.etat = "STABILISATION"
            self.stable += 1

            if self.stable >= TEMPS_STABILISATION:

                self.etat = "MAINTIEN"

                if self.stabilisation_atteinte is None:
                    self.stabilisation_atteinte = temps

        # ==================================
        # MAINTIEN
        # ==================================

        if self.etat == "MAINTIEN":

            self.maintien += 1

            if self.maintien >= TEMPS_MAINTIEN:

                self.etat = "DEPRESSURISATION"

                return PURGE

        # Corrections fines virtuelles.

        if erreur > 1.0:
            return MONTEE_LENTE

        if erreur < -1.0:
            return PURGE

        return AUCUNE


# ==========================================
# MODELE PNEUMATIQUE FICTIF
# ==========================================

def evolution_pression(pression, action):

    vitesses = {
        MONTEE_RAPIDE: 10.0,
        MONTEE_LENTE: 1.0,
        PURGE: -3.0,
        AUCUNE: 0.0
    }

    fuite_virtuelle = 0.1

    return max(
        0.0,
        pression + vitesses[action] - fuite_virtuelle
    )


# ==========================================
# SIMULATION COMPLETE
# ==========================================

def simuler(consigne):

    regulation = Regulation(consigne)

    pression = 0.0
    maximum = 0.0
    precedent = None

    print()
    print("=" * 60)
    print("SIMULATION POUR", consigne, "mbar")
    print("=" * 60)

    for temps in range(300):

        honeywell = pression + 0.02
        mpx = pression - 0.02

        action = regulation.actualiser(
            temps,
            honeywell,
            mpx
        )

        if regulation.etat != precedent:

            print(
                f"{temps:3d} s | "
                f"{pression:7.2f} mbar | "
                f"{regulation.etat}"
            )

            precedent = regulation.etat

        maximum = max(maximum, pression)

        if regulation.etat in (
            "TERMINE", "DEFAUT", "ARRET"
        ):
            break

        pression = evolution_pression(
            pression,
            action
        )

    assert regulation.etat == "TERMINE"

    assert regulation.stabilisation_atteinte is not None

    assert regulation.stabilisation_atteinte < TIMEOUT

    assert maximum <= PRESSION_MAX

    print("Temps de stabilisation :",
          regulation.stabilisation_atteinte, "s")

    print("Pression maximale virtuelle :",
          round(maximum, 2), "mbar")

    print("RESULTAT : OK")


# ==========================================
# TESTS DES DEFAUTS
# ==========================================

def tester_defauts():

    scenarios = [
        (
            "Perte UART",
            {"uart": False},
            "UART_INDISPONIBLE"
        ),
        (
            "Mesures perimees",
            {"age": 5},
            "MESURES_PERIMEES"
        ),
        (
            "Honeywell indisponible",
            {"honeywell": None},
            "CAPTEUR_INDISPONIBLE"
        ),
        (
            "MPX indisponible",
            {"mpx": None},
            "CAPTEUR_INDISPONIBLE"
        ),
        (
            "Ecart entre capteurs",
            {"mpx": 110.0},
            "ECART_CAPTEURS"
        ),
        (
            "Surpression virtuelle",
            {"honeywell": 301.0, "mpx": 301.0},
            "SURPRESSION_VIRTUELLE"
        )
    ]

    print()
    print("=" * 60)
    print("TESTS DES DEFAUTS")
    print("=" * 60)

    for nom, changements, attendu in scenarios:

        r = Regulation(200)

        donnees = {
            "temps": 0,
            "honeywell": 100.0,
            "mpx": 100.0
        }

        donnees.update(changements)

        action = r.actualiser(**donnees)

        assert action == AUCUNE
        assert r.etat == "DEFAUT"
        assert r.defaut == attendu

        # Le defaut doit rester memorise.
        assert r.actualiser(1, 100, 100) == AUCUNE

        print(nom, ": OK")

    r = Regulation(200)

    for temps in range(61):
        r.actualiser(temps, 0, 0)

    assert r.defaut == "TIMEOUT_STABILISATION"

    print("Absence de montee en pression : OK")

    r = Regulation(200)

    assert r.actualiser(
        0, 0, 0, stop=True
    ) == AUCUNE

    assert r.etat == "ARRET"

    print("STOP : OK")


if __name__ == "__main__":

    for consigne in (0, 50, 100, 200, 205, 250, 300):
        simuler(consigne)

    tester_defauts()

    print()
    print("=" * 60)
    print("TOUS LES TESTS DE SIMULATION REUSSIS")
    print("AUCUNE COMMANDE MATERIELLE ENVOYEE")
    print("=" * 60)
