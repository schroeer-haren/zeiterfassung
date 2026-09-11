"""Tests für die Auswertungen.

Alle Auswertungen arbeiten über Listen von Datensätzen, nicht über eine Datenbank —
dadurch laufen sie ohne Datenbank und ohne Oberfläche.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from zeiterfassung.domain.auswertung import (
    monatswerte,
    projekt_summen,
    tageswerte,
    wochenwerte,
    zahlenwerte,
)
from zeiterfassung.domain.modelle import Abwesenheit, Arbeitszeit, Projekt
from zeiterfassung.domain.soll import wochensoll
from zeiterfassung.konstanten import AbwesenheitsArt

MONTAG = date(2026, 9, 7)
DIENSTAG = date(2026, 9, 8)
MITTWOCH = date(2026, 9, 9)
SONNTAG = date(2026, 9, 13)


class FesterKalender:
    def __init__(self, *tage: date):
        self._tage = set(tage)

    def ist_feiertag(self, datum: date) -> bool:
        return datum in self._tage

    def name(self, datum: date) -> str | None:
        return "Feiertag" if datum in self._tage else None


OHNE_FEIERTAGE = FesterKalender()


def vollzeit() -> Arbeitszeit:
    return Arbeitszeit(wochenarbeitszeit_min=2400, wochentag_soll=(480, 480, 480, 480, 480, 0, 0))


class TestTageswerte:
    def test_liefert_jeden_tag_des_zeitraums(self, eintrag_fabrik):
        werte = tageswerte(
            [eintrag_fabrik(MONTAG, 480, 660)],
            vollzeit(),
            MONTAG,
            MITTWOCH,
            feiertage=OHNE_FEIERTAGE,
        )
        assert [wert.datum for wert in werte] == [MONTAG, DIENSTAG, MITTWOCH]

    def test_tag_ohne_eintrag_erscheint_mit_null(self, eintrag_fabrik):
        werte = tageswerte(
            [eintrag_fabrik(MONTAG, 480, 660)],
            vollzeit(),
            MONTAG,
            DIENSTAG,
            feiertage=OHNE_FEIERTAGE,
        )
        assert werte[1].ist_min == 0
        assert werte[1].soll_min == 480

    def test_ist_wird_aufsummiert(self, eintrag_fabrik):
        werte = tageswerte(
            [eintrag_fabrik(MONTAG, 480, 660), eintrag_fabrik(MONTAG, 780, 900)],
            vollzeit(),
            MONTAG,
            MONTAG,
            feiertage=OHNE_FEIERTAGE,
        )
        assert werte[0].ist_min == 300

    def test_saldo_ist_ist_minus_soll(self, eintrag_fabrik):
        werte = tageswerte(
            [eintrag_fabrik(MONTAG, 480, 720)],  # vier statt acht Stunden
            vollzeit(),
            MONTAG,
            MONTAG,
            feiertage=OHNE_FEIERTAGE,
        )
        assert werte[0].saldo_min == -240

    def test_feiertag_senkt_das_soll(self, eintrag_fabrik):
        werte = tageswerte(
            [],
            vollzeit(),
            MONTAG,
            MONTAG,
            feiertage=FesterKalender(MONTAG),
        )
        assert werte[0].soll_min == 0
        assert werte[0].saldo_min == 0

    def test_urlaub_senkt_das_soll(self, eintrag_fabrik):
        urlaub = Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=2)
        werte = tageswerte(
            [],
            vollzeit(),
            MONTAG,
            MONTAG,
            feiertage=OHNE_FEIERTAGE,
            abwesenheiten=[urlaub],
        )
        assert werte[0].soll_min == 0

    def test_eintrag_ueber_mitternacht_zaehlt_zum_starttag(self, eintrag_fabrik):
        # 22:00 bis 02:00 — der Block gehört zum Starttag, nicht zum Folgetag.
        werte = tageswerte(
            [eintrag_fabrik(MONTAG, 1320, 120)],
            vollzeit(),
            MONTAG,
            DIENSTAG,
            feiertage=OHNE_FEIERTAGE,
        )
        assert werte[0].ist_min == 240
        assert werte[1].ist_min == 0

    def test_leerer_zeitraum_ergibt_leere_liste(self):
        assert tageswerte([], vollzeit(), DIENSTAG, MONTAG, feiertage=OHNE_FEIERTAGE) == []

    def test_eintraege_ausserhalb_werden_ignoriert(self, eintrag_fabrik):
        werte = tageswerte(
            [eintrag_fabrik(SONNTAG, 480, 660)],
            vollzeit(),
            MONTAG,
            MONTAG,
            feiertage=OHNE_FEIERTAGE,
        )
        assert werte[0].ist_min == 0


class TestWochenwerte:
    def test_gruppiert_nach_iso_woche(self, eintrag_fabrik):
        # Zwei aufeinanderfolgende Wochen.
        werte = wochenwerte(
            [eintrag_fabrik(MONTAG, 480, 960)],
            vollzeit(),
            MONTAG,
            MONTAG + timedelta(days=8),
            feiertage=OHNE_FEIERTAGE,
        )
        assert len(werte) == 2

    def test_wochensumme_stimmt(self, eintrag_fabrik):
        eintraege = [
            eintrag_fabrik(MONTAG + timedelta(days=i), 480, 960) for i in range(5)
        ]
        werte = wochenwerte(eintraege, vollzeit(), MONTAG, SONNTAG, feiertage=OHNE_FEIERTAGE)
        assert werte[0].ist_min == 2400
        assert werte[0].soll_min == 2400

    def test_kalenderwoche_und_jahr_werden_angegeben(self, eintrag_fabrik):
        werte = wochenwerte([], vollzeit(), MONTAG, SONNTAG, feiertage=OHNE_FEIERTAGE)
        assert werte[0].kw == MONTAG.isocalendar().week
        assert werte[0].jahr == 2026

    def test_saldo_je_woche(self, eintrag_fabrik):
        # Nur ein Tag mit zehn Stunden in einer ansonsten leeren Woche.
        werte = wochenwerte(
            [eintrag_fabrik(MONTAG, 480, 1080)],
            vollzeit(),
            MONTAG,
            SONNTAG,
            feiertage=OHNE_FEIERTAGE,
        )
        assert werte[0].ist_min == 600
        assert werte[0].saldo_min == 600 - 2400

    def test_leerer_zeitraum(self):
        assert wochenwerte([], vollzeit(), SONNTAG, MONTAG, feiertage=OHNE_FEIERTAGE) == []


class TestMonatswerte:
    def test_gruppiert_nach_monat(self, eintrag_fabrik):
        werte = monatswerte(
            [eintrag_fabrik(MONTAG, 480, 960)],
            vollzeit(),
            date(2026, 8, 1),
            date(2026, 10, 31),
            feiertage=OHNE_FEIERTAGE,
        )
        assert [wert.monat for wert in werte] == [8, 9, 10]

    def test_monatssumme(self, eintrag_fabrik):
        werte = monatswerte(
            [eintrag_fabrik(MONTAG, 480, 960)],
            vollzeit(),
            date(2026, 9, 1),
            date(2026, 9, 30),
            feiertage=OHNE_FEIERTAGE,
        )
        assert werte[0].ist_min == 480
        # September 2026 hat 22 Werktage — das Soll ist deren Summe.
        assert werte[0].soll_min == 22 * 480


class TestProjektSummen:
    def test_summiert_je_projekt(self, eintrag_fabrik):
        projekte = [Projekt(name="Webseite", id=1, farbe="#111111"), Projekt(name="Meeting", id=2, farbe="#222222")]
        summen = projekt_summen(
            [eintrag_fabrik(MONTAG, 480, 660, projekt_id=1), eintrag_fabrik(MONTAG, 660, 720, projekt_id=2)],
            projekte,
        )
        nach_name = {summe.projekt.name: summe.minuten for summe in summen}
        assert nach_name == {"Webseite": 180, "Meeting": 60}

    def test_absteigend_nach_stunden_sortiert(self, eintrag_fabrik):
        projekte = [Projekt(name="Klein", id=1, farbe="#111111"), Projekt(name="Groß", id=2, farbe="#222222")]
        summen = projekt_summen(
            [eintrag_fabrik(MONTAG, 480, 540, projekt_id=1), eintrag_fabrik(MONTAG, 600, 900, projekt_id=2)],
            projekte,
        )
        assert [summe.projekt.name for summe in summen] == ["Groß", "Klein"]

    def test_projekt_ohne_zeit_erscheint_mit_null(self, eintrag_fabrik):
        projekte = [Projekt(name="Ungenutzt", id=9, farbe="#111111")]
        summen = projekt_summen([], projekte)
        assert summen[0].minuten == 0

    def test_anteil_bei_leerer_summe_ist_null(self):
        assert zahlenwerte([], vollzeit(), MONTAG, SONNTAG, feiertage=OHNE_FEIERTAGE).anteil_erfasster_tage == 0.0

    def test_verwaiste_eintraege_werden_uebersprungen(self, eintrag_fabrik):
        # Ein Eintrag zu einem Projekt, das nicht in der Liste steht.
        summen = projekt_summen([eintrag_fabrik(MONTAG, 480, 660, projekt_id=77)], [])
        assert summen == []


class TestZahlenwerte:
    def test_zaehlt_tage_mit_erfassung(self, eintrag_fabrik):
        zahlen = zahlenwerte(
            [eintrag_fabrik(MONTAG, 480, 960), eintrag_fabrik(MONTAG, 1000, 1100)],
            vollzeit(),
            MONTAG,
            SONNTAG,
            feiertage=OHNE_FEIERTAGE,
        )
        assert zahlen.tage_mit_erfassung == 1

    def test_laengster_tag(self, eintrag_fabrik):
        zahlen = zahlenwerte(
            [eintrag_fabrik(MONTAG, 480, 960), eintrag_fabrik(DIENSTAG, 480, 1200)],
            vollzeit(),
            MONTAG,
            SONNTAG,
            feiertage=OHNE_FEIERTAGE,
        )
        assert zahlen.laengster_tag_min == 720

    def test_durchschnitt_pro_erfasstem_tag(self, eintrag_fabrik):
        zahlen = zahlenwerte(
            [eintrag_fabrik(MONTAG, 480, 960), eintrag_fabrik(DIENSTAG, 480, 720)],
            vollzeit(),
            MONTAG,
            SONNTAG,
            feiertage=OHNE_FEIERTAGE,
        )
        assert zahlen.durchschnitt_pro_tag_min == 360

    def test_anzahl_eintraege(self, eintrag_fabrik):
        zahlen = zahlenwerte(
            [eintrag_fabrik(MONTAG, 480, 660), eintrag_fabrik(MONTAG, 700, 800)],
            vollzeit(),
            MONTAG,
            SONNTAG,
            feiertage=OHNE_FEIERTAGE,
        )
        assert zahlen.anzahl_eintraege == 2

    def test_ohne_daten_keine_division_durch_null(self):
        zahlen = zahlenwerte([], vollzeit(), MONTAG, SONNTAG, feiertage=OHNE_FEIERTAGE)
        assert zahlen.durchschnitt_pro_tag_min == 0
        assert zahlen.laengster_tag_min == 0
        assert zahlen.anzahl_eintraege == 0
