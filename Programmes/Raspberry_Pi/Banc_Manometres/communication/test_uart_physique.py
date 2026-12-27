#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# TEST UART PHYSIQUE - RASPBERRY PI 2
# ==========================================

import serial
import time

PORT = "/dev/serial0"
BAUDRATE = 9600

MESSAGE = b"BANC_MANOMETRES_TEST_UART\n"

print()
print("=====================================")
print("TEST UART PHYSIQUE - RASPBERRY PI")
print("=====================================")
print()

try:

    with serial.Serial(
        port=PORT,
        baudrate=BAUDRATE,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=2,
        write_timeout=2
    ) as uart:

        # Nettoyer les anciens messages
        uart.reset_input_buffer()
        uart.reset_output_buffer()

        time.sleep(0.1)

        print("Port :", PORT)
        print("Vitesse :", BAUDRATE, "bauds")
        print()

        print("MESSAGE ENVOYE :")
        print(MESSAGE.decode().strip())
        print()

        # Transmission
        uart.write(MESSAGE)
        uart.flush()

        # Reception par le fil de bouclage
        reception = uart.readline()

        print("MESSAGE RECU :")

        if reception:
            print(
                reception.decode(
                    "utf-8",
                    errors="replace"
                ).strip()
            )
        else:
            print("AUCUN MESSAGE RECU")

        print()

        if reception == MESSAGE:

            print("==============================")
            print("COMMUNICATION UART : OK")
            print("==============================")

        else:

            print("==============================")
            print("COMMUNICATION UART : ECHEC")
            print("==============================")

except serial.SerialException as erreur:

    print("ERREUR PORT SERIE :", erreur)

print()
print("AUCUN ATMEGA CONNECTE")
print("AUCUNE SORTIE MATERIELLE COMMANDEE")
