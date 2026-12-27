#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# ==========================================
#
# TEST UART V0.1
#
# Raspberry Pi 2 <--> ATmega1284
#
# Communication : UART0
# Vitesse       : 4800 bauds
# Format        : 8N1
#
# Fonction :
# Recevoir les messages envoyes par l'ATmega.
#
# Aucune commande envoyee.
# Aucun actionneur commande.
#
# ==========================================

import serial
import time

PORT = "/dev/serial0"
BAUDRATE = 4800

MESSAGE_ATTENDU = "ATMEGA1284_READY"


def main():

    print("======================================")
    print("BANC DE VERIFICATION DES MANOMETRES")
    print("======================================")
    print("TEST COMMUNICATION UART")
    print()
    print("Port :", PORT)
    print("Vitesse :", BAUDRATE, "bauds")
    print("Format : 8N1")
    print()
    print("Attente des messages de l'ATmega...")
    print("Ctrl+C pour quitter")
    print("======================================")

    compteur = 0

    try:

        with serial.Serial(
            port=PORT,
            baudrate=BAUDRATE,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=1
        ) as uart:

            uart.reset_input_buffer()

            while True:

                donnees = uart.readline()

                if not donnees:
                    continue

                message = donnees.decode(
                    "utf-8",
                    errors="replace"
                ).strip()

                compteur += 1

                heure = time.strftime("%H:%M:%S")

                print()
                print("Message numero :", compteur)
                print("Heure :", heure)
                print("Reception :", repr(message))

                if message == MESSAGE_ATTENDU:

                    print("ETAT : ATMEGA CONNECTE")

                else:

                    print("ETAT : MESSAGE NON RECONNU")

    except serial.SerialException as erreur:

        print()
        print("ERREUR UART :", erreur)

    except KeyboardInterrupt:

        print()
        print("======================================")
        print("TEST TERMINE")
        print("Messages recus :", compteur)
        print("======================================")


if __name__ == "__main__":
    main()
