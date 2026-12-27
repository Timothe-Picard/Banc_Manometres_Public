"""Instantane des instruments associes a un cycle (aucune commande materielle)."""
import json
import os
import math
import re
import sqlite3
import tempfile
from pathlib import Path
from datetime import datetime
import sys
RACINE=Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0,str(RACINE))
from communication import selection_instruments as sel

DOSSIER=RACINE/"donnees"/"associations_cycles"
ID=re.compile(r"[0-9A-F]{8}")
REF=re.compile(r"MANO-(?!000)[0-9]{3}")
MAX=100000

def vue():
    try:
        with sel.registre.connexion() as c:
            sel.schema(c);c.commit();c.execute("BEGIN")
            v=sel.vue(c)
        s=v["selection"]
        vide=not s["reference"] and not s["tests"] and not s["fiches"]
        return {"etat":"SANS_INSTRUMENT" if vide else ("ASSOCIE" if v["valide"] else "INVALIDE"),
                "revision":s["revision"],"reference":s["reference"],"tests":list(s["tests"]),
                "plage":v["plage_commune"],"fiches":s["fiches"],"raisons":v["raisons"]}
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as e:
        return {"etat":"INDISPONIBLE","revision":None,"reference":None,"tests":[],"plage":None,
                "fiches":{},"raisons":["REGISTRE INDISPONIBLE"]}

def resume(v=None):
    v=vue() if v is None else v
    return {k:v.get(k) for k in ("etat","revision","reference","tests","plage","raisons")}

def capturer(consigne,revision=None):
    v=vue()
    if v["etat"] not in ("ASSOCIE","SANS_INSTRUMENT"):
        raise ValueError("SELECTION INSTRUMENTS A REVALIDER")
    if revision is not None and (type(revision) is not int or v["revision"]!=revision):
        raise ValueError("SELECTION MODIFIEE : REVALIDER")
    if v["etat"]=="ASSOCIE":
        p=v["plage"]
        if not p or not p["min_mbar"]<=0<=consigne<=p["max_mbar"]:
            raise ValueError("CONSigne HORS PLAGE COMMUNE (0 A CONSIGNE)".upper())
    return v

def verifier_depart(v,consigne):
    if not isinstance(v,dict) or type(v.get("revision")) is not int:
        raise ValueError("ASSOCIATION MANQUANTE")
    maintenant=capturer(consigne,v["revision"])
    if maintenant!=v:
        raise ValueError("SELECTION MODIFIEE : REVALIDER")

def chemin(op):
    if not isinstance(op,str) or not ID.fullmatch(op):
        raise ValueError("ID OPERATION INVALIDE")
    return DOSSIER/(op+".json")

def enregistrer_operation(op,d):
    v=d["instruments"]
    programme=d.get("plan")
    cible=max(p["pression_mbar"] for p in programme["paliers"]) if programme else d["consigne_centi_mbar"]/100
    verifier_depart(v,cible)
    objet={"id_operation":op,"id_commande":d["id"],"source":d["source"],
           "mode":{"REG_RUN_START":"REGULATION","REG_RUN_LEAK":"ETANCHEITE","REG_RUN_MULTI":"MULTIPALIERS"}[d["commande"]],
           "consigne_mbar":d["consigne_centi_mbar"]/100,
           "branche_mbar":d["branche_centi_mbar"]/100,
           "reference_trace":d["reference"],
           "date_capture":datetime.now().astimezone().isoformat(timespec="seconds"),
           "selection":v}
    if programme:objet["programme"]=programme
    b=json.dumps(objet,ensure_ascii=False,allow_nan=False).encode("utf-8")
    if len(b)>MAX: raise ValueError("INSTANTANE TROP VOLUMINEUX")
    p=chemin(op);p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".association-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(b);f.flush();os.fsync(f.fileno())
        os.link(tmp,p) # Exclusif : aucune ecriture sur une operation deja associee.
        dirfd=os.open(p.parent,os.O_RDONLY)
        try: os.fsync(dirfd)
        finally: os.close(dirfd)
    finally:
        os.unlink(tmp)

def lire_operation(op):
    try:
        p=chemin(op)
        if p.stat().st_size>MAX:return None
        a=json.loads(p.read_text(encoding="utf-8"))
        if a["id_operation"]!=op or a["selection"]["etat"] not in ("ASSOCIE","SANS_INSTRUMENT"):
            return None
        return a
    except (OSError,ValueError,KeyError,TypeError):
        return None

def associer_etat(e):
    if not e or not e.get("operation"):return None
    a=lire_operation(e["operation"])
    if not a:return None
    if a.get("mode")!=e.get("mode") or a.get("branche_mbar")!=e.get("branche_mbar"):
        return None
    if a.get("mode")=="MULTIPALIERS":
        if e.get("consigne_mbar") not in [p["pression_mbar"] for p in a.get("programme",{}).get("paliers",[])]:return None
    elif a.get("consigne_mbar")!=e.get("consigne_mbar"):return None
    if e.get("reference") and a.get("reference_trace")!=e.get("reference"):
        return None
    return a
