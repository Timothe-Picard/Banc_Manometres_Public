"""Autorisation de depart Web : uniquement accordee par le TFT local."""
import os
import fcntl
from contextlib import contextmanager
import math
import time
import uuid
import subprocess
from pathlib import Path
if __package__:
    from .commandes_uart import lire_json, ecrire_json
else:
    from commandes_uart import lire_json, ecrire_json

DOSSIER = Path(__file__).resolve().parent
FICHIER = DOSSIER / "autorisation_regulation_web.json"
BOOT = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
DUREE = 300
SERVICES = ("banc-manometres.service", "banc-manometres-communication.service",
            "banc-manometres-web.service")

def identite(pid):
    try:
        # /proc stat : le champ 22 est le temps de naissance du processus.
        s = Path("/proc", str(pid), "stat").read_text().rsplit(")", 1)[1].split()
        if s[0] == "Z": return None
        return s[19]
    except (OSError, IndexError, ValueError):
        return None

def instances():
    res = subprocess.run(["systemctl", "show", "-p", "MainPID", "--value", *SERVICES],
                         capture_output=True, text=True, timeout=3, check=True)
    pids = [int(x) for x in res.stdout.split()]
    if len(pids) != len(SERVICES) or os.getpid() not in pids:
        raise ValueError("AUTORISATION TFT LOCALE REQUISE")
    a = {str(p): identite(p) for p in pids if p > 0}
    if len(a) != len(SERVICES) or not all(a.values()):
        raise ValueError("SERVICES NON DISPONIBLES")
    # Verifier que le processus courant est bien celui du service TFT.
    p = int(subprocess.check_output(["systemctl","show","-p","MainPID","--value",SERVICES[0]],text=True,timeout=2).strip())
    if p != os.getpid():
        raise ValueError("AUTORISATION TFT LOCALE REQUISE")
    return a

@contextmanager
def verrou():
    with (DOSSIER / "autorisation_regulation_web.lock").open("a+") as f:
        fcntl.flock(f.fileno(),fcntl.LOCK_EX)
        yield

def accorder():
    try:
        ps=instances()
    except (subprocess.SubprocessError,OSError) as exc:
        raise ValueError("SERVICES NON DISPONIBLES") from exc
    with verrou():
        ecrire_json(FICHIER, {"id":uuid.uuid4().hex,"boot":BOOT,
                 "expire":time.monotonic()+DUREE,"instances":ps})
    return etat()

def revoquer():
    try:
        with verrou():
            FICHIER.unlink(missing_ok=True)
    except OSError as err:
        print("[PILOTAGE WEB] Revocation impossible :",err,flush=True)
        return False
    return True

def brut():
    try:
        a=lire_json(FICHIER)
        if not isinstance(a,dict) or a.get("boot")!=BOOT: return None
        t=a.get("expire")
        if type(t) not in (int,float) or not math.isfinite(t) or not 0<t-time.monotonic()<=DUREE: return None
        ps=a.get("instances")
        if not isinstance(ps,dict) or len(ps)!=len(SERVICES): return None
        if not all(p.isdigit() and isinstance(v,str) and identite(int(p))==v for p,v in ps.items()): return None
        if not isinstance(a.get("id"),str): return None
        return a
    except (OSError,ValueError,TypeError):
        return None

def etat():
    a=brut()
    return {"autorise":bool(a),"reste_s":math.ceil(a["expire"]-time.monotonic()) if a else 0,
            "revision":a["id"] if a else None}

def valide(revision):
    a=brut()
    return bool(a and isinstance(revision,str) and revision==a["id"])
