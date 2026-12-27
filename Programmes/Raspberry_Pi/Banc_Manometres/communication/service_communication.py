#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# SERVICE DE COMMUNICATION V0.1
# MODE DEMONSTRATION UNIQUEMENT
# ==========================================

import argparse
import json
import math
import signal
import time

from protocole import decoder_message
from surveillance import SurveillanceCommunication
from etat_partage import publier_mesures, lire_mesures


FREQUENCE_HZ = 10
INTERVALLE = 1.0 / FREQUENCE_HZ

fonctionnement = True


def arreter_service(signum, frame):
    global fonctionnement

    print(
        "\nDemande d'arret du service...",
        flush=True
    )

    fonctionnement = False


signal.signal(signal.SIGINT, arreter_service)
signal.signal(signal.SIGTERM, arreter_service)


def generer_message_demo(ecoule, consigne):

    pression = consigne * (
        1.0 - math.exp(-ecoule / 7.0)
    )

    return json.dumps({
        "type": "MESURES",
        "pression_1": round(pression + 0.2, 2),
        "pression_2": round(pression - 0.2, 2),
        "pompe": False,
        "etat": "ATTENTE"
    })


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--demo",
        action="store_true",
        help="Autorise explicitement la simulation"
    )

    parser.add_argument(
        "--attente",
        action="store_true",
        help="Demarre sans simulation ni communication materielle"
    )

    parser.add_argument(
        "--duree",
        type=float,
        default=30.0
    )

    parser.add_argument(
        "--uart",
        action="store_true",
        help="Active la communication UART reelle avec l'ATmega1284"
    )

    args = parser.parse_args()

    # Les modes attente et demonstration
    # sont volontairement exclusifs.

    if sum((args.attente, args.demo, args.uart)) > 1:
        parser.error(
            "Choisir un seul mode : --attente, --demo ou --uart"
        )

    if args.uart:

        print("Demarrage du mode UART reel...", flush=True)

        from uart_atmega import main as main_uart

        main_uart()
        return

    if args.attente:

        print()
        print("=====================================")
        print("SERVICE COMMUNICATION - ATTENTE")
        print("=====================================")
        print()
        print("Service demarre : OUI")
        print("Simulation : DESACTIVEE")
        print("Liaison UART : NON CONFIGUREE")
        print("Publication de mesures : DESACTIVEE")
        print("Commande materielle : AUCUNE")
        print()
        print("En attente de l'integration UART...")
        print(flush=True)

        while fonctionnement:
            time.sleep(0.2)

        print(
            "Service arrete proprement.",
            flush=True
        )

        return

    # Les fausses mesures ne sont produites
    # que sur demande explicite.

    if not args.demo:
        parser.error(
            "Utiliser --attente ou --demo"
        )

    if not 0 < args.duree <= 300:
        parser.error(
            "Duree autorisee : 0 a 300 secondes"
        )

    surveillance = SurveillanceCommunication(
        timeout=0.5
    )

    consigne = 200.0

    messages = 0

    debut = time.monotonic()
    prochain_envoi = debut

    print()
    print("=====================================")
    print("SERVICE COMMUNICATION - DEMONSTRATION")
    print("=====================================")
    print()
    print("Source : SIMULATION")
    print("Frequence :", FREQUENCE_HZ, "Hz")
    print("Consigne fictive :", consigne, "mbar")
    print("Duree :", args.duree, "secondes")
    print()

    while fonctionnement:

        maintenant = time.monotonic()
        ecoule = maintenant - debut

        if ecoule >= args.duree:
            break

        message = generer_message_demo(
            ecoule,
            consigne
        )

        mesure = decoder_message(message)

        if mesure is not None:

            surveillance.recevoir(mesure)

            if surveillance.communication_active():

                publier_mesures(
                    mesure,
                    source="SIMULATION"
                )

                messages += 1

                if messages % 10 == 0:

                    print(
                        f"{messages:03d} messages | "
                        f"Pression : "
                        f"{mesure['pression_moyenne']:.1f} mbar",
                        flush=True
                    )

        prochain_envoi += INTERVALLE

        attente = prochain_envoi - time.monotonic()

        if attente > 0:
            time.sleep(attente)

    print()
    print("Service de demonstration arrete.")
    print("Messages publies :", messages)
    print()

    # Aucune nouvelle mesure n'est publiee.
    # Les lecteurs la rejetteront apres 0,5 s.
    print("Les donnees vont devenir perimees.")
    print("Aucune commande materielle effectuee.")


if __name__ == "__main__":
    main()
