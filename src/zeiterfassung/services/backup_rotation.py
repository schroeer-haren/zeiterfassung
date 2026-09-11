"""Auswahl der Sicherungen, die gelöscht werden dürfen.

Bewusst eine reine Funktion über Namen und Zeitstempel: So lässt sich das Verhalten
prüfen, ohne Dateien anzulegen oder zu löschen.
"""

from __future__ import annotations

from collections.abc import Sequence


def zu_loeschende(
    dateien: Sequence[tuple[str, float]],
    behalten: int,
) -> list[str]:
    """Wählt die Sicherungen aus, die gelöscht werden sollen.

    ``dateien`` sind Paare aus Dateiname und Änderungszeitpunkt. Behalten werden die
    ``behalten`` neuesten; alles Ältere kommt zurück. Sortiert wird nach Zeitstempel,
    nicht nach Namen — ein Name kann in die Irre führen.
    """
    if behalten < 0:
        behalten = 0
    if behalten == 0:
        return [name for name, _ in dateien]

    nach_alter = sorted(dateien, key=lambda eintrag: eintrag[1], reverse=True)
    return [name for name, _ in nach_alter[behalten:]]
