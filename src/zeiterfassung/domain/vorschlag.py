"""Vorschläge für einen neuen Zeiteintrag.

Ein Vorschlag ist keine Regel — er füllt nur vor, was meistens passt. Wer den Tag
über Block für Block erfasst, soll den Anfang nicht jedes Mal neu eintippen:
Der nächste Block beginnt dort, wo der letzte endete. Und der erste Block eines
Tages beginnt zu der Zeit, die man beim Einrichten als üblich angegeben hat.

Zwei Dinge, die hier bewusst **nicht** geschehen:

**Lücken werden nicht gefüllt.** Wer von 8 bis 11 gearbeitet hat und um 13 wieder
anfängt, bekommt 11 vorgeschlagen und nicht 11:30. Eine Pause ist eine bewusste
Entscheidung; sie einmal zu korrigieren ist weniger Arbeit, als jeden Vorschlag
zu prüfen.

**Das übliche Ende ist kein Vorschlag.** Von 7 bis 18 vorzufüllen ergäbe einen
elfstündigen Eintrag, den niemand so stehen lässt. Vorgefüllt wird eine Stunde —
kurz genug, um sie zu übersehen, lang genug, um sie zu ändern.

Reine Rechnung über Datenklassen: ohne Fenster, ohne Datenbank, ohne Uhr.
"""

from __future__ import annotations

from collections.abc import Sequence

from zeiterfassung.domain.modelle import Zeiteintrag

#: Wie lange ein vorgeschlagener Eintrag dauert.
STANDARDDAUER_MIN = 60

#: Fallback, wenn keine üblichen Zeiten eingestellt sind. Ein üblicher
#: Bürobeginn — besser als Mitternacht.
FALLBACK_START_MIN = 8 * 60


def vorschlag_fuer_neuen_eintrag(
    vorhandene: Sequence[Zeiteintrag],
    *,
    ueblicher_start: int | None,
    uebliches_ende: int | None,
    standarddauer: int = STANDARDDAUER_MIN,
) -> tuple[int, int]:
    """Schlägt Anfang und Ende für einen neuen Eintrag vor.

    ``vorhandene`` sind die Einträge des Tages, für den der Vorschlag gilt.
    Sortiert wird nach dem **Ende**, nicht nach dem Anfang: Ein Eintrag über
    Mitternacht endet rechnerisch hinter dem nächsten, und angeschlossen wird an
    das, was zuletzt aufgehört hat.
    """
    if vorhandene:
        beginn = max(eintrag.ende_min for eintrag in vorhandene)
        return beginn, beginn + standarddauer

    beginn = FALLBACK_START_MIN if ueblicher_start is None else ueblicher_start
    ende = beginn + standarddauer

    # Kurz vor Feierabend soll der Vorschlag nicht über den Tag hinauslaufen —
    # sonst müsste man erst kürzen, bevor man speichern kann.
    if uebliches_ende is not None and ende > uebliches_ende > beginn:
        ende = uebliches_ende

    return beginn, ende
