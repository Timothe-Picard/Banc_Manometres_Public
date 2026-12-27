#!/usr/bin/env python3
# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# ACQUISITION REELLE V1.0
# ==========================================

import argparse
import csv
import math
import signal
import sys
import time

from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(RACINE))

from communication.etat_uart import lire_etat_uart
from communication import suivi_acquisition as suivi

# VERROU_ACQUISITION_V1
from communication.verrou_operations import (
    VerrouOperation,
    OperationOccupee
)
from communication.etat_mesures_reelles import lire_mesures_reelles


DOSSIER_DONNEES = RACINE / "donnees"

PERIODE_S = 1.0

arret_demande = False


def demander_arret(signum, frame):
    global arret_demande
    arret_demande = True


signal.signal(signal.SIGINT, demander_arret)
signal.signal(signal.SIGTERM, demander_arret)


def acquisition(reference, duree, session):

    etat_session = suivi.lire()

    consigne = (
        etat_session.get("consigne")
        if etat_session
        and etat_session.get("id") == session
        else None
    )

    if (
        type(consigne) not in (int, float)
        or not math.isfinite(consigne)
        or not 0 <= consigne <= 300
    ):
        consigne = None


    DOSSIER_DONNEES.mkdir(
        parents=True,
        exist_ok=True
    )

    date_debut = datetime.now().astimezone()

    nom_fichier = (
        "REEL_ACQUISITION_"
        + date_debut.strftime("%Y-%m-%d_%H-%M-%S")
        + "_"
        + reference
        + ".csv"
    )

    chemin = DOSSIER_DONNEES / nom_fichier

    print("====================================")
    print("BANC DE MANOMETRES")
    print("ACQUISITION REELLE")
    print("====================================")
    print("Manometre :", reference)
    print("Frequence : 1 Hz")
    print("Duree     :", duree, "s")
    print("Pompe     : NON COMMANDEE")
    print("Vannes    : NON COMMANDEES")
    print("====================================")
    print(flush=True)

    debut = time.monotonic()

    nombre_mesures = 0
    nombre_valides = 0
    nombre_mpx_valides = 0
    nombre_moyennes_valides = 0
    derniere_reception = None

    with open(
        chemin,
        "x",
        newline="",
        encoding="utf-8"
    ) as fichier:

        writer = csv.writer(fichier)

        writer.writerow([
            "date_heure",
            "temps_s",
            "reference_manometre",
            "source",
            "honeywell_adc",
            "honeywell_mbar",
            "honeywell_valide",
            "honeywell_etalonne",
            "mpx_adc",
            "mpx_mbar",
            "mpx_valide",
            "mpx_etalonne",
            "etat_uart",
            "consigne_mbar",
            "pression_moyenne_mbar",
            "ecart_capteurs_mbar",
            "moyenne_valide",
            "erreur_moyenne"
        ])

        fichier.flush()

        prochain = debut

        while not arret_demande and not suivi.arret_demande(session):

            maintenant = time.monotonic()

            if duree is not None:
                if maintenant - debut >= duree:
                    break

            attente = prochain - maintenant

            if attente > 0:
                time.sleep(min(attente, 0.1))
                continue

            prochain += PERIODE_S

            # Eviter de rattraper artificiellement
            # plusieurs secondes de retard.

            if prochain < time.monotonic():
                prochain = time.monotonic() + PERIODE_S

            uart_connecte = lire_etat_uart()

            mesures = (
                lire_mesures_reelles()
                if uart_connecte else None
            )

            # Ne jamais enregistrer deux fois
            # la meme trame comme deux acquisitions.

            if mesures is not None:

                reception = mesures.get(
                    "date_reception"
                )

                if reception == derniere_reception:
                    continue

                derniere_reception = reception

                honeywell = mesures["honeywell"]
                mpx = mesures["mpx2050dp"]

            else:

                honeywell = None
                mpx = None

            horodatage = (
                datetime.now()
                .astimezone()
                .isoformat(timespec="milliseconds")
            )

            temps_s = time.monotonic() - debut

            h_valide = (
                honeywell is not None
                and honeywell["valide"] is True
                and honeywell["pression_mbar"] is not None
            )

            m_valide = (
                mpx is not None
                and mpx["valide"] is True
                and mpx["pression_mbar"] is not None
            )

            pression_h = (
                honeywell["pression_mbar"]
                if h_valide else None
            )

            pression_m = (
                mpx["pression_mbar"]
                if m_valide else None
            )

            moyenne = (
                mesures.get("pression_moyenne_mbar")
                if mesures else None
            )

            ecart = (
                mesures.get("ecart_capteurs_mbar")
                if mesures else None
            )

            moyenne_valide = (
                mesures is not None
                and mesures.get("moyenne_valide") is True
                and h_valide
                and m_valide
                and type(moyenne) in (int, float)
                and math.isfinite(moyenne)
                and type(ecart) in (int, float)
                and math.isfinite(ecart)
                and ecart >= 0
            )

            if moyenne_valide:
                erreur = ""

            elif not uart_connecte:
                erreur = "UART_INDISPONIBLE"

            elif mesures is None:
                erreur = "MESURES_INDISPONIBLES"

            else:
                erreur = (
                    mesures.get("erreur_moyenne")
                    or "MOYENNE_INDISPONIBLE"
                )

            writer.writerow([
                horodatage,
                f"{temps_s:.3f}",
                reference,
                "ATMEGA" if mesures else "",
                honeywell["adc"] if honeywell else "",
                f"{pression_h:.2f}" if h_valide else "",
                int(h_valide),
                int(honeywell["etalonne"]) if honeywell else "",
                mpx["adc"] if mpx else "",
                f"{pression_m:.2f}" if m_valide else "",
                int(m_valide),
                int(mpx["etalonne"]) if mpx else "",
                int(uart_connecte),
                f"{consigne:.2f}" if consigne is not None else "",
                f"{moyenne:.3f}" if moyenne_valide else "",
                f"{ecart:.3f}" if moyenne_valide else "",
                int(moyenne_valide),
                erreur
            ])

            fichier.flush()

            nombre_mesures += 1

            if h_valide:
                nombre_valides += 1

            if m_valide:
                nombre_mpx_valides += 1

            if moyenne_valide:
                nombre_moyennes_valides += 1

            affichage = (
                f"{pression_h:.2f} mbar"
                if h_valide
                else "INDISPONIBLE"
            )

            print(
                f"{temps_s:7.2f} s | "
                f"Honeywell : {affichage}",
                flush=True
            )

    print()
    print("====================================")
    print("ACQUISITION TERMINEE")
    print("====================================")
    print("Lignes enregistrees :", nombre_mesures)
    print("Mesures Honeywell valides :", nombre_valides)
    print("Mesures MPX valides :", nombre_mpx_valides)
    print("Moyennes valides :", nombre_moyennes_valides)
    print(
        "Moyennes invalides :",
        nombre_mesures - nombre_moyennes_valides
    )
    print("Fichier :", chemin)
    print("====================================")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--reference",
        default="MANO-001"
    )

    parser.add_argument(
        "--duree",
        type=float,
        default=None
    )

    args = parser.parse_args()

    if not (
        args.reference.startswith("MANO-")
        and len(args.reference) == 8
        and args.reference[5:].isdigit()
    ):
        parser.error("Reference invalide")

    if args.duree is not None and args.duree <= 0:
        parser.error("Duree invalide")

    try:

        with VerrouOperation():

            session = suivi.demarrer(args.reference)
            try:
                acquisition(args.reference, args.duree, session)
            finally:
                suivi.terminer()

    except OperationOccupee:

        print(
            "ACQUISITION REFUSEE : "
            "une autre operation utilise le banc.",
            flush=True
        )

        sys.exit(2)
