#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# RECEPTION CONTINUE - SIMULATION V0.1
# ==========================================

import json
import math
import time

from protocole import decoder_message
from surveillance import SurveillanceCommunication
from etat_partage import publier_mesures, lire_mesures


FREQUENCE_HZ = 10
DUREE_S = 10
CONSIGNE_MBAR = 200

surveillance = SurveillanceCommunication(timeout=0.5)


def generer_message(ecoule):

    pression = CONSIGNE_MBAR * (
        1.0 - math.exp(-ecoule / 3.0)
    )

    return json.dumps({
        "type": "MESURES",
        "pression_1": round(pression + 0.2, 2),
        "pression_2": round(pression - 0.2, 2),
        "pompe": False,
        "etat": "ATTENTE"
    })


def main():

    print()
    print("=====================================")
    print("RECEPTION CONTINUE - SIMULATION")
    print("=====================================")
    print()

    debut = time.monotonic()
    messages_valides = 0

    for numero in range(FREQUENCE_HZ * DUREE_S):

        ecoule = time.monotonic() - debut

        # Simulation du message ATmega1284
        message = generer_message(ecoule)

        # Decodage et validation
        mesure = decoder_message(message)

        if mesure is not None:

            surveillance.recevoir(mesure)

            # Publication uniquement si la
            # communication est consideree active.
            if surveillance.communication_active():

                publier_mesures(
                    mesure,
                    source="SIMULATION"
                )

                messages_valides += 1

                if messages_valides % 10 == 0:

                    etat = lire_mesures()

                    if etat is not None:

                        print(
                            f"Message {messages_valides:03d} | "
                            f"P1 : {etat['pression_1_mbar']:.1f} | "
                            f"P2 : {etat['pression_2_mbar']:.1f} | "
                            f"Moyenne : "
                            f"{etat['pression_moyenne_mbar']:.1f} mbar"
                        )

        prochain = debut + (numero + 1) / FREQUENCE_HZ
        attente = prochain - time.monotonic()

        if attente > 0:
            time.sleep(attente)

    print()
    print("=====================================")
    print("RESULTATS")
    print("=====================================")
    print()
    print("Messages publies :", messages_valides)

    assert messages_valides == 100

    print("Publication continue : OK")

    # Ne plus publier de nouvelles mesures.
    print()
    print("Arret de la transmission...")
    time.sleep(0.7)

    assert lire_mesures() is None

    print("Donnees perimees rejetees : OK")

    print()
    print("TEST TERMINE AVEC SUCCES")
    print()
    print("AUCUNE LIAISON UART PHYSIQUE")
    print("AUCUNE SORTIE COMMANDEE")


if __name__ == "__main__":
    main()
