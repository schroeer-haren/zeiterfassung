"""Sollzeit und Überstundenkonto.

Das Soll eines Tages steht nicht fest, sondern ergibt sich aus drei Dingen: dem
Wochentag, dem Feiertagskalender und den Abwesenheiten. Ein Feiertag setzt es auf
null, ein halber Urlaubstag halbiert es.

Das Überstundenkonto ist die laufende Summe aus geleisteter Zeit minus Soll. Es wird
nicht gespeichert, sondern bei Bedarf aus den Einträgen neu berechnet — so kann es
gar nicht erst in Widerspruch zu den Daten geraten.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date, timedelta

from zeiterfassung.domain.feiertage import FeiertagsProvider
from zeiterfassung.domain.modelle import Abwesenheit, Arbeitszeit
from zeiterfassung.konstanten import SOLL_NULL_ARTEN, AbwesenheitsArt

#: Eine Woche hat sieben Tage — Montag bis Sonntag.
TAGE_PRO_WOCHE = 7


def _reduziert_das_soll(arbeitszeit: Arbeitszeit, abwesenheit: Abwesenheit) -> bool:
    """Sagt, ob eine Abwesenheit das Tagessoll verringert."""
    if abwesenheit.art is AbwesenheitsArt.KRANK:
        # Krankheit ist ein Sonderfall: Wer krank arbeitet, kann sein Soll behalten.
        return arbeitszeit.krankheit_setzt_soll_auf_null
    return abwesenheit.art in SOLL_NULL_ARTEN


def _abwesenheiten_am_tag(
    abwesenheiten: Iterable[Abwesenheit], datum: date
) -> list[Abwesenheit]:
    return [eintrag for eintrag in abwesenheiten if eintrag.datum == datum]


def tagessoll(
    arbeitszeit: Arbeitszeit,
    datum: date,
    *,
    feiertage: FeiertagsProvider,
    abwesenheiten: Sequence[Abwesenheit] = (),
) -> int:
    """Berechnet das Soll eines Tages in Minuten.

    Reihenfolge der Regeln: Ein Feiertag setzt das Soll auf null, danach verringern
    Abwesenheiten es anteilig. Trifft beides zu, bleibt es bei null.
    """
    if feiertage.ist_feiertag(datum):
        return 0

    soll = arbeitszeit.soll_fuer_wochentag(datum.isoweekday())
    if soll == 0:
        return 0

    # Mehrere Abwesenheiten am selben Tag sind möglich (etwa halber Urlaub und halbe
    # Krankheit); ihre Anteile addieren sich, das Soll fällt aber nicht unter null.
    abzug = 0.0
    for abwesenheit in _abwesenheiten_am_tag(abwesenheiten, datum):
        if _reduziert_das_soll(arbeitszeit, abwesenheit):
            abzug += abwesenheit.anteil

    if abzug <= 0.0:
        return soll

    return max(0, round(soll * (1.0 - min(abzug, 1.0))))


def wochensoll(
    arbeitszeit: Arbeitszeit,
    wochenstart: date,
    *,
    feiertage: FeiertagsProvider,
    abwesenheiten: Sequence[Abwesenheit] = (),
) -> int:
    """Summiert das Soll der sieben Tage ab ``wochenstart``."""
    return sum(
        tagessoll(
            arbeitszeit,
            wochenstart + timedelta(days=versatz),
            feiertage=feiertage,
            abwesenheiten=abwesenheiten,
        )
        for versatz in range(TAGE_PRO_WOCHE)
    )


def zeitraum_soll(
    arbeitszeit: Arbeitszeit,
    von: date,
    bis: date,
    *,
    feiertage: FeiertagsProvider,
    abwesenheiten: Sequence[Abwesenheit] = (),
) -> int:
    """Summiert das Soll aller Tage im geschlossenen Zeitraum ``[von, bis]``."""
    if von > bis:
        return 0
    return sum(
        tagessoll(arbeitszeit, von + timedelta(days=versatz), feiertage=feiertage, abwesenheiten=abwesenheiten)
        for versatz in range((bis - von).days + 1)
    )


def ueberstundenkonto_verlauf(
    arbeitszeit: Arbeitszeit,
    ist_werte: Sequence[tuple[date, int]],
    *,
    feiertage: FeiertagsProvider,
    abwesenheiten: Sequence[Abwesenheit] = (),
    tage: Sequence[date] | None = None,
) -> list[tuple[date, int]]:
    """Berechnet den Verlauf des Überstundenkontos.

    ``ist_werte`` sind Paare aus Tag und geleisteten Minuten; mehrere Einträge
    desselben Tages werden addiert. Ohne ``tage`` ergeben genau die Tage mit Ist-Werten
    den Verlauf. Werden ``tage`` übergeben, erscheinen sie auch dann, wenn an ihnen
    nichts erfasst wurde — so entstehen an Feiertagen und Urlaubstagen keine Lücken
    im Verlauf.

    Zurückgegeben wird je Tag der Kontostand **nach** diesem Tag, beginnend beim
    eingestellten Anfangsbestand.
    """
    ist_je_tag: dict[date, int] = {}
    for tag, minuten in ist_werte:
        ist_je_tag[tag] = ist_je_tag.get(tag, 0) + minuten

    if tage is None:
        tagesliste = sorted(ist_je_tag)
    else:
        tagesliste = sorted(set(tage) | set(ist_je_tag))

    konto = arbeitszeit.ueberstunden_start_min
    verlauf: list[tuple[date, int]] = []
    for tag in tagesliste:
        soll = tagessoll(arbeitszeit, tag, feiertage=feiertage, abwesenheiten=abwesenheiten)
        konto += ist_je_tag.get(tag, 0) - soll
        verlauf.append((tag, konto))

    return verlauf
