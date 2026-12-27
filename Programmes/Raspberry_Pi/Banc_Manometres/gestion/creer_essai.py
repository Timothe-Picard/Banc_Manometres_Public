import json
import math
import uuid

from pathlib import Path
from datetime import datetime

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# GESTION DES ESSAIS - V1.0
# ==========================================

RACINE = Path.home() / "Banc_Manometres"

DOSSIER_ESSAIS = RACINE / "essais"
DOSSIER_DONNEES = RACINE / "donnees"
FICHIER_CONFIG = RACINE / "configuration.json"

DOSSIER_ESSAIS.mkdir(parents=True, exist_ok=True)


def lire_consigne():
    try:
        config = json.loads(
            FICHIER_CONFIG.read_text(encoding="utf-8")
        )

        valeur = config["consigne_mbar"]

        if (
            type(valeur) not in (int, float)
            or not math.isfinite(valeur)
            or not 0 <= valeur <= 300
        ):
            return None

        return float(valeur)

    except (OSError, ValueError, KeyError, TypeError):
        return None


def trouver_derniere_acquisition():

    fichiers = sorted(
        DOSSIER_DONNEES.glob("SIMULATION_ACQUISITION_*.csv"),
        key=lambda f: f.stat().st_mtime,
        reverse=True
    )

    if fichiers:
        return fichiers[0].name

    return None


def creer_essai():

    print()
    print("=====================================")
    print("BANC DE MANOMETRES")
    print("CREATION D'UN ESSAI")
    print("=====================================")
    print()

    reference = input(
        "Reference du manometre : "
    ).strip()

    if not reference:
        print("Erreur : reference obligatoire.")
        return

    operateur = input(
        "Nom de l'operateur : "
    ).strip()

    if not operateur:
        print("Erreur : operateur obligatoire.")
        return

    consigne = lire_consigne()

    acquisition = trouver_derniere_acquisition()

    maintenant = datetime.now().astimezone()

    # Identifiant unique, meme si plusieurs essais
    # sont crees pendant la meme seconde.
    identifiant = (
        "ESSAI-"
        + maintenant.strftime("%Y%m%d-%H%M%S")
        + "-"
        + uuid.uuid4().hex[:8].upper()
    )

    essai = {
        "identifiant": identifiant,
        "reference_manometre": reference,
        "operateur": operateur,
        "date_creation": maintenant.isoformat(
            timespec="seconds"
        ),
        "type_essai": "Verification de pression",
        "consigne_mbar": consigne,
        "duree_s": 30,
        "acquisition_csv": acquisition,
        "statut": "SIMULATION",
        "resultat_verification": "NON EVALUE",
        "observations": ""
    }

    chemin = DOSSIER_ESSAIS / f"{identifiant}.json"
    temporaire = chemin.with_suffix(".json.tmp")

    with open(
        temporaire,
        "w",
        encoding="utf-8"
    ) as fichier:

        json.dump(
            essai,
            fichier,
            indent=4,
            ensure_ascii=False
        )

    temporaire.replace(chemin)

    print()
    print("=====================================")
    print("ESSAI ENREGISTRE")
    print("=====================================")

    print("Identifiant :", identifiant)
    print("Manometre   :", reference)
    print("Operateur   :", operateur)
    print("Consigne    :", consigne, "mbar")
    print("Acquisition :", acquisition)
    print("Statut      : SIMULATION")
    print()
    print("Fiche :", chemin)


if __name__ == "__main__":
    creer_essai()
