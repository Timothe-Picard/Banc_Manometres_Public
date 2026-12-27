#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# SURVEILLANCE COMMUNICATION ATMEGA1284
# VERSION 0.1
# ==========================================

import time


class SurveillanceCommunication:

    def __init__(self, timeout=0.5):

        self.timeout = timeout
        self.derniere_reception = None
        self.derniere_mesure = None

    def recevoir(self, mesure):

        if mesure is None:
            return

        self.derniere_mesure = mesure
        self.derniere_reception = time.monotonic()

    def communication_active(self):

        if self.derniere_reception is None:
            return False

        age = (
            time.monotonic()
            - self.derniere_reception
        )

        return age <= self.timeout

    def lire_pression(self):

        if not self.communication_active():
            return None

        if self.derniere_mesure is None:
            return None

        return self.derniere_mesure.get(
            "pression_moyenne"
        )


# ==========================================
# TEST
# ==========================================

if __name__ == "__main__":

    surveillance = SurveillanceCommunication(
        timeout=0.5
    )

    print()
    print("=====================================")
    print("TEST SURVEILLANCE COMMUNICATION")
    print("=====================================")
    print()

    print(
        "Avant reception :",
        surveillance.communication_active()
    )

    # Reception d'une mesure fictive

    surveillance.recevoir({
        "pression_moyenne": 150.0
    })

    print(
        "Apres reception :",
        surveillance.communication_active()
    )

    print(
        "Pression disponible :",
        surveillance.lire_pression(),
        "mbar"
    )

    # Simuler une perte de communication

    print()
    print("Simulation perte de communication...")

    time.sleep(0.7)

    print(
        "Communication active :",
        surveillance.communication_active()
    )

    print(
        "Pression apres perte :",
        surveillance.lire_pression()
    )

    # Reprise de communication

    surveillance.recevoir({
        "pression_moyenne": 151.2
    })

    print()
    print(
        "Communication retablie :",
        surveillance.communication_active()
    )

    print(
        "Nouvelle pression :",
        surveillance.lire_pression(),
        "mbar"
    )

    assert surveillance.communication_active()
    assert surveillance.lire_pression() == 151.2

    print()
    print("TEST SURVEILLANCE : OK")
