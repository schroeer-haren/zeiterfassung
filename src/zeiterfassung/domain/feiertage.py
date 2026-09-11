"""Gesetzliche Feiertage je Bundesland.

Die Termine kommen aus der Bibliothek ``holidays``. Dieses Modul kapselt sie hinter
einer schmalen Schnittstelle und hält den fertigen Kalender eines Jahres vor — würde
jedes Datum einzeln nachgeschlagen, liefe die Berechnung bei jeder Tagesabfrage neu.

Reines Python plus ``holidays``: kein Qt, kein SQLite.
"""

from __future__ import annotations

from datetime import date
from typing import Protocol, runtime_checkable

import holidays
from holidays.constants import CATHOLIC, PUBLIC

from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.konstanten import BUNDESLAENDER, STANDARD_BUNDESLAND

#: Sprache der Feiertagsnamen.
SPRACHE = "de"

#: Bundesländer, deren Feiertagsgesetz selbst einen nur in katholischen Gemeinden
#: geltenden Feiertag nennt: Bayern führt Mariä Himmelfahrt in Art. 1 des Bayerischen
#: Feiertagsgesetzes und bekommt ihn deshalb zusätzlich aus der Kategorie CATHOLIC.
#: Sachsen und Thüringen regeln Fronleichnam dagegen nur per Rechtsverordnung für
#: einzelne Gemeinden und bleiben bei den landesweiten Feiertagen.
KATHOLISCHE_ZUSATZFEIERTAGE = frozenset({"BY"})


@runtime_checkable
class FeiertagsProvider(Protocol):
    """Die Schnittstelle, gegen die die Anwendung rechnet.

    Sie ist bewusst schmal: Tests können sie mit einem eigenen Ersatz erfüllen und
    kommen so ohne echte Kalenderdaten aus.
    """

    def ist_feiertag(self, datum: date) -> bool:
        """Ist ``datum`` ein gesetzlicher Feiertag?"""
        ...

    def name(self, datum: date) -> str | None:
        """Deutscher Name des Feiertags — oder None, wenn keiner ist."""
        ...


class DeutschlandFeiertage(FeiertagsProvider):
    """Die gesetzlichen Feiertage eines Bundeslands.

    Der Kalender wird je Jahr einmal gebaut und zwischengespeichert; eine Abfrage in
    einem anderen Jahr ersetzt den Zwischenspeicher.
    """

    def __init__(self, bundesland: str = STANDARD_BUNDESLAND) -> None:
        if bundesland not in BUNDESLAENDER:
            gueltig = ", ".join(sorted(BUNDESLAENDER))
            raise ValidierungsFehler(
                f"Unbekanntes Bundesland „{bundesland}“. Gültig sind: {gueltig}."
            )
        self._bundesland = bundesland
        self._jahr: int | None = None
        self._feiertage: dict[date, str] = {}

    @property
    def bundesland(self) -> str:
        """Das Kürzel des Bundeslands."""
        return self._bundesland

    @property
    def bundesland_name(self) -> str:
        """Der ausgeschriebene Name des Bundeslands."""
        return BUNDESLAENDER[self._bundesland]

    def ist_feiertag(self, datum: date) -> bool:
        return datum in self._feiertage_des_jahres(datum.year)

    def name(self, datum: date) -> str | None:
        return self._feiertage_des_jahres(datum.year).get(datum)

    def alle_im_jahr(self, jahr: int) -> dict[date, str]:
        """Alle Feiertage eines Jahres nach Datum sortiert, mit ihrem Namen.

        Die Rückgabe ist eine Kopie: Wer sie verändert, verändert nicht den
        Zwischenspeicher.
        """
        return dict(self._feiertage_des_jahres(jahr))

    def _feiertage_des_jahres(self, jahr: int) -> dict[date, str]:
        """Liefert den Kalender des Jahres aus dem Zwischenspeicher.

        Der Vergleich mit dem gespeicherten Jahr ist der Kern: Ohne ihn würde ein
        Jahreswechsel stillschweigend weiter die alten Termine liefern.
        """
        if jahr != self._jahr:
            kategorien = (
                (PUBLIC, CATHOLIC)
                if self._bundesland in KATHOLISCHE_ZUSATZFEIERTAGE
                else (PUBLIC,)
            )
            kalender = holidays.Germany(
                years=jahr,
                subdiv=self._bundesland,
                language=SPRACHE,
                categories=kategorien,
            )
            self._feiertage = dict(sorted(kalender.items()))
            self._jahr = jahr
        return self._feiertage


def ist_wochenende(datum: date) -> bool:
    """Ist ``datum`` ein Samstag oder Sonntag?"""
    return datum.weekday() >= 5
