"""Reine Erzeugung der Exportzeilen.

Der gesamte Inhalt eines Exports entsteht hier als Listen von Listen: ein Blatt ist
eine Liste von Zeilen, eine Zeile eine Liste von Zellwerten, die erste Wertzeile ist
immer die Kopfzeile. Kein Dateisystem, kein openpyxl, kein Qt — dadurch lässt sich
jeder Zellwert ohne Datei prüfen, und der Schreiber
(``zeiterfassung.services.excel_export``) bleibt eine dünne Hülle.

Zahlen: Die Dauer eines einzelnen Blocks steht als Text in ``H:MM`` („3:00"), weil
sie sich mit dem Folgetag-Zusatz zu „02:00 (Folgetag)“ verbindet. Alles
Aufsummierte — Ist, Soll, Saldo, Stunden, Anteil — steht dagegen als echte Zahl in
Dezimalstunden beziehungsweise Prozent, damit die Tabellenkalkulation damit rechnen
kann.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

from zeiterfassung.domain.modelle import Abwesenheit, Projekt, TagesWert, Zeiteintrag
from zeiterfassung.domain.zeit import (
    formatiere_dauer,
    formatiere_stunden_dezimal,
    formatiere_uhrzeit,
)
from zeiterfassung.konstanten import WOCHENTAGE, AbwesenheitsArt

#: Die Blätter in der Reihenfolge, in der sie in der Arbeitsmappe stehen.
BLATTNAMEN = ("Einträge", "Tagessummen", "Wochensummen", "Projekte", "Abwesenheiten")

#: Zusatz an der Endzeit, wenn ein Block erst am Folgetag endet.
FOLGETAG_ZUSATZ = " (Folgetag)"

#: Beschriftung der ersten Zelle einer Summenzeile.
SUMME = "Summe"


def _datum_text(datum: date) -> str:
    """Datum in deutscher Schreibweise, zum Beispiel ``07.09.2026``."""
    return datum.strftime("%d.%m.%Y")


def _wochentag_text(datum: date) -> str:
    """Ausgeschriebener Wochentag, zum Beispiel ``Montag``."""
    return WOCHENTAGE[datum.weekday()]


def _tage_von_bis(von: date, bis: date) -> list[date]:
    """Alle Kalendertage des Zeitraums — lückenlos, auch Tage ohne Eintrag."""
    if von > bis:
        return []
    return [von + timedelta(tage) for tage in range((bis - von).days + 1)]


def _ist_und_soll(nach_datum: dict[date, TagesWert], tag: date) -> tuple[int, int]:
    """Ist und Soll eines Tages in Minuten; ein fehlender Tag zählt als null."""
    wert = nach_datum.get(tag)
    if wert is None:
        return 0, 0
    return wert.ist_min, wert.soll_min


def _projektname(namen: dict[int | None, str], projekt_id: int) -> str:
    """Name des Projekts; ein unbekanntes Projekt wird als solches ausgewiesen."""
    name = namen.get(projekt_id)
    if name is None:
        return f"Unbekanntes Projekt #{projekt_id}"
    return name


def _art_text(art: AbwesenheitsArt | str) -> str:
    """Bezeichnung der Abwesenheitsart, auch wenn eine rohe Zeichenkette ankommt."""
    if isinstance(art, AbwesenheitsArt):
        return art.bezeichnung
    try:
        return AbwesenheitsArt(art).bezeichnung
    except ValueError:
        return str(art)


def _anteil_prozent(minuten: int, gesamt_minuten: int) -> float:
    """Anteil an der Gesamtzeit in Prozent, auf eine Nachkommastelle gerundet.

    Ohne Gesamtzeit gibt es keinen Anteil: statt einer Division durch null steht
    dort 0.0.
    """
    if gesamt_minuten <= 0:
        return 0.0
    return round(minuten / gesamt_minuten * 100, 1)


def _blatt_eintraege(
    eintraege: Iterable[Zeiteintrag],
    projekte: Iterable[Projekt],
    von: date,
    bis: date,
) -> list[list]:
    """Alle Einträge des Zeitraums, nach Datum und Startzeit sortiert."""
    namen = {projekt.id: projekt.name for projekt in projekte}
    gewaehlt = sorted(
        (eintrag for eintrag in eintraege if von <= eintrag.datum <= bis),
        key=lambda eintrag: (eintrag.datum, eintrag.start_min),
    )

    zeilen: list[list] = [
        ["Datum", "Wochentag", "Von", "Bis", "Dauer", "Projekt", "Notiz"]
    ]
    for eintrag in gewaehlt:
        ende = formatiere_uhrzeit(eintrag.ende_min)
        if eintrag.folgetag:
            ende += FOLGETAG_ZUSATZ
        zeilen.append(
            [
                _datum_text(eintrag.datum),
                _wochentag_text(eintrag.datum),
                formatiere_uhrzeit(eintrag.start_min),
                ende,
                formatiere_dauer(eintrag.dauer_min),
                _projektname(namen, eintrag.projekt_id),
                eintrag.notiz,
            ]
        )

    gesamt = sum(eintrag.dauer_min for eintrag in gewaehlt)
    zeilen.append([SUMME, "", "", "", formatiere_dauer(gesamt), "", ""])
    return zeilen


def _blatt_tagessummen(
    tageswerte: Iterable[TagesWert],
    von: date,
    bis: date,
) -> list[list]:
    """Je Kalendertag des Zeitraums eine Zeile — auch für Tage ohne Eintrag."""
    nach_datum = {wert.datum: wert for wert in tageswerte}

    zeilen: list[list] = [["Datum", "Wochentag", "Ist", "Soll", "Saldo"]]
    ist_gesamt = 0
    soll_gesamt = 0
    for tag in _tage_von_bis(von, bis):
        ist, soll = _ist_und_soll(nach_datum, tag)
        ist_gesamt += ist
        soll_gesamt += soll
        zeilen.append(
            [
                _datum_text(tag),
                _wochentag_text(tag),
                formatiere_stunden_dezimal(ist),
                formatiere_stunden_dezimal(soll),
                formatiere_stunden_dezimal(ist - soll),
            ]
        )

    zeilen.append(
        [
            SUMME,
            "",
            formatiere_stunden_dezimal(ist_gesamt),
            formatiere_stunden_dezimal(soll_gesamt),
            formatiere_stunden_dezimal(ist_gesamt - soll_gesamt),
        ]
    )
    return zeilen


def _blatt_wochensummen(
    tageswerte: Iterable[TagesWert],
    von: date,
    bis: date,
) -> list[list]:
    """Je ISO-Kalenderwoche eine Zeile; der Saldo läuft über die Zeilen weiter."""
    nach_datum = {wert.datum: wert for wert in tageswerte}

    wochen: dict[tuple[int, int], list[date]] = {}
    for tag in _tage_von_bis(von, bis):
        jahr, kalenderwoche, _ = tag.isocalendar()
        wochen.setdefault((jahr, kalenderwoche), []).append(tag)

    zeilen: list[list] = [
        ["KW", "Jahr", "Von", "Bis", "Ist", "Soll", "Saldo", "Saldo kumuliert"]
    ]
    kumuliert_min = 0
    for (jahr, kalenderwoche), tage in wochen.items():
        ist = 0
        soll = 0
        for tag in tage:
            tag_ist, tag_soll = _ist_und_soll(nach_datum, tag)
            ist += tag_ist
            soll += tag_soll
        saldo = ist - soll
        kumuliert_min += saldo
        zeilen.append(
            [
                kalenderwoche,
                jahr,
                _datum_text(tage[0]),
                _datum_text(tage[-1]),
                formatiere_stunden_dezimal(ist),
                formatiere_stunden_dezimal(soll),
                formatiere_stunden_dezimal(saldo),
                formatiere_stunden_dezimal(kumuliert_min),
            ]
        )
    return zeilen


def _blatt_projekte(
    eintraege: Iterable[Zeiteintrag],
    projekte: Iterable[Projekt],
    von: date,
    bis: date,
) -> list[list]:
    """Projekte absteigend nach Stunden, mit Anteil in Prozent.

    Projekte ohne Zeit im Zeitraum stehen mit null Stunden in der Tabelle; ein
    Zeitraum ganz ohne Einträge ergibt einen Anteil von 0.0 statt einer Division
    durch null. Zeigt ein Eintrag auf ein Projekt, das nicht in der Projektliste
    steht, bekommt es eine eigene Zeile — sonst würde Zeit im Export fehlen.
    """
    projekte = list(projekte)
    bekannt = {projekt.id for projekt in projekte}
    minuten: dict[int, int] = {projekt.id: 0 for projekt in projekte}
    for eintrag in eintraege:
        if von <= eintrag.datum <= bis:
            minuten[eintrag.projekt_id] = minuten.get(eintrag.projekt_id, 0) + eintrag.dauer_min

    posten = [(projekt.name, projekt.aktiv, minuten[projekt.id]) for projekt in projekte]
    posten += [
        (f"Unbekanntes Projekt #{projekt_id}", False, wert)
        for projekt_id, wert in minuten.items()
        if projekt_id not in bekannt
    ]

    gesamt = sum(wert for _, _, wert in posten)
    posten.sort(key=lambda eintrag: (-eintrag[2], eintrag[0].casefold()))

    zeilen: list[list] = [["Projekt", "Aktiv", "Stunden", "Anteil %"]]
    for name, aktiv, wert in posten:
        zeilen.append(
            [
                name,
                "Ja" if aktiv else "Nein",
                formatiere_stunden_dezimal(wert),
                _anteil_prozent(wert, gesamt),
            ]
        )

    zeilen.append(
        [
            SUMME,
            "",
            formatiere_stunden_dezimal(gesamt),
            100.0 if gesamt else 0.0,
        ]
    )
    return zeilen


def _blatt_abwesenheiten(
    abwesenheiten: Iterable[Abwesenheit],
    von: date,
    bis: date,
) -> list[list]:
    """Abwesenheiten des Zeitraums, nach Datum sortiert, mit Summe in Tagen."""
    gewaehlt = sorted(
        (abwesenheit for abwesenheit in abwesenheiten if von <= abwesenheit.datum <= bis),
        key=lambda abwesenheit: abwesenheit.datum,
    )

    zeilen: list[list] = [["Datum", "Wochentag", "Art", "Umfang", "Notiz"]]
    halbtage = 0
    for abwesenheit in gewaehlt:
        halbtage += abwesenheit.halbtage
        zeilen.append(
            [
                _datum_text(abwesenheit.datum),
                _wochentag_text(abwesenheit.datum),
                _art_text(abwesenheit.art),
                "ganz" if abwesenheit.ist_ganzer_tag else "halbtags",
                abwesenheit.notiz,
            ]
        )

    zeilen.append([SUMME, "", "", halbtage / 2, ""])
    return zeilen


def blaetter(
    *,
    eintraege: Iterable[Zeiteintrag],
    projekte: Iterable[Projekt],
    abwesenheiten: Iterable[Abwesenheit],
    tageswerte: Iterable[TagesWert],
    von: date,
    bis: date,
) -> dict[str, list[list]]:
    """Baut alle Blätter des Exports; die erste Zeile ist jeweils die Kopfzeile.

    Reihenfolge: ``Einträge``, ``Tagessummen``, ``Wochensummen``, ``Projekte``,
    ``Abwesenheiten``. Der Zeitraum umfasst ``von`` und ``bis`` einschließlich;
    Einträge und Abwesenheiten außerhalb fallen weg, Tage innerhalb des Zeitraums
    erscheinen dagegen lückenlos.
    """
    eintraege = list(eintraege)
    projekte = list(projekte)
    abwesenheiten = list(abwesenheiten)
    tageswerte = list(tageswerte)

    return {
        "Einträge": _blatt_eintraege(eintraege, projekte, von, bis),
        "Tagessummen": _blatt_tagessummen(tageswerte, von, bis),
        "Wochensummen": _blatt_wochensummen(tageswerte, von, bis),
        "Projekte": _blatt_projekte(eintraege, projekte, von, bis),
        "Abwesenheiten": _blatt_abwesenheiten(abwesenheiten, von, bis),
    }
