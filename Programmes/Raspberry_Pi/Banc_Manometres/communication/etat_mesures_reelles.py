#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# ==========================================
#
# PARTAGE DES MESURES REELLES - V1.0
#
# Raspberry Pi 2 / ATmega1284
#
# Fonctions :
# - Publication des mesures reelles
# - Conservation des valeurs ADC
# - Gestion des capteurs indisponibles
# - Verification de la fraicheur des mesures
# - Lecture par le TFT et le Web
#
# Aucune pression simulee.
# Aucune commande materielle.
#
# ==========================================

import json
import math
import os
import time

from pathlib import Path


# ==========================================
# CONFIGURATION
# ==========================================

DOSSIER = Path(__file__).resolve().parent

FICHIER_ETAT = DOSSIER / "mesures_reelles.json"

# L'ATmega transmet actuellement a 1 Hz.
# Une mesure devient perimee apres 3 secondes.

TIMEOUT_MESURES = 3.0


# ==========================================
# VALIDATION D'UN CAPTEUR
# ==========================================

def verifier_capteur(capteur):

    if not isinstance(capteur, dict):
        raise ValueError("Format capteur incorrect")

    adc = capteur.get("adc")
    valide = capteur.get("valide")
    pression = capteur.get("pression_mbar")

    # Controle ADC

    if type(adc) is not int:
        raise ValueError("ADC incorrect")

    if not (0 <= adc <= 1023):
        raise ValueError("ADC hors plage")

    # Controle validite

    if type(valide) is not bool:
        raise ValueError("Indicateur de validite incorrect")

    # Capteur indisponible

    if not valide:

        if pression is not None:
            raise ValueError(
                "Un capteur indisponible ne doit "
                "pas fournir de pression"
            )

        return

    # Capteur disponible

    if type(pression) not in (int, float):
        raise ValueError("Pression incorrecte")

    if not math.isfinite(pression):
        raise ValueError("Pression non finie")

    # Plage de diagnostic, pas une preuve
    # de precision ou de calibration.

    if not (-50.0 <= pression <= 400.0):
        raise ValueError("Pression hors plage")


# ==========================================
# PUBLICATION DES MESURES
# ==========================================

def calculer_moyenne_capteurs(donnees):

    honeywell = donnees["honeywell"]
    mpx = donnees["mpx2050dp"]

    donnees["pression_moyenne_mbar"] = None
    donnees["ecart_capteurs_mbar"] = None
    donnees["moyenne_valide"] = False
    donnees["erreur_moyenne"] = None

    if not honeywell["valide"] and not mpx["valide"]:
        donnees["erreur_moyenne"] = "CAPTEURS_INDISPONIBLES"
        return donnees

    if not honeywell["valide"]:
        donnees["erreur_moyenne"] = "HONEYWELL_INDISPONIBLE"
        return donnees

    if not mpx["valide"]:
        donnees["erreur_moyenne"] = "MPX_INDISPONIBLE"
        return donnees

    ph = honeywell["pression_mbar"]
    pm = mpx["pression_mbar"]

    donnees["pression_moyenne_mbar"] = round(
        (ph + pm) / 2.0, 3
    )

    donnees["ecart_capteurs_mbar"] = round(
        abs(ph - pm), 3
    )

    donnees["moyenne_valide"] = True

    return donnees


def publier_mesures_reelles(mesures):

    if not isinstance(mesures, dict):
        raise ValueError("Mesures incorrectes")

    honeywell = mesures.get("honeywell")
    mpx = mesures.get("mpx2050dp")

    verifier_capteur(honeywell)
    verifier_capteur(mpx)

    donnees = {

        "source": "ATMEGA",

        "date_reception": time.time(),

        "honeywell": {
            "adc": honeywell["adc"],
            "pression_mbar": honeywell["pression_mbar"],
            "valide": honeywell["valide"],
            "etalonne": False
        },

        "mpx2050dp": {
            "adc": mpx["adc"],
            "pression_mbar": mpx["pression_mbar"],
            "valide": mpx["valide"],
            "etalonne": False
        }
    }

    # Ecriture atomique pour eviter
    # qu'un lecteur voie un JSON incomplet.

    calculer_moyenne_capteurs(donnees)

    temporaire = FICHIER_ETAT.with_suffix(".tmp")

    with open(temporaire, "w") as f:

        json.dump(donnees, f, indent=4)

        f.flush()

        os.fsync(f.fileno())

    os.replace(temporaire, FICHIER_ETAT)


# ==========================================
# LECTURE DES MESURES
# ==========================================

def lire_mesures_reelles():

    try:

        with open(FICHIER_ETAT, "r") as f:
            donnees = json.load(f)

        if donnees.get("source") != "ATMEGA":
            return None

        age = (
            time.time()
            - donnees["date_reception"]
        )

        # Refuser une mesure ancienne
        # ou une date incoherente.

        if age < 0 or age > TIMEOUT_MESURES:
            return None

        verifier_capteur(donnees["honeywell"])
        verifier_capteur(donnees["mpx2050dp"])

        return calculer_moyenne_capteurs(donnees)

    except (
        OSError,
        ValueError,
        TypeError,
        KeyError
    ):

        return None


# ==========================================
# INVALIDATION DES MESURES
# ==========================================

def invalider_mesures_reelles():

    try:
        FICHIER_ETAT.unlink(missing_ok=True)

    except OSError:
        pass

