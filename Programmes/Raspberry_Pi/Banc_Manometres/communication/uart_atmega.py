#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# ==========================================
#
# COMMUNICATION UART ATMEGA1284 - V1.3
#
# Raspberry Pi 2 <--> ATmega1284
#
# UART : 4800 bauds - 8N1
#
# Fonctions :
# - Detection de l'ATmega
# - Surveillance de la communication
# - Detection des deconnexions
# - Reconnexion automatique
# - Reception des mesures reelles
# - Verification des trames MES
# - Gestion des capteurs indisponibles
#
# Aucune commande materielle.
# Aucune pression simulee.
#
# ==========================================

import serial
import time
import signal

# INTEGRATION_GESTIONNAIRE_ZERO_V1
from gestionnaire_zero import GestionnaireZero

from etat_uart import publier_etat_uart
from etat_mesures_reelles import (
    publier_mesures_reelles,
    invalider_mesures_reelles
)


# ==========================================
# CONFIGURATION
# ==========================================

PORT = "/dev/serial0"

BAUDRATE = 4800

MESSAGE_READY = "ATMEGA1284_READY"

TIMEOUT_COMMUNICATION = 3.0

fonctionnement = True


# ==========================================
# GESTION DES SIGNAUX
# ==========================================

def arreter_service(signum, frame):

    global fonctionnement

    fonctionnement = False


signal.signal(signal.SIGINT, arreter_service)
signal.signal(signal.SIGTERM, arreter_service)


# ==========================================
# DECODAGE DES MESURES
# ==========================================

def decoder_mesures(message):

    parties = message.split(",")

    if len(parties) != 7:
        raise ValueError("Nombre de champs incorrect")

    if parties[0] != "MES":
        raise ValueError("Type de message incorrect")

    try:

        h_adc = int(parties[1])
        h_pression = int(parties[2])
        h_valide = int(parties[3])

        m_adc = int(parties[4])
        m_pression = int(parties[5])
        m_valide = int(parties[6])

    except ValueError:
        raise ValueError("Valeur numerique incorrecte")

    # Verification des valeurs ADC

    if not (0 <= h_adc <= 1023):
        raise ValueError("ADC Honeywell hors plage")

    if not (0 <= m_adc <= 1023):
        raise ValueError("ADC MPX2050DP hors plage")

    # Verification des indicateurs de validite

    if h_valide not in (0, 1):
        raise ValueError("Validite Honeywell incorrecte")

    if m_valide not in (0, 1):
        raise ValueError("Validite MPX2050DP incorrecte")

    # Les pressions sont transmises en centiemes
    # de mbar par l'ATmega.

    pression_h = None
    pression_m = None

    if h_valide == 1:
        pression_h = h_pression / 100.0

    if m_valide == 1:
        pression_m = m_pression / 100.0

    return {

        "honeywell": {
            "adc": h_adc,
            "pression_mbar": pression_h,
            "valide": bool(h_valide)
        },

        "mpx2050dp": {
            "adc": m_adc,
            "pression_mbar": pression_m,
            "valide": bool(m_valide)
        }
    }


# ==========================================
# COMMUNICATION ATMEGA1284
# ==========================================

from gestionnaire_simulation import GestionnaireSimulation
from gestionnaire_manuel import GestionnaireManuel
from gestionnaire_regulation import GestionnaireRegulation

class CommunicationATmega:

    def __init__(self):

        self.uart = None

        self.connecte = False

        self.derniere_reception = None

        self.messages_corrects = 0

        self.messages_incorrects = 0

        self.mesures_recues = 0

        self.dernieres_mesures = None

        # Gestionnaire de mise a zero
        self.gestionnaire_zero = GestionnaireZero()
        self.gestionnaire_manuel = GestionnaireManuel()
        self.gestionnaire_regulation = GestionnaireRegulation()
        self.gestionnaire_simulation = GestionnaireSimulation()
        self.tampon_reception = b""
        self.abandon_reception = False

    # ======================================
    # OUVERTURE UART
    # ======================================

    def ouvrir(self):

        print()
        print("======================================")
        print("COMMUNICATION UART ATMEGA1284 - V1.3")
        print("======================================")
        print("Port :", PORT)
        print("Vitesse :", BAUDRATE, "bauds")
        print("Format : 8N1")
        print("Timeout :", TIMEOUT_COMMUNICATION, "s")
        print("======================================")
        print(flush=True)

        self.uart = serial.Serial(

            port=PORT,
            baudrate=BAUDRATE,

            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,

            timeout=0.2
        )

        self.uart.reset_input_buffer()

        # Au demarrage, aucune connexion valide.

        publier_etat_uart(False)
        invalider_mesures_reelles()

        print("Port UART ouvert.", flush=True)
        print("Attente de l'ATmega1284...", flush=True)

    # ======================================
    # RECEPTION UART
    # ======================================

    def recevoir(self):

        fragment = self.uart.readline(192)

        if not fragment:
            return

        if self.abandon_reception:
            if fragment.endswith(b"\n"):
                self.abandon_reception = False
            return

        self.tampon_reception += fragment

        if len(self.tampon_reception) > 192:
            self.tampon_reception = b""
            self.abandon_reception = not fragment.endswith(b"\n")
            return

        if not fragment.endswith(b"\n"):
            return

        donnees = self.tampon_reception
        self.tampon_reception = b""

        if self.gestionnaire_regulation.traiter_reponse(donnees):
            return
        
        if self.gestionnaire_manuel.traiter_reponse(donnees):
            return

        if self.gestionnaire_simulation.traiter_reponse(donnees):
            return

        if not donnees:
            return

        message = donnees.decode(
            "utf-8",
            errors="replace"
        ).strip()

        # ----------------------------------
        # REPONSES DE MISE A ZERO
        # ----------------------------------

        if self.gestionnaire_zero.traiter_reponse(message):
            print(
                "[UART] Reponse mise a zero :",
                message,
                flush=True
            )
            return

        # MESSAGE DE PRESENCE
        # ----------------------------------

        if message == MESSAGE_READY:

            self.messages_corrects += 1

            self.derniere_reception = time.monotonic()

            publier_etat_uart(

                True,
                self.messages_corrects,
                self.messages_incorrects
            )

            if not self.connecte:

                self.connecte = True

                print()
                print("[UART] ATMEGA1284 CONNECTE")
                print("[UART] Communication active")
                print(flush=True)

            return

        # ----------------------------------
        # MESSAGE DE MESURES
        # ----------------------------------

        if message.startswith("MES,"):

            try:

                mesures = decoder_mesures(message)

            except ValueError as erreur:

                self.messages_incorrects += 1

                print(
                    "[UART] Trame MES invalide :",
                    erreur,
                    flush=True
                )

                return

            self.messages_corrects += 1
            self.mesures_recues += 1

            self.dernieres_mesures = mesures

            # Publication pour le TFT et le Web.
            # Une pression invalide reste a None.

            publier_mesures_reelles(mesures)

            # Affichage des mesures reelles

            honeywell = mesures["honeywell"]
            mpx = mesures["mpx2050dp"]

            print()
            print("[MESURES REELLES]")

            print(
                "Honeywell ADC :",
                honeywell["adc"]
            )

            if honeywell["valide"]:

                print(
                    "Honeywell pression :",
                    f'{honeywell["pression_mbar"]:.2f} mbar'
                )

            else:

                print("Honeywell : INDISPONIBLE")

            print(
                "MPX2050DP ADC :",
                mpx["adc"]
            )

            if mpx["valide"]:

                print(
                    "MPX2050DP pression :",
                    f'{mpx["pression_mbar"]:.2f} mbar'
                )

            else:

                print("MPX2050DP : INDISPONIBLE")

            print(flush=True)

            return

        # ----------------------------------
        # MESSAGE INCONNU
        # ----------------------------------

        self.messages_incorrects += 1

        print(
            "[UART] Message non reconnu :",
            repr(message),
            flush=True
        )

    # ======================================
    # SURVEILLANCE COMMUNICATION
    # ======================================

    def surveiller(self):

        if self.derniere_reception is None:
            return

        age = (
            time.monotonic()
            - self.derniere_reception
        )

        if age > TIMEOUT_COMMUNICATION:

            if self.connecte:

                self.connecte = False

                self.gestionnaire_regulation.invalider("COMMUNICATION_UART_PERDUE")
                self.gestionnaire_manuel.invalider("COMMUNICATION_UART_PERDUE")

                self.gestionnaire_simulation.invalider(
                    "COMMUNICATION_UART_PERDUE"
                )

                # GESTION_PERTE_UART_ZERO_V1
                # Terminer toute calibration
                # en attente de confirmation.

                self.gestionnaire_zero.annuler_sur_perte_uart(
                    "COMMUNICATION_UART_PERDUE"
                )

                self.dernieres_mesures = None
                invalider_mesures_reelles()

                publier_etat_uart(

                    False,
                    self.messages_corrects,
                    self.messages_incorrects
                )

                print()
                print("[UART] COMMUNICATION PERDUE")
                print("[UART] ATmega1284 deconnecte")
                print(flush=True)

    # ======================================
    # FERMETURE UART
    # ======================================

    def fermer(self):

        self.gestionnaire_regulation.fermer(self.uart)
        self.gestionnaire_manuel.fermer(self.uart)

        self.gestionnaire_simulation.invalider(
            "SERVICE_UART_ARRETE"
        )

        # Ne jamais laisser une demande
        # active apres fermeture du service.

        self.gestionnaire_zero.annuler_sur_perte_uart(
            "SERVICE_UART_ARRETE"
        )

        self.dernieres_mesures = None
        invalider_mesures_reelles()

        publier_etat_uart(

            False,
            self.messages_corrects,
            self.messages_incorrects
        )

        if self.uart is not None:

            self.uart.close()

            print("Port UART ferme.", flush=True)


# ==========================================
# PROGRAMME PRINCIPAL
# ==========================================

def main():

    communication = CommunicationATmega()

    try:

        # RECUPERATION_UART_ACTIVE_V1
        # Recuperer les commandes interrompues
        # AVANT l'ouverture et le traitement UART.

        reprise = (
            communication.gestionnaire_zero
            .recuperer_commande_interrompue()
        )

        print(
            "[UART] Recuperation au demarrage :",
            reprise,
            flush=True
        )

        communication.ouvrir()

        while fonctionnement:

            communication.recevoir()
            communication.surveiller()

            communication.gestionnaire_regulation.actualiser(
                communication.uart, communication.connecte
            )
            
            communication.gestionnaire_manuel.actualiser(
                communication.uart, communication.connecte
            )

            communication.gestionnaire_simulation.actualiser(
                communication.uart,
                communication.connecte
            )

            gestionnaire = communication.gestionnaire_zero

            gestionnaire.verifier_timeout()

            demande = gestionnaire.verifier_demande()

            if demande is not None and communication.connecte:

                # VERROU_UART_ZERO_V1
                # Ne jamais envoyer la commande
                # si le verrou est refuse.

                autorisation = gestionnaire.marquer_en_cours(
                    demande
                )

                if autorisation is True:

                    try:

                        communication.uart.write(
                            (demande["commande"] + "\n").encode("ascii")
                        )

                        communication.uart.flush()

                        print(
                            f'[UART] {demande["commande"]} envoye',
                            flush=True
                        )

                    except Exception:

                        # En cas d'erreur d'envoi,
                        # arreter le suivi de la commande.
                        # Ne jamais renvoyer automatiquement.

                        gestionnaire.enregistrer_resultat(
                            gestionnaire.identifiant,
                            "ERREUR",
                            "ECHEC_ENVOI_UART"
                        )

                        gestionnaire.identifiant = None
                        gestionnaire.date_envoi = None

                        gestionnaire.liberer_verrou()

                        raise

                else:

                    print(
                        "[UART] Mise a zero refusee : "
                        "verrou indisponible",
                        flush=True
                    )

    except serial.SerialException as erreur:

        print(
            "[UART] Erreur de communication :",
            erreur,
            flush=True
        )

        # Permet au service systemd de redemarrer
        # apres une erreur serie.

        raise

    except Exception as erreur:

        print(
            "[UART] Erreur inattendue :",
            erreur,
            flush=True
        )

        raise

    finally:

        communication.fermer()

        print()
        print("======================================")
        print("BILAN COMMUNICATION UART")
        print("======================================")

        print(
            "Messages corrects :",
            communication.messages_corrects
        )

        print(
            "Messages incorrects :",
            communication.messages_incorrects
        )

        print(
            "Trames MES recues :",
            communication.mesures_recues
        )

        print("======================================")
        print(flush=True)


if __name__ == "__main__":

    main()

