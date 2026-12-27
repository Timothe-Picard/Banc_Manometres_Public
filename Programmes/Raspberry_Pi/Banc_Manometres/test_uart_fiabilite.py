#!/usr/bin/env python3

import serial
import time
from datetime import datetime

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# TEST DE FIABILITE UART V0.1
# ==========================================

PORT = "/dev/serial0"
BAUDRATE = 4800
DUREE_TEST = 300

MESSAGE_ATTENDU = "ATMEGA1284_READY"

def main():

    corrects = 0
    incorrects = 0
    dernier_message = None
    intervalles = []

    print("=" * 50)
    print("BANC DE MANOMETRES - TEST UART")
    print("=" * 50)
    print("Duree du test : 300 secondes")
    print("Vitesse       : 4800 bauds")
    print("Message       :", MESSAGE_ATTENDU)
    print("=" * 50)

    try:
        with serial.Serial(
            PORT,
            BAUDRATE,
            timeout=0.2
        ) as uart:

            uart.reset_input_buffer()

            debut = time.monotonic()
            prochaine_ligne = debut + 10

            while time.monotonic() - debut < DUREE_TEST:

                donnees = uart.readline()

                if donnees:

                    maintenant = time.monotonic()

                    message = donnees.decode(
                        "utf-8",
                        errors="replace"
                    ).strip()

                    if message == MESSAGE_ATTENDU:

                        corrects += 1

                        if dernier_message is not None:
                            intervalles.append(
                                maintenant - dernier_message
                            )

                        dernier_message = maintenant

                    else:

                        incorrects += 1

                        print(
                            "[ERREUR]",
                            datetime.now().strftime("%H:%M:%S"),
                            repr(message)
                        )

                if time.monotonic() >= prochaine_ligne:

                    ecoule = int(time.monotonic() - debut)

                    print(
                        f"[{ecoule:3d}s] "
                        f"Corrects : {corrects} | "
                        f"Incorrects : {incorrects}"
                    )

                    prochaine_ligne += 10

            total = corrects + incorrects

            taux = (
                corrects / total * 100
                if total > 0 else 0
            )

            print()
            print("=" * 50)
            print("RESULTATS DU TEST UART")
            print("=" * 50)

            print("Messages corrects   :", corrects)
            print("Messages incorrects :", incorrects)
            print("Total recus         :", total)
            print(f"Taux de reussite    : {taux:.2f} %")

            if intervalles:

                moyenne = sum(intervalles) / len(intervalles)

                print(f"Intervalle moyen    : {moyenne:.3f} s")
                print(f"Intervalle minimum  : {min(intervalles):.3f} s")
                print(f"Intervalle maximum  : {max(intervalles):.3f} s")

            print("=" * 50)

    except serial.SerialException as erreur:

        print("ERREUR UART :", erreur)

    except KeyboardInterrupt:

        print()
        print("Test interrompu par utilisateur.")


if __name__ == "__main__":
    main()
