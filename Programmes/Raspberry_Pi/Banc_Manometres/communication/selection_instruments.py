"""Preparation commune TFT/Web. Aucun depart, aucune commande UART."""
import json
from web import registre_manometres as registre

class Conflit(Exception): pass

def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS selection_instruments (
       revision INTEGER PRIMARY KEY, contenu TEXT NOT NULL)""")

def courant(c):
    r=c.execute("SELECT revision,contenu FROM selection_instruments ORDER BY revision DESC LIMIT 1").fetchone()
    return json.loads(r["contenu"]) if r else dict(revision=0,reference=None,tests=[],fiches={},date=None)

def actifs(c):
    return {f["id"]:dict(f) for f in c.execute("SELECT * FROM instruments WHERE actif=1 ORDER BY id")}

def plage(fiches):
    if not fiches: return None
    mini=max(0.0,*(f["min_mbar"] for f in fiches.values()))
    maxi=min(300.0,*(f["max_mbar"] for f in fiches.values()))
    return dict(min_mbar=mini,max_mbar=maxi) if mini<=maxi else None

def vue(c):
    s=courant(c); a=actifs(c)
    raisons=[]
    if not s["reference"] or not s["tests"]:
        raisons.append("AUCUNE SELECTION COMPLETE")
    for ident,f in s["fiches"].items():
        if ident not in a:
            raisons.append(ident+" archive ou absent")
        elif a[ident]["revision"]!=f["revision"]:
            raisons.append(ident+" modifie : revalider")
    p=plage(s["fiches"])
    if s["fiches"] and p is None: raisons.append("PLAGES INCOMPATIBLES")
    return dict(selection=s,instruments=list(a.values()),plage_commune=p,
                valide=not raisons,raisons=raisons)

def lire():
    with registre.connexion() as c:
        schema(c);return vue(c)

def enregistrer(d):
    if not isinstance(d,dict) or type(d.get("revision")) is not int:
        raise ValueError("Revision requise")
    ref=d.get("reference"); tests=d.get("tests"); revisions=d.get("revisions")
    if not isinstance(tests,list) or len(tests)>7 or not isinstance(revisions,dict):
        raise ValueError("Maximum sept manometres a verifier")
    if ref is None and not tests:
        fiches_ids=[]
    else:
        registre.identifiant(ref)
        if not 1<=len(tests)<=7: raise ValueError("Selectionner de un a sept manometres")
        for t in tests: registre.identifiant(t)
        if len(set(tests))!=len(tests) or ref in tests: raise ValueError("Instrument en double")
        fiches_ids=[ref]+tests
    with registre.connexion() as c:
        schema(c);c.commit();c.execute("BEGIN IMMEDIATE")
        ancien=courant(c)
        if d["revision"]!=ancien["revision"]: raise Conflit("Selection modifiee : recharger")
        a=actifs(c); f={}
        for ident in fiches_ids:
            v=a.get(ident)
            if not v: raise Conflit(ident+" absent ou archive")
            if type(revisions.get(ident)) is not int or revisions[ident]!=v["revision"]:
                raise Conflit(ident+" modifie : recharger")
            if v["type"]!=("REFERENCE" if ident==ref else "TEST"):
                raise ValueError(ident+" : type incompatible")
            f[ident]=v
        if f and plage(f) is None: raise ValueError("Aucune plage commune avec le banc")
        s=dict(revision=ancien["revision"]+1,reference=ref,tests=tests,fiches=f,date=registre.horodatage())
        c.execute("INSERT INTO selection_instruments VALUES (?,?)",
                  (s["revision"],json.dumps(s,ensure_ascii=False,allow_nan=False)))
        return vue(c)
