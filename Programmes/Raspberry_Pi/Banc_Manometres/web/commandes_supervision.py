from pathlib import Path
import json
import math
import os
import signal
import subprocess
import sys
import time

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
from communication.verrou_operations import VerrouOperation, OperationOccupee
from communication.etat_uart import lire_etat_uart
from communication.etat_mesures_reelles import lire_mesures_reelles

from communication import suivi_acquisition as suivi

from communication.calibration_tft import (
    CalibrationHoneywell,
    CalibrationMPX
)

from communication.commandes_uart import (
    FICHIER_COMMANDE,
    lire_json,
    lire_resultat
)

zero_web = None

CONFIG = RACINE / "configuration.json"
MANO = RACINE / "dernier_manometre.json"
processus = None
reference_active = None

def lire(chemin, cle, defaut):
    try:
        return json.loads(chemin.read_text())[cle]
    except (OSError, ValueError, KeyError, TypeError):
        return defaut

def ecrire(chemin, donnees):
    import tempfile
    with tempfile.NamedTemporaryFile(
        mode="w", dir=chemin.parent, delete=False
    ) as f:
        temporaire = Path(f.name)
        try:
            json.dump(donnees, f)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            temporaire.unlink(missing_ok=True)
            raise
    os.replace(temporaire, chemin)

def occupe():
    try:
        with VerrouOperation():
            return False
    except OperationOccupee:
        return True

def repondre(handler, objet, code=200):
    contenu = json.dumps(objet, allow_nan=False).encode()
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(contenu)))
    handler.end_headers()
    handler.wfile.write(contenu)

def etat_zero():
    demande = lire_json(FICHIER_COMMANDE)

    if not demande:
        return None

    nom = demande.get("commande")

    capteurs = {
        "ZERO_HONEYWELL": "Honeywell",
        "ZERO_MPX": "MPX2050DP"
    }

    if nom not in capteurs:
        return None

    identifiant = demande.get("id")

    if not isinstance(identifiant, str):
        return None

    etat = demande.get("etat", "INCONNU")
    en_cours = etat in ("EN_ATTENTE", "EN_COURS")
    message = ""

    resultat = lire_resultat(identifiant)

    if resultat:
        etat = resultat.get("etat", etat)
        message = resultat.get("message", "")

    elif not en_cours:
        etat = "NON CONFIRME"

    if zero_web is not None:
        if zero_web.identifiant == identifiant:
            zero_web.actualiser()

            if not resultat and zero_web.etat == "ERREUR":
                etat = "NON CONFIRME"
                message = zero_web.message

    return {
        "capteur": capteurs[nom],
        "etat": etat,
        "message": message,
        "en_cours": en_cours
    }



# MODE_MANUEL_WEB_V1
from communication import gestionnaire_manuel as manuel

MANUEL_WEB_AUTORISEES = frozenset(manuel.SORTIES) | {"MAN_OFF", "MAN_STOP"}


def etat_manuel_web():
    e = manuel.lire_etat()
    r = manuel.lire_json(manuel.FICHIER_COMMANDE) or {}
    return {
        "etat": e,
        "commande": {
            "id": r.get("id"),
            "nom": r.get("commande"),
            "source": r.get("source"),
            "etat": r.get("etat"),
            "message": r.get("message"),
        } if r else None
    }


def traiter_manuel_web(handler, origine, d):
    # Aucun ARM, RESET ni commande UART arbitraire depuis le Web.
    if handler.path != "/api/supervision/manuel":
        raise ValueError("Route invalide")
    hote = handler.headers.get("Host", "")
    if not hote or origine != "http://" + hote:
        raise ValueError("Origine refusee")
    if set(d) != {"commande"}:
        raise ValueError("Requete manuelle invalide")
    nom = d["commande"]
    if not isinstance(nom, str) or nom not in MANUEL_WEB_AUTORISEES:
        raise ValueError("Commande interdite depuis le Web")
    if nom != "MAN_STOP":
        if not lire_etat_uart():
            raise ValueError("UART indisponible")
        e = manuel.lire_etat()
        if not e or e.get("autorise") is not True:
            raise ValueError("Autorisation locale TFT requise")
        if nom in manuel.SORTIES:
            if (e.get("etat") != "AUTORISE" or e.get("applique") != 0
                    or e.get("mesure_valide") is not True):
                raise ValueError("Etat incompatible avec une activation")
        elif nom == "MAN_OFF":
            if e.get("etat") != "ACTIF" or e.get("applique") not in manuel.SORTIES.values():
                raise ValueError("Aucune sortie active")
    # Le gestionnaire permanent conserve la validation finale, le verrou
    # exclusif, les delais et la priorite STOP.
    try:
        identifiant = manuel.deposer(nom, source="WEB")
    except RuntimeError as erreur:
        raise ValueError(str(erreur)) from erreur
    return repondre(handler, {
        "succes": True, "id": identifiant, "etat": "EN_ATTENTE"
    })


# PREPARATION_REGULATION_WEB_API_V1
from communication import preparation_regulation
from communication import releves_metrologiques

def traiter_regulation_web(handler,origine,d,action):
    hote=handler.headers.get("Host","")
    if not hote or origine!="http://"+hote or handler.path!="/api/supervision/"+action:
        raise ValueError("Origine ou route refusee")
    if action=="regulation-suivant":
        if set(d)!={"operation","palier","revision"} or not isinstance(d["operation"],str) or type(d["palier"]) is not int or not isinstance(d["revision"],str):
            raise ValueError("Parametres invalides")
        r=preparation_regulation.suivant_web(d["operation"],d["palier"],d["revision"])
        return repondre(handler,{"succes":True,**r})
    if action=="regulation-demarrer":
        if d.get("mode")=="MULTIPALIERS":
            if set(d)!={"mode","numero","branche","plan","revision","revision_instruments"} or not isinstance(d["revision"],str) or type(d["revision_instruments"]) is not int:
                raise ValueError("Parametres invalides")
            r=preparation_regulation.demarrer_multipaliers_web(d["numero"],d["branche"],d["plan"],d["revision"],d["revision_instruments"])
            return repondre(handler,{"succes":True,**r})
        if set(d)!={"mode","numero","consigne","branche","revision","revision_instruments"} or not isinstance(d["revision"],str) or type(d["revision_instruments"]) is not int:
            raise ValueError("Parametres invalides")
        r=preparation_regulation.demarrer_web(d["mode"],d["numero"],d["consigne"],d["branche"],d["revision"],d["revision_instruments"])
        return repondre(handler,{"succes":True,**r})
    if action=="regulation-reset":
        if set(d)!={"revision"} or not isinstance(d["revision"],str):
            raise ValueError("Parametres invalides")
        r=preparation_regulation.reinitialiser_web(d["revision"])
        return repondre(handler,{"succes":True,**r})
    if action=="regulation-preparer":
        raise ValueError("Actualiser la page : utiliser le demarrage direct")
    if action=="regulation-annuler":
        if set(d)!={"id"} or not isinstance(d["id"],str):
            raise ValueError("Identifiant invalide")
        preparation_regulation.annuler(d["id"])
        return repondre(handler,{"succes":True,"message":"Demande annulee"})
    if action=="regulation-stop":
        if d:
            raise ValueError("Requete invalide")
        try:
            r=preparation_regulation.stop_web()
        except RuntimeError as err:
            raise ValueError(str(err)) from err
        return repondre(handler,{"succes":True,**r})
    raise ValueError("Action interdite")

def envoyer_etat(handler):
    zero = etat_zero()
    actif = processus is not None and processus.poll() is None
    mesures = lire_mesures_reelles() if lire_etat_uart() else None
    acquisition = suivi.lire()
    if acquisition:
        acquisition["temps_s"] = max(
            0, time.monotonic() - acquisition["debut"]
        )
    repondre(handler, {
        "acquisition": acquisition,
        "consigne": lire(CONFIG, "consigne_mbar", 200),
        "numero": lire(MANO, "numero_manometre", 1),
        "web_actif": actif,
        "reference_active": reference_active if actif else None,
        "occupe": occupe() or actif or bool(
            zero and zero["en_cours"]
        ),
        "calibration": zero,
        "manuel": etat_manuel_web(),
        "regulation": preparation_regulation.etat_web(),
        "metrologie": releves_metrologiques.vue_active(),
        "mesures": mesures
    })

def traiter_post(handler):
    global processus, reference_active, zero_web
    try:
        origine = handler.headers.get("Origin")
        if origine and origine != "http://" + handler.headers.get("Host", ""):
            raise ValueError("Origine refusee")
        if handler.headers.get_content_type() != "application/json":
            raise ValueError("Format JSON requis")
        taille = int(handler.headers.get("Content-Length", 0))
        if not 0 < taille <= 2048:
            raise ValueError("Taille invalide")
        d = json.loads(handler.rfile.read(taille))
        if not isinstance(d, dict):
            raise ValueError("Requete invalide")

        action = handler.path.rsplit("/", 1)[-1]
        if action in ("regulation-preparer","regulation-annuler","regulation-stop","regulation-demarrer","regulation-reset","regulation-suivant"):
            return traiter_regulation_web(handler,origine,d,action)
        if action == "manuel":
            return traiter_manuel_web(handler, origine, d)
        zero = etat_zero()

        if action in ("regler", "demarrer"):
            if zero and zero["en_cours"]:
                raise ValueError("Mise a zero en cours")

        if action == "zero":

            # Confirmation explicite provenant du navigateur.
            if origine != "http://" + handler.headers.get("Host", ""):
                raise ValueError("Origine refusee")

            if d.get("atmosphere") is not True:
                raise ValueError("Confirmation atmosphere obligatoire")

            if (
                suivi.lire()
                or occupe()
                or (processus is not None and processus.poll() is None)
                or (zero and zero["en_cours"])
            ):
                raise ValueError("Banc occupe")

            capteur = d.get("capteur")

            if capteur == "honeywell":
                calibration = CalibrationHoneywell()

            elif capteur == "mpx2050dp":
                calibration = CalibrationMPX()

            else:
                raise ValueError("Capteur inconnu")

            if not calibration.lancer():
                raise ValueError(calibration.message)

            zero_web = calibration

        elif action == "regler":
            consigne = d.get("consigne")
            numero = d.get("numero")
            if (type(consigne) not in (int, float)
                or not math.isfinite(consigne) or not 0 <= consigne <= 300
                or type(numero) is not int or not 1 <= numero <= 999):
                raise ValueError("Consigne ou numero invalide")
            if processus is not None and processus.poll() is None:
                raise ValueError("Acquisition Web active")
            try:
                with VerrouOperation():
                    ecrire(CONFIG, {"consigne_mbar": consigne})
                    ecrire(MANO, {"numero_manometre": numero})
            except OperationOccupee:
                raise ValueError("Banc occupe")

        elif action == "demarrer":
            if processus is not None and processus.poll() is None:
                raise ValueError("Acquisition Web deja active")
            if occupe() or not lire_etat_uart():
                raise ValueError("Banc occupe ou UART indisponible")
            mesures = lire_mesures_reelles()
            if not mesures or not mesures.get("moyenne_valide"):
                raise ValueError("Deux mesures valides requises")
            numero = lire(MANO, "numero_manometre", 1)
            if type(numero) is not int or not 1 <= numero <= 999:
                raise ValueError("Numero invalide")
            reference_active = f"MANO-{numero:03d}"
            dossier = RACINE / "logs"
            dossier.mkdir(exist_ok=True)
            with (dossier / "acquisition_web.log").open("a") as log:
                processus = subprocess.Popen(
                    [sys.executable, "-u",
                     str(RACINE / "gestion/acquisition_reelle.py"),
                     "--reference", reference_active],
                    stdin=subprocess.DEVNULL, stdout=log,
                    stderr=subprocess.STDOUT
                )
        elif action == "arreter":
            if not suivi.demander_arret():
                raise ValueError("Aucune acquisition active")
        else:
            raise ValueError("Action inconnue")

        repondre(handler, {"succes": True})
    except (ValueError, OSError, TypeError) as erreur:
        repondre(handler, {"erreur": str(erreur)}, 409)
