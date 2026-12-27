"""Routes de preparation : cette page ne commande pas le banc."""
import json
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlsplit
root=str(Path(__file__).resolve().parent.parent)
if root not in sys.path: sys.path.insert(0,root)
from communication import selection_instruments as sel
from web.registre_manometres import repondre

def get(h):
    if urlsplit(h.path).path=="/selection-instruments":
        b=Path(__file__).with_name("selection_instruments.html").read_bytes()
        h.send_response(200)
        h.send_header("Content-Type","text/html; charset=utf-8")
        h.send_header("Cache-Control","no-store")
        h.send_header("X-Content-Type-Options","nosniff")
        h.send_header("X-Frame-Options","DENY")
        h.send_header("Content-Length",str(len(b)));h.end_headers();h.wfile.write(b)
    else:
        try: repondre(h,sel.lire())
        except (OSError,sqlite3.Error,ValueError): repondre(h,{"erreur":"Selection indisponible"},503)

def post(h):
    host=h.headers.get("Host","")
    if not host or h.headers.get("Origin","")!="http://"+host:
        return repondre(h,{"erreur":"Origine non autorisee"},403)
    if h.headers.get("Content-Type","").split(";")[0].strip().lower()!="application/json":
        return repondre(h,{"erreur":"JSON requis"},415)
    try: taille=int(h.headers.get("Content-Length","-1"))
    except ValueError: taille=-1
    if not 0<taille<=16384: return repondre(h,{"erreur":"Taille invalide"},413)
    try: repondre(h,sel.enregistrer(json.loads(h.rfile.read(taille))))
    except sel.Conflit as e: repondre(h,{"erreur":str(e)},409)
    except (ValueError,TypeError,UnicodeError) as e: repondre(h,{"erreur":str(e)},400)
    except (sqlite3.Error,OSError): repondre(h,{"erreur":"Selection indisponible"},503)
