
#!/usr/bin/env python3

# ==========================================
# PROTOCOLE REGULATION UART V1.0
# TESTS ISOLES - ATMEGA VIRTUEL
# ==========================================

import binascii
import re

TAILLE_MAX = 96

COMMANDES = {
    "REG_START",
    "ETANCHEITE_START",
    "REG_STOP",
    "REG_STATUS",
    "REG_RESET"
}


# ==========================================
# CRC-16/CCITT
# ==========================================

def calculer_crc(donnees):

    return binascii.crc_hqx(donnees, 0xFFFF)


# ==========================================
# ENCODAGE DES TRAMES
# ==========================================

def encoder(*champs):

    parties = [str(c) for c in champs]

    if not parties or any(
        not re.fullmatch(r"[A-Z0-9_-]+", c)
        for c in parties
    ):
        raise ValueError("Champs invalides")

    contenu = ",".join(parties).encode("ascii")

    crc = calculer_crc(contenu)

    trame = contenu + f"*{crc:04X}".encode("ascii") + b"\n"

    if len(trame) > TAILLE_MAX:
        raise ValueError("Trame trop longue")

    return trame


# ==========================================
# DECODAGE DES TRAMES
# ==========================================

def decoder(trame):

    if not isinstance(trame, bytes):
        raise ValueError("Format invalide")

    if len(trame) > TAILLE_MAX:
        raise ValueError("Trame trop longue")

    if not trame.endswith(b"\n"):
        raise ValueError("Trame incomplete")

    partie = trame[:-1]

    if partie.count(b"*") != 1:
        raise ValueError("CRC absent")

    contenu, crc_brut = partie.split(b"*")

    if not re.fullmatch(rb"[0-9A-F]{4}", crc_brut):
        raise ValueError("Format CRC incorrect")

    crc_recu = int(crc_brut, 16)

    if calculer_crc(contenu) != crc_recu:
        raise ValueError("CRC incorrect")

    champs = contenu.decode("ascii").split(",")

    if any(
        not re.fullmatch(r"[A-Z0-9_-]+", c)
        for c in champs
    ):
        raise ValueError("Champ invalide")

    return champs


# ==========================================
# VERIFICATION DES COMMANDES
# ==========================================

def valider_commande(champs):

    if len(champs) < 2:
        raise ValueError("Commande incomplete")

    nom, identifiant = champs[:2]

    if nom not in COMMANDES:
        raise ValueError("Commande inconnue")

    if not re.fullmatch(r"[0-9A-F]{8}", identifiant):
        raise ValueError("Identifiant invalide")

    resultat = {
        "commande": nom,
        "id": identifiant
    }

    if nom in ("REG_START", "ETANCHEITE_START"):

        if len(champs) != 4:
            raise ValueError("Parametres invalides")

        if not re.fullmatch(r"[0-9]{1,5}", champs[2]):
            raise ValueError("Consigne invalide")

        if not re.fullmatch(r"[0-9]{1,4}", champs[3]):
            raise ValueError("Duree invalide")

        consigne = int(champs[2])
        duree = int(champs[3])

        if not 0 <= consigne <= 30000:
            raise ValueError("Consigne hors limites")

        # Plage provisoire des durees de test virtuelles.
        if not 1 <= duree <= 3600:
            raise ValueError("Duree hors limites")

        resultat["consigne_centi_mbar"] = consigne
        resultat["duree_s"] = duree

    elif len(champs) != 2:

        raise ValueError("Nombre de champs incorrect")

    return resultat


# ==========================================
# ATMEGA VIRTUEL
# ==========================================

class ATmegaVirtuel:

    def __init__(self):

        self.etat = "ATTENTE"
        self.operation = "-"
        self.mode = "-"
        self.consigne = 0

        self.defaut = "-"

        self.commandes_recues = {}

        # Aucun port physique.
        # Aucune sortie materielle.

    def traiter(self, trame):

        champs = decoder(trame)
        commande = valider_commande(champs)

        nom = commande["commande"]
        identifiant = commande["id"]

        # Une commande identique ne doit pas
        # declencher une deuxieme operation.

        ancienne = self.commandes_recues.get(identifiant)

        if ancienne is not None:

            ancienne_trame, reponse = ancienne

            if ancienne_trame == trame:
                return reponse

            return encoder(
                "REG_ACK",
                identifiant,
                "REFUS",
                "ID_REUTILISE"
            )

        if nom in ("REG_START", "ETANCHEITE_START"):

            if self.etat != "ATTENTE":

                reponse = encoder(
                    "REG_ACK", identifiant,
                    "REFUS", "BANC_OCCUPE"
                )

            else:

                self.operation = identifiant

                self.consigne = commande[
                    "consigne_centi_mbar"
                ]

                self.mode = (
                    "REGULATION"
                    if nom == "REG_START"
                    else "ETANCHEITE"
                )

                self.etat = "VERIFICATIONS"

                reponse = encoder(
                    "REG_ACK", identifiant, "OK"
                )

        elif nom == "REG_STOP":

            self.etat = "ARRET"

            reponse = encoder(
                "REG_ACK", identifiant, "OK"
            )

        elif nom == "REG_RESET":

            if self.etat == "ARRET" and self.defaut == "-":

                self.etat = "ATTENTE"
                self.operation = "-"
                self.mode = "-"
                self.consigne = 0

                reponse = encoder(
                    "REG_ACK", identifiant, "OK"
                )

            else:

                reponse = encoder(
                    "REG_ACK", identifiant,
                    "REFUS", "RESET_INTERDIT"
                )

        elif nom == "REG_STATUS":

            reponse = encoder(
                "REG_ETAT",
                identifiant,
                self.operation,
                self.mode,
                self.etat,
                self.consigne,
                self.defaut
            )

        self.commandes_recues[identifiant] = (
            trame,
            reponse
        )

        return reponse


# ==========================================
# TESTS DU PROTOCOLE
# ==========================================

def tests():

    print("=" * 60)
    print("PROTOCOLE UART REGULATION V1.0")
    print("ATMEGA VIRTUEL")
    print("=" * 60)

    assert calculer_crc(b"123456789") == 0x29B1

    print("CRC-16 : OK")

    atmega = ATmegaVirtuel()

    def envoyer(*champs):

        trame = encoder(*champs)

        print("TX :", trame.decode().strip())

        reponse = atmega.traiter(trame)

        print("RX :", reponse.decode().strip())
        print()

        return decoder(reponse)

    trame = encoder(
        "REG_START", "00000001", 20500, 20
    )

    reponse = atmega.traiter(trame)

    assert decoder(reponse)[2] == "OK"

    assert atmega.traiter(trame) == reponse

    print("COMMANDE REPETEE SANS REDEMARRAGE : OK")

    assert envoyer(
        "REG_START", "00000001", 10000, 20
    )[3] == "ID_REUTILISE"

    assert envoyer(
        "REG_START", "00000002", 20000, 20
    )[2] == "REFUS"

    assert envoyer(
        "REG_STATUS", "00000003"
    )[2] == "00000001"

    assert envoyer(
        "REG_RESET", "00000004"
    )[2] == "REFUS"

    assert envoyer(
        "REG_STOP", "00000005"
    )[2] == "OK"

    assert atmega.etat == "ARRET"

    assert envoyer(
        "REG_RESET", "00000006"
    )[2] == "OK"

    assert envoyer(
        "ETANCHEITE_START", "00000007", 20000, 20
    )[2] == "OK"

    # ======================================
    # TRAMES INVALIDES
    # ======================================

    tests_erreurs = [
        (
            "CRC incorrect",
            trame.replace(b"20500", b"20501", 1)
        ),
        (
            "Trame incomplete",
            trame[:-1]
        ),
        (
            "Consigne excessive",
            encoder("REG_START", "00000008", 30100, 20)
        ),
        (
            "Duree invalide",
            encoder("REG_START", "00000009", 20000, 0)
        ),
        (
            "Commande inconnue",
            encoder("INCONNUE", "0000000A")
        ),
        (
            "Identifiant invalide",
            encoder("REG_STATUS", "123")
        )
    ]

    for nom, donnees in tests_erreurs:

        try:

            atmega.traiter(donnees)

        except ValueError as erreur:

            print(nom, ": OK -", erreur)

        else:

            raise AssertionError(
                nom + " : commande acceptee a tort"
            )

    print("=" * 60)
    print("TOUS LES TESTS DU PROTOCOLE REUSSIS")
    print("AUCUNE COMMANDE UART PHYSIQUE ENVOYEE")
    print("=" * 60)


if __name__ == "__main__":
    tests()
