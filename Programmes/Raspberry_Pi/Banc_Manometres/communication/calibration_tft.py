#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# CALIBRATION CAPTEURS TFT - V1.1
# ==========================================

import time
import math
import fcntl

from communication.verrou_operations import (
    VerrouOperation,
    OperationOccupee
)

from communication.commandes_uart import (
    creer_commande,
    ecrire_json,
    lire_json,
    lire_resultat,
    FICHIER_COMMANDE
)

from communication.etat_uart import lire_etat_uart

from communication.etat_mesures_reelles import (
    lire_mesures_reelles
)


DELAI_RESULTAT = 12.0


class CalibrationCapteur:

    def __init__(self, capteur="honeywell"):

        if capteur not in ("honeywell", "mpx2050dp"):
            raise ValueError("Capteur inconnu")

        self.capteur = capteur

        self.commande_uart = (
            "ZERO_HONEYWELL"
            if capteur == "honeywell"
            else "ZERO_MPX"
        )


        self.etat = "CONFIRMATION"

        self.identifiant = None

        self.debut = None

        self.message = ""

    def reinitialiser(self):

        self.etat = "CONFIRMATION"

        self.identifiant = None

        self.debut = None

        self.message = ""

    def pression_actuelle(self):

        mesures = lire_mesures_reelles()

        if mesures is None:
            return None

        honeywell = mesures.get("honeywell")

        if not isinstance(honeywell, dict):
            return None

        if not honeywell.get("valide"):
            return None

        return honeywell.get("pression_mbar")

    # SECURITE_CALIBRATION_TFT_V1

    def lancer(self):

        if self.etat != "CONFIRMATION":
            return False

        # Verrou dedie au depot des demandes.
        # Ne pas le confondre avec operations.lock.

        verrou_depot = (
            FICHIER_COMMANDE.parent
            / "commandes_depot.lock"
        )

        try:

            with open(verrou_depot, "a+") as fichier:

                fcntl.flock(
                    fichier.fileno(),
                    fcntl.LOCK_EX | fcntl.LOCK_NB
                )

                try:

                    # Verification recente de l'UART.

                    if not lire_etat_uart():

                        self.etat = "ERREUR"
                        self.message = "ATMEGA DECONNECTE"

                        return False

                    pression = self.pression_actuelle()

                    if (
                        type(pression) not in (int, float)
                        or not math.isfinite(pression)
                    ):

                        self.etat = "ERREUR"
                        self.message = "CAPTEUR INDISPONIBLE"

                        return False

                    if abs(pression) > 2.0:

                        self.etat = "ERREUR"
                        self.message = "PRESSION HORS ZERO"

                        return False

                    if self.capteur == "mpx2050dp":

                        mesures = lire_mesures_reelles()

                        if mesures is None:
                            self.etat = "ERREUR"
                            self.message = "MESURES INDISPONIBLES"
                            return False

                        mpx = mesures.get("mpx2050dp")

                        if not isinstance(mpx, dict):
                            self.etat = "ERREUR"
                            self.message = "MPX INDISPONIBLE"
                            return False

                        adc = mpx.get("adc")

                        if (
                            type(adc) is not int
                            or not 60 <= adc <= 180
                        ):
                            self.etat = "ERREUR"
                            self.message = "ADC MPX HORS ZERO"
                            return False

                    # La pression mesuree ne prouve
                    # pas une mise a l'atmosphere.
                    # Verification physique obligatoire.

                    # Rejeter une operation active.
                    # Ce verrou est libere aussitot.
                    # Le service UART reprendra le
                    # verrou pour la calibration reelle.

                    try:

                        with VerrouOperation():
                            pass

                    except OperationOccupee:

                        self.etat = "ERREUR"
                        self.message = "OPERATION EN COURS"

                        return False

                    ancienne = lire_json(
                        FICHIER_COMMANDE
                    )

                    if (
                        FICHIER_COMMANDE.exists()
                        and ancienne is None
                    ):

                        self.etat = "ERREUR"
                        self.message = "COMMANDE ILLISIBLE"

                        return False

                    if ancienne is not None:

                        if ancienne.get("etat") in (
                            "EN_ATTENTE",
                            "EN_COURS"
                        ):

                            self.etat = "ERREUR"
                            self.message = "OPERATION EN COURS"

                            return False

                    commande = creer_commande(
                        self.commande_uart
                    )

                    ecrire_json(
                        FICHIER_COMMANDE,
                        commande
                    )

                    self.identifiant = commande["id"]
                    self.debut = time.monotonic()

                    self.etat = "EN_COURS"
                    self.message = "ATTENTE ATMEGA"

                    return True

                finally:

                    fcntl.flock(
                        fichier.fileno(),
                        fcntl.LOCK_UN
                    )

        except BlockingIOError:

            self.etat = "ERREUR"
            self.message = "DEPOT DEJA EN COURS"

            return False

        except OSError as erreur:

            print(
                "Erreur calibration TFT :",
                erreur,
                flush=True
            )

            self.etat = "ERREUR"
            self.message = "ERREUR FICHIER"

            return False

    def actualiser(self):

        if self.etat != "EN_COURS":
            return False

        resultat = lire_resultat(
            self.identifiant
        )

        if resultat is not None:

            etat = resultat.get("etat")

            if etat == "SUCCES":

                self.etat = "SUCCES"

                self.message = str(
                    resultat.get("message", "")
                )

                return True

            if etat in ("ERREUR", "REFUSE"):

                self.etat = "ERREUR"

                self.message = str(
                    resultat.get("message", "ERREUR")
                )

                return True

        if (
            self.debut is not None
            and time.monotonic() - self.debut
            > DELAI_RESULTAT
        ):

            self.etat = "ERREUR"

            self.message = "REPONSE NON CONFIRMEE"

            # Ne jamais renvoyer automatiquement
            # une commande apres un timeout.

            return True

        return False


# ==========================================
# CALIBRATION HONEYWELL
# ==========================================

class CalibrationHoneywell(CalibrationCapteur):

    def __init__(self):

        super().__init__("honeywell")


# ==========================================
# CALIBRATION MPX2050DP
# ==========================================

class CalibrationMPX(CalibrationCapteur):

    def __init__(self):

        super().__init__("mpx2050dp")
