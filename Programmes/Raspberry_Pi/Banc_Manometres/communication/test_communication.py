#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# TEST COMMUNICATION CONTINUE
# RASPBERRY PI / ATMEGA1284
# VERSION 0.1 - SIMULATION
# ==========================================

import json
import math
import subprocess
import sys
import time

from pathlib import Path

from protocole import decoder_message


# ==========================================
# CONFIGURATION
# ==========================================

FREQUENCE_HZ = 10
DUREE_S = 10
CONSIGNE_MBAR = 200

INTERVALLE = 1.0 / FREQUENCE_HZ


# ==========================================
# SIMULATEUR ATMEGA1284
# ==========================================

def simulateur_atmega():

    debut = time.monotonic()
    prochain_envoi = debut

    for numero in range(FREQUENCE_HZ * DUREE_S):

        maintenant = time.monotonic()

        # Montee en pression simulee
        ecoule = maintenant - debut

        pression = CONSIGNE_MBAR * (
            1.0 - math.exp(-ecoule / 3.0)
        )

        # Deux capteurs fictifs
        p1 = pression + 0.2
        p2 = pression - 0.2

        message = {
            "type": "MESURES",
            "pression_1": round(p1, 2),
            "pression_2": round(p2, 2),
            "pompe": False,
            "etat": "ATTENTE"
        }

        # Un message JSON par ligne.
        # Ce flux simule des trames UART,
        # mais utilise ici un tube logiciel.

        print(
            json.dumps(message),
            flush=True
        )

        prochain_envoi += INTERVALLE

        attente = prochain_envoi - time.monotonic()

        if attente > 0:
            time.sleep(attente)


# ==========================================
# RECEPTION RASPBERRY PI
# ==========================================

def reception_raspberry():

    print()
    print("=====================================")
    print("BANC DE MANOMETRES")
    print("SIMULATION ATMEGA1284 -> RASPBERRY PI")
    print("=====================================")
    print()

    print("Frequence :", FREQUENCE_HZ, "Hz")
    print("Duree :", DUREE_S, "secondes")
    print("Consigne :", CONSIGNE_MBAR, "mbar")
    print()

    programme = Path(__file__).resolve()

    processus = subprocess.Popen(
        [
            sys.executable,
            str(programme),
            "--simulateur"
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1
    )

    messages_valides = 0
    messages_rejetes = 0

    try:

        for ligne in processus.stdout:

            donnees = decoder_message(ligne)

            if donnees is None:
                messages_rejetes += 1
                continue

            messages_valides += 1

            # Afficher une mesure sur dix
            # pour ne pas saturer le Terminal.

            if messages_valides % FREQUENCE_HZ == 0:

                print(
                    f"Mesure {messages_valides:03d} | "
                    f"P1 : {donnees['pression_1']:6.1f} mbar | "
                    f"P2 : {donnees['pression_2']:6.1f} mbar | "
                    f"Moyenne : "
                    f"{donnees['pression_moyenne']:6.1f} mbar"
                )

        code_retour = processus.wait(timeout=5)

    finally:

        if processus.poll() is None:
            processus.terminate()

            try:
                processus.wait(timeout=2)
            except subprocess.TimeoutExpired:
                processus.kill()
                processus.wait()

        processus.stdout.close()

    print()
    print("=====================================")
    print("RESULTATS DU TEST")
    print("=====================================")

    print("Messages valides :", messages_valides)
    print("Messages rejetes :", messages_rejetes)
    print("Code retour simulateur :", code_retour)

    if (
        messages_valides == FREQUENCE_HZ * DUREE_S
        and messages_rejetes == 0
        and code_retour == 0
    ):

        print()
        print("COMMUNICATION SIMULEE : OK")

    else:

        print()
        print("COMMUNICATION SIMULEE : ECHEC")
        raise SystemExit(1)

    print()
    print("AUCUNE LIAISON UART PHYSIQUE")
    print("AUCUNE SORTIE MATERIELLE ACTIVE")


# ==========================================
# PROGRAMME PRINCIPAL
# ==========================================

if __name__ == "__main__":

    if "--simulateur" in sys.argv:
        simulateur_atmega()
    else:
        reception_raspberry()
