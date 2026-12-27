import csv
import json
import math
import random
import time

from datetime import datetime
from pathlib import Path

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# ACQUISITION SIMULEE - VERSION 1.0
# ==========================================

DOSSIER_PROJET = Path.home() / "Banc_Manometres"
DOSSIER_DONNEES = DOSSIER_PROJET / "donnees"
FICHIER_CONFIG = DOSSIER_PROJET / "configuration.json"

# PARAMETRES D'ACQUISITION
FREQUENCE_HZ = 10
DUREE_SECONDES = 30

PERIODE = 1.0 / FREQUENCE_HZ

DOSSIER_DONNEES.mkdir(
    parents=True,
    exist_ok=True
)


# ==========================================
# LECTURE DE LA CONSIGNE
# ==========================================

def lire_consigne():

    try:
        with open(FICHIER_CONFIG, "r") as f:
            config = json.load(f)

        valeur = config["consigne_mbar"]

        if type(valeur) not in (int, float):
            raise ValueError("Type incorrect")

        if not math.isfinite(valeur):
            raise ValueError("Valeur non finie")

        if not 0 <= valeur <= 300:
            raise ValueError("Consigne invalide")

        return float(valeur)

    except (OSError, ValueError, KeyError, TypeError):

        print("Consigne par defaut : 200 mbar")

        return 200.0


# ==========================================
# SIMULATION DES CAPTEURS
# ==========================================

def simuler_capteurs(temps, consigne):

    # Simulation d'une augmentation progressive
    # de la pression vers la consigne.

    pression_theorique = consigne * (
        1 - math.exp(-temps / 7.0)
    )

    # Petite variation propre a chaque capteur
    bruit_1 = random.uniform(-0.3, 0.3)
    bruit_2 = random.uniform(-0.3, 0.3)

    # Simulation du premier capteur
    capteur_1 = pression_theorique + bruit_1

    # Simulation du second capteur
    capteur_2 = pression_theorique + bruit_2 + 0.15

    # Limites
    capteur_1 = max(0.0, min(300.0, capteur_1))
    capteur_2 = max(0.0, min(300.0, capteur_2))

    return capteur_1, capteur_2


# ==========================================
# PROGRAMME PRINCIPAL
# ==========================================

def acquisition():

    consigne = lire_consigne()

    date_test = datetime.now().strftime(
        "%Y-%m-%d_%H-%M-%S"
    )

    nom_fichier = (
        f"SIMULATION_ACQUISITION_{date_test}.csv"
    )

    chemin = DOSSIER_DONNEES / nom_fichier

    print()
    print("=====================================")
    print("BANC DE MANOMETRES")
    print("ACQUISITION SIMULEE")
    print("=====================================")

    print(f"Consigne : {consigne:.1f} mbar")
    print(f"Frequence : {FREQUENCE_HZ} Hz")
    print(f"Duree : {DUREE_SECONDES} secondes")
    print(f"Fichier : {chemin}")
    print()

    print("Demarrage de l'acquisition...")
    print()

    nombre_points = int(
        DUREE_SECONDES * FREQUENCE_HZ
    )

    with open(
        chemin,
        "w",
        newline="",
        encoding="utf-8"
    ) as fichier:

        writer = csv.writer(fichier)

        # Entete du fichier CSV
        writer.writerow([
            "date_heure",
            "temps_s",
            "capteur_1_mbar",
            "capteur_2_mbar",
            "moyenne_mbar"
        ])

        debut = time.monotonic()

        for i in range(nombre_points):

            # Maintien de la cadence
            prochain_point = debut + i * PERIODE

            attente = prochain_point - time.monotonic()

            if attente > 0:
                time.sleep(attente)

            temps = time.monotonic() - debut

            # Acquisition simulee
            p1, p2 = simuler_capteurs(
                temps,
                consigne
            )

            # Moyenne des deux capteurs
            moyenne = (p1 + p2) / 2.0

            # Horodatage
            date_mesure = datetime.now().isoformat(
                timespec="milliseconds"
            )

            # Enregistrement
            writer.writerow([
                date_mesure,
                round(temps, 3),
                round(p1, 3),
                round(p2, 3),
                round(moyenne, 3)
            ])

            # Affichage toutes les secondes environ
            if i % FREQUENCE_HZ == 0:

                print(
                    f"T={temps:5.1f}s | "
                    f"P1={p1:6.2f} mbar | "
                    f"P2={p2:6.2f} mbar | "
                    f"MOY={moyenne:6.2f} mbar",
                    flush=True
                )

        fichier.flush()

    print()
    print("=====================================")
    print("ACQUISITION TERMINEE")
    print("=====================================")

    print(f"Points enregistres : {nombre_points}")
    print(f"Fichier cree : {chemin}")


if __name__ == "__main__":

    try:
        acquisition()

    except KeyboardInterrupt:
        print()
        print("Acquisition interrompue.")
        print("Les points deja ecrits sont conserves.")
