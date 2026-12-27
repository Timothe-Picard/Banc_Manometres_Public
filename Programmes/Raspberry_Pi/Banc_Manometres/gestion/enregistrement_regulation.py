#!/usr/bin/env python3
"""Enregistreur passif des cycles physiques. Aucun envoi UART ni commande."""
import csv
import json
import fcntl
import math
import re
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
from communication import gestionnaire_regulation as reg
from communication import association_cycles as assoc
from communication.commandes_uart import lire_json, ecrire_json
from communication.etat_uart import lire_etat_uart
from communication.etat_mesures_reelles import lire_mesures_reelles

DOSSIER = RACINE / "donnees" / "cycles_reels"
ETAT = RACINE / "communication" / "etat_enregistrement_regulation.json"
INDEX = RACINE / "communication" / "index_enregistrement_regulation.json"
VERROU = RACINE / "communication" / "enregistrement_regulation.lock"
PERIODE = 1.0
ATTENTE_TRAME = 0.35
DELAI_PERTE_ETAT = 12.0
ID = re.compile(r"[0-9A-F]{8}")
REF = re.compile(r"MANO-[0-9]{3}")
COLONNES = [
    "date_heure","temps_s","reference_manometre","source","honeywell_adc",
    "honeywell_mbar","honeywell_valide","honeywell_etalonne","mpx_adc",
    "mpx_mbar","mpx_valide","mpx_etalonne","etat_uart","consigne_mbar",
    "pression_moyenne_mbar","ecart_capteurs_mbar","moyenne_valide","erreur_moyenne",
    "type_ligne","evenement","id_operation","mode_cycle","branche_mbar",
    "date_mesure_epoch","date_etat_regulation_epoch","etat_regulation_disponible",
    "temps_atmega_s","phase_regulation","pression_regulation_mbar","pwm_pct",
    "masque_demande","masque_applique","ev1_commande","ev2_commande","ev3_commande",
    "perte_etancheite_mbar","defaut_regulation","issue_cycle",
    "association_instruments","revision_selection","manometre_reference_externe",
    "manometres_a_verifier","instruments_json",
    "palier","nombre_paliers","mode_multipaliers","paliers_valides","issue_multipaliers"
]

arret = False
def demander_arret(*args):
    global arret
    arret = True


def nombre(x):
    return x if type(x) in (int,float) and math.isfinite(x) else None


def fmt(x, decimals=2):
    return "" if nombre(x) is None else f"{x:.{decimals}f}"


def horodatage():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def etat_cycle(e):
    if not isinstance(e,dict):
        return None
    op=e.get("operation")
    if not isinstance(op,str) or not ID.fullmatch(op) or e.get("mode") not in ("REGULATION","ETANCHEITE","MULTIPALIERS"):
        return None
    if e.get("etat") not in reg.ACTIFS | {"TERMINE","DEFAUT"}:
        return None
    if type(e.get("actif")) is not bool or e["actif"] != (e["etat"] in reg.ACTIFS):
        return None
    return e


META_INSTRUMENTS=("association_instruments","revision_selection",
                  "manometre_reference_externe","manometres_a_verifier")

def meta(e,a=None):
    ref=a["reference_trace"] if a else e.get("reference")
    if not isinstance(ref,str) or not REF.fullmatch(ref):
        ref="MANO-INCONNU"
    v=a["selection"] if a else {}
    return {"association_instruments":v.get("etat","INCONNUE"),
            "revision_selection":v.get("revision",""),
            "manometre_reference_externe":v.get("reference") or "",
            "manometres_a_verifier":";".join(v.get("tests",[])),
            "id_operation":e["operation"],"reference_manometre":ref,
            "mode_cycle":e["mode"],"consigne_mbar":fmt(e.get("consigne_mbar")),
            "branche_mbar":fmt(e.get("branche_mbar"),0)}


def lecture_mesures(m, uart, dernier_rx):
    ligne={k:"" for k in COLONNES}
    ligne.update(etat_uart=int(bool(uart)), honeywell_valide=0, mpx_valide=0,
                 moyenne_valide=0)
    rx=nombre(m.get("date_reception")) if isinstance(m,dict) else None
    if not uart:
        ligne["erreur_moyenne"]="UART_INDISPONIBLE"
        return ligne,None
    if rx is None or not 0 <= time.time()-rx <= 3:
        ligne["erreur_moyenne"]="MESURES_INDISPONIBLES"
        return ligne,None
    if dernier_rx is not None and rx <= dernier_rx:
        ligne["erreur_moyenne"]="PAS_DE_NOUVELLE_TRAME"
        return ligne,None
    ligne.update(source="ATMEGA",date_mesure_epoch=f"{rx:.6f}")
    for source,prefixe in (("honeywell","honeywell"),("mpx2050dp","mpx")):
        cap=m.get(source)
        if not isinstance(cap,dict):
            continue
        p=nombre(cap.get("pression_mbar"))
        adc=cap.get("adc")
        valide=cap.get("valide") is True and p is not None
        ligne[prefixe+"_adc"]=adc if type(adc) is int and 0<=adc<=1023 else ""
        ligne[prefixe+"_valide"]=int(valide)
        ligne[prefixe+"_mbar"]=fmt(p) if valide else ""
        ligne[prefixe+"_etalonne"]=int(cap["etalonne"]) if type(cap.get("etalonne")) is bool else ""
    p=nombre(m.get("pression_moyenne_mbar"))
    ec=nombre(m.get("ecart_capteurs_mbar"))
    valide=(m.get("moyenne_valide") is True and ligne["honeywell_valide"]==1
            and ligne["mpx_valide"]==1 and p is not None and ec is not None and ec>=0)
    ligne.update(moyenne_valide=int(valide),pression_moyenne_mbar=fmt(p,3) if valide else "",
                 ecart_capteurs_mbar=fmt(ec,3) if valide else "",
                 erreur_moyenne="" if valide else m.get("erreur_moyenne") or "MOYENNE_INDISPONIBLE")
    return ligne,rx


def champs_etat(e):
    if e is None:
        return {"etat_regulation_disponible":0,"phase_regulation":"INDISPONIBLE"}
    masque=e.get("applique")
    ok=type(masque) is int and 0<=masque<=15
    x=e.get("multipaliers") or {}
    return {"etat_regulation_disponible":1,
            "consigne_mbar":fmt(e.get("consigne_mbar")),
            "palier":x.get("palier") or "", "nombre_paliers":x.get("nombre") or "",
            "mode_multipaliers":x.get("mode") or "", "paliers_valides":x.get("valides",""),
            "issue_multipaliers":x.get("issue") or "",
            "date_etat_regulation_epoch":fmt(e.get("date_reception"),6),
            "temps_atmega_s":fmt(e.get("temps_s"),0),
            "phase_regulation":e["etat"],"pression_regulation_mbar":fmt(e.get("pression_mbar")) if e.get("mesure_valide") else "",
            "pwm_pct":fmt(e.get("pwm"),0),"masque_demande":fmt(e.get("demande"),0),
            "masque_applique":masque if ok else "",
            "ev1_commande":int(bool(masque&2)) if ok else "",
            "ev2_commande":int(bool(masque&4)) if ok else "",
            "ev3_commande":int(bool(masque&8)) if ok else "",
            "perte_etancheite_mbar":fmt(e.get("perte_mbar")),
            "defaut_regulation":e.get("defaut") or ""}


class Cycle:
    def __init__(self,e=None,path=None):
        self.dernier_rx=None
        self.dernier_palier=None
        self.n=0
        self.dernier_t=0.0
        self.dernier_etat=0
        self.prochain=time.monotonic()
        if path is not None:
            self.path=path
            with path.open("rb") as f:
                f.seek(-1,2)
                if f.read(1)!=b"\n":
                    raise RuntimeError("Fichier partiel incomplet a conserver : "+path.name)
            with path.open(newline="",encoding="utf-8") as f:
                rdr=csv.DictReader(f,strict=True)
                if rdr.fieldnames!=COLONNES:
                    raise RuntimeError("Colonnes inattendues : "+path.name)
                premier=None
                for l in rdr:
                    if None in l or any(v is None for v in l.values()):
                        raise RuntimeError("Ligne incomplete : "+path.name)
                    if premier is None:
                        premier=l
                    self.dernier_t=max(self.dernier_t,float(l["temps_s"]))
                    if l.get("palier"):self.dernier_palier=int(l["palier"])
                    if l["type_ligne"]=="MESURE":
                        self.n+=1
                        if l["date_mesure_epoch"]:
                            self.dernier_rx=float(l["date_mesure_epoch"])
                if premier is None or not ID.fullmatch(premier["id_operation"]):
                    raise RuntimeError("Operation illisible : "+path.name)
                self.meta={k:premier[k] for k in ("id_operation","reference_manometre","mode_cycle","consigne_mbar","branche_mbar")+META_INSTRUMENTS}
            self.f=path.open("a",newline="",encoding="utf-8")
            self.base=time.monotonic()-self.dernier_t
            self.writer=csv.DictWriter(self.f,fieldnames=COLONNES)
            self.event("REPRISE_ENREGISTREMENT",None)
        else:
            a=assoc.associer_etat(e)
            self.meta=meta(e,a)
            self.instantane=json.dumps(a,ensure_ascii=False,allow_nan=False,separators=(",",":")) if a else ""
            date=datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S")
            self.path=DOSSIER/f"REEL_CYCLE_{date}_{self.meta['reference_manometre']}_{self.meta['id_operation']}.csv.part"
            self.f=self.path.open("x",newline="",encoding="utf-8")
            self.base=time.monotonic()-max(0,nombre(e.get("temps_s")) or 0)
            self.writer=csv.DictWriter(self.f,fieldnames=COLONNES)
            self.writer.writeheader()
            self.event("DEBUT_OBSERVE" if e["actif"] else "DEBUT_NON_OBSERVE",e)
            self.dernier_palier=(e.get("multipaliers") or {}).get("palier")
        self.dernier_etat=time.monotonic()
        print("[ENREGISTREMENT]",self.path.name,flush=True)

    @property
    def op(self):
        return self.meta["id_operation"]

    def ecrire(self,l):
        c=l.get("consigne_mbar")
        l.update(self.meta)
        if self.meta["mode_cycle"]=="MULTIPALIERS":
            l["consigne_mbar"]=c if c is not None else ""
        t=max(self.dernier_t,time.monotonic()-self.base)
        self.dernier_t=t
        l.update(date_heure=horodatage(),temps_s=f"{t:.3f}")
        self.writer.writerow(l)
        self.f.flush()

    def event(self,nom,e,issue=""):
        l=champs_etat(e)
        l.update(type_ligne="EVENEMENT",evenement=nom,issue_cycle=issue)
        if nom in ("DEBUT_OBSERVE","DEBUT_NON_OBSERVE"):
            l["instruments_json"]=self.instantane
        self.ecrire(l)

    def mesure(self,e,uart,m):
        l,rx=lecture_mesures(m,uart,self.dernier_rx)
        if rx is not None:
            self.dernier_rx=rx
        l.update(champs_etat(e),type_ligne="MESURE")
        self.ecrire(l)
        self.n+=1

    def finaliser(self,e,issue):
        self.event("FIN",e,issue)
        self.f.close()
        final=self.path.with_suffix("")
        if final.exists():
            raise RuntimeError("Fichier final deja present : "+final.name)
        self.path.rename(final)
        print("[ENREGISTREMENT] FIN",issue,final.name,flush=True)
        return final

    def suspendre(self):
        if not self.f.closed:
            self.event("SERVICE_ENREGISTREMENT_ARRETE",None)
            self.f.close()


class Enregistreur:
    def __init__(self):
        d=lire_json(INDEX)
        if INDEX.exists() and not isinstance(d,dict):
            raise RuntimeError("Index enregistrement illisible")
        self.index=(d or {}).get("operations",[])
        if not isinstance(self.index,list) or any(not isinstance(x,str) or not ID.fullmatch(x) for x in self.index):
            raise RuntimeError("Index invalide")
        self.premier_contact=d is None
        self.cycle=None
        self.dernier_fichier=(d or {}).get("dernier_fichier")
        self.prochain_etat=0
        # En cas d'interruption, conserver le CSV temporaire puis le reprendre.
        parts=sorted(DOSSIER.glob("REEL_CYCLE_*.csv.part"))
        if len(parts)>1:
            raise RuntimeError("Plusieurs cycles inacheves : conserver et verifier les fichiers .part")
        if parts:
            part=parts[0]
            # Terminaison deja enregistree avant un arret entre FIN et renommage.
            with part.open(newline="",encoding="utf-8") as f:
                rdr=csv.DictReader(f,strict=True)
                dernier=None
                for ligne in rdr:
                    if None in ligne or any(v is None for v in ligne.values()):
                        raise RuntimeError("Ligne incomplete : "+part.name)
                    dernier=ligne
            with part.open("rb") as f:
                f.seek(-1,2)
                complet=f.read(1)==b"\n"
            if (complet and rdr.fieldnames==COLONNES and dernier
                and dernier.get("type_ligne")=="EVENEMENT" and dernier.get("evenement")=="FIN"
                and dernier.get("issue_cycle") in ("TERMINE","DEFAUT","FIN_NON_CONFIRMEE")
                and ID.fullmatch(dernier.get("id_operation",""))):
                final=part.with_suffix("")
                if final.exists():
                    raise RuntimeError("Fichier final deja present : "+final.name)
                part.rename(final)
                self.dernier_fichier=final.name
                self.indexer(dernier["id_operation"])
            else:
                self.cycle=Cycle(path=part)
            self.premier_contact=False
        self.publier("REPRISE" if self.cycle else "INITIALISATION")

    def indexer(self,op):
        if op not in self.index:
            self.index.append(op)
        self.index=self.index[-512:]
        ecrire_json(INDEX,{"operations":self.index,"dernier_fichier":self.dernier_fichier})

    def connu(self,op):
        return op in self.index or any(DOSSIER.glob(f"REEL_CYCLE_*_{op}.csv"))

    def publier(self,etat,erreur=None):
        c=self.cycle
        ecrire_json(ETAT,{"source":"ENREGISTREUR_CYCLES_REELS","date_reception":time.time(),
                         "etat":etat,"en_cours":c is not None,
                         "operation":c.op if c else None,
                         "fichier_en_cours":c.path.name if c else None,
                         "nombre_mesures":c.n if c else 0,
                         "dernier_fichier":self.dernier_fichier,"erreur":erreur})
        self.prochain_etat=time.monotonic()+2

    def finir(self,e,issue):
        op=self.cycle.op
        p=self.cycle.finaliser(e,issue)
        self.dernier_fichier=p.name
        self.cycle=None
        self.indexer(op)
        self.publier("ATTENTE")

    def actualiser(self):
        t=time.monotonic()
        brut=reg.lire_etat()
        e=etat_cycle(brut)
        if self.premier_contact and brut is not None:
            # Ne pas inventer d'acquisition pour un ancien cycle deja termine
            # avant la premiere installation.
            self.premier_contact=False
            self.prochain_etat=0
            if e and not e["actif"]:
                self.indexer(e["operation"])
            else:
                ecrire_json(INDEX,{"operations":self.index,"dernier_fichier":self.dernier_fichier})

        if self.cycle:
            c=self.cycle
            associe=e if e and e["operation"]==c.op else None
            if associe:
                c.dernier_etat=t
                palier=(associe.get("multipaliers") or {}).get("palier")
                if palier is not None and palier!=c.dernier_palier:
                    c.event("PALIER_OBSERVE",associe)
                    c.dernier_palier=palier
                if not associe["actif"]:
                    self.finir(associe,associe["etat"])
                    return
            elif (e and e["operation"]!=c.op) or (brut and brut.get("etat")=="ATTENTE"):
                self.finir(None,"FIN_NON_CONFIRMEE")
                return
            elif t-c.dernier_etat>=DELAI_PERTE_ETAT:
                self.finir(None,"FIN_NON_CONFIRMEE")
                return

            if t>=c.prochain:
                uart=bool(lire_etat_uart())
                m=lire_mesures_reelles() if uart else None
                rx=nombre(m.get("date_reception")) if isinstance(m,dict) else None
                neuve=rx is not None and (c.dernier_rx is None or rx>c.dernier_rx)
                if neuve or t>=c.prochain+ATTENTE_TRAME:
                    c.mesure(associe,uart,m)
                    c.prochain+=PERIODE
                    if c.prochain<=t:
                        c.prochain=t+PERIODE
                    self.publier("ENREGISTREMENT" if associe else "TELEMETRIE_INDISPONIBLE")
            return

        if e and not self.connu(e["operation"]):
            self.cycle=Cycle(e=e)
            self.publier("ENREGISTREMENT")
            if not e["actif"]:
                # Cycle tres court : conserver uniquement ce qui est connu.
                self.finir(e,e["etat"])
        elif t>=self.prochain_etat:
            self.publier("ATTENTE" if brut else "REGULATION_INDISPONIBLE")


def main():
    DOSSIER.mkdir(parents=True,exist_ok=True)
    with VERROU.open("a+") as verrou:
        fcntl.flock(verrou.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        enregistreur=None
        try:
            enregistreur=Enregistreur()
            while not arret:
                enregistreur.actualiser()
                time.sleep(0.10)
        except Exception as exc:
            print("[ENREGISTREMENT] ERREUR :",exc,flush=True)
            if enregistreur:
                enregistreur.publier("ERREUR",str(exc))
            else:
                ecrire_json(ETAT,{"etat":"ERREUR","erreur":str(exc),"date_reception":time.time()})
            raise
        finally:
            if enregistreur and enregistreur.cycle:
                enregistreur.cycle.suspendre()
            if enregistreur and arret:
                enregistreur.publier("ARRETE")


if __name__=="__main__":
    signal.signal(signal.SIGTERM,demander_arret)
    signal.signal(signal.SIGINT,demander_arret)
    main()
