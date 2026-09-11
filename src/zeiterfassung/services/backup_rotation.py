"""Auswahl der Sicherungen, die gelöscht werden dürfen.

Bewusst eine reine Funktion über Namen und Zeitstempel: So lässt sich das Verhalten
prüfen, ohne Dateien anzulegen oder zu löschen.

**Das Alter führt.** Sicherungen, die älter sind als eingestellt, kommen weg — damit
wächst der Ordner nicht unbegrenzt, und die Zeitspanne, die man zurückblicken kann,
hängt nicht davon ab, wie oft gesichert wird. Eine Anzahl im Kopf zu behalten wäre
das Gegenteil davon: Bei stündlicher Sicherung wären dreißig Stände gut einen Tag
tief, bei wöchentlicher ein halbes Jahr.

**Die Anzahl ist die Untergrenze.** Die neuesten bleiben immer, auch wenn sie älter
sind als erlaubt. Sonst würde eine längere Pause die letzte Sicherung wegräumen —
und ein alter Stand ist immer noch besser als keiner.
"""

from __future__ import annotations

import time
from collections.abc import Sequence

#: Ein Tag in Sekunden.
TAG = 86400.0


def zu_loeschende(
    dateien: Sequence[tuple[str, float]],
    behalten: int,
    max_alter_tage: float | None = None,
    jetzt: float | None = None,
) -> list[str]:
    """Wählt die Sicherungen aus, die gelöscht werden sollen.

    ``dateien`` sind Paare aus Dateiname und Änderungszeitpunkt (als Sekunden seit
    der Epoche). Sortiert wird nach Zeitstempel, nicht nach Namen — ein Name kann in
    die Irre führen.

    ``max_alter_tage`` ist die Altersgrenze; ``None`` schaltet sie ab. ``behalten``
    ist die **Untergrenze**: So viele der neuesten bleiben in jedem Fall.

    ``jetzt`` ist für die Tests da — ohne Angabe gilt die Uhr.
    """
    if behalten < 0:
        behalten = 0

    # Die neuesten zuerst: Sie sind es, die in jedem Fall bleiben.
    nach_alter = sorted(dateien, key=lambda eintrag: eintrag[1], reverse=True)

    if max_alter_tage is None:
        return []

    bezug = time.time() if jetzt is None else jetzt
    grenze = bezug - max_alter_tage * TAG

    # Alles, was älter ist als die Grenze — bis auf die geschützten Neuesten.
    return [name for name, zeitpunkt in nach_alter[behalten:] if zeitpunkt < grenze]
