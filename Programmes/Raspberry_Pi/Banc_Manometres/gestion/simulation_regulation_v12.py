
#!/usr/bin/env python3

# ==========================================
# SIMULATION REGULATION V1.1
# AUCUNE COMMANDE MATERIELLE
# ==========================================

import math

AUCUNE = "AUCUNE"
RAPIDE = "MONTEE_RAPIDE_VIRTUELLE"
LENTE = "MONTEE_LENTE_VIRTUELLE"
PURGE = "PURGE_VIRTUELLE"

PRESSION_MAX = 300.0
TOLERANCE = 2.0
SEUIL_APPROCHE = 15.0

# Parametres provisoires de simulation.
ECART_MAX = 3.0
DUREE_STABLE = 5.0
DUREE_MAINTIEN = 20.0
DUREE_ETANCHEITE = 20.0
TIMEOUT_STABLE = 60.0
TIMEOUT_PURGE = 120.0
TIMEOUT_CYCLE = 300.0


def nombre_valide(v):

    return (
        type(v) in (int, float)
        and math.isfinite(v)
    )


class Regulation:

    def __init__(self, consigne, mode="REGULATION", duree=None):

        if not nombre_valide(consigne):
            raise ValueError("Consigne invalide")

        if not 0 <= consigne <= PRESSION_MAX:
            raise ValueError("Consigne hors limites")

        if mode not in ("REGULATION", "ETANCHEITE"):
            raise ValueError("Mode inconnu")

        self.consigne = consigne
        self.mode = mode

        if duree is None:

            duree = (
                DUREE_MAINTIEN
                if mode == "REGULATION"
                else DUREE_ETANCHEITE
            )

        if not nombre_valide(duree) or not 1 <= duree <= 3600:
            raise ValueError("Duree invalide")

        self.duree = duree

        self.timeout_cycle = max(
            TIMEOUT_CYCLE,
            duree + 240
        )

        self.etat = "VERIFICATIONS"
        self.defaut = None

        self.debut = None
        self.dernier_temps = None
        self.recherche_depuis = None
        self.stable_depuis = None
        self.maintien_depuis = None
        self.purge_depuis = None

        self.premiere_stabilisation = None

        self.etancheite_depuis = None
        self.pression_initiale = None
        self.pression_finale = None
        self.perte_etancheite = None

    def erreur(self, message):

        self.etat = "DEFAUT"
        self.defaut = message

        return AUCUNE

    def commencer_purge(self, temps):

        self.etat = "DEPRESSURISATION"
        self.purge_depuis = temps

        return PURGE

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

        # ==================================
        # VERIFICATIONS
        # ==================================

        if not nombre_valide(temps) or temps < 0:
            return self.erreur("TEMPS_INVALIDE")

        if (
            self.dernier_temps is not None
            and temps <= self.dernier_temps
        ):
            return self.erreur("TEMPS_INCOHERENT")

        self.dernier_temps = temps

        if self.debut is None:

            self.debut = temps
            self.recherche_depuis = temps

        if temps - self.debut >= self.timeout_cycle:
            return self.erreur("TIMEOUT_CYCLE")

        if not uart:
            return self.erreur("UART_INDISPONIBLE")

        if not nombre_valide(age) or not 0 <= age <= 3:
            return self.erreur("MESURES_PERIMEES")

        for valeur in (honeywell, mpx):

            if not nombre_valide(valeur):
                return self.erreur("CAPTEUR_INDISPONIBLE")

            if valeur > PRESSION_MAX:
                return self.erreur("SURPRESSION_VIRTUELLE")

        if abs(honeywell - mpx) > ECART_MAX:
            return self.erreur("ECART_CAPTEURS")

        pression = (honeywell + mpx) / 2.0
        erreur = self.consigne - pression

        # ==================================
        # DEPRESSURISATION
        # ==================================

        if self.etat == "DEPRESSURISATION":

            if pression <= 0.2:

                self.etat = "TERMINE"

                return AUCUNE

            if temps - self.purge_depuis >= TIMEOUT_PURGE:
                return self.erreur("TIMEOUT_PURGE")

            return PURGE

        # ==================================
        # TEST ETANCHEITE
        # ==================================

        if self.etat == "ETANCHEITE":

            duree = temps - self.etancheite_depuis

            if duree >= self.duree:

                self.pression_finale = pression

                self.perte_etancheite = (
                    self.pression_initiale - pression
                )

                return self.commencer_purge(temps)

            # Aucune correction pendant cette phase.
            return AUCUNE

        # ==================================
        # RECHERCHE DE LA CONSIGNE
        # ==================================

        if abs(erreur) > TOLERANCE:

            if self.etat == "MAINTIEN":
                self.recherche_depuis = temps

            self.stable_depuis = None
            self.maintien_depuis = None

            if temps - self.recherche_depuis >= TIMEOUT_STABLE:
                return self.erreur("TIMEOUT_STABILISATION")

            if erreur > SEUIL_APPROCHE:

                self.etat = "MONTEE_RAPIDE"

                return RAPIDE

            self.etat = "APPROCHE"

            return LENTE if erreur > 0 else PURGE

        # ==================================
        # STABILISATION
        # ==================================

        if self.etat != "MAINTIEN":

            if temps - self.recherche_depuis >= TIMEOUT_STABLE:
                return self.erreur("TIMEOUT_STABILISATION")

            self.etat = "STABILISATION"

            if self.stable_depuis is None:
                self.stable_depuis = temps

            duree = temps - self.stable_depuis

            if duree >= DUREE_STABLE:

                if self.premiere_stabilisation is None:
                    self.premiere_stabilisation = temps

                if self.mode == "ETANCHEITE":

                    self.etat = "ETANCHEITE"
                    self.etancheite_depuis = temps
                    self.pression_initiale = pression

                    return AUCUNE

                self.etat = "MAINTIEN"
                self.maintien_depuis = temps

        # ==================================
        # MAINTIEN
        # ==================================

        if self.etat == "MAINTIEN":

            if temps - self.maintien_depuis >= self.duree:

                return self.commencer_purge(temps)

        if erreur > 1:
            return LENTE

        if erreur < -1:
            return PURGE

        return AUCUNE


# ==========================================
# MODELE PNEUMATIQUE VIRTUEL
# ==========================================

def simuler(
    nom,
    consigne=205,
    mode="REGULATION",
    rapide=10.0,
    lente=1.0,
    purge=3.0,
    fuite=0.1,
    perturbation=False,
    attendu="TERMINE"
):

    print()
    print("=" * 60)
    print(nom)
    print("=" * 60)

    r = Regulation(consigne, mode)

    pression = 0.0
    precedent = None
    perturbe = False

    for temps in range(310):

        # Perturbation virtuelle unique de -6 mbar
        # pendant le maintien.

        if (
            perturbation
            and not perturbe
            and r.etat == "MAINTIEN"
            and temps - r.maintien_depuis >= 5
        ):

            pression = max(0, pression - 6)
            perturbe = True

            print("PERTURBATION VIRTUELLE : -6 mbar")

        action = r.actualiser(
            temps,
            pression + 0.02,
            pression - 0.02
        )

        if r.etat != precedent:

            print(
                f"{temps:3d} s | "
                f"{pression:7.2f} mbar | "
                f"{r.etat}"
            )

            precedent = r.etat

        if r.etat == "ETANCHEITE":
            assert action == AUCUNE

        if r.etat in ("TERMINE", "DEFAUT"):
            break

        variation = {
            RAPIDE: rapide,
            LENTE: lente,
            PURGE: -purge,
            AUCUNE: 0.0
        }[action]

        pression = max(
            0.0,
            pression + variation - fuite
        )

    print("Etat final :", r.etat)

    if r.defaut:
        print("Defaut :", r.defaut)

    if r.premiere_stabilisation is not None:

        print(
            "Stabilisation :",
            r.premiere_stabilisation,
            "s"
        )

    if r.perte_etancheite is not None:

        print(
            "Pression initiale :",
            round(r.pression_initiale, 3),
            "mbar"
        )

        print(
            "Pression finale :",
            round(r.pression_finale, 3),
            "mbar"
        )

        print(
            "Perte etancheite :",
            round(r.perte_etancheite, 3),
            "mbar"
        )

        print("Conformite etancheite : NON EVALUEE")

    if attendu == "TERMINE":
        assert r.etat == "TERMINE"

    else:
        assert r.etat == "DEFAUT"
        assert r.defaut == attendu

    print("RESULTAT : OK")

    return r


# ==========================================
# BANQUE DE TESTS
# ==========================================

if __name__ == "__main__":

    for consigne in (0, 50, 100, 200, 205, 250, 300):

        simuler(
            "REGULATION NOMINALE " + str(consigne),
            consigne=consigne
        )

    simuler(
        "MONTEE PLUS RAPIDE",
        rapide=12.0
    )

    simuler(
        "FUITE PLUS IMPORTANTE",
        fuite=0.25
    )

    simuler(
        "PERTURBATION PENDANT MAINTIEN",
        perturbation=True
    )

    simuler(
        "MONTEE TROP LENTE",
        consigne=300,
        rapide=4.0,
        attendu="TIMEOUT_STABILISATION"
    )

    simuler(
        "PURGE BLOQUEE",
        purge=0.0,
        fuite=0.0,
        attendu="TIMEOUT_PURGE"
    )

    simuler(
        "ETANCHEITE SANS FUITE",
        mode="ETANCHEITE",
        fuite=0.0
    )

    simuler(
        "ETANCHEITE AVEC FUITE",
        mode="ETANCHEITE",
        fuite=0.25
    )

    # Verification des durees reelles ecoulees.

    r = Regulation(0)

    for t in range(5):

        r.actualiser(t, 0, 0)

        assert r.etat == "STABILISATION"

    r.actualiser(5, 0, 0)

    assert r.etat == "MAINTIEN"

    for t in range(6, 25):

        r.actualiser(t, 0, 0)

        assert r.etat == "MAINTIEN"

    r.actualiser(25, 0, 0)

    assert r.etat == "DEPRESSURISATION"

    print()
    print("TEMPORISATIONS STABILISATION ET MAINTIEN : OK")

    r = Regulation(200)

    r.actualiser(0, 100, 100)

    assert r.actualiser(0, 100, 100) == AUCUNE
    assert r.defaut == "TEMPS_INCOHERENT"

    print("HORODATAGE INCOHERENT : OK")

    print()
    print("=" * 60)
    print("TOUS LES TESTS V1.1 REUSSIS")
    print("AUCUNE COMMANDE MATERIELLE ENVOYEE")
    print("=" * 60)
