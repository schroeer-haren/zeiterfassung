"""Die Urlaubsrechnung.

Urlaub wird durchgehend in **halben Tagen als Ganzzahl** gerechnet (1 = halber Tag,
2 = ganzer Tag). Fließkommazahlen sind hier verboten: 0,5 ist binär nicht exakt, und
Summen über viele Jahre driften dadurch auseinander. Nur zur Anzeige wird durch zwei
geteilt — die ``*_tage``-Eigenschaften liefern deshalb ``float``.

Krankheit und Freizeitausgleich stehen in derselben Tabelle wie der Urlaub, verbrauchen
aber keinen Urlaubsanspruch: Es zählen nur die Arten aus :data:`URLAUBSARTEN`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.domain.feiertage import FeiertagsProvider
from zeiterfassung.domain.modelle import (
    HALBTAGE_PRO_TAG,
    Abwesenheit,
    Arbeitszeit,
    Urlaubskonto,
)
from zeiterfassung.konstanten import URLAUBSARTEN


@dataclass(frozen=True, slots=True)
class UrlaubsUebersicht:
    """Der Stand eines Urlaubsjahres.

    „Genommen" und „geplant" trennt der Stichtag: Was am oder vor dem Stichtag liegt,
    ist verbraucht; was danach liegt, ist vorgemerkt. Beides schmälert den Rest, damit
    die Anzeige nicht mehr verspricht, als am Jahresende übrig bleibt.
    """

    jahr: int
    anspruch_halbtage: int = 0
    uebertrag_halbtage: int = 0
    genommen_halbtage: int = 0
    geplant_halbtage: int = 0

    @property
    def rest_halbtage(self) -> int:
        """Was nach genommenem und geplantem Urlaub übrig bleibt — auch negativ."""
        return (
            self.anspruch_halbtage
            + self.uebertrag_halbtage
            - self.genommen_halbtage
            - self.geplant_halbtage
        )

    @property
    def rest_tage(self) -> float:
        return self.rest_halbtage / HALBTAGE_PRO_TAG

    @property
    def genommen_tage(self) -> float:
        return self.genommen_halbtage / HALBTAGE_PRO_TAG

    @property
    def geplant_tage(self) -> float:
        return self.geplant_halbtage / HALBTAGE_PRO_TAG

    @property
    def anspruch_tage(self) -> float:
        return self.anspruch_halbtage / HALBTAGE_PRO_TAG

    @property
    def uebertrag_tage(self) -> float:
        return self.uebertrag_halbtage / HALBTAGE_PRO_TAG

    @property
    def ist_ueberzogen(self) -> bool:
        """Ist mehr Urlaub genommen und geplant, als das Jahr hergibt?"""
        return self.rest_halbtage < 0


def berechne_uebersicht(
    konto: Urlaubskonto,
    abwesenheiten: Sequence[Abwesenheit],
    *,
    stichtag: date,
) -> UrlaubsUebersicht:
    """Rechnet den Stand des Urlaubsjahres ``konto.jahr`` aus.

    Berücksichtigt werden nur Abwesenheiten der Art ``URLAUB`` und nur solche des
    Jahres ``konto.jahr`` — Krankheitstage und Freizeitausgleich belasten das
    Urlaubskonto ebenso wenig wie Urlaub aus einem Nachbarjahr.
    """
    genommen_halbtage = 0
    geplant_halbtage = 0

    for abwesenheit in abwesenheiten:
        if abwesenheit.art not in URLAUBSARTEN:
            continue
        if abwesenheit.datum.year != konto.jahr:
            continue
        if abwesenheit.datum <= stichtag:
            genommen_halbtage += abwesenheit.halbtage
        else:
            geplant_halbtage += abwesenheit.halbtage

    return UrlaubsUebersicht(
        jahr=konto.jahr,
        anspruch_halbtage=konto.anspruch_halbtage,
        uebertrag_halbtage=konto.uebertrag_halbtage,
        genommen_halbtage=genommen_halbtage,
        geplant_halbtage=geplant_halbtage,
    )


def uebertrag_ins_folgejahr(
    uebersicht: UrlaubsUebersicht,
    *,
    maximal_halbtage: int | None = None,
) -> int:
    """Gibt den Übertrag ins Folgejahr in halben Tagen zurück.

    Eine Unterdeckung wird nicht ins nächste Jahr geschleppt: Ein negativer Rest
    ergibt 0. ``maximal_halbtage`` deckelt den Übertrag, falls das Haus ihn begrenzt
    („höchstens fünf Tage"); ohne Angabe zählt der volle Rest.
    """
    if maximal_halbtage is not None and maximal_halbtage < 0:
        raise ValidierungsFehler("Der Höchstübertrag kann nicht negativ sein.")

    uebertrag = max(uebersicht.rest_halbtage, 0)
    if maximal_halbtage is None:
        return uebertrag
    return min(uebertrag, maximal_halbtage)


def urlaubstage_im_zeitraum(
    abwesenheiten: Sequence[Abwesenheit],
    von: date,
    bis: date,
) -> int:
    """Summiert die Urlaubshalbtage im geschlossenen Zeitraum ``[von, bis]``.

    Anders als :func:`berechne_uebersicht` ist die Auswertung nicht an ein
    Urlaubsjahr gebunden — der Zeitraum darf über einen Jahreswechsel laufen.
    """
    if von > bis:
        raise ValidierungsFehler(
            f"Der Zeitraum beginnt nach seinem Ende: {von.isoformat()} bis {bis.isoformat()}."
        )

    return sum(
        abwesenheit.halbtage
        for abwesenheit in abwesenheiten
        if abwesenheit.art in URLAUBSARTEN and von <= abwesenheit.datum <= bis
    )


def monatsverteilung(abwesenheiten: Sequence[Abwesenheit], jahr: int) -> dict[int, int]:
    """Verteilt die Urlaubshalbtage eines Jahres auf die Monate 1–12.

    Monate ohne Urlaub tauchen nicht auf — die Verteilung ist dünn besetzt, damit
    eine Anzeige sie ohne Nullzeilen durchlaufen kann.
    """
    verteilung: dict[int, int] = {}

    for abwesenheit in abwesenheiten:
        if abwesenheit.art not in URLAUBSARTEN:
            continue
        if abwesenheit.datum.year != jahr:
            continue
        monat = abwesenheit.datum.month
        verteilung[monat] = verteilung.get(monat, 0) + abwesenheit.halbtage

    return verteilung


def arbeitstage_im_zeitraum(
    von: date,
    bis: date,
    *,
    arbeitszeit: Arbeitszeit,
    feiertage: FeiertagsProvider,
) -> list[date]:
    """Die Arbeitstage zwischen ``von`` und ``bis``, beide eingeschlossen.

    Ein Arbeitstag ist, was das eingestellte **Soll** hergibt: ein Wochentag mit
    mehr als null Minuten und kein Feiertag. Maßgeblich ist damit die
    Wocheneinstellung und nicht der Wochentagsname — wer samstags arbeitet,
    bekommt seinen Urlaub auch am Samstag eingetragen.

    Ein umgekehrter Zeitraum ergibt eine leere Liste: Lieber nichts tun als
    etwas Unerwartetes.
    """
    if bis < von:
        return []

    tage: list[date] = []
    tag = von
    while tag <= bis:
        if arbeitszeit.soll_fuer_wochentag(tag.isoweekday()) > 0 and not feiertage.ist_feiertag(tag):
            tage.append(tag)
        tag += timedelta(days=1)
    return tage
