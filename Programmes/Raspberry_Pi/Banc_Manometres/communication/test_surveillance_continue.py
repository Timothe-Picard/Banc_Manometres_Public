#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# TEST COMMUNICATION + SURVEILLANCE
# VERSION 0.1 - SIMULATION
# ==========================================

import json
import os
import selectors
import subprocess
import sys
import time

from pathlib import Path

from protocole import decoder_message
from surveillance import SurveillanceCommunication


FREQUENCE_HZ = 10
TIMEOUT = 0.5


# ==========================================
# SIMULATEUR ATMEGA
# ==========================================

def simulateur():

    for numero in range(50):

        # Coupure de communication apres
        # 20 messages, pendant 1 seconde.

        if numero == 20:
            time.sleep(1.0)

        pression = 100.0 + numero

        message = {
            "type": "MESURES",
            "pression_1": pression + 0.2,
            "pression_2": pression - 0.2,
            "pompe": False,
            "etat": "ATTENTE"
        }

        print(
            json.dumps(message),
            flush=True
        )

        time.sleep(0.1)


# ==========================================
# RECEPTEUR RASPBERRY PI
# ==========================================

def reception():

    print()
    print("=====================================")
    print("BANC DE MANOMETRES")
    print("TEST COMMUNICATION AVEC COUPURE")
    print("=====================================")
    print()

    surveillance = SurveillanceCommunication(
        timeout=TIMEOUT
    )

    programme = Path(__file__).resolve()

    processus = subprocess.Popen(
        [
            sys.executable,
            str(programme),
            "--simulateur"
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0
    )

    selecteur = selectors.DefaultSelector()

    selecteur.register(
        processus.stdout,
        selectors.EVENT_READ
    )

    tampon = b""
    messages = 0

    etat_precedent = False
    coupure_detectee = False
    reprise_detectee = False

    debut = time.monotonic()

    try:

        while True:

            evenements = selecteur.select(
                timeout=0.05
            )

            fin_flux = False

            for cle, _ in evenements:

                bloc = os.read(
                    cle.fileobj.fileno(),
                    4096
                )

                if not bloc:
                    fin_flux = True
                    break

                tampon += bloc

                while b"\n" in tampon:

                    ligne, tampon = tampon.split(
                        b"\n", 1
                    )

                    mesure = decoder_message(
                        ligne
                    )

                    if mesure is None:
                        continue

                    surveillance.recevoir(
                        mesure
                    )

                    messages += 1

                    # Detecter la reprise apres
                    # une coupure deja constatee.

                    if coupure_detectee:
                        reprise_detectee = True

            actif = surveillance.communication_active()

            if actif != etat_precedent:

                temps = time.monotonic() - debut

                if actif:

                    print(
                        f"[{temps:.1f} s] "
                        "COMMUNICATION ACTIVE"
                    )

                    if coupure_detectee:
                        print(
                            "         COMMUNICATION "
                            "RETABLIE"
                        )

                else:

                    print(
                        f"[{temps:.1f} s] "
                        "COMMUNICATION PERDUE"
                    )

                    print(
                        "         PRESSION :",
                        surveillance.lire_pression()
                    )

                    coupure_detectee = True

                etat_precedent = actif

            if fin_flux:
                break

        code_retour = processus.wait(
            timeout=5
        )

    finally:

        selecteur.close()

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
    print("RESULTATS")
    print("=====================================")

    print("Messages recus :", messages)
    print("Coupure detectee :", coupure_detectee)
    print("Reprise detectee :", reprise_detectee)
    print("Code retour :", code_retour)

    assert messages == 50
    assert coupure_detectee
    assert reprise_detectee
    assert code_retour == 0

    print()
    print("TEST COMMUNICATION : OK")
    print("TEST DETECTION COUPURE : OK")
    print("TEST RETABLISSEMENT : OK")
    print()
    print("AUCUNE LIAISON UART PHYSIQUE")
    print("AUCUNE SORTIE MATERIELLE ACTIVE")


if __name__ == "__main__":

    if "--simulateur" in sys.argv:
        simulateur()
    else:
        reception()
