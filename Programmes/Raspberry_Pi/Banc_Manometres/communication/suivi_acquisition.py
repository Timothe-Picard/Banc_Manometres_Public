from pathlib import Path
import json
import os
import time
import uuid

DOSSIER = Path(__file__).resolve().parent
ETAT = DOSSIER / "acquisition_active.json"
ARRET = DOSSIER / "arret_acquisition.json"

def ecrire(chemin, donnees):
    temporaire = chemin.with_name(chemin.name + "." + uuid.uuid4().hex)
    try:
        temporaire.write_text(json.dumps(donnees), encoding="utf-8")
        os.replace(temporaire, chemin)
    finally:
        temporaire.unlink(missing_ok=True)

def identite(pid):
    try:
        stat = Path(f"/proc/{int(pid)}/stat").read_text()
        return stat.rsplit(")", 1)[1].split()[19]
    except (OSError, ValueError, TypeError, IndexError):
        return None

def lire():
    try:
        e = json.loads(ETAT.read_text())
        if e["identite"] and identite(e["pid"]) == e["identite"]:
            return e
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None

def demarrer(reference):
    try:
        config = json.loads(
            (DOSSIER.parent / "configuration.json").read_text()
        )
        consigne = config.get("consigne_mbar")
    except (OSError, ValueError):
        consigne = None

    etat = {
        "id": uuid.uuid4().hex,
        "pid": os.getpid(),
        "identite": identite(os.getpid()),
        "reference": reference,
        "consigne": consigne,
        "debut": time.monotonic()
    }
    ecrire(ETAT, etat)
    return etat["id"]

def demander_arret():
    etat = lire()
    if not etat:
        return False
    ecrire(ARRET, {"id": etat["id"]})
    return True

def arret_demande(session):
    try:
        return json.loads(ARRET.read_text()).get("id") == session
    except (OSError, ValueError):
        return False

def terminer():
    ETAT.unlink(missing_ok=True)
