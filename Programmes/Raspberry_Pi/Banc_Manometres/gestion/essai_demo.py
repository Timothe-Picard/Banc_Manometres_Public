import csv
import json
import math
import os
import random
import subprocess
import sys
import time
import uuid

from datetime import datetime
from pathlib import Path

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# GESTION COMPLETE D'UN ESSAI SIMULE
# VERSION 1.0
# ==========================================

RACINE = Path.home() / "Banc_Manometres"

DOSSIER_ESSAIS = RACINE / "essais"
DOSSIER_DONNEES = RACINE / "donnees"

FICHIER_CONFIG = RACINE / "configuration.json"

FREQUENCE_HZ = 10
DUREE_S = 30

PERIODE_S = 1.0 / FREQUENCE_HZ

DOSSIER_ESSAIS.mkdir(parents=True, exist_ok=True)
DOSSIER_DONNEES.mkdir(parents=True, exist_ok=True)


# ==========================================
# LECTURE DE LA CONSIGNE
# ==========================================

def lire_consigne():

    try:
        config = json.loads(
            FICHIER_CONFIG.read_text(encoding="utf-8")
        )

        valeur = config["consigne_mbar"]

        if type(valeur) not in (int, float):
            raise ValueError("Type incorrect")

        if not math.isfinite(valeur):
            raise ValueError("Valeur non finie")

        if not 0 <= valeur <= 300:
            raise ValueError("Consigne hors limites")

        return float(valeur)

    except (OSError, ValueError, KeyError, TypeError):
        raise RuntimeError(
            "Consigne invalide ou introuvable. "
            "Regler d'abord la pression sur le TFT."
        )


# ==========================================
# SIMULATION DES DEUX CAPTEURS
# ==========================================

def simuler_capteurs(temps_s, consigne):

    pression = consigne * (
        1 - math.exp(-temps_s / 7.0)
    )

    bruit_1 = random.uniform(-0.3, 0.3)
    bruit_2 = random.uniform(-0.3, 0.3)

    p1 = pression + bruit_1
    p2 = pression + bruit_2 + 0.15

    p1 = max(0.0, min(300.0, p1))
    p2 = max(0.0, min(300.0, p2))

    return p1, p2


# ==========================================
# SAUVEGARDE ATOMIQUE DE LA FICHE
# ==========================================

def sauvegarder_essai(chemin, essai):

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

        fichier.flush()
        os.fsync(fichier.fileno())

    temporaire.replace(chemin)


# ==========================================
# PROGRAMME PRINCIPAL
# ==========================================

def lancer_essai():

    print()
    print("=====================================")
    print("BANC DE MANOMETRES")
    print("NOUVEL ESSAI SIMULE")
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

    maintenant = datetime.now().astimezone()

    identifiant = (
        "ESSAI-"
        + maintenant.strftime("%Y%m%d-%H%M%S")
        + "-"
        + uuid.uuid4().hex[:8].upper()
    )

    # Le prefixe reste compatible avec
    # notre API web actuelle.

    nom_csv = (
        "SIMULATION_ACQUISITION_"
        + maintenant.strftime("%Y-%m-%d_%H-%M-%S")
        + "_"
        + identifiant
        + ".csv"
    )

    chemin_csv = DOSSIER_DONNEES / nom_csv

    chemin_json = (
        DOSSIER_ESSAIS / f"{identifiant}.json"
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
        "duree_s": DUREE_S,
        "frequence_hz": FREQUENCE_HZ,
        "acquisition_csv": nom_csv,
        "statut": "SIMULATION",
        "resultat_verification": "NON EVALUE",
        "observations": (
            "Acquisition simulee. "
            "Aucune mesure physique realisee."
        ),
        "nombre_points": 0
    }

    print()
    print("=====================================")
    print("PARAMETRES DE L'ESSAI")
    print("=====================================")
    print("Identifiant :", identifiant)
    print("Manometre   :", reference)
    print("Operateur   :", operateur)
    print("Consigne    :", consigne, "mbar")
    print("Frequence   :", FREQUENCE_HZ, "Hz")
    print("Duree       :", DUREE_S, "s")
    print("Mode        : SIMULATION")
    print()

    # Enregistrement initial de la fiche.
    # Elle restera identifiable en cas
    # d'interruption de l'acquisition.

    essai["statut"] = "SIMULATION_EN_COURS"
    sauvegarder_essai(chemin_json, essai)

    nombre_points = 0

    try:

        with open(
            chemin_csv,
            "x",
            newline="",
            encoding="utf-8"
        ) as fichier:

            writer = csv.writer(fichier)

            writer.writerow([
                "date_heure",
                "temps_s",
                "capteur_1_mbar",
                "capteur_2_mbar",
                "moyenne_mbar"
            ])

            debut = time.monotonic()

            nombre_prevu = int(
                DUREE_S * FREQUENCE_HZ
            )

            print("Acquisition en cours...")
            print()

            for i in range(nombre_prevu):

                prochain = debut + i * PERIODE_S

                attente = prochain - time.monotonic()

                if attente > 0:
                    time.sleep(attente)

                temps_s = time.monotonic() - debut

                p1, p2 = simuler_capteurs(
                    temps_s,
                    consigne
                )

                moyenne = (p1 + p2) / 2.0

                horodatage = datetime.now().astimezone().isoformat(
                    timespec="milliseconds"
                )

                writer.writerow([
                    horodatage,
                    round(temps_s, 3),
                    round(p1, 3),
                    round(p2, 3),
                    round(moyenne, 3)
                ])

                nombre_points += 1

                if i % FREQUENCE_HZ == 0:

                    print(
                        f"T={temps_s:5.1f}s | "
                        f"P1={p1:6.2f} | "
                        f"P2={p2:6.2f} | "
                        f"MOY={moyenne:6.2f} mbar",
                        flush=True
                    )

            fichier.flush()
            os.fsync(fichier.fileno())

        essai["statut"] = "SIMULATION"
        essai["nombre_points"] = nombre_points

        sauvegarder_essai(chemin_json, essai)

        print()
        print("=====================================")
        print("ESSAI TERMINE")
        print("=====================================")
        print("Identifiant :", identifiant)
        print("Points      :", nombre_points)
        print("CSV         :", chemin_csv)
        print("Fiche JSON  :", chemin_json)
        print()
        print("Association JSON / CSV : OK")

        # ======================================
        # GENERATION AUTOMATIQUE DU RAPPORT PDF
        # ======================================

        print()
        print("Generation automatique du rapport PDF...")

        generateur = (
            RACINE / "gestion" / "generer_rapport.py"
        )

        resultat = subprocess.run(
            [
                sys.executable,
                str(generateur),
                identifiant
            ],
            capture_output=True,
            text=True,
            timeout=60
        )

        if resultat.returncode == 0:

            print("RAPPORT PDF : GENERE AVEC SUCCES")

        else:

            print("ERREUR GENERATION PDF")
            print(resultat.stdout)
            print(resultat.stderr)

        print()


    except KeyboardInterrupt:

        essai["statut"] = "SIMULATION_INTERROMPUE"
        essai["nombre_points"] = nombre_points
        essai["observations"] = (
            "Acquisition simulee interrompue."
        )

        sauvegarder_essai(chemin_json, essai)

        print()
        print("Acquisition interrompue.")
        print("Points conserves :", nombre_points)

    except Exception:

        essai["statut"] = "SIMULATION_ERREUR"
        essai["nombre_points"] = nombre_points
        essai["observations"] = (
            "Erreur pendant l'acquisition simulee."
        )

        sauvegarder_essai(chemin_json, essai)

        raise


if __name__ == "__main__":

    try:
        lancer_essai()

    except RuntimeError as erreur:
        print("ERREUR :", erreur)
