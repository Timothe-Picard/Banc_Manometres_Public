#!/usr/bin/env python3

# ==========================================
# BANC DE VERIFICATION DES MANOMETRES
# VERROU DES OPERATIONS - V1.0
# ==========================================
#
# Empêche deux operations incompatibles
# d'utiliser simultanement le banc.
#
# Utilise un verrou exclusif Linux flock.
#
# ==========================================

import fcntl

from pathlib import Path


DOSSIER = Path(__file__).resolve().parent

FICHIER_VERROU = DOSSIER / "operations.lock"


class OperationOccupee(Exception):
    pass


class VerrouOperation:

    def __init__(self):

        self.fichier = None

    def acquerir(self):

        if self.fichier is not None:
            raise RuntimeError(
                "Verrou deja acquis par cet objet"
            )

        fichier = open(
            FICHIER_VERROU,
            "a+"
        )

        try:

            fcntl.flock(
                fichier.fileno(),
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

        except BlockingIOError:

            fichier.close()

            raise OperationOccupee(
                "Une autre operation utilise le banc"
            )

        except Exception:

            fichier.close()
            raise

        self.fichier = fichier

    def liberer(self):

        if self.fichier is None:
            return

        try:

            fcntl.flock(
                self.fichier.fileno(),
                fcntl.LOCK_UN
            )

        finally:

            self.fichier.close()
            self.fichier = None

    def __enter__(self):

        self.acquerir()
        return self

    def __exit__(
        self,
        exception_type,
        exception,
        traceback
    ):

        self.liberer()
        return False


if __name__ == "__main__":

    print("=" * 50)
    print("TEST VERROU OPERATIONS")
    print("=" * 50)

    with VerrouOperation():

        print("Premier verrou : ACQUIS")

        try:

            with VerrouOperation():
                raise AssertionError(
                    "Second verrou accepte"
                )

        except OperationOccupee:

            print("Second verrou : REFUSE")

    with VerrouOperation():

        print("Verrou apres liberation : ACQUIS")

    print("=" * 50)
    print("TEST REUSSI")
    print("AUCUNE COMMANDE MATERIELLE")
    print("=" * 50)
