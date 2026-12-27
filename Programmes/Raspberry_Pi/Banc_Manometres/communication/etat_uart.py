#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# ETAT PARTAGE UART - V1.0
# ==========================================

import json
import os
import time

from pathlib import Path

FICHIER_ETAT = Path(__file__).resolve().parent / "etat_uart.json"

TIMEOUT_UART = 3.0


def publier_etat_uart(connecte, messages_corrects=0, messages_incorrects=0):

    donnees = {
        "connecte": bool(connecte),
        "date_publication": time.time(),
        "messages_corrects": messages_corrects,
        "messages_incorrects": messages_incorrects
    }

    temporaire = FICHIER_ETAT.with_suffix(".tmp")

    with open(temporaire, "w") as fichier:
        json.dump(donnees, fichier, indent=4)
        fichier.flush()
        os.fsync(fichier.fileno())

    os.replace(temporaire, FICHIER_ETAT)


def lire_etat_uart():

    try:
        with open(FICHIER_ETAT, "r") as fichier:
            donnees = json.load(fichier)

        age = time.time() - donnees["date_publication"]

        if age < 0 or age > TIMEOUT_UART:
            return False

        return donnees.get("connecte") is True

    except (OSError, ValueError, TypeError, KeyError):
        return False


if __name__ == "__main__":

    print("TEST ETAT PARTAGE UART")

    publier_etat_uart(True, 10, 0)

    assert lire_etat_uart() is True

    print("Etat CONNECTE : OK")

    publier_etat_uart(False, 10, 0)

    assert lire_etat_uart() is False

    print("Etat DECONNECTE : OK")

    print("TEST TERMINE AVEC SUCCES")
