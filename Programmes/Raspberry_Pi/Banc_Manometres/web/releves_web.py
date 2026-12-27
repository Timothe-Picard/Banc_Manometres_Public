"""API de releves : aucune commande au microcontroleur."""
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
root=str(Path(__file__).resolve().parent.parent)
if root not in sys.path:sys.path.insert(0,root)
from communication import releves_metrologiques as met
from web.registre_manometres import repondre
from gestion.synthese_releves import synthese

def get(h):
    try:
        q=parse_qs(urlsplit(h.path).query)
        if set(q)!={"operation"} or len(q["operation"])!=1:
            raise ValueError("Operation requise")
        op=q["operation"][0]
        met.assoc.chemin(op)
        return repondre(h,synthese(met.assoc.lire_operation(op)))
    except ValueError as e:return repondre(h,{"erreur":str(e)},400)
    except (OSError,KeyError,TypeError):return repondre(h,{"erreur":"Historique indisponible"},503)

def post(h):
    host=h.headers.get("Host","")
    if not host or h.headers.get("Origin","")!="http://"+host:
        return repondre(h,{"erreur":"Origine non autorisee"},403)
    if h.headers.get_content_type()!="application/json":
        return repondre(h,{"erreur":"JSON requis"},415)
    try: taille=int(h.headers.get("Content-Length","-1"))
    except ValueError:taille=-1
    if not 0<taille<=16384:return repondre(h,{"erreur":"Taille invalide"},413)
    try:return repondre(h,met.enregistrer(json.loads(h.rfile.read(taille))),201)
    except met.Conflit as e:return repondre(h,{"erreur":str(e)},409)
    except (ValueError,TypeError,UnicodeError,OverflowError) as e:return repondre(h,{"erreur":str(e)},400)
    except (OSError,KeyError):return repondre(h,{"erreur":"Releve indisponible; actualiser avant de reessayer"},503)
