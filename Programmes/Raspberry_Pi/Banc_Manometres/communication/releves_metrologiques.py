"""Releves manuels immuables par operation et palier. Aucun pilotage UART."""
import json
import math
import os
import tempfile
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from . import association_cycles as assoc
from . import gestionnaire_regulation as reg

DOSSIER = assoc.RACINE / "donnees" / "releves_metrologiques"

class Conflit(RuntimeError):
    pass

def nombre(v):
    if type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1000000:
        raise ValueError("Lecture numerique finie requise (mbar)")
    return Decimal(str(v))

def chemin(op, palier):
    assoc.chemin(op)
    if type(palier) is not int or not 1 <= palier <= 20:
        raise ValueError("Palier invalide")
    return DOSSIER / f"{op}-P{palier:02d}.json"

def lire(op, palier):
    p = chemin(op, palier)
    try:
        with p.open(encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return None
    if d.get("operation") != op or d.get("palier") != palier:
        raise OSError("Releve incoherent")
    return d

def programme(a):
    if a["mode"] == "REGULATION":
        return [{"pression_mbar": a["consigne_mbar"]}]
    if a["mode"] == "MULTIPALIERS":
        return a["programme"]["paliers"]
    return []

def contexte():
    e = reg.lire_etat()
    if not e:
        return None, None, None, "Etat du banc indisponible"
    a = assoc.associer_etat(e)
    if not a or a["selection"]["etat"] != "ASSOCIE":
        return e, None, None, "Aucun instrument associe a ce cycle"
    p = programme(a)
    if not p:
        return e, a, None, "Pas de releve de comparaison en etancheite"
    m = e.get("multipaliers") or {}
    i = m.get("palier") if a["mode"] == "MULTIPALIERS" else 1
    if type(i) is not int or not 1 <= i <= len(p):
        return e, a, None, "Palier non confirme"
    if p[i-1]["pression_mbar"] != e.get("consigne_mbar"):
        return e, a, None, "Consigne du palier non confirmee"
    if e.get("actif") is not True or e.get("etat") != "MAINTIEN":
        return e, a, i, "Attendre la stabilisation du palier"
    if (e.get("mesure_valide") is not True or e.get("defaut")
        or time.time()-e["date_reception"] > 2.5
        or abs(nombre(e["pression_mbar"])-nombre(e["consigne_mbar"])) > 2):
        return e, a, i, "Pression non stable ou mesure indisponible"
    if a["mode"] == "MULTIPALIERS" and (m.get("pret") is not True or m.get("transition") is not False):
        return e, a, i, "Palier en transition ou non stable"
    c = reg.lire_json(reg.FICHIER_COMMANDE) or {}
    if c.get("etat") in ("EN_ATTENTE", "EN_COURS"):
        return e, a, i, "Commande de regulation en cours"
    return e, a, i, None

def vue_active():
    try:
        e, a, i, motif = contexte()
        v = {"autorise": motif is None, "message": motif, "operation": e.get("operation") if e else None,
             "palier": i, "actif": bool(e and e.get("actif")), "selection": None, "releve": None}
        if a and i:
            v.update(selection=a["selection"], consigne_mbar=programme(a)[i-1]["pression_mbar"],
                     nombre=len(programme(a)), mode=a["mode"],
                     mode_multipaliers=(a.get("programme") or {}).get("mode"),
                     releve=lire(a["id_operation"],i))
            if v["releve"]:
                v.update(autorise=False, message="Releve deja enregistre")
        return v
    except (OSError, ValueError, KeyError, TypeError):
        return {"autorise":False,"message":"Releves indisponibles"}

def en_plage(fiche, val):
    return nombre(fiche["min_mbar"]) <= val <= nombre(fiche["max_mbar"])

def calculer(selection, lectures):
    ids = [selection["reference"], *selection["tests"]]
    if not isinstance(lectures, dict) or set(lectures) != set(ids):
        raise ValueError("Renseigner exactement tous les instruments associes")
    vals = {k:nombre(lectures[k]) for k in ids}
    ref = ids[0]; fiches = selection["fiches"]; r = vals[ref]
    lignes = []
    for k in ids[1:]:
        f = fiches[k]; erreur = vals[k]-r
        tolerance = f.get("tolerance_mbar")
        tol = nombre(tolerance) if tolerance is not None else None
        if not en_plage(fiches[ref],r) or not en_plage(f,vals[k]):
            etat = "HORS_PLAGE"
        elif tol is None or tol < 0:
            etat = "NON_EVALUE"
        else:
            etat = "DANS_TOLERANCE" if abs(erreur)<=tol else "HORS_TOLERANCE"
        lignes.append({"instrument":k,"lecture_mbar":float(vals[k]),"erreur_mbar":float(erreur),
                       "erreur_absolue_mbar":float(abs(erreur)),"tolerance_mbar":tolerance,"resultat":etat})
    return {"reference":ref,"lecture_reference_mbar":float(r),"comparaisons":lignes}

def enregistrer(d, source="WEB"):
    if not isinstance(d,dict) or set(d)!={"operation","palier","lectures"}:
        raise ValueError("Contenu du releve invalide")
    op,i=d["operation"],d["palier"]
    p=chemin(op,i)
    if p.exists():
        raise Conflit("Releve deja enregistre")
    e,a,j,motif=contexte()
    if motif or not a or a["id_operation"]!=op or j!=i:
        raise Conflit(motif or "Le palier a change")
    resultats=calculer(a["selection"],d["lectures"])
    # Relire juste avant la sauvegarde : ne jamais appliquer une saisie au palier suivant.
    e2,a2,j2,motif2=contexte()
    if motif2 or a2!=a or j2!=i:
        raise Conflit(motif2 or "Le palier a change")
    obj={"version":1,"operation":op,"palier":i,"mode":a["mode"],
         "date_capture":datetime.now().astimezone().isoformat(timespec="milliseconds"),
         "date_etat_regulation_epoch":e2["date_reception"],"source":source,
         "consigne_mbar":e2["consigne_mbar"],"pression_banc_mbar":e2["pression_mbar"],
         "revision_selection":a["selection"]["revision"],**resultats}
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".releve-",dir=p.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(obj,f,ensure_ascii=False,allow_nan=False,indent=2);f.flush();os.fsync(f.fileno())
        try: os.link(tmp,p)
        except FileExistsError: raise Conflit("Releve deja enregistre") from None
        dirfd=os.open(p.parent,os.O_RDONLY)
        try: os.fsync(dirfd)
        finally: os.close(dirfd)
    finally:
        os.unlink(tmp)
    return obj

def historique(op):
    assoc.chemin(op)
    a=assoc.lire_operation(op)
    if not a or a["selection"]["etat"]!="ASSOCIE":
        return {"operation":op,"associe":False,"paliers":[]}
    return {"operation":op,"associe":True,"paliers":[
        {"palier":i,"consigne_mbar":p["pression_mbar"],"releve":lire(op,i)}
        for i,p in enumerate(programme(a),1)]}
