"""Datenklassen der Domäne.

Alle Modelle sind unveränderlich (``frozen``). Änderungen entstehen, indem ein neues
Objekt erzeugt und gespeichert wird — nicht, indem ein vorhandenes verändert wird. Das
macht Weiterreichungen zwischen Ansichten ungefährlich.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from zeiterfassung.domain.zeit import dauer_minuten
from zeiterfassung.konstanten import STANDARD_BUNDESLAND, AbwesenheitsArt, MINUTEN_PRO_STUNDE

#: Ein ganzer Urlaubstag. Urlaub wird in halben Tagen gerechnet, damit 0,5 exakt
#: bleibt — Fließkommazahlen driften über Jahre.
HALBTAGE_PRO_TAG = 2

#: Vierzig Stunden in Minuten — die Voreinstellung der Wochenarbeitszeit.
STANDARD_WOCHENARBEITSZEIT = 40 * MINUTEN_PRO_STUNDE


@dataclass(frozen=True, slots=True)
class Projekt:
    """Ein Projekt, auf das Zeiten gebucht werden."""

    name: str
    id: int | None = None
    farbe: str = "#3B82F6"
    aktiv: bool = True
    sortierung: int = 0
    beschreibung: str = ""

    def passt_zu(self, suchbegriff: str) -> bool:
        """Sagt, ob der Suchbegriff im Namen oder der Beschreibung vorkommt."""
        begriff = suchbegriff.strip().casefold()
        if not begriff:
            return True
        return begriff in self.name.casefold() or begriff in self.beschreibung.casefold()


@dataclass(frozen=True, slots=True)
class Zeiteintrag:
    """Ein Von–Bis-Block, der auf ein Projekt gebucht ist."""

    datum: date
    start_min: int
    ende_min: int
    projekt_id: int
    id: int | None = None
    notiz: str = ""

    @property
    def folgetag(self) -> bool:
        """Läuft der Block über Mitternacht und endet am Folgetag?"""
        return self.ende_min < self.start_min

    @property
    def dauer_min(self) -> int:
        """Dauer des Blocks in Minuten."""
        return dauer_minuten(self.start_min, self.ende_min)

    def ueberlappt(self, andere: Zeiteintrag) -> bool:
        """Sagt, ob sich zwei Blöcke desselben Tages zeitlich schneiden."""
        if self.datum != andere.datum:
            return False
        return self.start_min < andere.effektives_ende and andere.start_min < self.effektives_ende

    @property
    def effektives_ende(self) -> int:
        """Endzeit als Minuten seit Mitternacht des Starttages.

        Für Blöcke über Mitternacht wird das Tagesende addiert, damit sich zwei
        Blöcke mit einer gewöhnlichen Bereichsprüfung vergleichen lassen.
        """
        return self.ende_min + 1440 if self.folgetag else self.ende_min


@dataclass(frozen=True, slots=True)
class Abwesenheit:
    """Ein Urlaubs-, Krankheits- oder Freizeitausgleichstag."""

    datum: date
    art: AbwesenheitsArt
    halbtage: int = HALBTAGE_PRO_TAG
    id: int | None = None
    notiz: str = ""

    @property
    def ist_ganzer_tag(self) -> bool:
        return self.halbtage >= HALBTAGE_PRO_TAG

    @property
    def anteil(self) -> float:
        """Anteil am Tagessoll: 1.0 für einen ganzen, 0.5 für einen halben Tag."""
        return self.halbtage / HALBTAGE_PRO_TAG


@dataclass(frozen=True, slots=True)
class Urlaubskonto:
    """Urlaubsanspruch eines Jahres samt Übertrag aus dem Vorjahr."""

    jahr: int
    anspruch_halbtage: int = 0
    uebertrag_halbtage: int = 0
    notiz: str = ""

    @property
    def verfuegbar_halbtage(self) -> int:
        """Anspruch plus Übertrag — der Betrag, über den das Jahr verfügen kann."""
        return self.anspruch_halbtage + self.uebertrag_halbtage


@dataclass(frozen=True, slots=True)
class Arbeitszeit:
    """Die Arbeitszeit-Konfiguration.

    ``wochenarbeitszeit_min`` ist die zentrale Stellschraube; ``wochentag_soll``
    verteilt sie auf die einzelnen Wochentage (Index 0 = Montag).
    """

    wochenarbeitszeit_min: int = STANDARD_WOCHENARBEITSZEIT
    wochentag_soll: tuple[int, ...] = (480, 480, 480, 480, 480, 0, 0)
    bundesland: str = STANDARD_BUNDESLAND
    urlaubsanspruch_halbtage: int = 30 * HALBTAGE_PRO_TAG
    uebertrag_halbtage: int = 0
    ueberstunden_start_min: int = 0
    krankheit_setzt_soll_auf_null: bool = True

    @property
    def summe_wochentag_soll(self) -> int:
        """Summe der auf Wochentage verteilten Sollzeit."""
        return sum(self.wochentag_soll)

    @property
    def weicht_von_wochenarbeitszeit_ab(self) -> bool:
        """Passt die Verteilung nicht zur eingestellten Wochenarbeitszeit?"""
        return self.summe_wochentag_soll != self.wochenarbeitszeit_min

    def soll_fuer_wochentag(self, wochentag: int) -> int:
        """Sollzeit für einen ISO-Wochentag (1 = Montag, 7 = Sonntag)."""
        if not 1 <= wochentag <= 7:
            raise ValueError(f"Ungültiger Wochentag: {wochentag}")
        return self.wochentag_soll[wochentag - 1]

    def mit_wochenarbeitszeit(self, minuten: int) -> Arbeitszeit:
        """Verteilt eine neue Wochenarbeitszeit gleichmäßig auf die bisherigen Arbeitstage.

        Eine bestehende Teilzeit-Struktur bleibt erhalten: Wer an vier Tagen arbeitet,
        bekommt die neue Zeit auf vier Tage verteilt — die freien Tage bleiben frei.
        """
        arbeitstage = [i for i, wert in enumerate(self.wochentag_soll) if wert > 0]
        if not arbeitstage:
            arbeitstage = list(range(5))

        grundbetrag, rest = divmod(minuten, len(arbeitstage))
        neu = [0] * 7
        for position, index in enumerate(arbeitstage):
            # Der Rest verteilt sich auf die vorderen Tage, damit die Summe exakt stimmt.
            neu[index] = grundbetrag + (1 if position < rest else 0)

        return replace_arbeitszeit(self, wochenarbeitszeit_min=minuten, wochentag_soll=tuple(neu))


def replace_arbeitszeit(arbeitszeit: Arbeitszeit, **aenderungen: object) -> Arbeitszeit:
    """Erzeugt eine Kopie der Arbeitszeit mit geänderten Feldern."""
    from dataclasses import replace

    return replace(arbeitszeit, **aenderungen)  # type: ignore[arg-type]


@dataclass(frozen=True, slots=True)
class TagesWert:
    """Ist und Soll eines Tages — die Grundlage jeder Auswertung."""

    datum: date
    ist_min: int = 0
    soll_min: int = 0

    @property
    def saldo_min(self) -> int:
        """Differenz zwischen geleisteter und geplanter Zeit."""
        return self.ist_min - self.soll_min


@dataclass(frozen=True, slots=True)
class ProjektSumme:
    """Aufsummierte Zeit eines Projekts in einem Zeitraum."""

    projekt: Projekt
    minuten: int

    @property
    def stunden_dezimal(self) -> float:
        return round(self.minuten / MINUTEN_PRO_STUNDE, 2)
