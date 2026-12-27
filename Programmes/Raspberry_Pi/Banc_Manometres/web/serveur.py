import re
from http.server import HTTPServer, BaseHTTPRequestHandler
import csv
from urllib.parse import urlsplit, parse_qs
from pathlib import Path
import json
import math
import sys

RACINE_PROJET = Path(__file__).resolve().parent.parent

if str(RACINE_PROJET) not in sys.path:
    sys.path.insert(0, str(RACINE_PROJET))

from communication.etat_uart import lire_etat_uart
from communication.etat_mesures_reelles import lire_mesures_reelles

FICHIER_CONFIG = (
    Path(__file__).resolve().parent.parent
    / "configuration.json"
)


def lire_consigne():
    try:
        with open(FICHIER_CONFIG, "r") as f:
            configuration = json.load(f)

        valeur = configuration["consigne_mbar"]

        if type(valeur) not in (int, float):
            return None

        if not math.isfinite(valeur):
            return None

        if not 0 <= valeur <= 300:
            return None

        return float(valeur)

    except (OSError, ValueError, KeyError, TypeError):
        return None


PORT = 8080

DOSSIER_RAPPORTS = (
    Path(__file__).resolve().parent.parent / "rapports"
)


DOSSIER_ESSAIS = (
    Path(__file__).resolve().parent.parent / "essais"
)


DOSSIER_DONNEES = (
    Path(__file__).resolve().parent.parent / "donnees"
)


PAGE = """
<!DOCTYPE html>
<html lang="fr">

<head>
    <meta charset="UTF-8">
    <meta name="viewport"
          content="width=device-width, initial-scale=1">

    <title>Banc de Manomètres</title>

    <style>
        body {
            margin: 0;
            font-family: Arial, sans-serif;
            background: #071421;
            color: white;
        }

        header {
            background: #123954;
            padding: 22px;
            text-align: center;
            border-bottom: 2px solid #00D9FF;
        }

        h1 {
            margin: 0;
            font-size: 26px;
        }

        .conteneur {
            max-width: 1000px;
            margin: auto;
            padding: 25px;
        }

        .etat {
            text-align: center;
            color: #FF5263;
            margin-bottom: 25px;
        }

        .grille {
            display: grid;
            grid-template-columns:
                repeat(auto-fit, minmax(220px, 1fr));
            gap: 20px;
        }

        .carte {
            background: #10283B;
            padding: 25px;
            border-radius: 12px;
            border: 1px solid #00D9FF;
            text-align: center;
        }

        .titre {
            color: #91A8B8;
            font-size: 15px;
        }

        .valeur {
            font-size: 38px;
            font-weight: bold;
            margin-top: 15px;
            color: #00D9FF;
        }

        .jaune {
            color: #FFD447;
        }

        .vert {
            color: #00E69A;
        }

        .information {
            margin-top: 25px;
            background: #10283B;
            padding: 20px;
            border-radius: 12px;
        }

        footer {
            text-align: center;
            margin-top: 40px;
            color: #91A8B8;
        }
    </style>
</head>

<body>

<header>
    <h1>⚙️ BANC DE MANOMÈTRES</h1>
    <p>Interface de supervision</p>
</header>

<div class="conteneur">

    <div class="etat" id="etat-atmega">
        ● ATmega1284 : EN ATTENTE
    </div>

    <div class="grille">

        <div class="carte">
            <div class="titre">HONEYWELL</div>
            <div class="valeur" id="pression-honeywell">
                --- mbar
            </div>
        </div>

        <div class="carte">
            <div class="titre">MPX2050DP</div>
            <div class="valeur vert" id="pression-mpx" style="font-size:22px;">
                INDISPONIBLE
            </div>
        </div>

        <div class="carte">
            <div class="titre">MOYENNE</div>
            <div class="valeur jaune" id="pression-moyenne">
                ---
            </div>
        </div>

        <div class="carte">
            <div class="titre">CONSIGNE</div>
            <div class="valeur jaune" id="consigne">
                --- mbar
            </div>
        </div>

    </div>

    <div class="information">
        <h3>État du système</h3>

        <p>Pompe : COMMANDE INACTIVE</p>
        <p id="etat-acquisition">Acquisition : EN ATTENTE</p>
        <p id="etat-communication">Communication : EN ATTENTE</p>

        <p id="information-mesure" style="color:#91A8B8">
            Acquisition réelle en attente.
        </p>
    </div>

    <footer>
        Banc de vérification des manomètres
    </footer>

</div>


<script>
async function actualiserMesures() {

    const afficher = (id, valeur) => {
        document.getElementById(id).textContent = valeur;
    };

    try {

        const reponse = await fetch("/api/etat", {
            cache: "no-store"
        });

        if (!reponse.ok) {
            throw new Error("Serveur indisponible");
        }

        const donnees = await reponse.json();

        // Consigne

        if (
            typeof donnees.consigne_mbar === "number"
            && Number.isFinite(donnees.consigne_mbar)
        ) {
            afficher(
                "consigne",
                donnees.consigne_mbar.toFixed(1) + " mbar"
            );
        } else {
            afficher("consigne", "--- mbar");
        }

        // Etat ATmega

        const connecte = donnees.atmega_connecte === true;

        afficher(
            "etat-atmega",
            connecte
                ? "● ATmega1284 : CONNECTE"
                : "● ATmega1284 : HORS LIGNE"
        );

        document.getElementById("etat-atmega").style.color =
            connecte ? "#00E69A" : "#FF5263";


        const h = donnees.honeywell;
        const m = donnees.mpx2050dp;

        const valide = c =>
            connecte && c && c.valide === true &&
            typeof c.pression_mbar === "number" &&
            Number.isFinite(c.pression_mbar);

        const hOK = Boolean(valide(h));
        const mOK = Boolean(valide(m));

        afficher("pression-honeywell",
            hOK ? h.pression_mbar.toFixed(2) + " mbar" : "INDISPONIBLE");

        afficher("pression-mpx",
            mOK ? m.pression_mbar.toFixed(2) + " mbar" : "INDISPONIBLE");

        const moyenneOK = hOK && mOK &&
            donnees.moyenne_valide === true &&
            typeof donnees.pression_moyenne_mbar === "number" &&
            Number.isFinite(donnees.pression_moyenne_mbar);

        afficher("pression-moyenne", moyenneOK
            ? donnees.pression_moyenne_mbar.toFixed(2) + " mbar"
            : "INDISPONIBLE");

        // Etats de supervision

        afficher(
            "etat-communication",
            connecte
                ? "Communication : UART CONNECTEE"
                : "Communication : HORS LIGNE"
        );

        afficher(
            "etat-acquisition",
            moyenneOK
                ? "Mesures : REELLES"
                : "Acquisition : INDISPONIBLE"
        );

        afficher(
            "information-mesure",
            !connecte ? "Communication UART indisponible." :
            !hOK && !mOK ? "Erreur : deux capteurs indisponibles." :
            !hOK ? "Erreur : Honeywell indisponible." :
            !mOK ? "Erreur : MPX2050DP indisponible." :
            !moyenneOK ? "Erreur : moyenne indisponible." :
            "Deux capteurs disponibles — mesures non etalonnees."

        );

    } catch (erreur) {

        afficher("consigne", "--- mbar");
        afficher("etat-atmega", "● ATmega1284 : HORS LIGNE");

        document.getElementById("etat-atmega").style.color =
            "#FF5263";

        afficher("pression-honeywell", "--- mbar");
        afficher("pression-mpx", "INDISPONIBLE");
        afficher("pression-moyenne", "---");

        afficher(
            "etat-communication",
            "Communication : INDISPONIBLE"
        );

        afficher(
            "etat-acquisition",
            "Acquisition : INDISPONIBLE"
        );

        afficher(
            "information-mesure",
            "Serveur ou donnees indisponibles."
        );

    }
}


async function boucleAccueil() {
    const debut = performance.now();

    try {
        await actualiserMesures();
    } finally {
        const duree = performance.now() - debut;

        setTimeout(
            boucleAccueil,
            Math.max(100, 1000 - duree)
        );
    }
}

boucleAccueil();

</script>





<div style="text-align:center; margin:20px">
<a href="/commandes"
       style="
           display:inline-block;
           padding:15px 25px;
           background:#173c54;
           border:1px solid #00c8e8;
           color:#e8f4ff;
           border-radius:8px;
           font-weight:bold;
           text-decoration:none;
       
           display:inline-flex;
           align-items:center;
           justify-content:center;
           box-sizing:border-box;
           width:260px;
           max-width:100%;
           height:56px;
           padding:0 12px;
           margin:0;
        ">
       ⚙️ Commandes du banc
    </a>
<a href="/manometres"
       style="
           display:inline-block;
           padding:15px 25px;
           background:#173c54;
           border:1px solid #00c8e8;
           color:#e8f4ff;
           border-radius:8px;
           font-weight:bold;
           text-decoration:none;
       
           display:inline-flex;
           align-items:center;
           justify-content:center;
           box-sizing:border-box;
           width:260px;
           max-width:100%;
           height:56px;
           padding:0 12px;
           margin:0;
        ">Manomètres</a>
</div>
<div style="text-align:center; margin:20px">
<a href="/pedagogique"
       style="
           display:inline-block;
           padding:15px 25px;
           background:#173c54;
           border:1px solid #00c8e8;
           color:#e8f4ff;
           border-radius:8px;
           font-weight:bold;
           text-decoration:none;
       
           display:inline-flex;
           align-items:center;
           justify-content:center;
           box-sizing:border-box;
           width:260px;
           max-width:100%;
           height:56px;
           padding:0 12px;
           margin:0;
        ">
       🎓 Mode pédagogique
    </a>
</div>
<div style="text-align:center; margin:15px 25px 30px;">
    <a href="/essais"
       style="
           display:inline-block;
           padding:15px 25px;
           background:#173c54;
           border:1px solid #00c8e8;
           color:#e8f4ff;
           border-radius:8px;
           font-weight:bold;
           text-decoration:none;
       
           display:inline-flex;
           align-items:center;
           justify-content:center;
           box-sizing:border-box;
           width:260px;
           max-width:100%;
           height:56px;
           padding:0 12px;
           margin:0;
        ">
       📋 Historique des essais
    </a>
</div>

</body>
</html>
"""



def rapport_pour_essai(identifiant):

    # Accepter uniquement les identifiants
    # generes par notre gestionnaire d'essais.

    if not isinstance(identifiant, str):
        return None

    if not re.fullmatch(
        r"ESSAI-[0-9]{8}-[0-9]{6}-[A-F0-9]{8}",
        identifiant
    ):
        return None

    nom = f"RAPPORT_{identifiant}.pdf"

    chemin = DOSSIER_RAPPORTS / nom

    if not chemin.is_file():
        return None

    # Empêcher de sortir du dossier rapports
    # par un éventuel lien symbolique.

    if chemin.resolve().parent != DOSSIER_RAPPORTS.resolve():
        return None

    return chemin



# ==========================================
# HISTORIQUE DES ACQUISITIONS REELLES
# ==========================================

PREFIXE_ACQ_REELLE = "REEL_ACQUISITION_"

MOTIF_ACQ_REELLE = re.compile(
    r"REEL_ACQUISITION_"
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}_"
    r"[0-9]{2}-[0-9]{2}-[0-9]{2}_"
    r"MANO-[0-9]{3}\.csv"
)


def fichier_acquisition_reelle(nom):
    if not isinstance(nom,str):
        return None
    if MOTIF_ACQ_REELLE.fullmatch(nom):
        dossier = DOSSIER_DONNEES
    elif re.fullmatch(r"REEL_CYCLE_[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}_MANO-(?:[0-9]{3}|INCONNU)_[0-9A-F]{8}\.csv",nom):
        dossier = DOSSIER_DONNEES / "cycles_reels"
        if dossier.is_symlink() or dossier.resolve().parent != DOSSIER_DONNEES.resolve():
            return None
    else:
        return None
    chemin = dossier / nom
    if chemin.is_symlink() or not chemin.is_file() or chemin.resolve().parent != dossier.resolve():
        return None
    return chemin


def identifiant_acquisition_reelle(chemin):
    if chemin.name.startswith("REEL_CYCLE_"):
        return "ACQ-CYCLE-" + chemin.stem[len("REEL_CYCLE_"):]
    return "ACQ-" + chemin.stem[len(PREFIXE_ACQ_REELLE):]


def chemin_depuis_identifiant_reel(identifiant):
    if not isinstance(identifiant,str):
        return None
    if identifiant.startswith("ACQ-CYCLE-"):
        return fichier_acquisition_reelle("REEL_CYCLE_" + identifiant[len("ACQ-CYCLE-"):] + ".csv")
    if identifiant.startswith("ACQ-"):
        nom = PREFIXE_ACQ_REELLE + identifiant[4:] + ".csv"
        if not MOTIF_ACQ_REELLE.fullmatch(nom):
            return None
        return fichier_acquisition_reelle(nom)
    return None


def lire_fiche_acquisition_reelle(chemin):
    import sys
    racine=str(Path(__file__).resolve().parent.parent)
    if racine not in sys.path:
        sys.path.insert(0,racine)
    from communication.lecture_acquisition import resume_acquisition
    r=resume_acquisition(chemin)
    m=r["moyenne"]
    cycle=chemin.name.startswith("REEL_CYCLE_")
    type_cycle=r.get("type_cycle") if cycle else None
    reference=chemin.stem.rsplit("_",2)[-2] if cycle else chemin.stem.rsplit("_",1)[-1]
    statut=r.get("issue_cycle") or "FIN_NON_CONFIRMEE" if cycle else "ACQUISITION REELLE"
    type_essai={"REGULATION":"Régulation physique","ETANCHEITE":"Test d'étanchéité physique"}.get(type_cycle,"Cycle physique" if cycle else "Acquisition de pression")
    mode_multi=r.get("mode_multipaliers")
    if type_cycle=="MULTIPALIERS":
        type_essai={"AUTO":"Multipaliers automatique","MANUEL":"Multipaliers manuel"}.get(mode_multi,"Multipaliers (mode non renseigné)")
    return {
        "mode_multipaliers":mode_multi,
        "nombre_paliers":r.get("nombre_paliers"),
        "paliers_valides":r.get("paliers_valides"),
        "issue_multipaliers":r.get("issue_multipaliers"),
        "segments_paliers":r.get("segments_paliers",[]),
        "origine_commande":r.get("origine_commande"),
        "identifiant":identifiant_acquisition_reelle(chemin),
        "reference_manometre":reference,"operateur":None,
        "date_creation":r["date"],"consigne_mbar":r["consigne"],
        "statut":statut,"simulation":False,"type_essai":type_essai,
        "type_cycle":type_cycle,"id_operation":r.get("id_operation"),
        "branche_mbar":r.get("branche_mbar"),"defaut":r.get("defaut"),
        "duree_s":round(r["duree"],3),"frequence_hz":1,
        "acquisition_csv":chemin.name,"resultat_verification":"NON EVALUE",
        "observations":("Cycle physique enregistré. Précision et conformité non validées. Les commandes de sortie ne constituent pas une mesure de position des actionneurs." if cycle else "Mesures physiques Honeywell et MPX2050DP. Aucune regulation active."),
        "nombre_points":r["nombre"],"nombre_valides":m["valides"],"nombre_invalides":m["invalides"],
        "pression_min_mbar":m["min"],"pression_max_mbar":m["max"],"pression_moyenne_mbar":m["moy"],
        "honeywell_etalonne":r["honeywell_etalonne"],"mpx_etalonne":r["mpx_etalonne"],
        "statistiques_honeywell":r["honeywell"],"statistiques_mpx":r["mpx"],"statistiques_ecart":r["ecart"]
    }


def lister_acquisitions_reelles():
    resultats=[]
    candidats=list(DOSSIER_DONNEES.glob("REEL_ACQUISITION_*.csv"))
    cycles=DOSSIER_DONNEES/"cycles_reels"
    if not cycles.is_symlink():
        candidats.extend(cycles.glob("REEL_CYCLE_*.csv"))
    for chemin in candidats:
        sain=fichier_acquisition_reelle(chemin.name)
        if sain is None or sain!=chemin:
            continue
        try:
            resultats.append(lire_fiche_acquisition_reelle(sain))
        except (OSError,ValueError,TypeError) as erreur:
            print("Erreur acquisition reelle :",chemin.name,erreur,flush=True)
    return sorted(resultats,key=lambda r:r.get("date_creation") or "",reverse=True)



# HISTORIQUE_V2_SECURISE - acquisition et corbeille
import hmac as _hmac_hv2
import secrets as _secrets_hv2
import shutil as _shutil_hv2
from datetime import datetime as _datetime_hv2

_TOKEN_HV2 = Path(__file__).with_name('.suppression_token')
_CORBEILLE_HV2 = Path(__file__).resolve().parent.parent / 'corbeille'


def _fichier_sain_hv2(dossier, nom):
    if not isinstance(nom, str) or Path(nom).name != nom:
        return None
    chemin = dossier / nom
    if chemin.is_symlink() or not chemin.is_file():
        return None
    if chemin.resolve().parent != dossier.resolve():
        return None
    return chemin


def _ressources_hv2(identifiant):
    """Retourne fichiers originaux de l'essai, jamais d'un chemin fourni par le client."""
    if not isinstance(identifiant, str):
        return None
    if identifiant.startswith('ACQ-'):
        fichier = chemin_depuis_identifiant_reel(identifiant)
        if fichier is None or fichier.is_symlink():
            return None
        return [fichier]
    if not re.fullmatch(r'ESSAI-[0-9]{8}-[0-9]{6}-[A-F0-9]{8}', identifiant):
        return None
    meta = _fichier_sain_hv2(DOSSIER_ESSAIS, identifiant + '.json')
    if meta is None:
        return None
    with meta.open(encoding='utf-8') as f:
        contenu = json.load(f)
    if contenu.get('identifiant') != identifiant:
        return None
    resultats = [meta]
    csv_nom = contenu.get('acquisition_csv')
    if csv_nom:
        if not isinstance(csv_nom, str) or not re.fullmatch(r'SIMULATION_ACQUISITION_[A-Za-z0-9_-]+\.csv', csv_nom):
            return None
        csv_chemin = _fichier_sain_hv2(DOSSIER_DONNEES, csv_nom)
        if csv_chemin is not None:
            # Un CSV partage entre plusieurs essais ne doit pas etre supprime sans verification.
            for autre in DOSSIER_ESSAIS.glob('ESSAI-*.json'):
                if autre == meta or autre.is_symlink():
                    continue
                try:
                    with autre.open(encoding='utf-8') as f:
                        if json.load(f).get('acquisition_csv') == csv_nom:
                            raise ValueError('CSV partage avec un autre essai')
                except (OSError, json.JSONDecodeError):
                    raise ValueError('Metadonnees essais illisibles')
            resultats.append(csv_chemin)
    rapport = rapport_pour_essai(identifiant)
    if rapport is not None and not rapport.is_symlink():
        resultats.append(rapport)
    return resultats


def _acquisition_active_hv2():
    # Protection globale : ne pas deplacer de fichiers pendant une acquisition reelle.
    proc = Path('/proc')
    try:
        for p in proc.iterdir():
            if not p.name.isdigit():
                continue
            try:
                cmd = (p / 'cmdline').read_bytes().replace(b'\x00', b' ')
                if b'acquisition_reelle.py' in cmd:
                    return True
            except (OSError, PermissionError):
                continue
    except OSError:
        return True
    return False


def _deplacer_corbeille_hv2_sans_verrou(identifiants):
    if _acquisition_active_hv2():
        raise ValueError('Acquisition reelle en cours : suppression interdite')
    fichiers = []
    deja = set()
    for identifiant in identifiants:
        ressources = _ressources_hv2(identifiant)
        if not ressources:
            raise ValueError('Essai introuvable : ' + str(identifiant))
        for fichier in ressources:
            if fichier not in deja:
                fichiers.append(fichier)
                deja.add(fichier)
    # Interdire la suppression d'un fichier recemment modifie (risque d'ecriture en cours).
    import time as _time_hv2
    for fichier in fichiers:
        if _time_hv2.time() - fichier.stat().st_mtime < 20:
            raise ValueError('Fichier modifie recemment : reessayer dans 20 secondes')
    lot = _CORBEILLE_HV2 / (
        _datetime_hv2.now().strftime('%Y%m%d_%H%M%S_') + _secrets_hv2.token_hex(4)
    )
    lot.mkdir(parents=True, exist_ok=False)
    deplaces = []
    try:
        for fichier in fichiers:
            destination = lot / fichier.relative_to(Path(__file__).resolve().parent.parent)
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                raise ValueError('Collision de fichier corbeille')
            _shutil_hv2.move(str(fichier), str(destination))
            deplaces.append((fichier, destination))
        manifeste = {'date': _datetime_hv2.now().isoformat(),
                    'identifiants': identifiants,
                    'fichiers': [str(p.relative_to(Path(__file__).resolve().parent.parent)) for p, _ in deplaces]}
        (lot / 'manifest.json').write_text(
            json.dumps(manifeste, indent=2, ensure_ascii=False), encoding='utf-8'
        )
    except Exception:
        for origine, destination in reversed(deplaces):
            if destination.exists():
                _shutil_hv2.move(str(destination), str(origine))
        raise
    return lot

def _deplacer_corbeille_hv2(identifiants):
    import sys
    racine=str(Path(__file__).resolve().parent.parent)
    if racine not in sys.path:
        sys.path.insert(0,racine)
    from communication.verrou_operations import VerrouOperation, OperationOccupee
    try:
        with VerrouOperation():
            return _deplacer_corbeille_hv2_sans_verrou(identifiants)
    except OperationOccupee:
        raise ValueError("Banc occupe : suppression interdite")

class ServeurBanc(BaseHTTPRequestHandler):


    def envoyer_json(self, donnees):

        contenu = json.dumps(
            donnees,
            allow_nan=False
        ).encode("utf-8")

        self.send_response(200)

        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8"
        )

        self.send_header(
            "Cache-Control",
            "no-store"
        )

        self.send_header(
            "Content-Length",
            str(len(contenu))
        )

        self.end_headers()
        self.wfile.write(contenu)


    def do_POST(self):
        if urlsplit(self.path).path == "/api/releves-metrologiques":
            from releves_web import post as traiter_releves
            return traiter_releves(self)
        # SELECTION_INSTRUMENTS_WEB_V1
        if urlsplit(self.path).path in ("/api/selection-instruments",):
            from selection_web import post as traiter_selection
            return traiter_selection(self)
        # REGISTRE_MANOMETRES_V1
        if urlsplit(self.path).path in ("/api/manometres",):
            from registre_manometres import post as traiter_registre
            return traiter_registre(self)

        if urlsplit(self.path).path == "/api/simulation/commande":

            from simulation_web import traiter_commande

            traiter_commande(self)
            return

        if urlsplit(self.path).path.startswith("/api/supervision/"):
            from commandes_supervision import traiter_post
            return traiter_post(self)
        return self.do_POST_historique()

    def do_POST_historique(self):
        if urlsplit(self.path).path != '/api/corbeille':
            self.send_error(404)
            return
        try:
            taille = int(self.headers.get('Content-Length', '-1'))
        except ValueError:
            taille = -1
        if not 0 < taille <= 32768:
            self.send_error(413, 'Taille requete invalide')
            return
        try:
            demande = json.loads(self.rfile.read(taille))

            if not isinstance(demande, dict):
                raise ValueError('Requete invalide')

            identifiants = demande.get('identifiants')
            if (not isinstance(identifiants, list) or not identifiants or
                len(identifiants) > 500 or
                any(not isinstance(i, str) or len(i) > 120 for i in identifiants) or
                len(set(identifiants)) != len(identifiants)):
                raise ValueError('Selection invalide')
            lot = _deplacer_corbeille_hv2(identifiants)
            self.envoyer_json({'succes': True, 'deplaces': len(identifiants),
                               'lot': lot.name})
        except (ValueError, OSError, json.JSONDecodeError) as erreur:
            contenu = json.dumps({'erreur': str(erreur)}).encode('utf-8')
            self.send_response(409)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(contenu)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(contenu)

    def do_GET(self):
        if urlsplit(self.path).path == "/api/releves-metrologiques":
            from releves_web import get as traiter_releves
            return traiter_releves(self)
        # SELECTION_INSTRUMENTS_WEB_V1
        if urlsplit(self.path).path in ("/selection-instruments", "/api/selection-instruments"):
            from selection_web import get as traiter_selection
            return traiter_selection(self)
        # REGISTRE_MANOMETRES_V1
        if urlsplit(self.path).path in ("/manometres", "/api/manometres"):
            from registre_manometres import get as traiter_registre
            return traiter_registre(self)

        from urllib.parse import urlsplit as urlsplit_cycle, parse_qs as parse_qs_cycle
        # HISTORIQUE_CYCLES_REELS_V1 : routes dediees aux cycles finalises.
        url_cycle = urlsplit_cycle(self.path)
        ids_cycle = parse_qs_cycle(url_cycle.query).get("id", [])
        if url_cycle.path == "/api/telecharger-cycle":
            if len(ids_cycle) != 1 or not ids_cycle[0].startswith("ACQ-CYCLE-"):
                self.send_error(400, "Identifiant invalide")
                return
            chemin_cycle = chemin_depuis_identifiant_reel(ids_cycle[0])
            if chemin_cycle is None:
                self.send_error(404, "Cycle introuvable")
                return
            try:
                contenu_cycle = chemin_cycle.read_bytes()
            except OSError:
                self.send_error(404, "Cycle indisponible")
                return
            self.send_response(200)
            self.send_header("Content-Type","text/csv; charset=utf-8")
            self.send_header("Content-Disposition",f'attachment; filename="{chemin_cycle.name}"')
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(contenu_cycle)))
            self.end_headers()
            self.wfile.write(contenu_cycle)
            return
        if url_cycle.path in ("/api/rapport","/api/rapport-info") and len(ids_cycle)==1 and ids_cycle[0].startswith("ACQ-CYCLE-"):
            identifiant_cycle=ids_cycle[0]
            chemin_cycle=chemin_depuis_identifiant_reel(identifiant_cycle)
            if chemin_cycle is None:
                self.send_error(404,"Cycle introuvable")
                return
            if url_cycle.path=="/api/rapport-info":
                self.envoyer_json({"identifiant":identifiant_cycle,"disponible":True})
                return
            try:
                # Ne pas faire travailler le generateur PDF pendant un essai.
                import sys as sys_pdf_cycle
                racine_pdf_cycle=str(Path(__file__).resolve().parent.parent)
                if racine_pdf_cycle not in sys_pdf_cycle.path:
                    sys_pdf_cycle.path.insert(0,racine_pdf_cycle)
                from communication.verrou_operations import VerrouOperation as VerrouPdfCycle, OperationOccupee as PdfCycleOccupe
                from communication.lecture_acquisition import AcquisitionTropLongue as CyclePdfTropLong
                from gestion.generer_rapport_cycle import generer_pdf_cycle
                try:
                    with VerrouPdfCycle():
                        if _acquisition_active_hv2():
                            self.send_error(409,"Terminer l'acquisition avant le rapport")
                            return
                        chemin_cycle=chemin_depuis_identifiant_reel(identifiant_cycle)
                        if chemin_cycle is None:
                            self.send_error(404,"Cycle introuvable")
                            return
                        contenu_cycle=generer_pdf_cycle(chemin_cycle,identifiant_cycle)
                except PdfCycleOccupe:
                    self.send_error(409,"Banc occupe : terminer l'essai avant le rapport")
                    return
                except CyclePdfTropLong:
                    self.send_error(413,"Cycle trop long pour le rapport PDF. CSV disponible.")
                    return
            except Exception as erreur:
                print("ERREUR PDF CYCLE :",erreur,flush=True)
                self.send_error(500,"Generation du rapport de cycle impossible")
                return
            self.send_response(200)
            self.send_header("Content-Type","application/pdf")
            self.send_header("Content-Disposition",f'attachment; filename="RAPPORT_{identifiant_cycle}.pdf"')
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(contenu_cycle)))
            self.end_headers()
            self.wfile.write(contenu_cycle)
            return

        route_sim = urlsplit(self.path).path

        if route_sim == "/api/simulation/etat":

            from simulation_web import envoyer_etat

            envoyer_etat(self)
            return

        if route_sim == "/cycles-virtuels":

            try:

                contenu = (
                    Path(__file__).parent / "cycles_virtuels.html"
                ).read_bytes()

            except OSError:

                self.send_error(404)
                return

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(contenu)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(contenu)

            return

        if urlsplit(self.path).path == "/pedagogique":
            try:
                contenu = (Path(__file__).parent / "pedagogique.html").read_bytes()
            except OSError:
                self.send_error(500, "Page indisponible")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(contenu)))
            self.end_headers()
            self.wfile.write(contenu)
            return
        return self.do_GET_banc()

    def do_GET_banc(self):
        route = urlsplit(self.path).path
        if route == "/commandes":
            contenu = (Path(__file__).parent / "commandes.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(contenu)))
            self.end_headers()
            self.wfile.write(contenu)
            return
        if route == "/api/supervision/etat":
            from commandes_supervision import envoyer_etat
            return envoyer_etat(self)
        return self.do_GET_historique()

    def do_GET_historique(self):


        if self.path.startswith("/telecharger?"):


            parametres = parse_qs(
                urlsplit(self.path).query
            )

            noms = parametres.get("fichier", [])

            if len(noms) != 1:
                self.send_error(400, "Fichier manquant")
                return

            nom = noms[0]

            if (
                Path(nom).name != nom
                or not nom.startswith("SIMULATION_ACQUISITION_")
                or not nom.endswith(".csv")
            ):
                self.send_error(400, "Nom invalide")
                return

            fichier_csv = DOSSIER_DONNEES / nom

            if not fichier_csv.is_file():
                self.send_error(404, "Fichier introuvable")
                return

            try:
                contenu = fichier_csv.read_bytes()
            except OSError:
                self.send_error(500, "Lecture impossible")
                return

            self.send_response(200)

            self.send_header(
                "Content-Type",
                "text/csv; charset=utf-8"
            )

            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{nom}"'
            )

            self.send_header(
                "Content-Length",
                str(len(contenu))
            )

            self.send_header(
                "Cache-Control",
                "no-store"
            )

            self.end_headers()
            self.wfile.write(contenu)
            return


        # ======================================
        # DISPONIBILITE D'UN RAPPORT PDF
        # ======================================

        chemin_url_pdf = urlsplit(self.path)

        if chemin_url_pdf.path in (
            "/api/rapport",
            "/api/rapport-info"
        ):

            ids = parse_qs(
                chemin_url_pdf.query
            ).get("id", [])

            if len(ids) == 1 and ids[0].startswith("ACQ-"):

                identifiant = ids[0]
                chemin = chemin_depuis_identifiant_reel(identifiant)

                if (
                    chemin is None
                    or chemin.is_symlink()
                    or chemin.resolve().parent
                    != DOSSIER_DONNEES.resolve()
                ):
                    self.send_error(404, "Acquisition introuvable")
                    return

                if chemin_url_pdf.path == "/api/rapport-info":

                    self.envoyer_json({
                        "identifiant": identifiant,
                        "disponible": True
                    })

                    return

                if _acquisition_active_hv2():
                    self.send_error(
                        409,
                        "Terminer l'acquisition avant le rapport"
                    )
                    return

                try:

                    from commandes_supervision import suivi
                    from gestion.generer_rapport_reel import (
                        generer_pdf_reel
                    )

                    contenu = generer_pdf_reel(
                        chemin,
                        identifiant
                    )

                except Exception as erreur:

                    print("ERREUR PDF :", erreur, flush=True)

                    self.send_error(
                        500,
                        "Generation du rapport impossible"
                    )

                    return

                self.send_response(200)
                self.send_header(
                    "Content-Type", "application/pdf"
                )
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="RAPPORT_{identifiant}.pdf"'
                )
                self.send_header("Cache-Control", "no-store")
                self.send_header(
                    "Content-Length", str(len(contenu))
                )
                self.end_headers()
                self.wfile.write(contenu)

                return


        if chemin_url_pdf.path == "/api/rapport-info":

            parametres = parse_qs(
                chemin_url_pdf.query
            )

            identifiants = parametres.get("id", [])

            if len(identifiants) != 1:
                self.send_error(400, "Identifiant manquant")
                return

            identifiant = identifiants[0]

            if not re.fullmatch(
                r"ESSAI-[0-9]{8}-[0-9]{6}-[A-F0-9]{8}",
                identifiant
            ):
                self.send_error(400, "Identifiant invalide")
                return

            rapport = rapport_pour_essai(identifiant)

            self.envoyer_json({
                "identifiant": identifiant,
                "disponible": rapport is not None
            })

            return

        # ======================================
        # TELECHARGEMENT D'UN RAPPORT PDF
        # ======================================

        if chemin_url_pdf.path == "/api/rapport":

            parametres = parse_qs(
                chemin_url_pdf.query
            )

            identifiants = parametres.get("id", [])

            if len(identifiants) != 1:
                self.send_error(400, "Identifiant manquant")
                return

            identifiant = identifiants[0]

            rapport = rapport_pour_essai(identifiant)

            if rapport is None:
                self.send_error(404, "Rapport introuvable")
                return

            try:
                contenu = rapport.read_bytes()
            except OSError:
                self.send_error(500, "Lecture impossible")
                return

            self.send_response(200)

            self.send_header(
                "Content-Type",
                "application/pdf"
            )

            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{rapport.name}"'
            )

            self.send_header(
                "Cache-Control",
                "no-store"
            )

            self.send_header(
                "Content-Length",
                str(len(contenu))
            )

            self.end_headers()

            self.wfile.write(contenu)
            return

        if self.path == "/essais":

            fichier_html = Path(__file__).with_name(
                "essais.html"
            )

            try:
                contenu = fichier_html.read_bytes()
            except OSError:
                self.send_error(500, "Page essais indisponible")
                return

            self.send_response(200)

            self.send_header(
                "Content-Type",
                "text/html; charset=utf-8"
            )

            self.send_header(
                "Cache-Control",
                "no-store"
            )

            self.send_header(
                "Content-Length",
                str(len(contenu))
            )

            self.end_headers()
            self.wfile.write(contenu)
            return

        if urlsplit(self.path).path == "/graphiques":

            fichier_html = Path(__file__).with_name(
                "graphiques.html"
            )

            contenu = fichier_html.read_bytes()

            self.send_response(200)
            self.send_header(
                "Content-Type",
                "text/html; charset=utf-8"
            )
            self.send_header(
                "Cache-Control",
                "no-store"
            )
            self.send_header(
                "Content-Length",
                str(len(contenu))
            )
            self.end_headers()
            self.wfile.write(contenu)
            return



        chemin_url = urlsplit(self.path)
        route = chemin_url.path

        # Liste des acquisitions disponibles

        # ======================================
        # API : LISTE DES ESSAIS
        # ======================================

        if route == "/api/telecharger-reel":

            parametres = parse_qs(chemin_url.query)
            noms = parametres.get("fichier", [])

            if len(noms) != 1:
                self.send_error(400, "Fichier manquant")
                return

            chemin = fichier_acquisition_reelle(noms[0])

            if chemin is None:
                self.send_error(404, "Fichier introuvable")
                return

            try:
                contenu = chemin.read_bytes()

            except OSError:
                self.send_error(500, "Lecture impossible")
                return

            self.send_response(200)

            self.send_header(
                "Content-Type",
                "text/csv; charset=utf-8"
            )

            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{chemin.name}"'
            )

            self.send_header(
                "Cache-Control",
                "no-store"
            )

            self.send_header(
                "Content-Length",
                str(len(contenu))
            )

            self.end_headers()
            self.wfile.write(contenu)
            return


        if route == '/fiche-acquisition':
            chemin_fiche = Path(__file__).with_name('fiche_acquisition.html')
            try:
                contenu = chemin_fiche.read_bytes()
            except OSError:
                self.send_error(500, 'Page indisponible')
                return
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(contenu)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(contenu)
            return


        if route == "/api/trace-reelle":

            ids = parse_qs(chemin_url.query).get("id", [])

            if len(ids) != 1:
                self.send_error(400, "Identifiant manquant")
                return

            chemin_csv = chemin_depuis_identifiant_reel(ids[0])

            if (
                chemin_csv is None
                or chemin_csv.is_symlink()
            ):
                self.send_error(404, "Acquisition introuvable")
                return

            import sys

            racine = str(Path(__file__).resolve().parent.parent)

            if racine not in sys.path:
                sys.path.insert(0, racine)

            from communication.lecture_acquisition import (
                lire_acquisition,
                AcquisitionTropLongue
            )

            try:

                mesures, date, consigne = lire_acquisition(
                    chemin_csv,
                    limite=100000
                )

                points = [
                    {
                        "temps_s": p["t"],
                        "honeywell_mbar": p["h"],
                        "mpx_mbar": p["m"],
                        "moyenne_mbar": p["p"],
                        "ecart_capteurs_mbar": p["e"],
                        "moyenne_valide": p["p"] is not None,
                        "erreur_moyenne": p["erreur"],
                        "phase_regulation": p.get("phase"),
                        "pwm_pct": p.get("pwm"),
                        "pression_regulation_mbar": p.get("pression_regulation"),
                        "perte_etancheite_mbar": p.get("perte"),
                        "ev1_commande": p.get("ev1"),
                        "ev2_commande": p.get("ev2"),
                        "ev3_commande": p.get("ev3"),
                        "masque_applique": p.get("masque_applique")
                    }
                    for p in mesures
                ]

                self.envoyer_json({
                    "simulation": False,
                    "consigne_mbar": consigne,
                    "points": points
                })

            except AcquisitionTropLongue:
                self.send_error(413, "Acquisition trop longue")

            except (OSError, ValueError):
                self.send_error(500, "Erreur de lecture CSV")

            return

        if route == "/api/essais":

            essais = []

            fichiers = sorted(
                DOSSIER_ESSAIS.glob("ESSAI-*.json"),
                reverse=True
            )

            for fichier_essai in fichiers:

                try:
                    with open(
                        fichier_essai,
                        "r",
                        encoding="utf-8"
                    ) as f:

                        essai = json.load(f)

                    essais.append({
                        "identifiant": essai.get("identifiant"),
                        "reference_manometre": essai.get(
                            "reference_manometre"
                        ),
                        "operateur": essai.get("operateur"),
                        "date_creation": essai.get(
                            "date_creation"
                        ),
                        "consigne_mbar": essai.get(
                            "consigne_mbar"
                        ),
                        "statut": essai.get("statut"),
                        "acquisition_csv": essai.get(
                            "acquisition_csv"
                        )
                    })

                except (OSError, ValueError, TypeError):
                    continue

            # Ajouter les acquisitions reelles
            # sans modifier les anciens essais.

            essais.extend(
                lister_acquisitions_reelles()
            )

            essais.sort(
                key=lambda essai: (
                    essai.get("date_creation") or ""
                ),
                reverse=True
            )

            self.envoyer_json({
                "nombre_essais": len(essais),
                "essais": essais
            })

            return

        # ======================================
        # API : DETAILS D'UN ESSAI
        # ======================================

        if route == "/api/essai":

            parametres_reels = parse_qs(
                chemin_url.query
            )

            ids_reels = parametres_reels.get("id", [])

            if (
                len(ids_reels) == 1
                and ids_reels[0].startswith("ACQ-")
            ):

                chemin_reel = (
                    chemin_depuis_identifiant_reel(
                        ids_reels[0]
                    )
                )

                if chemin_reel is None:
                    self.send_error(
                        404,
                        "Acquisition introuvable"
                    )
                    return

                try:
                    fiche = lire_fiche_acquisition_reelle(
                        chemin_reel
                    )

                    self.envoyer_json(fiche)

                except (OSError, ValueError, TypeError):
                    self.send_error(
                        500,
                        "Erreur de lecture acquisition"
                    )

                return


            parametres = parse_qs(
                chemin_url.query
            )

            identifiants = parametres.get(
                "id", []
            )

            if len(identifiants) != 1:
                self.send_error(
                    400,
                    "Identifiant manquant"
                )
                return

            identifiant = identifiants[0]

            # Protection contre les chemins invalides
            if (
                not identifiant.startswith("ESSAI-")
                or not all(
                    c.isalnum() or c == "-"
                    for c in identifiant
                )
            ):
                self.send_error(
                    400,
                    "Identifiant invalide"
                )
                return

            chemin_essai = (
                DOSSIER_ESSAIS /
                f"{identifiant}.json"
            )

            if not chemin_essai.is_file():
                self.send_error(
                    404,
                    "Essai introuvable"
                )
                return

            try:
                with open(
                    chemin_essai,
                    "r",
                    encoding="utf-8"
                ) as f:

                    essai = json.load(f)

                self.envoyer_json(essai)

            except (OSError, ValueError, TypeError):
                self.send_error(
                    500,
                    "Erreur de lecture"
                )

            return

        if route == "/api/acquisitions":

            fichiers = sorted(
                DOSSIER_DONNEES.glob("SIMULATION_ACQUISITION_*.csv"),
                reverse=True
            )

            donnees = {
                "acquisitions": [f.name for f in fichiers]
            }

            self.envoyer_json(donnees)
            return

        # Lecture d'une acquisition
        if route == "/api/acquisition":

            parametres = parse_qs(chemin_url.query)
            noms = parametres.get("fichier", [])

            if len(noms) != 1:
                self.send_error(400, "Fichier manquant")
                return

            nom = noms[0]
            fichier_csv = DOSSIER_DONNEES / nom

            # Accepter uniquement un fichier connu du dossier
            if (
                not nom.startswith("SIMULATION_ACQUISITION_")
                or not nom.endswith(".csv")
                or Path(nom).name != nom
                or not fichier_csv.is_file()
            ):
                self.send_error(404, "Acquisition introuvable")
                return

            try:
                with open(
                    fichier_csv,
                    newline="",
                    encoding="utf-8"
                ) as f:

                    lecteur = csv.DictReader(f)

                    points = []

                    for ligne in lecteur:
                        points.append({
                            "temps_s": float(ligne["temps_s"]),
                            "capteur_1_mbar": float(
                                ligne["capteur_1_mbar"]
                            ),
                            "capteur_2_mbar": float(
                                ligne["capteur_2_mbar"]
                            ),
                            "moyenne_mbar": float(
                                ligne["moyenne_mbar"]
                            )
                        })

                self.envoyer_json({
                    "fichier": nom,
                    "simulation": True,
                    "points": points
                })

            except (OSError, ValueError, KeyError) as erreur:
                print("Erreur CSV :", erreur)
                self.send_error(500, "Erreur de lecture CSV")

            return

        if self.path == "/api/etat":

            connecte = lire_etat_uart()
            mesures = (
                lire_mesures_reelles()
                if connecte else None
            )

            honeywell = None
            mpx2050dp = None

            if mesures is not None:

                honeywell = mesures.get("honeywell")
                mpx2050dp = mesures.get("mpx2050dp")

            pression_valide = (
                honeywell is not None
                and honeywell.get("valide") is True
                and honeywell.get("pression_mbar") is not None
            )

            if not connecte:
                mode = "HORS LIGNE"
            elif pression_valide:
                mode = "REEL"
            else:
                mode = "ATTENTE"

            donnees = {
                "consigne_mbar": lire_consigne(),
                "atmega_connecte": connecte,
                "mode": mode,
                "source": "ATMEGA" if mesures else None,
                "honeywell": honeywell,
                "mpx2050dp": mpx2050dp,
                "pression_mbar": (
                    honeywell["pression_mbar"]
                    if pression_valide else None
                ),
                "pression_moyenne_mbar": (
                    mesures.get("pression_moyenne_mbar") if mesures else None
                ),
                "ecart_capteurs_mbar": (
                    mesures.get("ecart_capteurs_mbar") if mesures else None
                ),
                "moyenne_valide": (
                    mesures.get("moyenne_valide", False) if mesures else False
                ),
                "erreur_moyenne": (
                    mesures.get("erreur_moyenne") if mesures else "MESURES_INDISPONIBLES"
                ),
                "pompe_commande_active": False
            }

            self.envoyer_json(donnees)
            return

        if self.path != "/":
            self.send_error(404)
            return

        contenu = PAGE.encode("utf-8")

        self.send_response(200)
        self.send_header(
            "Content-Type",
            "text/html; charset=utf-8"
        )
        self.send_header(
            "Content-Length",
            str(len(contenu))
        )
        self.end_headers()

        self.wfile.write(contenu)


print("====================================")
print("BANC DE MANOMETRES - SERVEUR WEB")
print("====================================")
print(f"Serveur disponible sur le port {PORT}")
print("CTRL+C pour arreter.")
print()

serveur = HTTPServer(
    ("0.0.0.0", PORT),
    ServeurBanc
)

try:
    serveur.serve_forever()

except KeyboardInterrupt:
    print("Arret du serveur web.")

finally:
    serveur.server_close()
