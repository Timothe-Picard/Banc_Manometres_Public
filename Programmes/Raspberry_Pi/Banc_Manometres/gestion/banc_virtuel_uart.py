
#!/usr/bin/env python3

# ==========================================
# BANC VIRTUEL UART V1.0
# AUCUN ACCES MATERIEL
# ==========================================

import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parent.parent)
)

from communication.protocole_regulation import (
    encoder,
    decoder,
    valider_commande
)

from simulation_regulation_v12 import Regulation

TIMEOUT_CONTACT = 3

ACTIONS = {
    "AUCUNE": 0.0,
    "MONTEE_RAPIDE_VIRTUELLE": 10.0,
    "MONTEE_LENTE_VIRTUELLE": 1.0,
    "PURGE_VIRTUELLE": -3.0
}


class BancVirtuel:

    def __init__(self, fuite=0.1):

        self.regulation = None
        self.operation = "-"
        self.temps = 0

        self.pression = 0.0
        self.fuite = fuite

        self.dernier_contact = 0
        self.action = "AUCUNE"

        self.commandes = {}

        # Autorisation de reset injectee uniquement
        # par les tests de simulation.
        self.autorisation_reset = False

        self.capteurs_disponibles = True

    @property
    def etat(self):

        if self.regulation is None:
            return "ATTENTE"

        return self.regulation.etat

    def recevoir(self, trame):

        commande = valider_commande(
            decoder(trame)
        )

        nom = commande["commande"]
        identifiant = commande["id"]

        ancienne = self.commandes.get(identifiant)

        if ancienne:

            if ancienne[0] == trame:
                return ancienne[1]

            return encoder(
                "REG_ACK", identifiant,
                "REFUS", "ID_REUTILISE"
            )

        def ack(*champs):

            return encoder(
                "REG_ACK",
                identifiant,
                *champs
            )

        # ==================================
        # DEMARRAGE
        # ==================================

        if nom in ("REG_START", "ETANCHEITE_START"):

            if self.etat != "ATTENTE":

                reponse = ack("REFUS", "BANC_OCCUPE")

            elif (
                not self.capteurs_disponibles
                or self.pression > 0.2
            ):

                reponse = ack(
                    "REFUS", "CONDITIONS_INITIALES"
                )

            else:

                mode = (
                    "REGULATION"
                    if nom == "REG_START"
                    else "ETANCHEITE"
                )

                self.regulation = Regulation(
                    commande["consigne_centi_mbar"] / 100,
                    mode,
                    commande["duree_s"]
                )

                self.operation = identifiant
                self.dernier_contact = self.temps

                reponse = ack("OK")

        # ==================================
        # ARRET
        # ==================================

        elif nom == "REG_STOP":

            if self.regulation is not None:

                # STOP ne doit pas effacer un defaut.
                if self.etat not in ("DEFAUT", "TERMINE"):

                    self.regulation.etat = "ARRET"

            self.action = "AUCUNE"

            reponse = ack("OK")

        # ==================================
        # ACQUITTEMENT VIRTUEL
        # ==================================

        elif nom == "REG_RESET":

            if (
                self.etat in ("ARRET", "DEFAUT", "TERMINE")
                and self.autorisation_reset
                and self.capteurs_disponibles
                and self.pression <= 0.2
            ):

                self.regulation = None
                self.operation = "-"
                self.action = "AUCUNE"
                self.autorisation_reset = False

                reponse = ack("OK")

            else:

                reponse = ack(
                    "REFUS", "RESET_INTERDIT"
                )

        # ==================================
        # CONSULTATION ET SUPERVISION
        # ==================================

        elif nom == "REG_STATUS":

            self.dernier_contact = self.temps

            r = self.regulation

            reponse = encoder(
                "REG_ETAT",
                identifiant,
                self.operation,
                r.mode if r else "-",
                self.etat,
                round(r.consigne * 100) if r else 0,
                r.defaut or "-" if r else "-"
            )

        self.commandes[identifiant] = (
            trame,
            reponse
        )

        return reponse

    # ======================================
    # EVOLUTION DU BANC VIRTUEL
    # ======================================

    def avancer(self):

        self.temps += 1

        if self.regulation is None:

            self.action = "AUCUNE"

            return

        if self.etat in ("TERMINE", "DEFAUT", "ARRET"):

            self.action = "AUCUNE"

            return

        contact = (
            self.temps - self.dernier_contact
            <= TIMEOUT_CONTACT
        )

        honeywell = (
            self.pression + 0.02
            if self.capteurs_disponibles else None
        )

        self.action = self.regulation.actualiser(
            self.temps,
            honeywell,
            self.pression - 0.02,
            uart=contact
        )

        if self.etat in ("DEFAUT", "ARRET", "TERMINE"):
            return

        self.pression = max(
            0.0,
            self.pression
            + ACTIONS[self.action]
            - self.fuite
        )


# ==========================================
# OUTILS DE TEST
# ==========================================

class ClientVirtuel:

    def __init__(self, banc):

        self.banc = banc
        self.numero = 0

    def envoyer(self, commande, *parametres):

        self.numero += 1

        identifiant = f"{self.numero:08X}"

        trame = encoder(
            commande,
            identifiant,
            *parametres
        )

        return decoder(
            self.banc.recevoir(trame)
        )


def cycle(commande, duree, fuite=0.1):

    banc = BancVirtuel(fuite)
    client = ClientVirtuel(banc)

    reponse = client.envoyer(
        commande,
        20500,
        duree
    )

    assert reponse[2] == "OK"

    print()
    print("=" * 60)
    print(commande, "- DUREE :", duree, "s")
    print("=" * 60)

    transitions = {}
    precedent = None

    for i in range(310):

        # Nouvelle interrogation a chaque seconde.
        statut = client.envoyer("REG_STATUS")

        assert statut[0] == "REG_ETAT"

        banc.avancer()

        if banc.etat != precedent:

            print(
                f"{banc.temps:3d} s | "
                f"{banc.pression:7.2f} mbar | "
                f"{banc.etat}"
            )

            transitions[banc.etat] = banc.temps
            precedent = banc.etat

        if banc.etat in ("TERMINE", "DEFAUT"):
            break

    assert banc.etat == "TERMINE"

    phase = (
        "MAINTIEN"
        if commande == "REG_START"
        else "ETANCHEITE"
    )

    duree_mesuree = (
        transitions["DEPRESSURISATION"]
        - transitions[phase]
    )

    assert duree_mesuree == duree

    print("Duree transmise :", duree)
    print("Duree mesuree   :", duree_mesuree)

    if commande == "ETANCHEITE_START":

        perte = banc.regulation.perte_etancheite

        assert abs(perte - fuite * duree) < 0.001

        print("Perte de pression :", round(perte, 3), "mbar")

    print("RESULTAT : OK")


# ==========================================
# TESTS
# ==========================================

if __name__ == "__main__":

    cycle("REG_START", 12)

    cycle(
        "ETANCHEITE_START",
        20,
        fuite=0.25
    )

    print()
    print("=" * 60)
    print("TESTS DES PROTECTIONS")
    print("=" * 60)

    banc = BancVirtuel()
    client = ClientVirtuel(banc)

    assert client.envoyer(
        "REG_START", 20500, 20
    )[2] == "OK"

    assert client.envoyer(
        "REG_START", 10000, 20
    )[2] == "REFUS"

    print("Double demarrage refuse : OK")

    banc.avancer()

    assert client.envoyer("REG_STOP")[2] == "OK"

    assert banc.etat == "ARRET"
    assert banc.action == "AUCUNE"

    print("STOP par UART : OK")

    banc = BancVirtuel()
    client = ClientVirtuel(banc)

    client.envoyer("REG_START", 20500, 20)

    for i in range(5):

        banc.avancer()

    assert banc.etat == "DEFAUT"

    assert banc.regulation.defaut == "UART_INDISPONIBLE"

    assert banc.action == "AUCUNE"

    print("Perte de supervision UART : OK")

    client.envoyer("REG_STATUS")

    assert banc.etat == "DEFAUT"

    assert client.envoyer(
        "REG_START", 20500, 20
    )[2] == "REFUS"

    print("Retour UART sans redemarrage : OK")

    client.envoyer("REG_STOP")

    assert banc.etat == "DEFAUT"

    print("STOP conserve le defaut : OK")

    assert client.envoyer("REG_RESET")[2] == "REFUS"

    print("Reset sans autorisation : REFUSE")

    # Simulation d'une mise a l'atmosphere
    # et d'une autorisation externe.

    banc.pression = 0
    banc.autorisation_reset = True

    assert client.envoyer("REG_RESET")[2] == "OK"

    assert banc.etat == "ATTENTE"

    print("Reset virtuel autorise : OK")

    banc = BancVirtuel()
    client = ClientVirtuel(banc)

    client.envoyer("REG_START", 20500, 20)

    banc.capteurs_disponibles = False

    banc.avancer()

    assert banc.regulation.defaut == "CAPTEUR_INDISPONIBLE"
    assert banc.action == "AUCUNE"

    print("Capteur indisponible : OK")

    print()
    print("=" * 60)
    print("INTEGRATION UART ET REGULATION REUSSIE")
    print("AUCUNE COMMANDE MATERIELLE ENVOYEE")
    print("=" * 60)
