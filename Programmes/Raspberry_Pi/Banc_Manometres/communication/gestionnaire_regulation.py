#!/usr/bin/env python3
"""Gestionnaire de regulation physique V1.6. Seul le service UART emet."""
import binascii
import fcntl
import math
import re
import time
import uuid
import sys
from contextlib import contextmanager
from pathlib import Path

if __package__:
    from .commandes_uart import lire_json, ecrire_json
    from .verrou_operations import VerrouOperation, OperationOccupee
else:
    from commandes_uart import lire_json, ecrire_json
    from verrou_operations import VerrouOperation, OperationOccupee

DOSSIER = Path(__file__).resolve().parent
if str(DOSSIER.parent) not in sys.path:
    sys.path.insert(0,str(DOSSIER.parent))
from communication import association_cycles as assoc
from communication import multipaliers as multi
FICHIER_ETAT = DOSSIER / "etat_regulation.json"
FICHIER_COMMANDE = DOSSIER / "commande_regulation.json"
VERROU_DEPOT = DOSSIER / "commande_regulation.lock"
# Le gestionnaire manuel reserve aussi des blocs dans ce fichier.
# Un seul service UART, des blocs disjoints, des ACK sans ambiguite.
FICHIER_SEQUENCE = DOSSIER / "sequence_manuel.json"
DEPARTS = {"REG_RUN_START", "REG_RUN_LEAK", "REG_RUN_MULTI"}
COMMANDES = DEPARTS | {"REG_RUN_STOP", "REG_RUN_RESET", "REG_RUN_NEXT"}
ACTIFS = {"MONTEE", "APPROCHE", "STABILISATION", "MAINTIEN", "ETANCHEITE", "PURGE"}
REPOS = {"ATTENTE", "TERMINE", "DEFAUT"}
DELAI_REPONSE = 1.8
DELAI_DEPOT = 5.0
ID = re.compile(r"[0-9A-F]{8}")
REF = re.compile(r"MANO-[0-9]{3}")


@contextmanager
def verrou_depot():
    with VERROU_DEPOT.open("a+") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        yield


def parametres(nom, consigne, branche, reference):
    if nom not in COMMANDES:
        raise ValueError("COMMANDE_INCONNUE")
    if nom not in DEPARTS:
        return None, None, None
    if type(branche) is not int or branche not in (200, 300):
        raise ValueError("BRANCHE_INVALIDE")
    if type(consigne) not in (int, float) or not math.isfinite(consigne) or not 0 <= consigne <= branche:
        raise ValueError("CONSIGNE_INVALIDE")
    if not isinstance(reference, str) or not REF.fullmatch(reference) or reference == "MANO-000":
        raise ValueError("REFERENCE_INVALIDE")
    return int(round(consigne * 100)), branche * 100, reference


def deposer(nom, consigne=None, branche=None, reference=None, source="TFT", revision=None, revision_instruments=None, plan=None, operation_attendue=None, palier_attendu=None):
    # Les deux interfaces deposent dans la meme file. La revision Web
    # est automatique, elle evite de rejouer une demande devenue obsolete.
    if source not in ("TFT", "TEST_LOCAL", "WEB"):
        raise ValueError("SOURCE_INVALIDE")
    if source == "WEB" and nom != "REG_RUN_STOP" and not isinstance(revision,str):
        raise ValueError("ACTUALISER_ETAT_WEB")
    if nom=="REG_RUN_MULTI":
        plan=multi.verifier(plan,branche)
        consigne=plan["paliers"][0]["pression_mbar"]
    elif plan is not None:
        raise ValueError("PROGRAMME_INATTENDU")
    if nom=="REG_RUN_NEXT":
        if not isinstance(operation_attendue,str) or not ID.fullmatch(operation_attendue) or type(palier_attendu) is not int:
            raise ValueError("PALIER_ATTENDU_INVALIDE")
    c, b, ref = parametres(nom, consigne, branche, reference)
    instruments=None
    if nom in DEPARTS:
        if source in ("TFT","WEB") and type(revision_instruments) is not int:
            raise ValueError("RECHARGER SELECTION INSTRUMENTS")
        instruments=assoc.capturer(multi.maximum(plan) if plan else c/100,revision_instruments)
        if instruments["etat"]=="ASSOCIE":
            ref=instruments["tests"][0]
    with verrou_depot():
        ancien = lire_json(FICHIER_COMMANDE)
        if source == "WEB" and nom != "REG_RUN_STOP":
            if revision != ((ancien or {}).get("id") or "AUCUNE"):
                raise ValueError("ETAT_MODIFIE_ACTUALISER")
            e = lire_etat()
            attendu = "TERMINE" if nom == "REG_RUN_RESET" else "ATTENTE"
            if nom=="REG_RUN_NEXT":
                if not e or e.get("mode")!="MULTIPALIERS" or e.get("operation")!=operation_attendue or (e.get("multipaliers") or {}).get("palier")!=palier_attendu:
                    raise ValueError("PALIER_MODIFIE_ACTUALISER")
            elif (not e or e.get("etat") != attendu or e.get("actif") is not False
                or e.get("mesure_valide") is not True
                or any(e.get(k)!=0 for k in ("demande","applique","pwm"))):
                raise ValueError("REGULATION_NON_PRETE")
        if ancien and ancien.get("etat") in ("EN_ATTENTE", "EN_COURS") and nom != "REG_RUN_STOP":
            raise ValueError("COMMANDE_EN_COURS")
        d = {"id": uuid.uuid4().hex, "commande": nom, "source": source,
             "consigne_centi_mbar": c, "branche_centi_mbar": b, "reference": ref,
             "date_creation": time.time(), "etat": "EN_ATTENTE", "revision_web": revision if source == "WEB" else None, "instruments": instruments,"plan":plan,"operation_attendue":operation_attendue,"palier_attendu":palier_attendu}
        ecrire_json(FICHIER_COMMANDE, d)
        return d["id"]


def lire_etat():
    d = lire_json(FICHIER_ETAT)
    if not d or not d.get("disponible"):
        return None
    t = d.get("date_reception")
    if type(t) not in (int, float) or not math.isfinite(t) or not 0 <= time.time() - t <= 4.5:
        return None
    return d


def encoder(*champs):
    corps = ",".join(map(str, champs)).encode("ascii")
    return corps + f"*{binascii.crc_hqx(corps, 0xFFFF):04X}\n".encode("ascii")


def decoder(trame):
    if len(trame) > 192 or not trame.endswith(b"\n"):
        raise ValueError("TRAME_INCOMPLETE")
    corps, crc = trame.rstrip(b"\r\n").rsplit(b"*", 1)
    if not re.fullmatch(rb"[0-9A-F]{4}", crc) or binascii.crc_hqx(corps, 0xFFFF) != int(crc, 16):
        raise ValueError("CRC")
    c = corps.decode("ascii").split(",")
    if len(c) < 2 or not ID.fullmatch(c[1]) or any(not re.fullmatch(r"[A-Z0-9_-]+", x) for x in c):
        raise ValueError("CHAMPS")
    return c


def decoder_etat(c):
    if len(c) != 15 or c[0] != "REG_RUN_ETAT":
        raise ValueError("FORMAT_ETAT")
    op, mode, etat = c[2:5]
    demande, applique, pwm, pression, valide = map(int, c[5:10])
    defaut = c[10]
    cible, branche = map(int, c[11:13])
    perte = None if c[13] == "-" else int(c[13]) / 100
    temps = int(c[14])
    actif = etat in ACTIFS
    if (etat not in ACTIFS | REPOS or not 0 <= demande <= 15 or not 0 <= applique <= 15
        or pwm not in (0, 25, 100) or valide not in (0, 1)
        or not -5000 <= pression <= 40000 or temps < 0
        or (applique & 14) != (demande & 14)
        or (pwm == 0 and applique & 1)
        or (pwm > 0 and not demande & 1)
        or (pwm == 100 and not applique & 1)
        or (not actif and (demande or applique or pwm))
        or (actif and (not valide or defaut != "-"))
        or ((etat == "DEFAUT") != (defaut != "-"))):
        raise ValueError("ETAT_INCOHERENT")
    if etat == "ATTENTE":
        if (op, mode, cible, branche, temps) != ("-", "-", 0, 0, 0) or perte is not None:
            raise ValueError("ATTENTE_INCOHERENTE")
    elif not ID.fullmatch(op) or mode not in ("R", "E", "M") or branche not in (20000, 30000) or not 0 <= cible <= branche:
        raise ValueError("OPERATION_INCOHERENTE")
    return {"source": "ATMEGA_REGULATION", "simulation": False, "disponible": True,
            "date_reception": time.time(), "operation": None if op == "-" else op,
            "mode": {"R":"REGULATION", "E":"ETANCHEITE", "M":"MULTIPALIERS", "-":None}[mode],
            "etat": etat, "actif": actif, "demande": demande, "applique": applique,
            "pwm": pwm, "pression_mbar": pression / 100 if valide else None,
            "mesure_valide": bool(valide), "defaut": None if defaut == "-" else defaut,
            "consigne_mbar": cible / 100, "branche_mbar": branche / 100,
            "perte_mbar": perte, "temps_s": temps, "erreur": None}


class GestionnaireRegulation:
    def __init__(self):
        self.verrou = None
        self.requete = None
        self.pending = None
        self.sequence = self.fin_sequence = 0
        self.stop_requis = True
        self.stop_confirme = False
        self.prochain = time.monotonic()
        self.dernier = None
        self.date_etat = 0.0
        self.operation = None
        self.reference = None
        self.multi = None
        self.multi_fin_en_cours = False
        with verrou_depot():
            d = lire_json(FICHIER_COMMANDE)
            if d and d.get("etat") in ("EN_ATTENTE", "EN_COURS"):
                d.update(etat="ERREUR", message="SERVICE_REDEMARRE")
                ecrire_json(FICHIER_COMMANDE, d)
        self.indisponible("INITIALISATION")
        # Premier contact: STOP, puis verification du repos. Jamais de reprise.

    def reserver(self):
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

    def envoyer(self, uart, nom, *args):
        if self.sequence >= self.fin_sequence:
            self.reserver()
        self.sequence += 1
        identifiant = f"{self.sequence:08X}"
        if nom in DEPARTS:
            if not self.requete or self.requete.get("commande")!=nom:
                raise ValueError("INSTANTANE DEPART ABSENT")
            assoc.enregistrer_operation(identifiant,self.requete)
        self.pending = (identifiant, nom, time.monotonic())
        uart.write(encoder(nom, identifiant, *args))
        uart.flush()

    def acquerir(self):
        if self.verrou is None:
            v = VerrouOperation()
            v.acquerir()
            self.verrou = v

    def liberer(self):
        if self.verrou is not None:
            self.verrou.liberer()
            self.verrou = None

    def indisponible(self, motif):
        self.dernier = None
        self.date_etat = 0
        ecrire_json(FICHIER_ETAT, {
            "source": "ATMEGA_REGULATION", "simulation": False, "disponible": False,
            "date_reception": None, "etat": None, "actif": None, "demande": None,
            "applique": None, "pwm": None, "erreur": motif})

    def resultat(self, etat, message):
        if self.requete is not None:
            with verrou_depot():
                actuel = lire_json(FICHIER_COMMANDE)
                if actuel and actuel.get("id") == self.requete.get("id"):
                    actuel.update(etat=etat, message=message)
                    ecrire_json(FICHIER_COMMANDE, actuel)
            self.requete = None

    def invalider(self, motif):
        # Conserver le verrou tant que la coupure n'a pas ete confirmee.
        # ACK perdu : ne pas supposer quel palier est reellement actif.
        self.multi=None
        self.multi_fin_en_cours=False
        self.resultat("ERREUR", motif)
        self.pending = None
        self.stop_requis = True
        self.stop_confirme = False
        self.prochain = time.monotonic() + 0.3
        self.indisponible(motif)

    def demande(self, seulement_stop=False):
        with verrou_depot():
            d = lire_json(FICHIER_COMMANDE)
            if not d or d.get("etat") != "EN_ATTENTE":
                return None
            nom = d.get("commande")
            if seulement_stop and nom != "REG_RUN_STOP":
                return None
            source, date = d.get("source"), d.get("date_creation")
            c, b, ref = d.get("consigne_centi_mbar"), d.get("branche_centi_mbar"), d.get("reference")
            ok = (isinstance(d.get("id"), str) and nom in COMMANDES and
                  source in ("TFT", "TEST_LOCAL", "WEB") and
                  (source != "WEB" or nom == "REG_RUN_STOP" or isinstance(d.get("revision_web"),str)) and
                  type(date) in (int, float) and math.isfinite(date) and
                  0 <= time.time() - date <= DELAI_DEPOT)
            if nom in DEPARTS:
                ok = ok and isinstance(d.get("instruments"),dict) and type(c) is int and type(b) is int and b in (20000, 30000) and 0 <= c <= b and isinstance(ref, str) and REF.fullmatch(ref) and ref != "MANO-000"
            if ok and nom=="REG_RUN_MULTI":
                try:
                    plan=multi.verifier(d.get("plan"),b//100)
                    ok=round(plan["paliers"][0]["pression_mbar"]*100)==c
                except (ValueError,TypeError):
                    ok=False
            if ok and nom=="REG_RUN_NEXT":
                op=d.get("operation_attendue")
                ok=isinstance(op,str) and bool(ID.fullmatch(op)) and type(d.get("palier_attendu")) is int
            if not ok:
                d.update(etat="ERREUR", message="DEMANDE_INVALIDE_OU_EXPIREE")
                ecrire_json(FICHIER_COMMANDE, d)
                return None
            d["etat"] = "EN_COURS"
            ecrire_json(FICHIER_COMMANDE, d)
            return d

    def traiter_demande(self, uart, d):
        self.requete = d
        nom = d["commande"]
        if nom == "REG_RUN_STOP":
            # STOP preempte une demande en vol, mais pas les autres modes.
            self.pending = None
            if self.multi:self.multi.interrompre("INTERROMPU")
            self.multi_fin_en_cours=False
            try:
                self.acquerir()
            except OperationOccupee:
                self.resultat("ERREUR", "AUTRE_OPERATION_ACTIVE")
                return
            self.stop_requis = True
            self.stop_confirme = False
            self.envoyer(uart, nom)
            return
        if self.stop_requis or not self.dernier or time.monotonic() - self.date_etat > 3.5:
            self.resultat("ERREUR", "ETAT_NON_DISPONIBLE")
            return
        etat = self.dernier["etat"]
        if nom=="REG_RUN_NEXT":
            if (self.verrou is None or not self.multi or self.multi.plan["mode"]!="MANUEL"
                or self.operation!=d.get("operation_attendue") or self.multi.index+1!=d.get("palier_attendu")
                or not self.multi.pret(time.monotonic())):
                self.resultat("ERREUR","PALIER_NON_PRET_OU_MODIFIE")
                return
            with verrou_depot():
                courant=lire_json(FICHIER_COMMANDE) or {}
                autorise=courant.get("id")==d.get("id") and courant.get("etat")=="EN_COURS"
                if autorise:self.avancer_multi(uart)
            if not autorise:self.resultat("ERREUR","COMMANDE_REMPLACEE")
            return
        if (nom in DEPARTS and etat != "ATTENTE") or (nom == "REG_RUN_RESET" and etat not in REPOS) or (
            d.get("source")=="WEB" and nom=="REG_RUN_RESET" and etat!="TERMINE"):
            self.resultat("ERREUR", "ETAT_INTERDIT")
            return
        if nom=="REG_RUN_MULTI":
            enreg=lire_json(DOSSIER/"etat_enregistrement_regulation.json") or {}
            date=enreg.get("date_reception")
            if (enreg.get("etat")!="ATTENTE" or enreg.get("en_cours") is not False
                or type(date) not in (int,float) or not 0<=time.time()-date<=6):
                self.resultat("ERREUR","ENREGISTREUR_NON_PRET")
                return
        if nom in DEPARTS:
            try:
                assoc.verifier_depart(d.get("instruments"),multi.maximum(d["plan"]) if nom=="REG_RUN_MULTI" else d["consigne_centi_mbar"]/100)
            except ValueError as exc:
                self.resultat("ERREUR",str(exc))
                return
        try:
            self.acquerir()
        except OperationOccupee:
            self.resultat("ERREUR", "BANC_OCCUPE")
            return
        # Verifier la commande sous le verrou du depot juste avant emission.
        # Si STOP a remplace le depart, ne pas transmettre l'ancien depart.
        remplacee = False
        with verrou_depot():
            courant = lire_json(FICHIER_COMMANDE) or {}
            if courant.get("id") != d.get("id") or courant.get("etat") != "EN_COURS":
                remplacee = True
            elif nom in DEPARTS:
                self.reference = d["reference"]
                self.multi=multi.Suivi(d["plan"]) if nom=="REG_RUN_MULTI" else None
                self.multi_fin_en_cours=False
                self.envoyer(uart, nom, d["consigne_centi_mbar"], d["branche_centi_mbar"])
            else:
                self.envoyer(uart, nom)
        if remplacee:
            self.liberer()
            self.resultat("ERREUR", "COMMANDE_REMPLACEE")
            return
        self.indisponible("COMMANDE_EN_COURS")

    def avancer_multi(self,uart):
        # Appel sous verrou_depot, STOP ne peut pas etre overtaken.
        if self.multi.demander():
            self.multi_fin_en_cours=True
            self.stop_requis=True
            self.stop_confirme=False
            self.envoyer(uart,"REG_RUN_STOP")
        else:
            c=self.multi.plan["paliers"][self.multi.index+1]["pression_mbar"]
            self.envoyer(uart,"REG_RUN_NEXT",self.operation,round(c*100))

    def actualiser(self, uart, connecte):
        t = time.monotonic()
        if not connecte:
            if self.pending is not None or not self.stop_requis:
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
                self.traiter_demande(uart, d)
                return
            if self.pending:
                if t - self.pending[2] > DELAI_REPONSE:
                    self.invalider("TIMEOUT_REPONSE")
                return
            if self.stop_requis:
                d = self.demande()
                if d:
                    self.requete = d
                    self.resultat("ERREUR", "ARRET_OU_INITIALISATION")
                if t >= self.prochain:
                    try:
                        self.acquerir()
                    except OperationOccupee:
                        self.prochain = t + 0.5
                        return
                    self.envoyer(uart, "REG_RUN_STATUS" if self.stop_confirme else "REG_RUN_STOP")
                return
            d = self.demande()
            if d:
                self.traiter_demande(uart, d)
                return
            if self.multi and self.verrou is not None and self.multi.auto(t):
                with verrou_depot():
                    courant=lire_json(FICHIER_COMMANDE) or {}
                    if courant.get("etat") not in ("EN_ATTENTE","EN_COURS"):
                        self.avancer_multi(uart)
                        return
            if t < self.prochain:
                return
            if self.verrou is not None:
                self.envoyer(uart, "REG_RUN_STATUS")
            else:
                self.prochain = t + 2.0
                try:
                    with VerrouOperation():
                        self.envoyer(uart, "REG_RUN_STATUS")
                except OperationOccupee:
                    pass
        except (OSError, ValueError, RuntimeError) as e:
            print("[REGULATION] Erreur :", e, flush=True)
            self.invalider("ERREUR_ENVOI")

    def traiter_reponse(self, donnees):
        statut = donnees.startswith(b"REG_RUN_ETAT,")
        if not statut and not donnees.startswith(b"REG_ACK,"):
            return False
        try:
            c = decoder(donnees)
        except (ValueError, UnicodeError):
            return statut  # ne pas voler un ACK destine a un autre gestionnaire
        if not self.pending or c[1] != self.pending[0]:
            return statut
        identifiant, nom, _ = self.pending
        self.pending = None
        self.prochain = time.monotonic()
        try:
            if c[0] == "REG_ACK":
                if len(c) == 4 and c[2] == "REFUS":
                    if self.multi:self.multi.interrompre("FIN_NON_CONFIRMEE")
                    self.multi_fin_en_cours=False
                    self.resultat("ERREUR", c[3])
                    # Une commande refusee ne justifie pas une nouvelle activation.
                    # Si on possede un verrou, confirmer d'abord le repos.
                    if self.verrou is not None:
                        self.stop_requis = True
                        self.stop_confirme = False
                    self.indisponible(c[3])
                    self.prochain += 0.5
                    return True
                if len(c) != 3 or c[2] != "OK" or nom not in COMMANDES:
                    raise ValueError("ACK_INATTENDU")
                if nom in DEPARTS:
                    if self.verrou is None:
                        raise ValueError("VERROU_ABSENT")
                    self.operation = identifiant
                elif nom == "REG_RUN_NEXT":
                    if not self.multi or not self.multi.transition:raise ValueError("PALIER_ACK_INATTENDU")
                    self.multi.suivant_confirme()
                elif nom == "REG_RUN_STOP":
                    self.stop_confirme = True
                    if self.multi_fin_en_cours and self.multi:
                        self.multi.fin_confirmee()
                    self.multi_fin_en_cours=False
                else:
                    self.operation = self.reference = None
                    self.multi=None
                self.resultat("SUCCES", "ARRET_ACCEPTE" if nom == "REG_RUN_STOP" else "COMMANDE_ACCEPTEE")
                return True
            if nom != "REG_RUN_STATUS":
                raise ValueError("REPONSE_INATTENDUE")
            d = decoder_etat(c)
            if d["actif"]:
                # Une operation inconnue ne doit jamais etre reprise.
                if self.verrou is None or (self.stop_requis and d["etat"] != "PURGE") or (not self.stop_requis and d["operation"] != self.operation):
                    self.invalider("OPERATION_NON_RECONNUE")
                    return True
            else:
                self.stop_requis = self.stop_confirme = False
                self.liberer()
            d["reference"] = self.reference if d["operation"] is not None and d["operation"] == self.operation else None
            a=assoc.associer_etat(d)
            if a:
                d["reference"]=a["reference_trace"]
                d["instruments"]=assoc.resume(a["selection"])
            elif d["operation"]:
                d["instruments"]={"etat":"INCONNUE","reference":None,"tests":[]}
            if d["mode"]=="MULTIPALIERS":
                if self.multi and d["operation"]==self.operation:
                    if not a or a.get("programme")!=self.multi.plan:
                        raise ValueError("PROGRAMME_INCOHERENT")
                    self.multi.observer(d,time.monotonic())
                    d["multipaliers"]=self.multi.vue(time.monotonic())
                else:
                    if d["actif"] and not self.stop_requis:
                        raise ValueError("MULTIPALIERS_NON_RECONNU")
                    d["multipaliers"]={"mode":(a or {}).get("programme",{}).get("mode"),
                        "paliers":(a or {}).get("programme",{}).get("paliers",[]),
                        "palier":None,"issue":"FIN_NON_CONFIRMEE","pret":False}
            elif d["actif"] and self.multi and not self.stop_requis:
                raise ValueError("MODE_MULTIPALIERS_INCOHERENT")
            self.dernier, self.date_etat = d, time.monotonic()
            ecrire_json(FICHIER_ETAT, d)
            self.prochain = self.date_etat + (0.50 if d["actif"] else 2.0)
            if not d["actif"] and d["etat"] == "ATTENTE":
                self.operation = self.reference = None
                self.multi=None
                self.multi_fin_en_cours=False
        except (ValueError, OSError, RuntimeError) as e:
            print("[REGULATION] Reponse incoherente :", e, flush=True)
            self.invalider("REPONSE_INCOHERENTE")
        return True

    def fermer(self, uart):
        risque = self.verrou is not None
        if risque and uart is not None:
            try:
                # STOP est accepte meme si l'identifiant est ancien.
                uart.write(encoder("REG_RUN_STOP", "00000000"))
                uart.flush()
            except Exception:
                pass
        try:
            self.invalider("SERVICE_UART_ARRETE")
        finally:
            # Aucun heartbeat pendant cette attente.
            if risque:
                time.sleep(3.5)
            self.liberer()
