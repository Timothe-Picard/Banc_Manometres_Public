"""Commandes Web directes, partagees avec le TFT."""
import fcntl
import math
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from . import gestionnaire_regulation as reg
from . import gestionnaire_manuel as man
from .commandes_uart import lire_json, ecrire_json
from .etat_uart import lire_etat_uart
from .etat_mesures_reelles import lire_mesures_reelles
from .verrou_operations import VerrouOperation, OperationOccupee

DOSSIER=Path(__file__).resolve().parent
FICHIER=DOSSIER/"preparation_regulation_web.json"
VERROU=DOSSIER/"preparation_regulation_web.lock"
DUREE=60.0
MODES={"REGULATION":"REG_RUN_START","ETANCHEITE":"REG_RUN_LEAK"}
BOOT=Path("/proc/sys/kernel/random/boot_id").read_text().strip()


@contextmanager
def verrou(nonbloquant=False):
    with VERROU.open("a+") as f:
        fcntl.flock(f.fileno(),fcntl.LOCK_EX | (fcntl.LOCK_NB if nonbloquant else 0))
        yield


def _lire():
    d=lire_json(FICHIER)
    if not isinstance(d,dict):
        return None
    if d.get("etat")=="ATTENTE_TFT":
        t=d.get("creation_mono")
        age=time.monotonic()-t if type(t) in (int,float) and math.isfinite(t) else -1
        if d.get("boot")!=BOOT or not 0<=age<DUREE:
            return dict(d,etat="EXPIREE",message="Validation TFT expiree",reste_s=0)
        return dict(d,reste_s=max(0,math.ceil(DUREE-age)))
    return d


def lire_demande():
    return _lire()


def _sauver(d,etat,message,**champs):
    d=dict(d,etat=etat,message=message,**champs)
    d.pop("reste_s",None)
    ecrire_json(FICHIER,d)
    return d


def _params(mode,numero,consigne,branche):
    if not isinstance(mode,str) or mode not in MODES or type(numero) is not int or not 1<=numero<=999:
        raise ValueError("Mode ou manometre invalide")
    ref=f"MANO-{numero:03d}"
    c,b,_=reg.parametres(MODES[mode],consigne,branche,ref)
    return MODES[mode],c/100,b//100,ref


def _disponible(attendu="ATTENTE"):
    if not lire_etat_uart():
        raise ValueError("UART indisponible")
    e=reg.lire_etat()
    if not e or e.get("etat")!=attendu or e.get("actif") is not False or any(e.get(k)!=0 for k in ("demande","applique","pwm")) or e.get("mesure_valide") is not True:
        raise ValueError("Regulation non prete : verifier sur TFT")
    m=man.lire_etat()
    if not m or m.get("etat")!="VERROUILLE" or m.get("applique")!=0:
        raise ValueError("Mode manuel non verrouille")
    d=reg.lire_json(reg.FICHIER_COMMANDE) or {}
    if d.get("etat") in ("EN_ATTENTE","EN_COURS"):
        raise ValueError("Commande regulation en cours")
    mesures=lire_mesures_reelles()
    if not mesures or mesures.get("moyenne_valide") is not True:
        raise ValueError("Deux mesures valides requises")
    try:
        with VerrouOperation():
            pass
    except OperationOccupee as exc:
        raise ValueError("Banc occupe") from exc


def demarrer_web(mode,numero,consigne,branche,revision,revision_instruments):
    nom,c,b,ref=_params(mode,numero,consigne,branche)
    with verrou():
        d=_lire()
        if d and d.get("etat")=="ATTENTE_TFT":
            raise ValueError("Ancienne preparation en attente : annuler")
        _disponible()
        ident=reg.deposer(nom,c,b,ref,source="WEB",revision=revision,revision_instruments=revision_instruments)
        return {"id":ident,"message":"Depart transmis : attendre confirmation ATmega"}


# MULTIPALIERS_WEB_V1
def demarrer_multipaliers_web(numero,branche,plan,revision,revision_instruments):
    if type(numero) is not int or not 1<=numero<=999:
        raise ValueError("Manometre invalide")
    plan=reg.multi.verifier(plan,branche)
    with verrou():
        d=_lire()
        if d and d.get("etat")=="ATTENTE_TFT":
            raise ValueError("Ancienne preparation en attente : annuler")
        _disponible()
        ident=reg.deposer("REG_RUN_MULTI",branche=branche,reference=f"MANO-{numero:03d}",source="WEB",
                          revision=revision,revision_instruments=revision_instruments,plan=plan)
        return {"id":ident,"message":"Programme transmis : attendre confirmation ATmega"}

def suivant_web(operation,palier,revision):
    with verrou():
        e=reg.lire_etat()
        m=(e or {}).get("multipaliers") or {}
        if not e or not e.get("actif") or e.get("operation")!=operation or m.get("palier")!=palier or m.get("mode")!="MANUEL" or not m.get("pret") or m.get("transition"):
            raise ValueError("Palier non valide ou modifie")
        ident=reg.deposer("REG_RUN_NEXT",source="WEB",revision=revision,operation_attendue=operation,palier_attendu=palier)
        return {"id":ident,"message":"Validation transmise"}


def reinitialiser_web(revision):
    # Un defaut reste verrouille jusqu'au RESET local.
    with verrou():
        _disponible("TERMINE")
        ident=reg.deposer("REG_RUN_RESET",source="WEB",revision=revision)
        return {"id":ident,"message":"Reinitialisation demandee"}


def preparer(mode,numero,consigne,branche):
    _,c,b,ref=_params(mode,numero,consigne,branche)
    with verrou():
        d=_lire()
        if d and d.get("etat")=="ATTENTE_TFT":
            raise ValueError("Une demande attend deja la validation TFT")
        _disponible()
        nouveau={"id":uuid.uuid4().hex,"mode":mode,"numero":numero,"reference":ref,
                 "consigne":c,"branche":b,"boot":BOOT,"creation_mono":time.monotonic(),
                 "date_creation":time.time()}
        return _sauver(nouveau,"ATTENTE_TFT","Ouvrir le mode concerne sur TFT puis confirmer")


def annuler(identifiant,nonbloquant=False):
    with verrou(nonbloquant):
        d=_lire()
        if not d or d.get("id")!=identifiant or d.get("etat")!="ATTENTE_TFT":
            raise ValueError("Demande absente, expiree ou deja traitee")
        return _sauver(d,"ANNULEE","Demande annulee")


def annuler_si_attente(nonbloquant=False):
    with verrou(nonbloquant):
        d=_lire()
        if d and d.get("etat")=="ATTENTE_TFT":
            _sauver(d,"ANNULEE","Demande annulee localement")
            return True
        return False


def confirmer_tft(identifiant):
    """Appelee uniquement au second appui physique OK, jamais par les routes Web."""
    with verrou(nonbloquant=True):
        d=_lire()
        if not d or d.get("id")!=identifiant or d.get("etat")!="ATTENTE_TFT":
            raise ValueError("Demande expiree ou annulee")
        try:
            nom,c,b,ref=_params(d["mode"],d["numero"],d["consigne"],d["branche"])
            if ref!=d["reference"]:
                raise ValueError("Reference incoherente")
            _disponible()
            # Rendre la validation non rejouable AVANT de deposer la commande.
            _sauver(d,"VALIDEE_TFT","Validation locale recue")
            commande=reg.deposer(nom,c,b,ref,source="TFT")
        except (ValueError,OSError,RuntimeError,TypeError,KeyError) as exc:
            _sauver(d,"REFUSEE",str(exc))
            raise ValueError(str(exc)) from exc
        # Si ce dernier enregistrement echoue, ne jamais retenter un depart.
        # La commande reste suivie par le gestionnaire et le STOP global.
        try:
            _sauver(d,"TRANSMISE","Commande deposee au gestionnaire",commande_id=commande)
        except OSError:
            pass
        return commande


def risque_regulation():
    e=reg.lire_etat()
    d=reg.lire_json(reg.FICHIER_COMMANDE) or {}
    brut=reg.lire_json(reg.FICHIER_ETAT) or {}
    depart=d.get("commande") in reg.DEPARTS
    if depart and d.get("etat") in ("EN_ATTENTE","EN_COURS"):
        return True
    if e and e.get("actif") is True:
        return True
    if not e and brut.get("actif") is True:
        return True
    if depart and d.get("etat")=="SUCCES":
        reception=(e or {}).get("date_reception")
        creation=d.get("date_creation")
        if type(reception) not in (int,float) or type(creation) not in (int,float) or reception<creation:
            return True
    if d.get("commande")=="REG_RUN_STOP" and d.get("etat") in ("EN_ATTENTE","EN_COURS"):
        return True
    return False


def stop_web():
    # Meme verrou que confirmer_tft : l'arret annule une preparation ou
    # preempte une commande deja deposee. Aucun demarrage par le Web.
    with verrou():
        d=_lire()
        annule=bool(d and d.get("etat")=="ATTENTE_TFT")
        if annule:
            _sauver(d,"ANNULEE","Arret demande depuis le Web")
        if risque_regulation():
            ident=reg.deposer("REG_RUN_STOP",source="WEB")
            return {"id":ident,"message":"Demande STOP deposee, attendre confirmation"}
        if annule:
            return {"id":None,"message":"Preparation annulee"}
        # Meme au repos, STOP sur la page regulation invalide la
        # revision des departs Web qui n'ont pas encore ete transmis.
        e=reg.lire_etat()
        if e and e.get("etat") in ("ATTENTE","TERMINE"):
            _disponible(e["etat"])
            ident=reg.deposer("REG_RUN_STOP",source="WEB")
            return {"id":ident,"message":"STOP transmis"}
        raise ValueError("Aucune regulation active ou preparation en attente")


def etat_web():
    e=reg.lire_etat()
    d=_lire()
    c=reg.lire_json(reg.FICHIER_COMMANDE) or {}
    if d:
        # Publier seulement les champs utiles au navigateur.
        d={k:d.get(k) for k in ("id","mode","reference","consigne","branche","etat","message","reste_s","commande_id")}
        if d["etat"]=="TRANSMISE":
            if c.get("id")==d.get("commande_id"):
                d["etat_commande"]=c.get("etat")
                d["message_commande"]=c.get("message")
            else:
                d["etat_commande"]="NON_CONFIRMEE"
    return {"etat":e,"preparation":d,"risque":risque_regulation(),
            "instruments":reg.assoc.resume(),
            "revision_depart":c.get("id") or "AUCUNE",
            "commande":{k:c.get(k) for k in ("id","commande","source","etat","message")} if c else None}
