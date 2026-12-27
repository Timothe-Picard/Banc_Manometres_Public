"""Registre local des instruments. Aucun acces UART, GPIO ou commande du banc."""
import json
import math
import sqlite3
import re
from contextlib import contextmanager, closing
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

RACINE = Path(__file__).resolve().parent.parent
BASE = RACINE / "donnees" / "registre_manometres.sqlite3"
CHAMPS = ("type", "fabricant", "modele", "serie", "min_mbar", "max_mbar",
          "resolution_mbar", "tolerance_mbar", "date_etalonnage",
          "validite_etalonnage", "certificat", "notes")
SCHEMA = """
CREATE TABLE IF NOT EXISTS instruments (
 id TEXT PRIMARY KEY, type TEXT NOT NULL, fabricant TEXT NOT NULL,
 modele TEXT NOT NULL, serie TEXT NOT NULL, min_mbar REAL NOT NULL,
 max_mbar REAL NOT NULL, resolution_mbar REAL NOT NULL, tolerance_mbar REAL,
 date_etalonnage TEXT, validite_etalonnage TEXT, certificat TEXT NOT NULL,
 notes TEXT NOT NULL, actif INTEGER NOT NULL CHECK(actif IN (0,1)),
 revision INTEGER NOT NULL, creation TEXT NOT NULL, modification TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS revisions (
 id TEXT NOT NULL, revision INTEGER NOT NULL, fiche TEXT NOT NULL,
 PRIMARY KEY (id, revision)
);
"""
class Conflit(Exception): pass

def horodatage():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

@contextmanager
def connexion():
    BASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(BASE), timeout=2)) as c:
        c.row_factory = sqlite3.Row
        c.executescript(SCHEMA)
        with c:
            yield c

def texte(d, k, taille=120):
    v = d.get(k, "")
    if not isinstance(v, str) or len(v)>taille or any(ord(x)<32 and x not in "\n\t" for x in v):
        raise ValueError("Champ invalide : "+k)
    return v.strip()

def nombre(d,k,facultatif=False):
    v=d.get(k)
    if facultatif and v in (None,""): return None
    if isinstance(v,bool) or not isinstance(v,(int,float)):
        raise ValueError("Nombre requis : "+k)
    if abs(v)>1000000 or not math.isfinite(v):
        raise ValueError("Valeur hors limites : "+k)
    return float(v)

def jour(d,k):
    v=texte(d,k,10)
    if not v: return None
    try:
        if date.fromisoformat(v).isoformat()!=v: raise ValueError()
    except ValueError: raise ValueError("Date invalide : "+k)
    return v

def valider(d):
    if not isinstance(d,dict): raise ValueError("Fiche invalide")
    t=d.get("type")
    if t not in ("TEST","REFERENCE"): raise ValueError("Type invalide")
    mini,maxi,res,tol=(nombre(d,"min_mbar"),nombre(d,"max_mbar"),
                         nombre(d,"resolution_mbar"),nombre(d,"tolerance_mbar",True))
    if mini>=maxi or res<=0 or res>maxi-mini or (tol is not None and (tol<=0 or tol>maxi-mini)):
        raise ValueError("Verifier plage, resolution et tolerance")
    cal,fin=jour(d,"date_etalonnage"),jour(d,"validite_etalonnage")
    if fin and (not cal or fin<cal): raise ValueError("Dates d'etalonnage incoherentes")
    return dict(type=t,fabricant=texte(d,"fabricant"),modele=texte(d,"modele"),
                serie=texte(d,"serie"),min_mbar=mini,max_mbar=maxi,resolution_mbar=res,
                tolerance_mbar=tol,date_etalonnage=cal,validite_etalonnage=fin,
                certificat=texte(d,"certificat"),notes=texte(d,"notes",1000))

def identifiant(v):
    if not isinstance(v,str) or not re.fullmatch(r"MANO-(?!000)[0-9]{3}",v):
        raise ValueError("Reference attendue : MANO-001 a MANO-999")
    return v

def fiche(c, ref):
    r=c.execute("SELECT * FROM instruments WHERE id=?", (ref,)).fetchone()
    return dict(r) if r else None

def historique(c, f):
    c.execute("INSERT INTO revisions VALUES (?,?,?)",
              (f["id"],f["revision"],json.dumps(f,ensure_ascii=False,allow_nan=False)))

def liste():
    with connexion() as c:
        return [dict(r) for r in c.execute("SELECT * FROM instruments ORDER BY id")]

def enregistrer(d):
    if not isinstance(d,dict): raise ValueError("Requete invalide")
    action=d.get("action")
    ref=identifiant(d.get("id"))
    now=horodatage()
    with connexion() as c:
        c.execute("BEGIN IMMEDIATE")
        ancien=fiche(c,ref)
        if action=="creer":
            if ancien: raise Conflit("Reference deja utilisee, meme archivee")
            v=valider(d)
            f=dict(id=ref,**v,actif=1,revision=1,creation=now,modification=now)
            noms=tuple(f)
            c.execute("INSERT INTO instruments ("+",".join(noms)+") VALUES ("+
                      ",".join("?" for _ in noms)+")",tuple(f[k] for k in noms))
        else:
            if not ancien: raise Conflit("Instrument introuvable")
            if type(d.get("revision")) is not int or d["revision"]!=ancien["revision"]:
                raise Conflit("Fiche modifiee depuis son ouverture : recharger")
            if action=="modifier":
                if not ancien["actif"]: raise Conflit("Restaurer la fiche avant modification")
                v=valider(d)
                if v["type"]!=ancien["type"]: raise ValueError("Le type d'un instrument est permanent")
            elif action=="archiver":
                if not ancien["actif"]: raise Conflit("Deja archive")
                v={"actif":0}
            elif action=="restaurer":
                if ancien["actif"]: raise Conflit("Deja actif")
                v={"actif":1}
            else: raise ValueError("Action inconnue")
            v.update(revision=ancien["revision"]+1,modification=now)
            c.execute("UPDATE instruments SET "+",".join(k+"=?" for k in v)+" WHERE id=?",
                      (*v.values(),ref))
            f=fiche(c,ref)
        historique(c,f)
        return f

def repondre(h, objet, status=200):
    b=json.dumps(objet,ensure_ascii=False,allow_nan=False).encode("utf-8")
    h.send_response(status)
    h.send_header("Content-Type","application/json; charset=utf-8")
    h.send_header("Cache-Control","no-store")
    h.send_header("X-Content-Type-Options","nosniff")
    h.send_header("Content-Length",str(len(b)))
    h.end_headers(); h.wfile.write(b)

def get(h):
    if urlsplit(h.path).path=="/manometres":
        b=Path(__file__).with_name("manometres.html").read_bytes()
        h.send_response(200)
        h.send_header("Content-Type","text/html; charset=utf-8")
        h.send_header("Cache-Control","no-store")
        h.send_header("X-Content-Type-Options","nosniff")
        h.send_header("X-Frame-Options","DENY")
        h.send_header("Content-Length",str(len(b)))
        h.end_headers(); h.wfile.write(b); return
    try: repondre(h, {"instruments":liste()})
    except (OSError,sqlite3.Error): repondre(h,{"erreur":"Registre indisponible"},503)

def post(h):
    # Le serveur existant est HTTP local. Refuser les POST provenant d'un autre site.
    host=h.headers.get("Host","")
    origine=h.headers.get("Origin","")
    if not host or origine!="http://"+host:
        return repondre(h,{"erreur":"Origine non autorisee"},403)
    if h.headers.get("Content-Type","").split(";")[0].strip().lower()!="application/json":
        return repondre(h,{"erreur":"JSON requis"},415)
    try: taille=int(h.headers.get("Content-Length","-1"))
    except ValueError: taille=-1
    if not 0<taille<=16384:
        return repondre(h,{"erreur":"Taille invalide"},413)
    try:
        d=json.loads(h.rfile.read(taille))
        repondre(h,{"instrument":enregistrer(d)},201 if d.get("action")=="creer" else 200)
    except Conflit as e: repondre(h,{"erreur":str(e)},409)
    except (ValueError,TypeError,UnicodeError) as e: repondre(h,{"erreur":str(e)},400)
    except (OSError,sqlite3.Error): repondre(h,{"erreur":"Registre indisponible"},503)
