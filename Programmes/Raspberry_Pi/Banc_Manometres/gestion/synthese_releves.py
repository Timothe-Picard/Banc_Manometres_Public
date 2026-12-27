"""Lecture et synthese des releves figes, sans acces aux commandes du banc."""
from datetime import datetime
from communication import releves_metrologiques as met

STATUTS = ("DANS_TOLERANCE","HORS_TOLERANCE","HORS_PLAGE","NON_EVALUE")

def verifier(a, i, consigne, d):
    s=a["selection"]
    if (d.get("version")!=1 or d.get("operation")!=a["id_operation"] or d.get("palier")!=i
        or d.get("mode")!=a["mode"] or d.get("revision_selection")!=s["revision"]
        or met.nombre(d["consigne_mbar"])!=met.nombre(consigne) or d.get("reference")!=s["reference"]):
        raise ValueError("Releve non associe au palier")
    if d.get("source")!="WEB":
        raise ValueError("Origine du releve inconnue")
    date=datetime.fromisoformat(d["date_capture"])
    if date.tzinfo is None:raise ValueError("Date sans fuseau")
    met.nombre(d["pression_banc_mbar"])
    lignes=d["comparaisons"]
    if not isinstance(lignes,list) or len(lignes)!=len(s["tests"]):
        raise ValueError("Liste instruments incoherente")
    vals={s["reference"]:d["lecture_reference_mbar"]}
    for l in lignes:
        if l["instrument"] in vals:raise ValueError("Instrument en double")
        vals[l["instrument"]]=l["lecture_mbar"]
    calc=met.calculer(s,vals)
    if calc["comparaisons"]!=lignes:
        raise ValueError("Calcul ou tolerance incoherents")
    return d

def synthese(a):
    if not a or a["selection"]["etat"]!="ASSOCIE":
        return {"associe":False,"paliers":[],"instruments":[]}
    plan=met.programme(a)
    if not plan:
        return {"associe":True,"paliers":[],"instruments":[]}
    if not 1<=len(plan)<=20:raise ValueError("Nombre de paliers invalide")
    s=a["selection"]
    instruments={k:{"instrument":k,"tolerance_mbar":s["fiches"][k].get("tolerance_mbar"),
        "attendus":len(plan),"releves":0,"max_abs_mbar":None,"palier_max":None,
        "absents":0,"illisibles":0,**{x:0 for x in STATUTS}} for k in s["tests"]}
    paliers=[]
    for i,p in enumerate(plan,1):
        consigne=p["pression_mbar"]
        d=None;etat="ABSENT"
        try:
            d=met.lire(a["id_operation"],i)
            if d is not None:
                d=verifier(a,i,consigne,d)
                etat="ENREGISTRE"
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
            d=None;etat="ILLISIBLE"
        paliers.append({"palier":i,"consigne_mbar":consigne,"etat_releve":etat,"releve":d})
        if d is None:
            for z in instruments.values():z["absents" if etat=="ABSENT" else "illisibles"]+=1
            continue
        for l in d["comparaisons"]:
            z=instruments[l["instrument"]]
            z["releves"]+=1;z[l["resultat"]]+=1
            v=l["erreur_absolue_mbar"]
            if z["max_abs_mbar"] is None or v>z["max_abs_mbar"]:
                z["max_abs_mbar"]=v;z["palier_max"]=i
    return {"operation":a["id_operation"],"associe":True,"paliers":paliers,
            "instruments":list(instruments.values()),
            "nombre_attendus":len(plan),"nombre_releves":sum(p["etat_releve"]=="ENREGISTRE" for p in paliers),
            "nombre_absents":sum(p["etat_releve"]=="ABSENT" for p in paliers),
            "nombre_illisibles":sum(p["etat_releve"]=="ILLISIBLE" for p in paliers)}
