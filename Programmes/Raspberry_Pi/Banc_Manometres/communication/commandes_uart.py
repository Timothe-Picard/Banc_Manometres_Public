#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# COMMANDES UART - V1.0
# ==========================================
#
# Communication entre les programmes
# Raspberry Pi et le service UART.
#
# Ce module ne commande directement
# aucun materiel.
#
# ==========================================

import json
import os
import time
import uuid

from pathlib import Path


DOSSIER = Path(__file__).resolve().parent

FICHIER_COMMANDE = DOSSIER / "commande_uart.json"

FICHIER_RESULTAT = DOSSIER / "resultat_commande_uart.json"


# ==========================================
# ECRITURE ATOMIQUE JSON
# ==========================================

def ecrire_json(chemin, donnees):

    temporaire = chemin.with_suffix(
        chemin.suffix + ".tmp"
    )

    with open(
        temporaire,
        "w",
        encoding="utf-8"
    ) as fichier:

        json.dump(
            donnees,
            fichier,
            indent=4
        )

        fichier.flush()
        os.fsync(fichier.fileno())

    os.replace(temporaire, chemin)


# ==========================================
# LECTURE JSON
# ==========================================

def lire_json(chemin):

    try:

        with open(
            chemin,
            "r",
            encoding="utf-8"
        ) as fichier:

            donnees = json.load(fichier)

        if not isinstance(donnees, dict):
            return None

        return donnees

    except (
        OSError,
        ValueError,
        TypeError
    ):

        return None


# ==========================================
# CREATION D'UNE COMMANDE
# ==========================================

def creer_commande(nom):

    if nom not in ("ZERO_HONEYWELL", "ZERO_MPX"):
        raise ValueError(
            "Commande non autorisee"
        )

    identifiant = uuid.uuid4().hex

    return {

        "id": identifiant,

        "commande": nom,

        "date_creation": time.time(),

        "etat": "EN_ATTENTE"

    }


# ==========================================
# LECTURE D'UN RESULTAT
# ==========================================

def lire_resultat(identifiant=None):

    resultat = lire_json(
        FICHIER_RESULTAT
    )

    if resultat is None:
        return None

    if (
        identifiant is not None
        and resultat.get("id") != identifiant
    ):
        return None

    return resultat


# ==========================================
# TEST LOCAL SANS UART
# ==========================================

if __name__ == "__main__":

    print("=" * 50)
    print("TEST MODULE COMMANDES UART")
    print("=" * 50)

    commande = creer_commande(
        "ZERO_HONEYWELL"
    )

    print("Commande :", commande["commande"])
    print("Identifiant :", commande["id"])
    print("Etat :", commande["etat"])

    assert commande["etat"] == "EN_ATTENTE"

    try:

        creer_commande("ACTIVER_POMPE")

        raise AssertionError(
            "Commande interdite acceptee"
        )

    except ValueError:

        print("Commande interdite : REFUSEE")

    print("=" * 50)
    print("TEST REUSSI")
    print("Aucune commande UART envoyee")
    print("Aucun fichier de commande cree")
    print("=" * 50)
