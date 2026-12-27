#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# PARTAGE DES MESURES ENTRE PROGRAMMES
# VERSION 0.1
# ==========================================

import json
import math
import os
import time

from pathlib import Path


RACINE = Path(__file__).resolve().parent.parent

FICHIER_ETAT = (
    RACINE / "communication" / "etat_atmega.json"
)

TIMEOUT = 0.5


def publier_mesures(mesure, source="SIMULATION"):

    if not isinstance(mesure, dict):
        raise ValueError("Mesure incorrecte")

    if source not in ("SIMULATION", "ATMEGA"):
        raise ValueError("Source inconnue")

    p1 = mesure.get("pression_1")
    p2 = mesure.get("pression_2")

    if (
        type(p1) not in (int, float)
        or type(p2) not in (int, float)
        or not math.isfinite(p1)
        or not math.isfinite(p2)
    ):
        raise ValueError("Pressions invalides")

    donnees = {
        "source": source,
        "date_reception": time.time(),
        "pression_1_mbar": p1,
        "pression_2_mbar": p2,
        "pression_moyenne_mbar": (
            p1 + p2
        ) / 2,
        "pompe": mesure.get("pompe", False),
        "etat": mesure.get("etat", "ATTENTE")
    }

    temporaire = FICHIER_ETAT.with_suffix(".tmp")

    with open(temporaire, "w") as f:
        json.dump(donnees, f, indent=4)
        f.flush()
        os.fsync(f.fileno())

    os.replace(temporaire, FICHIER_ETAT)


def lire_mesures():

    try:
        with open(FICHIER_ETAT, "r") as f:
            donnees = json.load(f)

        age = (
            time.time()
            - donnees["date_reception"]
        )

        if age < 0 or age > TIMEOUT:
            return None

        return donnees

    except (
        OSError,
        ValueError,
        TypeError,
        KeyError
    ):
        return None


if __name__ == "__main__":

    print()
    print("TEST PARTAGE DES MESURES")
    print()

    publier_mesures({
        "pression_1": 149.8,
        "pression_2": 150.2,
        "pompe": False,
        "etat": "ATTENTE"
    })

    mesures = lire_mesures()

    assert mesures is not None

    print("Source :", mesures["source"])

    print(
        "Pression 1 :",
        mesures["pression_1_mbar"]
    )

    print(
        "Pression 2 :",
        mesures["pression_2_mbar"]
    )

    print(
        "Moyenne :",
        mesures["pression_moyenne_mbar"]
    )

    print()
    print("Attente pour simuler des donnees anciennes...")
    time.sleep(0.7)

    assert lire_mesures() is None

    print("Anciennes donnees rejetees : OK")

    print()
    print("TEST PARTAGE : OK")
