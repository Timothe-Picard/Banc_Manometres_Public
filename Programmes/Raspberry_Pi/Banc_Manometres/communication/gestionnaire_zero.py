#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# GESTIONNAIRE ZERO HONEYWELL - V1.0
# ==========================================

import time
from pathlib import Path

# VERROU_ZERO_V1
from verrou_operations import (
    VerrouOperation,
    OperationOccupee
)

from commandes_uart import (
    FICHIER_COMMANDE,
    FICHIER_RESULTAT,
    lire_json,
    ecrire_json
)


DELAI_COMMANDE = 15.0
DELAI_REPONSE = 5.0


def acquisition_active():

    """
    Recherche des acquisitions reelles
    actives sur le Raspberry Pi.
    """

    dossier_proc = Path("/proc")

    try:
        processus = dossier_proc.glob("[0-9]*")

        for processus_dir in processus:

            try:
                contenu = (
                    processus_dir / "cmdline"
                ).read_bytes()

                arguments = contenu.decode(
                    "utf-8",
                    errors="replace"
                ).split("\0")

                for argument in arguments:

                    if argument.endswith(
                        "gestion/acquisition_reelle.py"
                    ):
                        return True

            except (
                OSError,
                PermissionError
            ):
                continue

    except OSError:
        return True

    return False


class GestionnaireZero:

    def __init__(self):

        self.identifiant = None
        self.date_envoi = None

        self.verrou = None

    def liberer_verrou(self):

        if self.verrou is not None:

            self.verrou.liberer()
            self.verrou = None

    # CLOTURE_AUTOMATIQUE_COMMANDES_V1

    def enregistrer_resultat(
        self,
        identifiant,
        etat,
        message
    ):

        resultat = {

            "id": identifiant,

            "etat": etat,

            "message": message,

            "date_resultat": time.time()

        }

        # Publication du resultat pour le TFT.

        ecrire_json(
            FICHIER_RESULTAT,
            resultat
        )

        # Correspondance entre le resultat
        # et l'etat definitif de la commande.

        etats_definitifs = {
            "SUCCES": "TERMINEE",
            "ERREUR": "ERREUR",
            "REFUSE": "REFUSEE"
        }

        if etat not in etats_definitifs:
            return

        demande = lire_json(
            FICHIER_COMMANDE
        )

        if demande is None:
            return

        # Ne jamais modifier une commande
        # portant un autre identifiant.

        if demande.get("id") != identifiant:
            return

        # Ne pas modifier une commande deja
        # cloturee avec un autre resultat.

        if demande.get("etat") not in (
            "EN_ATTENTE",
            "EN_COURS",
            "EXPIREE",
            "REFUSEE"
        ):
            return

        demande["etat"] = (
            etats_definitifs[etat]
        )

        demande["date_cloture"] = time.time()

        ecrire_json(
            FICHIER_COMMANDE,
            demande
        )

    # RECUPERATION_COMMANDES_DEMARRAGE_V1

    def recuperer_commande_interrompue(self):

        """
        A appeler une seule fois au demarrage
        du service UART, avant le traitement
        des nouvelles commandes.

        Ne transmet aucune commande UART.
        """

        demande = lire_json(FICHIER_COMMANDE)

        if demande is None:
            return "AUCUNE_COMMANDE"

        etat = demande.get("etat")
        identifiant = demande.get("id")

        # RECUPERATION_UART_ACTIVE_V1
        # Aucune ancienne demande en attente
        # ne doit etre executee apres redemarrage.

        if etat not in ("EN_COURS", "EN_ATTENTE"):
            return "AUCUNE_RECUPERATION_NECESSAIRE"

        if not isinstance(identifiant, str):
            raise ValueError(
                "Identifiant de commande invalide"
            )

        resultat = lire_json(FICHIER_RESULTAT)

        etats = {
            "SUCCES": "TERMINEE",
            "ERREUR": "ERREUR",
            "REFUSE": "REFUSEE"
        }

        # Si une reponse definitive correspondant
        # a cette commande existe deja, on la conserve.

        if (
            resultat is not None
            and resultat.get("id") == identifiant
            and resultat.get("etat") in etats
        ):

            demande["etat"] = etats[
                resultat["etat"]
            ]

            demande["date_cloture"] = time.time()

            ecrire_json(
                FICHIER_COMMANDE,
                demande
            )

            return "RESULTAT_EXISTANT_RECUPERE"

        # Sans confirmation definitive, nous ne
        # savons pas si l'ATmega a termine.
        #
        # Aucune reexecution automatique.

        demande["etat"] = "ERREUR"
        demande["date_cloture"] = time.time()

        ecrire_json(
            FICHIER_COMMANDE,
            demande
        )

        self.enregistrer_resultat(
            identifiant,
            "ERREUR",
            "SERVICE_INTERROMPU_ETAT_ATMEGA_INCONNU"
        )

        return "COMMANDE_INTERROMPUE"

    def verifier_demande(self):

        """
        Retourne une demande autorisee
        ou None.
        
        Aucune commande UART n'est
        envoyee ici.
        """

        if self.identifiant is not None:
            return None

        demande = lire_json(
            FICHIER_COMMANDE
        )

        if demande is None:
            return None

        identifiant = demande.get("id")
        commande = demande.get("commande")
        etat = demande.get("etat")
        date = demande.get("date_creation")

        if not isinstance(identifiant, str):
            return None

        if (
            commande not in ("ZERO_HONEYWELL", "ZERO_MPX")
            or etat != "EN_ATTENTE"
        ):
            return None

        if type(date) not in (int, float):
            return None

        age = time.time() - date

        if age < 0 or age > DELAI_COMMANDE:

            demande["etat"] = "EXPIREE"

            ecrire_json(
                FICHIER_COMMANDE,
                demande
            )

            self.enregistrer_resultat(
                identifiant,
                "ERREUR",
                "COMMANDE_EXPIREE"
            )

            return None

        if acquisition_active():

            demande["etat"] = "REFUSEE"

            ecrire_json(
                FICHIER_COMMANDE,
                demande
            )

            self.enregistrer_resultat(
                identifiant,
                "REFUSE",
                "ACQUISITION_ACTIVE"
            )

            return None

        return demande

    def marquer_en_cours(self, demande):

        """
        Marque la commande comme prise
        en charge avant son envoi UART.
        """

        identifiant = demande["id"]

        # Acquisition exclusive avant envoi UART.
        verrou = VerrouOperation()

        try:
            verrou.acquerir()

        except OperationOccupee:

            demande["etat"] = "REFUSEE"

            ecrire_json(
                FICHIER_COMMANDE,
                demande
            )

            self.enregistrer_resultat(
                identifiant,
                "REFUSE",
                "OPERATION_ACTIVE"
            )

            return False

        self.verrou = verrou

        demande["etat"] = "EN_COURS"

        demande["date_traitement"] = time.time()

        ecrire_json(
            FICHIER_COMMANDE,
            demande
        )

        self.identifiant = identifiant
        self.commande_active = demande["commande"]

        self.date_envoi = time.monotonic()

        self.enregistrer_resultat(
            identifiant,
            "EN_COURS",
            "ATTENTE_REPONSE_ATMEGA"
        )

        return True

    # GESTION_PERTE_UART_ZERO_V1

    def annuler_sur_perte_uart(self, motif):

        """
        Termine une demande de zero en cours
        apres perte de communication ou arret
        du service.

        Aucun nouvel envoi UART.
        """

        if self.identifiant is None:
            return False

        identifiant = self.identifiant

        try:

            self.enregistrer_resultat(
                identifiant,
                "ERREUR",
                motif
            )

        finally:

            self.identifiant = None
            self.date_envoi = None

            self.liberer_verrou()

        return True

    def traiter_reponse(self, message):

        """
        Traitement des reponses de calibration
        Honeywell et MPX2050DP.
        """

        prefixe = message.split(",", 1)[0]

        reponses = {
            "ZERO_OK": (
                "ZERO_HONEYWELL", "SUCCES"
            ),
            "ZERO_ERREUR": (
                "ZERO_HONEYWELL", "ERREUR"
            ),
            "ZERO_MPX_OK": (
                "ZERO_MPX", "SUCCES"
            ),
            "ZERO_MPX_ERREUR": (
                "ZERO_MPX", "ERREUR"
            )
        }

        if prefixe not in reponses:
            return False

        if self.identifiant is None:
            return True

        commande, etat = reponses[prefixe]

        if commande != getattr(
            self, "commande_active", None
        ):
            print(
                "[ZERO] Reponse inattendue ignoree",
                flush=True
            )
            return True

        parties = message.split(",")

        if len(parties) != 2 or not parties[1]:
            return True

        if etat == "SUCCES":

            try:
                valeur = float(parties[1])
            except ValueError:
                return True

            maximum = (
                145.0
                if commande == "ZERO_HONEYWELL"
                else 180.0
            )

            if not (60.0 <= valeur <= maximum):
                return True

        try:

            self.enregistrer_resultat(
                self.identifiant,
                etat,
                message
            )

        finally:

            self.identifiant = None
            self.date_envoi = None
            self.commande_active = None
            self.liberer_verrou()

        return True

    def verifier_timeout(self):

        if self.identifiant is None:
            return

        if self.date_envoi is None:
            return

        age = (
            time.monotonic()
            - self.date_envoi
        )

        if age > DELAI_REPONSE:

            self.enregistrer_resultat(
                self.identifiant,
                "ERREUR",
                "TIMEOUT_REPONSE_ATMEGA"
            )

            self.identifiant = None
            self.date_envoi = None
            self.liberer_verrou()


if __name__ == "__main__":

    print("=" * 55)
    print("TEST GESTIONNAIRE ZERO HONEYWELL")
    print("=" * 55)

    gestionnaire = GestionnaireZero()

    print(
        "Acquisition active :",
        acquisition_active()
    )

    print(
        "Gestionnaire initialise :",
        gestionnaire.identifiant is None
    )

    assert gestionnaire.identifiant is None

    print("=" * 55)
    print("TEST TERMINE")
    print("AUCUNE COMMANDE UART ENVOYEE")
    print("AUCUN SERVICE MODIFIE")
    print("=" * 55)
