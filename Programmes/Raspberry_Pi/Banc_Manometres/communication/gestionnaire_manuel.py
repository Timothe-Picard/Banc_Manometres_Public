#!/usr/bin/env python3
"""Supervision des essais manuels electriques ATmega V1.5.2.
Seul le service UART ouvre le port. Aucune autorisation automatique.
"""
import fcntl
import math
import time
import uuid
from pathlib import Path
from contextlib import contextmanager

if __package__:
    from .commandes_uart import lire_json, ecrire_json
    from .protocole_regulation import encoder, decoder
    from .verrou_operations import VerrouOperation, OperationOccupee
else:
    from commandes_uart import lire_json, ecrire_json
    from protocole_regulation import encoder, decoder
    from verrou_operations import VerrouOperation, OperationOccupee

DOSSIER = Path(__file__).resolve().parent
FICHIER_COMMANDE = DOSSIER / "commande_manuel.json"
FICHIER_ETAT = DOSSIER / "etat_manuel.json"
FICHIER_SEQUENCE = DOSSIER / "sequence_manuel.json"
VERROU_DEPOT = DOSSIER / "commande_manuel.lock"
SORTIES = {"MAN_POMPE": 1, "MAN_EV1": 2, "MAN_EV2": 4, "MAN_EV3": 8}
COMMANDES = set(SORTIES) | {"MAN_ARM", "MAN_RESET", "MAN_STOP", "MAN_OFF"}
DELAI_COMMANDE = 3.0
DELAI_REPONSE = 1.6
DELAI_QUARANTAINE = 4.0
ETATS = {"VERROUILLE", "AUTORISE", "ACTIF", "DEFAUT"}


@contextmanager
def verrou_depot():
    with VERROU_DEPOT.open("a+") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        yield


def lire_etat():
    d = lire_json(FICHIER_ETAT)
    if not d or not d.get("disponible"):
        return None
    t = d.get("date_reception")
    if type(t) not in (int, float) or not math.isfinite(t):
        return None
    if not 0 <= time.time() - t <= 4.0:
        return None
    return d


def _deposer(nom, source):
    if nom not in COMMANDES or source not in ("TFT", "WEB"):
        raise ValueError("COMMANDE_INTERDITE")
    if nom in ("MAN_ARM", "MAN_RESET") and source != "TFT":
        raise ValueError("AUTORISATION_TFT_OBLIGATOIRE")
    with verrou_depot():
        ancienne = lire_json(FICHIER_COMMANDE)
        if ancienne and ancienne.get("etat") in ("EN_ATTENTE", "EN_COURS"):
            if nom != "MAN_STOP":
                raise ValueError("COMMANDE_EN_COURS")
        if nom in SORTIES or nom == "MAN_OFF":
            e = lire_etat()
            if not e or not e.get("autorise"):
                raise ValueError("NON_AUTORISE")
        d = {"id": uuid.uuid4().hex, "commande": nom, "source": source,
             "date_creation": time.time(), "etat": "EN_ATTENTE"}
        ecrire_json(FICHIER_COMMANDE, d)
        return d["id"]


def autoriser_tft():
    return _deposer("MAN_ARM", "TFT")


def reinitialiser_tft():
    return _deposer("MAN_RESET", "TFT")


def deposer(nom, source="TFT"):
    if nom in ("MAN_ARM", "MAN_RESET"):
        raise ValueError("COMMANDE_RESERVEE_INTERFACE_LOCALE")
    return _deposer(nom, source)


class GestionnaireManuel:
    def __init__(self):
        self.verrou = None
        self.session = False
        self.fin_session = 0.0
        self.identifiant = None
        self.nom = None
        self.date_envoi = 0.0
        self.requete = None
        self.quarantaine = 0.0
        self.prochain = 0.0
        self.stop_requis = True
        self.verifier_stop = False
        self.dernier = None
        self.date_etat = 0.0
        self.sequence = 0
        self.fin_sequence = 0
        self.sequence_ok = True
        with verrou_depot():
            d = lire_json(FICHIER_COMMANDE)
            if d and d.get("etat") in ("EN_ATTENTE", "EN_COURS"):
                d.update(etat="ERREUR", message="SERVICE_REDEMARRE")
                ecrire_json(FICHIER_COMMANDE, d)
        try:
            self.reserver_sequence()
        except (OSError, ValueError, RuntimeError) as e:
            self.sequence_ok = False
            print("[MANUEL] Sequence indisponible :", e, flush=True)
        self.indisponible("INITIALISATION")

    def reserver_sequence(self):
        d = lire_json(FICHIER_SEQUENCE)
        if FICHIER_SEQUENCE.exists() and not d:
            raise ValueError("SEQUENCE_ILLISIBLE")
        ancienne = 0 if d is None else d.get("fin")
        if type(ancienne) is not int or not 0 <= ancienne <= 0xFFFFFFFF:
            raise ValueError("SEQUENCE_INVALIDE")
        debut = max(ancienne, self.sequence, int(time.time()) * 2)
        fin = debut + 128
        if fin > 0xFFFFFFFF:
            raise RuntimeError("SEQUENCE_EPUISEE")
        ecrire_json(FICHIER_SEQUENCE, {"fin": fin})
        self.sequence, self.fin_sequence = debut, fin

    def publier(self, d):
        ecrire_json(FICHIER_ETAT, d)

    def indisponible(self, motif):
        self.dernier = None
        self.date_etat = 0.0
        self.publier({"source": "ATMEGA_MANUEL", "disponible": False,
                      "date_reception": None, "etat": None,
                      "autorise": False, "actif": False,
                      "demande": None, "applique": None, "erreur": motif})

    def liberer(self):
        if self.verrou is not None:
            self.verrou.liberer()
            self.verrou = None

    def acquerir(self):
        if self.verrou is None:
            v = VerrouOperation()
            v.acquerir()
            self.verrou = v

    def resultat(self, etat, message):
        if self.requete is not None:
            with verrou_depot():
                actuel = lire_json(FICHIER_COMMANDE)
                if actuel and actuel.get("id") == self.requete.get("id"):
                    actuel.update(etat=etat, message=message)
                    ecrire_json(FICHIER_COMMANDE, actuel)
            self.requete = None

    def oublier(self):
        self.identifiant = None
        self.nom = None

    def invalider(self, motif):
        self.resultat("ERREUR", motif)
        self.oublier()
        self.session = False
        self.fin_session = 0.0
        self.stop_requis = True
        self.verifier_stop = False
        self.quarantaine = time.monotonic() + DELAI_QUARANTAINE
        self.prochain = time.monotonic() + 0.2
        self.indisponible(motif)

    def envoyer(self, uart, nom):
        if self.sequence >= self.fin_sequence:
            self.reserver_sequence()
        self.sequence += 1
        self.identifiant = f"{self.sequence:08X}"
        self.nom = nom
        self.date_envoi = time.monotonic()
        uart.write(encoder(nom, self.identifiant))
        uart.flush()

    def demande(self, seulement_stop=False):
        with verrou_depot():
            d = lire_json(FICHIER_COMMANDE)
            if not d or d.get("etat") != "EN_ATTENTE":
                return None
            if seulement_stop and d.get("commande") != "MAN_STOP":
                return None
            date = d.get("date_creation")
            if (not isinstance(d.get("id"), str) or
                d.get("commande") not in COMMANDES or
                d.get("source") not in ("TFT", "WEB") or
                type(date) not in (int, float) or not math.isfinite(date) or
                not 0 <= time.time() - date <= DELAI_COMMANDE):
                d.update(etat="ERREUR", message="DEMANDE_INVALIDE_OU_EXPIREE")
                ecrire_json(FICHIER_COMMANDE, d)
                return None
            d["etat"] = "EN_COURS"
            ecrire_json(FICHIER_COMMANDE, d)
            return d

    def traiter_demande(self, uart, d):
        self.requete = d
        nom = d["commande"]
        if nom == "MAN_STOP":
            self.session = False
            self.fin_session = 0.0
            self.stop_requis = True
            self.verifier_stop = False
            self.quarantaine = time.monotonic() + DELAI_QUARANTAINE
            self.indisponible("ARRET_DEMANDE")
            self.envoyer(uart, nom)
            return
        if self.stop_requis:
            self.resultat("ERREUR", "ARRET_OU_INITIALISATION_EN_COURS")
            return
        frais = self.dernier is not None and time.monotonic() - self.date_etat <= 3.0
        if nom in ("MAN_ARM", "MAN_RESET"):
            if d["source"] != "TFT" or self.session or not frais:
                self.resultat("ERREUR", "AUTORISATION_TFT_OU_ETAT_REQUIS")
                return
            if nom == "MAN_ARM" and self.dernier["etat"] != "VERROUILLE":
                self.resultat("ERREUR", "BANC_NON_VERROUILLE")
                return
            if nom == "MAN_RESET" and self.dernier["etat"] not in ("DEFAUT", "VERROUILLE"):
                self.resultat("ERREUR", "RESET_INTERDIT")
                return
            try:
                self.acquerir()
            except OperationOccupee:
                self.resultat("ERREUR", "BANC_OCCUPE")
                return
            self.quarantaine = time.monotonic() + DELAI_QUARANTAINE
        elif not (self.session and self.verrou is not None and frais
                  and self.dernier.get("autorise")):
            self.resultat("ERREUR", "NON_AUTORISE")
            return
        self.indisponible("COMMANDE_EN_COURS")
        self.envoyer(uart, nom)

    def actualiser(self, uart, connecte):
        t = time.monotonic()
        if self.verrou is not None and not self.session and t >= self.quarantaine:
            self.liberer()
        if not connecte or not self.sequence_ok:
            if self.identifiant is not None or self.session:
                self.invalider("UART_INDISPONIBLE")
            d = self.demande()
            if d:
                self.requete = d
                self.resultat("ERREUR", "UART_INDISPONIBLE")
            return
        try:
            d = self.demande(seulement_stop=True)
            if d:
                self.resultat("ERREUR", "STOP_PRIORITAIRE")
                self.oublier()
                self.traiter_demande(uart, d)
                return
            if self.session and t >= self.fin_session:
                self.invalider("AUTORISATION_EXPIREE")
            if self.identifiant is not None:
                if t - self.date_envoi > DELAI_REPONSE:
                    self.invalider("TIMEOUT_REPONSE")
                return
            if self.stop_requis:
                d = self.demande()
                if d:
                    self.requete = d
                    self.resultat("ERREUR", "INITIALISATION_OU_ARRET")
                if t >= self.prochain:
                    self.prochain = t + 2.0
                    self.envoyer(uart, "MAN_STATUS" if self.verifier_stop else "MAN_STOP")
                return
            d = self.demande()
            if d:
                self.traiter_demande(uart, d)
                return
            if t < self.prochain:
                return
            if self.session:
                self.prochain = t + 0.65
                self.envoyer(uart, "MAN_STATUS")
            else:
                self.prochain = t + 2.0
                try:
                    with VerrouOperation():
                        self.envoyer(uart, "MAN_STATUS")
                except OperationOccupee:
                    pass
        except (OSError, ValueError, RuntimeError) as e:
            print("[MANUEL] Erreur :", e, flush=True)
            self.invalider("ERREUR_ENVOI")

    def traiter_reponse(self, donnees):
        if not donnees.startswith((b"MAN_ETAT,", b"REG_ACK,")):
            return False
        try:
            c = decoder(donnees.rstrip(b"\r\n") + b"\n")
        except (ValueError, UnicodeError) as e:
            print("[MANUEL] Trame invalide :", e, flush=True)
            return True
        if len(c) < 2 or self.identifiant is None or c[1] != self.identifiant:
            return c[0] == "MAN_ETAT"
        nom, date = self.nom, self.date_envoi
        self.oublier()
        self.prochain = time.monotonic()
        try:
            if c[0] == "REG_ACK":
                if nom not in COMMANDES:
                    raise ValueError("ACK_INATTENDU")
                if len(c) >= 4 and c[2] == "REFUS":
                    self.resultat("ERREUR", ",".join(c[3:]))
                    if not self.session or nom == "MAN_STOP":
                        self.stop_requis = True
                        self.verifier_stop = nom != "MAN_STOP"
                    return True
                if len(c) != 3 or c[2] != "OK":
                    raise ValueError("ACK_INVALIDE")
                if nom == "MAN_ARM":
                    if self.verrou is None:
                        raise ValueError("VERROU_ABSENT")
                    self.session = True
                    self.fin_session = date + 60.0
                elif nom in ("MAN_STOP", "MAN_RESET"):
                    self.session = False
                    self.stop_requis = True
                    self.verifier_stop = True
                self.resultat("SUCCES", "COMMANDE_ACCEPTEE")
                return True

            if nom != "MAN_STATUS" or len(c) != 9 or c[2] not in ETATS:
                raise ValueError("ETAT_INVALIDE")
            etat = c[2]
            demande, applique, reste, pression, valide = map(int, c[3:8])
            if (demande not in (0, 1, 2, 4, 8) or applique != demande or
                not 0 <= reste <= 5000 or valide not in (0, 1) or
                (etat == "ACTIF") != (applique != 0) or
                (etat != "ACTIF" and reste != 0)):
                raise ValueError("SORTIES_INCOHERENTES")
            if etat in ("ACTIF", "AUTORISE"):
                if not self.session or self.verrou is None or self.stop_requis:
                    self.invalider("AUTORISATION_NON_RECONNUE")
                    return True
                if not valide or c[8] != "-":
                    raise ValueError("MESURE_OU_DEFAUT")
            else:
                self.session = False
                self.fin_session = 0.0
                self.stop_requis = False
                self.verifier_stop = False
                self.liberer()
            d = {"source": "ATMEGA_MANUEL", "disponible": True,
                 "date_reception": time.time(), "etat": etat,
                 "autorise": self.session and etat in ("AUTORISE", "ACTIF"),
                 "actif": etat == "ACTIF", "demande": demande,
                 "applique": applique, "reste_ms": reste,
                 "pression_mbar": pression / 100 if valide else None,
                 "mesure_valide": bool(valide),
                 "defaut": None if c[8] == "-" else c[8], "erreur": None}
            self.dernier, self.date_etat = d, time.monotonic()
            self.publier(d)
            self.prochain = self.date_etat + (0.65 if self.session else 2.0)
        except (ValueError, OSError, RuntimeError) as e:
            print("[MANUEL] Reponse incoherente :", e, flush=True)
            self.invalider("REPONSE_INCOHERENTE")
        return True

    def fermer(self, uart):
        # Si l'arret ne peut pas etre confirme, couper les heartbeats.
        risque = self.verrou is not None or self.session or self.nom == "MAN_ARM"
        if risque:
            try:
                if uart is not None and self.sequence_ok:
                    self.envoyer(uart, "MAN_STOP")
            except Exception:
                pass
        self.invalider("SERVICE_UART_ARRETE")
        if risque:
            time.sleep(DELAI_QUARANTAINE)
        self.liberer()
