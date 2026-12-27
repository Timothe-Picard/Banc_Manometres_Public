import json

from communication import gestionnaire_simulation as sim

from commandes_supervision import (
    repondre,
    occupe,
    etat_zero
)


def envoyer_etat(handler):

    zero = etat_zero()

    repondre(handler, {
        "simulation": sim.lire_etat(),
        "commande": sim.lire_json(sim.FICHIER_COMMANDE),
        "occupe": occupe() or bool(
            zero and zero.get("en_cours")
        )
    })


def traiter_commande(handler):

    try:

        origine = handler.headers.get("Origin")

        if origine != "http://" + handler.headers.get("Host", ""):
            raise ValueError("Origine refusee")

        if handler.headers.get_content_type() != "application/json":
            raise ValueError("Format JSON requis")

        taille = int(handler.headers.get("Content-Length", 0))

        if not 0 < taille <= 2048:
            raise ValueError("Requete invalide")

        d = json.loads(handler.rfile.read(taille))

        if not isinstance(d, dict):
            raise ValueError("Requete invalide")

        action = d.get("action")
        etat = sim.lire_etat()

        if etat is None:
            raise ValueError("Simulation indisponible")

        if action == "demarrer":

            if etat["etat"] != "ATTENTE":
                raise ValueError("Reinitialisation requise")

            if occupe():
                raise ValueError("Banc occupe")

            zero = etat_zero()

            if zero and zero.get("en_cours"):
                raise ValueError("Mise a zero en cours")

            mode = d.get("mode")
            numero = d.get("numero")
            consigne = d.get("consigne")
            duree = d.get("duree")

            if mode not in ("R", "E"):
                raise ValueError("Mode invalide")

            if type(numero) is not int or not 1 <= numero <= 999:
                raise ValueError("Numero invalide")

            if type(consigne) is not int or not 0 <= consigne <= 300:
                raise ValueError("Consigne invalide")

            identifiant = sim.deposer(
                "SIM_START" if mode == "R" else "SIM_ETANCHEITE_START",
                consigne * 100,
                duree,
                reference=f"MANO-{numero:03d}"
            )

        elif action == "arreter":

            if not etat.get("actif"):
                raise ValueError("Aucun cycle actif")

            identifiant = sim.deposer("SIM_STOP")

        elif action == "reset":

            if etat["etat"] not in sim.TERMINAUX:
                raise ValueError("Reset interdit")

            identifiant = sim.deposer("SIM_RESET")

        else:
            raise ValueError("Action inconnue")

        repondre(handler, {
            "succes": True,
            "id": identifiant,
            "message": "Commande deposee"
        }, 202)

    except (ValueError, RuntimeError, TypeError, OSError) as erreur:

        repondre(handler, {
            "erreur": str(erreur)
        }, 409)
