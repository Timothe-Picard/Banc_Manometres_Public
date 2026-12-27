#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# COMMUNICATION RASPBERRY PI / ATMEGA1284
# PROTOCOLE V0.1 - SIMULATION
# ==========================================

import json
import math


# ==========================================
# VALIDATION DES MESURES
# ==========================================

def nombre_valide(valeur):

    return (
        type(valeur) in (int, float)
        and math.isfinite(valeur)
    )


def decoder_message(message):

    try:

        if isinstance(message, bytes):
            message = message.decode("utf-8")

        donnees = json.loads(message)

        if not isinstance(donnees, dict):
            raise ValueError("Format incorrect")

        if donnees.get("type") != "MESURES":
            raise ValueError("Type de message incorrect")

        p1 = donnees.get("pression_1")
        p2 = donnees.get("pression_2")

        if not nombre_valide(p1):
            raise ValueError("Capteur 1 invalide")

        if not nombre_valide(p2):
            raise ValueError("Capteur 2 invalide")

        # Plage de validation provisoire :
        # elle n'est pas une securite materielle.
        if not -10 <= p1 <= 350:
            raise ValueError("Capteur 1 hors plage")

        if not -10 <= p2 <= 350:
            raise ValueError("Capteur 2 hors plage")

        pompe = donnees.get("pompe")

        if type(pompe) is not bool:
            raise ValueError("Etat pompe invalide")

        etat = donnees.get("etat")

        if etat not in ("ATTENTE", "REGULATION", "DEFAUT"):
            raise ValueError("Etat systeme invalide")

        return {
            "pression_1": float(p1),
            "pression_2": float(p2),
            "pression_moyenne": round(
                (p1 + p2) / 2, 2
            ),
            "pompe": pompe,
            "etat": etat
        }

    except (
        ValueError,
        TypeError,
        UnicodeError,
        json.JSONDecodeError
    ) as erreur:

        print("MESSAGE REJETE :", erreur)

        return None


# ==========================================
# TEST DU PROTOCOLE
# ==========================================

if __name__ == "__main__":

    print()
    print("=====================================")
    print("COMMUNICATION PI / ATMEGA1284")
    print("TEST DU PROTOCOLE V0.1")
    print("=====================================")

    message_test = {
        "type": "MESURES",
        "pression_1": 149.8,
        "pression_2": 150.2,
        "pompe": False,
        "etat": "ATTENTE"
    }

    message_json = json.dumps(message_test)

    print()
    print("MESSAGE RECU :")
    print(message_json)

    resultat = decoder_message(message_json)

    if resultat is None:
        raise SystemExit("ECHEC DU TEST")

    print()
    print("MESURES DECODEES :")
    print()

    print(
        "Capteur 1 :",
        resultat["pression_1"],
        "mbar"
    )

    print(
        "Capteur 2 :",
        resultat["pression_2"],
        "mbar"
    )

    print(
        "Moyenne :",
        resultat["pression_moyenne"],
        "mbar"
    )

    print(
        "Pompe :",
        "MARCHE" if resultat["pompe"] else "ARRET"
    )

    print(
        "Etat :",
        resultat["etat"]
    )

    print()
    print("TEST MESSAGE INVALIDE :")

    mauvais_message = (
        '{"type":"MESURES","pression_1":999,'
        '"pression_2":150,"pompe":false,'
        '"etat":"ATTENTE"}'
    )

    erreur = decoder_message(mauvais_message)

    assert erreur is None

    print()
    print("TESTS TERMINES AVEC SUCCES")
    print()
    print("AUCUNE COMMUNICATION MATERIELLE")
    print("AUCUNE SORTIE COMMANDEE")
