"""Auswertungen über Zeiträume.

Diese Schicht bekommt Listen von Datensätzen und rechnet daraus die Werte, die die
Oberfläche und der Excel-Export anzeigen. Sie kennt keine Datenbank und keine
Oberfläche — dadurch lässt sie sich vollständig ohne beides prüfen.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from zeiterfassung.domain.feiertage import FeiertagsProvider
from zeiterfassung.domain.modelle import (
    Abwesenheit,
    Arbeitszeit,
    Projekt,
    ProjektSumme,
    TagesWert,
    Zeiteintrag,
)
from zeiterfassung.domain.soll import tagessoll

#: Ein Tag, um bequem über Kalendertage zu laufen.
EIN_TAG = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class WochenWert:
    """Ist, Soll und Saldo einer Kalenderwoche."""

    wochenstart: date
    wochenende: date
    kw: int
    jahr: int
    ist_min: int = 0
    soll_min: int = 0

    @property
    def saldo_min(self) -> int:
        return self.ist_min - self.soll_min


@dataclass(frozen=True, slots=True)
class MonatsWert:
    """Ist, Soll und Saldo eines Monats."""

    jahr: int
    monat: int
    ist_min: int = 0
    soll_min: int = 0

    @property
    def saldo_min(self) -> int:
        return self.ist_min - self.soll_min


@dataclass(frozen=True, slots=True)
class ZahlenWerte:
    """Kennzahlen eines Zeitraums für die Übersichtskacheln."""

    tage_mit_erfassung: int = 0
    laengster_tag_min: int = 0
    durchschnitt_pro_tag_min: int = 0
    anzahl_eintraege: int = 0
    anteil_erfasster_tage: float = 0.0


def _ist_je_tag(eintraege: Sequence[Zeiteintrag]) -> dict[date, int]:
    """Fasst die geleistete Zeit je Kalendertag zusammen.

    Ein Block über Mitternacht zählt vollständig zu seinem Starttag. Das hält die
    Auswertung einfach und passt dazu, dass das Soll tageweise gilt.
    """
    summen: dict[date, int] = {}
    for eintrag in eintraege:
        summen[eintrag.datum] = summen.get(eintrag.datum, 0) + eintrag.dauer_min
    return summen


def tageswerte(
    eintraege: Sequence[Zeiteintrag],
    arbeitszeit: Arbeitszeit,
    von: date,
    bis: date,
    *,
    feiertage: FeiertagsProvider,
    abwesenheiten: Sequence[Abwesenheit] = (),
) -> list[TagesWert]:
    """Liefert Ist und Soll für **jeden** Kalendertag des Zeitraums.

    Die Liste ist lückenlos: Auch Tage ohne Eintrag erscheinen, mit Ist gleich null.
    Nur so lassen sich Wochen und Monate sauber darstellen.
    """
    if von > bis:
        return []

    geleistet = _ist_je_tag(eintraege)
    werte: list[TagesWert] = []
    tag = von
    while tag <= bis:
        werte.append(
            TagesWert(
                datum=tag,
                ist_min=geleistet.get(tag, 0),
                soll_min=tagessoll(
                    arbeitszeit, tag, feiertage=feiertage, abwesenheiten=abwesenheiten
                ),
            )
        )
        tag += EIN_TAG
    return werte


def wochenwerte(
    eintraege: Sequence[Zeiteintrag],
    arbeitszeit: Arbeitszeit,
    von: date,
    bis: date,
    *,
    feiertage: FeiertagsProvider,
    abwesenheiten: Sequence[Abwesenheit] = (),
) -> list[WochenWert]:
    """Fasst die Tage des Zeitraums nach Kalenderwoche zusammen."""
    gruppen: dict[tuple[int, int], list[TagesWert]] = {}
    for wert in tageswerte(
        eintraege, arbeitszeit, von, bis, feiertage=feiertage, abwesenheiten=abwesenheiten
    ):
        kalenderwoche = wert.datum.isocalendar()
        gruppen.setdefault((kalenderwoche.year, kalenderwoche.week), []).append(wert)

    ergebnis = [
        WochenWert(
            wochenstart=werte[0].datum,
            wochenende=werte[-1].datum,
            kw=kw,
            jahr=jahr,
            ist_min=sum(wert.ist_min for wert in werte),
            soll_min=sum(wert.soll_min for wert in werte),
        )
        for (jahr, kw), werte in gruppen.items()
    ]
    # Nach Datum sortieren, nicht nach (Jahr, Woche): Die erste Woche eines Jahres
    # kann Tage des Vorjahres enthalten und stünde sonst falsch.
    ergebnis.sort(key=lambda wert: wert.wochenstart)
    return ergebnis


def monatswerte(
    eintraege: Sequence[Zeiteintrag],
    arbeitszeit: Arbeitszeit,
    von: date,
    bis: date,
    *,
    feiertage: FeiertagsProvider,
    abwesenheiten: Sequence[Abwesenheit] = (),
) -> list[MonatsWert]:
    """Fasst die Tage des Zeitraums nach Monat zusammen."""
    gruppen: dict[tuple[int, int], list[TagesWert]] = {}
    for wert in tageswerte(
        eintraege, arbeitszeit, von, bis, feiertage=feiertage, abwesenheiten=abwesenheiten
    ):
        gruppen.setdefault((wert.datum.year, wert.datum.month), []).append(wert)

    return [
        MonatsWert(
            jahr=jahr,
            monat=monat,
            ist_min=sum(wert.ist_min for wert in werte),
            soll_min=sum(wert.soll_min for wert in werte),
        )
        for (jahr, monat), werte in sorted(gruppen.items())
    ]


def projekt_summen(
    eintraege: Sequence[Zeiteintrag],
    projekte: Sequence[Projekt],
) -> list[ProjektSumme]:
    """Summiert die Zeit je Projekt, absteigend nach Stunden.

    Projekte ohne Zeit im Zeitraum erscheinen mit null, damit die Liste vollständig
    bleibt. Einträge zu gelöschten Projekten werden übersprungen.
    """
    bekannt = {projekt.id: projekt for projekt in projekte}
    summen: dict[int, int] = {}
    for eintrag in eintraege:
        if eintrag.projekt_id in bekannt:
            summen[eintrag.projekt_id] = summen.get(eintrag.projekt_id, 0) + eintrag.dauer_min

    ergebnis = [
        ProjektSumme(projekt=projekt, minuten=summen.get(projekt.id, 0))
        for projekt in projekte
        if projekt.id is not None
    ]
    ergebnis.sort(key=lambda summe: (-summe.minuten, summe.projekt.name.casefold()))
    return ergebnis


def anteile(summen: Sequence[ProjektSumme]) -> list[float]:
    """Berechnet den prozentualen Anteil je Projekt in derselben Reihenfolge."""
    gesamt = sum(summe.minuten for summe in summen)
    if gesamt <= 0:
        return [0.0 for _ in summen]
    return [round(summe.minuten / gesamt * 100, 1) for summe in summen]


def zahlenwerte(
    eintraege: Sequence[Zeiteintrag],
    arbeitszeit: Arbeitszeit,
    von: date,
    bis: date,
    *,
    feiertage: FeiertagsProvider,
    abwesenheiten: Sequence[Abwesenheit] = (),
) -> ZahlenWerte:
    """Kennzahlen eines Zeitraums.

    Der Durchschnitt bezieht sich auf die Tage, an denen tatsächlich etwas erfasst
    wurde — nicht auf alle Kalendertage. Sonst würde ein einzelner Arbeitstag in einem
    Monatszeitraum als erschreckend niedrig erscheinen.
    """
    tage = tageswerte(
        eintraege, arbeitszeit, von, bis, feiertage=feiertage, abwesenheiten=abwesenheiten
    )
    erfasste_tage = [wert for wert in tage if wert.ist_min > 0]
    arbeitstage = [wert for wert in tage if wert.soll_min > 0]

    summe_ist = sum(wert.ist_min for wert in erfasste_tage)
    return ZahlenWerte(
        tage_mit_erfassung=len(erfasste_tage),
        laengster_tag_min=max((wert.ist_min for wert in tage), default=0),
        durchschnitt_pro_tag_min=round(summe_ist / len(erfasste_tage)) if erfasste_tage else 0,
        anzahl_eintraege=sum(1 for eintrag in eintraege if von <= eintrag.datum <= bis),
        anteil_erfasster_tage=(
            len(erfasste_tage) / len(arbeitstage) if arbeitstage else 0.0
        ),
    )


def wochentag_verteilung(tage: Sequence[TagesWert]) -> list[int]:
    """Summiert das Ist je Wochentag (Index 0 = Montag).

    Zeigt Muster: ob regelmäßig am Wochenende gearbeitet wird etwa.
    """
    summen = [0] * 7
    for wert in tage:
        summen[wert.datum.weekday()] += wert.ist_min
    return summen
