import csv
import math
from statistics import mean
from pathlib import Path

class AcquisitionTropLongue(ValueError):
    pass

def nombre(valeur):
    try:
        v = float(valeur)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError):
        return None

# HISTORIQUE_MULTIPALIERS_V1
def _observer_palier(meta, ligne, t):
    """Metadonnees d'observation, jamais de reconstitution par la pression."""
    if meta["type_cycle"]!="MULTIPALIERS":
        return
    mode=ligne.get("mode_multipaliers")
    if mode in ("AUTO","MANUEL"):
        if meta["mode_multipaliers"] is None: meta["mode_multipaliers"]=mode
        elif meta["mode_multipaliers"]!=mode: meta["mode_multipaliers"]="INCONNU"
    n=nombre(ligne.get("nombre_paliers"))
    if n is not None and 1<=n<=20 and n==int(n):
        if meta["nombre_paliers"] is None: meta["nombre_paliers"]=int(n)
    v=nombre(ligne.get("paliers_valides"))
    if v is not None and 0<=v<=20 and v==int(v):
        meta["paliers_valides"]=int(v)
    issue=ligne.get("issue_multipaliers")
    if issue in ("PALIERS_COMPLETS","INTERROMPU","DEFAUT","FIN_NON_CONFIRMEE"):
        meta["issue_multipaliers"]=issue
    if t is None or t<0:return
    segments=meta["segments_paliers"]
    if segments and t<segments[-1]["fin_s"]:return
    if ligne.get("type_ligne")=="EVENEMENT" and ligne.get("evenement")=="FIN":
        if segments:segments[-1]["fin_s"]=t
        return
    if ligne.get("type_ligne") not in ("EVENEMENT","MESURE"):return
    palier=nombre(ligne.get("palier"))
    cible=nombre(ligne.get("consigne_mbar"))
    phase=ligne.get("phase_regulation")
    if ligne.get("etat_regulation_disponible")!="1":
        cle=("INCONNU",None,None)
    elif phase=="PURGE":
        cle=("PURGE",None,None)
    elif phase in ("TERMINE","DEFAUT","ATTENTE"):
        cle=("INCONNU",None,None)
    elif palier is not None and palier==int(palier) and 1<=palier<=20 and cible is not None and 0<=cible<=300:
        cle=("PALIER",int(palier),cible)
    else:
        cle=("INCONNU",None,None)
    if segments:
        dernier=segments[-1]
        if (dernier["type"],dernier["palier"],dernier["consigne_mbar"])==cle:
            dernier["fin_s"]=t
            return
        dernier["fin_s"]=t
    segments.append(dict(type=cle[0],palier=cle[1],consigne_mbar=cle[2],debut_s=t,fin_s=t))


def _lire_details(chemin, limite=None):
    points = []
    date = None
    consignes = set()
    meta = {"type_cycle": None, "issue_cycle": None, "duree_cycle": None,
            "branche_mbar": None, "id_operation": None, "defaut": None,
            "mode_multipaliers":None,"nombre_paliers":None,"paliers_valides":None,
            "issue_multipaliers":None,"segments_paliers":[],"origine_commande":None}
    with Path(chemin).open(encoding="utf-8", newline="") as f:
        lecteur = csv.DictReader(f)
        champs = lecteur.fieldnames or []
        cycle = "type_ligne" in champs
        nouvelles_colonnes = "moyenne_valide" in champs
        for ligne in lecteur:
            if date is None:
                date = ligne.get("date_heure")
                if cycle:
                    meta.update(type_cycle=ligne.get("mode_cycle") or "INCONNU",
                                id_operation=ligne.get("id_operation"),
                                branche_mbar=nombre(ligne.get("branche_mbar")))
            t = nombre(ligne.get("temps_s"))
            consigne = nombre(ligne.get("consigne_mbar"))
            if consigne is not None:
                consignes.add(consigne)
            if cycle:
                _observer_palier(meta,ligne,t)
                if meta["origine_commande"] is None and ligne.get("instruments_json"):
                    try:
                        import json
                        a=json.loads(ligne["instruments_json"])
                        if a.get("id_operation")==meta["id_operation"] and a.get("source") in ("WEB","TFT","TEST_LOCAL"):
                            meta["origine_commande"]=a["source"]
                    except (ValueError,TypeError,AttributeError):pass
                # Ne jamais traiter les evenements comme des echantillons.
                if ligne.get("type_ligne") == "EVENEMENT":
                    if ligne.get("evenement") == "FIN":
                        issue = ligne.get("issue_cycle")
                        meta.update(issue_cycle=issue if issue in ("TERMINE","DEFAUT","FIN_NON_CONFIRMEE") else "FIN_NON_CONFIRMEE",
                                    duree_cycle=t if t is not None and t >= 0 else None,
                                    defaut=ligne.get("defaut_regulation") or None)
                    continue
                if ligne.get("type_ligne") != "MESURE":
                    continue
            if limite is not None and len(points) >= limite:
                raise AcquisitionTropLongue("Acquisition trop longue")
            ph = nombre(ligne.get("honeywell_mbar")) if ligne.get("honeywell_valide") == "1" else None
            pm = nombre(ligne.get("mpx_mbar")) if ligne.get("mpx_valide") == "1" else None
            if ligne.get("etat_uart") == "0":
                ph = pm = None
            moyenne = ecart = None
            if ph is not None and pm is not None:
                if nouvelles_colonnes:
                    if ligne.get("moyenne_valide") == "1":
                        moyenne = nombre(ligne.get("pression_moyenne_mbar"))
                        ecart = nombre(ligne.get("ecart_capteurs_mbar"))
                        if moyenne is None or ecart is None or ecart < 0:
                            moyenne = ecart = None
                else:
                    moyenne = round((ph + pm) / 2, 3)
                    ecart = round(abs(ph - pm), 3)
            point = {"t": t, "h": ph, "m": pm, "p": moyenne, "e": ecart,
                     "he": ligne.get("honeywell_etalonne") == "1",
                     "me": ligne.get("mpx_etalonne") == "1",
                     "erreur": ligne.get("erreur_moyenne") or ("MESURE INDISPONIBLE" if moyenne is None else "")}
            if cycle:
                disponible = ligne.get("etat_regulation_disponible") == "1"
                point.update(phase=ligne.get("phase_regulation") if disponible else None,
                             pwm=nombre(ligne.get("pwm_pct")) if disponible else None,
                             pression_regulation=nombre(ligne.get("pression_regulation_mbar")) if disponible else None,
                             perte=nombre(ligne.get("perte_etancheite_mbar")) if disponible else None,
                             ev1=nombre(ligne.get("ev1_commande")) if disponible else None,
                             ev2=nombre(ligne.get("ev2_commande")) if disponible else None,
                             ev3=nombre(ligne.get("ev3_commande")) if disponible else None,
                             masque_applique=nombre(ligne.get("masque_applique")) if disponible else None)
            points.append(point)
    if cycle and not meta["issue_cycle"]:
        meta["issue_cycle"] = "FIN_NON_CONFIRMEE"
    consigne = next(iter(consignes)) if len(consignes) == 1 else None
    return points, date, consigne, meta

def lire_acquisition(chemin, limite=None):
    points, date, consigne, _ = _lire_details(chemin, limite)
    return points, date, consigne

def statistiques(points, cle):

    valeurs = [
        p[cle] for p in points
        if p[cle] is not None
    ]

    return {
        "valides": len(valeurs),
        "invalides": len(points) - len(valeurs),
        "min": min(valeurs) if valeurs else None,
        "max": max(valeurs) if valeurs else None,
        "moy": mean(valeurs) if valeurs else None
    }


def resume_acquisition(chemin):
    points, date, consigne, meta = _lire_details(chemin)
    duree = max((p["t"] for p in points if p["t"] is not None), default=0.0)
    if meta["duree_cycle"] is not None:
        duree = max(duree, meta["duree_cycle"])
    def etalonnage(cle, flag):
        valides = [p for p in points if p[cle] is not None]
        return bool(valides) and all(p[flag] for p in valides)
    return {"date":date,"consigne":consigne,"duree":duree,"nombre":len(points),
            "honeywell":statistiques(points,"h"),"mpx":statistiques(points,"m"),
            "moyenne":statistiques(points,"p"),"ecart":statistiques(points,"e"),
            "honeywell_etalonne":etalonnage("h","he"),"mpx_etalonne":etalonnage("m","me"),
            **meta}
