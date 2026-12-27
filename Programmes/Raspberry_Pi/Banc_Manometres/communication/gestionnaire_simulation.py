
import time
import re
import uuid
import fcntl
from pathlib import Path

if __package__:
    from .protocole_regulation import encoder, decoder
    from .commandes_uart import ecrire_json, lire_json
    from .verrou_operations import VerrouOperation, OperationOccupee
else:
    from protocole_regulation import encoder, decoder
    from commandes_uart import ecrire_json, lire_json
    from verrou_operations import VerrouOperation, OperationOccupee


DOSSIER = Path(__file__).resolve().parent

FICHIER_ETAT = DOSSIER / "etat_simulation.json"
FICHIER_COMMANDE = DOSSIER / "commande_simulation.json"
VERROU_DEPOT = DOSSIER / "simulation_depot.lock"

DEMARRAGES = {
    "SIM_START",
    "SIM_ETANCHEITE_START"
}

COMMANDES = DEMARRAGES | {
    "SIM_STOP",
    "SIM_RESET"
}

TERMINAUX = {
    "TERMINE",
    "ARRET",
    "DEFAUT"
}

ETATS = TERMINAUX | {
    "ATTENTE",
    "VERIFICATIONS",
    "MONTEE",
    "APPROCHE",
    "STABILISATION",
    "MAINTIEN",
    "ETANCHEITE",
    "PURGE"
}


def verifier_parametres(nom, consigne, duree):

    if nom not in COMMANDES:
        raise ValueError("COMMANDE_INTERDITE")

    if nom in DEMARRAGES:

        if type(consigne) is not int or not 0 <= consigne <= 30000:
            raise ValueError("CONSIGNE_INVALIDE")

        if type(duree) is not int or not 1 <= duree <= 3600:
            raise ValueError("DUREE_INVALIDE")

    elif consigne is not None or duree is not None:

        raise ValueError("PARAMETRES_INTERDITS")


def deposer(nom, consigne=None, duree=None, reference=None):

    verifier_parametres(nom, consigne, duree)

    if reference is not None:

        if (
            nom not in DEMARRAGES
            or not isinstance(reference, str)
            or not re.fullmatch(r"MANO-[0-9]{3}", reference)
            or reference == "MANO-000"
        ):
            raise ValueError("REFERENCE_INVALIDE")

    with open(VERROU_DEPOT, "a+") as verrou:

        fcntl.flock(verrou.fileno(), fcntl.LOCK_EX)

        ancienne = lire_json(FICHIER_COMMANDE)

        if ancienne and ancienne.get("etat") in (
            "EN_ATTENTE", "EN_COURS"
        ):
            raise RuntimeError("COMMANDE_DEJA_ACTIVE")

        demande = {
            "id": uuid.uuid4().hex,
            "commande": nom,
            "consigne_centi_mbar": consigne,
            "duree_s": duree,
            "reference": reference,
            "date_creation": time.time(),
            "etat": "EN_ATTENTE"
        }

        ecrire_json(FICHIER_COMMANDE, demande)

        return demande["id"]


def lire_etat():

    etat = lire_json(FICHIER_ETAT)

    if not etat or not etat.get("disponible"):
        return None

    date = etat.get("date_reception")

    if type(date) not in (int, float):
        return None

    delai = 3 if etat.get("actif") else 8

    if not 0 <= time.time() - date <= delai:
        return None

    return etat


class GestionnaireSimulation:

    def __init__(self):

        self.sequence = int(time.time()) * 2
        self.prochaine_demande = time.monotonic() + 5

        self.identifiant = None
        self.date_envoi = None
        self.commande_envoyee = None
        self.requete = None

        self.operation = None
        self.verrou = None
        self.dernier_etat = None
        self.date_etat = None
        self.arret_attendu = False
        self.reference_cycle = None
        self.duree_cycle = None

        with open(VERROU_DEPOT, "a+") as verrou:

            fcntl.flock(verrou.fileno(), fcntl.LOCK_EX)

            ancienne = lire_json(FICHIER_COMMANDE)

            if ancienne and ancienne.get("etat") in (
                "EN_ATTENTE", "EN_COURS"
            ):

                ancienne["etat"] = "ERREUR"
                ancienne["message"] = "SERVICE_REDEMARRE"

                ecrire_json(FICHIER_COMMANDE, ancienne)

        self.invalider("INITIALISATION")

    def liberer(self):

        if self.verrou is not None:

            self.verrou.liberer()
            self.verrou = None

        self.operation = None
        self.arret_attendu = False

    def resultat(self, etat, message):

        if self.requete is None:
            return

        self.requete["etat"] = etat
        self.requete["message"] = message

        ecrire_json(
            FICHIER_COMMANDE,
            self.requete
        )

        self.requete = None

    def invalider(self, motif):

        self.resultat("ERREUR", motif)

        self.identifiant = None
        self.date_envoi = None
        self.commande_envoyee = None
        self.dernier_etat = None
        self.date_etat = None

        self.prochaine_demande = time.monotonic() + 5

        self.liberer()

        ecrire_json(FICHIER_ETAT, {
            "source": "ATMEGA_SIMULATION",
            "simulation": True,
            "disponible": False,
            "date_reception": None,
            "etat": None,
            "erreur": motif
        })

    def envoyer(self, uart, nom, *parametres):

        self.sequence = max(
            self.sequence + 1,
            int(time.time()) * 2
        )

        if self.sequence > 0xFFFFFFFF:
            raise RuntimeError("SEQUENCE_EPUISEE")

        identifiant = f"{self.sequence:08X}"

        self.identifiant = identifiant
        self.commande_envoyee = nom
        self.date_envoi = time.monotonic()

        uart.write(
            encoder(nom, identifiant, *parametres)
        )

        uart.flush()

    def traiter_demande(self, uart, connecte):

        demande = lire_json(FICHIER_COMMANDE)

        if not demande or demande.get("etat") != "EN_ATTENTE":
            return False

        self.requete = demande

        demande["etat"] = "EN_COURS"

        ecrire_json(FICHIER_COMMANDE, demande)

        try:

            nom = demande.get("commande")
            consigne = demande.get("consigne_centi_mbar")
            duree = demande.get("duree_s")

            verifier_parametres(nom, consigne, duree)

            reference = demande.get("reference")

            if reference is not None:

                if (
                    nom not in DEMARRAGES
                    or not isinstance(reference, str)
                    or not re.fullmatch(r"MANO-[0-9]{3}", reference)
                    or reference == "MANO-000"
                ):
                    raise ValueError("REFERENCE_INVALIDE")

            date = demande.get("date_creation")

            if type(date) not in (int, float):
                raise ValueError("DATE_INVALIDE")

            if not 0 <= time.time() - date <= 10:
                raise ValueError("COMMANDE_EXPIREE")

            if not connecte:
                raise ValueError("UART_INDISPONIBLE")

            if nom == "SIM_STOP":

                if self.operation is None:
                    raise ValueError("AUCUNE_SIMULATION_ACTIVE")

                self.envoyer(uart, nom)

                return True

            if self.operation is not None:
                raise ValueError("SIMULATION_ACTIVE")

            if (
                self.date_etat is None
                or time.monotonic() - self.date_etat > 7
            ):
                raise ValueError("ETAT_INDISPONIBLE")

            if nom in DEMARRAGES:

                if self.dernier_etat != "ATTENTE":
                    raise ValueError("RESET_OU_ATTENTE_REQUIS")

            elif nom == "SIM_RESET":

                if self.dernier_etat not in TERMINAUX:
                    raise ValueError("RESET_INTERDIT")

            verrou = VerrouOperation()
            verrou.acquerir()

            self.verrou = verrou

            if nom in DEMARRAGES:
                self.envoyer(uart, nom, consigne, duree)

            else:
                self.envoyer(uart, nom)

        except OperationOccupee:

            self.resultat("ERREUR", "BANC_OCCUPE")

        except ValueError as erreur:

            self.resultat("ERREUR", str(erreur))

        return True

    def actualiser(self, uart, connecte):

        maintenant = time.monotonic()

        if not connecte:

            if self.identifiant or self.operation:
                self.invalider("UART_INDISPONIBLE")

            self.traiter_demande(uart, False)

            return

        if self.identifiant is not None:

            if maintenant - self.date_envoi > 1.8:
                self.invalider("TIMEOUT_REPONSE")

            return

        if self.traiter_demande(uart, connecte):
            return

        if maintenant < self.prochaine_demande:
            return

        if self.operation is not None:

            self.prochaine_demande = maintenant + 0.85

            self.envoyer(uart, "SIM_STATUS")

        else:

            self.prochaine_demande = maintenant + 5

            try:

                with VerrouOperation():

                    self.envoyer(uart, "SIM_STATUS")

            except OperationOccupee:
                pass

    def traiter_reponse(self, donnees):

        if not donnees.startswith(
            (b"SIM_ETAT,", b"SIM_ACK,", b"REG_ERR,")
        ):
            return False

        try:

            champs = decoder(
                donnees.rstrip(bytes((13, 10)))
                + bytes((10,))
            )

            if len(champs) < 2:
                return True

            if (
                self.identifiant is None
                or champs[1] != self.identifiant
            ):
                return True

            nom = self.commande_envoyee

            if champs[0] == "SIM_ACK":

                if len(champs) < 3:
                    raise ValueError("ACK_INVALIDE")

                if champs[2] == "REFUS":

                    self.invalider(
                        ",".join(champs[2:])
                    )

                    return True

                if champs[2] != "OK" or len(champs) != 3:
                    raise ValueError("ACK_INVALIDE")

                if nom not in COMMANDES:
                    raise ValueError("ACK_INATTENDU")

                if nom in DEMARRAGES:

                    self.operation = self.identifiant
                    self.reference_cycle = self.requete.get("reference")
                    self.duree_cycle = self.requete.get("duree_s")

                elif nom == "SIM_STOP":

                    self.arret_attendu = True

                elif nom == "SIM_RESET":

                    self.liberer()
                    self.reference_cycle = None
                    self.duree_cycle = None

                self.resultat("SUCCES", "COMMANDE_ACCEPTEE")

                self.dernier_etat = None
                self.date_etat = None

                self.identifiant = None
                self.commande_envoyee = None
                self.date_envoi = None

                self.prochaine_demande = time.monotonic()

                return True

            if champs[0] != "SIM_ETAT":
                return True

            if nom != "SIM_STATUS" or len(champs) != 10:
                raise ValueError("TRAME_INVALIDE")

            operation = champs[2]
            mode = champs[3]
            etat = champs[4]

            if etat not in ETATS:
                raise ValueError("ETAT_INVALIDE")

            if mode not in ("-", "R", "E"):
                raise ValueError("MODE_INVALIDE")

            if operation != "-" and not re.fullmatch(
                r"[0-9A-F]{8}", operation
            ):
                raise ValueError("OPERATION_INVALIDE")

            consigne = int(champs[5])
            pression = int(champs[6])
            temps = int(champs[7])

            if not 0 <= consigne <= 30000:
                raise ValueError("CONSIGNE_INVALIDE")

            if pression < 0 or temps < 0:
                raise ValueError("MESURE_INVALIDE")

            perte = (
                None if champs[8] == "-"
                else int(champs[8]) / 100.0
            )

            if self.operation is not None:

                if operation != self.operation:
                    self.invalider("OPERATION_INCOHERENTE")
                    return True

                if self.arret_attendu and etat not in TERMINAUX:
                    self.invalider("ARRET_NON_CONFIRME")
                    return True

            if self.operation is not None and etat in TERMINAUX:
                self.liberer()

            ecrire_json(FICHIER_ETAT, {
                "source": "ATMEGA_SIMULATION",
                "simulation": True,
                "disponible": True,
                "date_reception": time.time(),
                "operation": None if operation == "-" else operation,
                "mode": {
                    "-": None,
                    "R": "REGULATION",
                    "E": "ETANCHEITE"
                }[mode],
                "etat": etat,
                "actif": self.operation is not None,
                "consigne_mbar": consigne / 100.0,
                "pression_virtuelle_mbar": pression / 100.0,
                "temps_s": temps,
                "reference": self.reference_cycle if etat != "ATTENTE" else None,
                "duree_programmee_s": self.duree_cycle if etat != "ATTENTE" else None,
                "perte_mbar": perte,
                "defaut": None if champs[9] == "-" else champs[9],
                "erreur": None
            })

            if etat != self.dernier_etat:

                print(
                    "[SIMULATION]", etat,
                    "|", pression / 100.0, "mbar",
                    flush=True
                )

            self.dernier_etat = etat
            self.date_etat = time.monotonic()

            self.identifiant = None
            self.commande_envoyee = None
            self.date_envoi = None

        except (ValueError, UnicodeError) as erreur:

            print(
                "[SIMULATION] Trame invalide :",
                erreur,
                flush=True
            )

        return True
