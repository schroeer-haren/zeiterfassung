"""Tests für die Sollzeit- und Überstundenrechnung.

Das Tagessoll ergibt sich aus dem Wochentag, wird aber von zwei Dingen übersteuert:
einem Feiertag und einer Abwesenheit. Beide setzen es auf null — bei einem halben
Urlaubstag zur Hälfte.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from zeiterfassung.domain.feiertage import FeiertagsProvider
from zeiterfassung.domain.modelle import Arbeitszeit, Abwesenheit
from zeiterfassung.domain.soll import (
    tagessoll,
    ueberstundenkonto_verlauf,
    wochensoll,
)
from zeiterfassung.konstanten import AbwesenheitsArt

#: Ein Montag im September 2026.
MONTAG = date(2026, 9, 7)


class FesterKalender:
    """Testdouble für den Feiertagskalender — kennt genau die angegebenen Tage."""

    def __init__(self, *tage: date):
        self._tage = {tag: "Feiertag" for tag in tage}

    def ist_feiertag(self, datum: date) -> bool:
        return datum in self._tage

    def name(self, datum: date) -> str | None:
        return self._tage.get(datum)


OHNE_FEIERTAGE = FesterKalender()


def vollzeit() -> Arbeitszeit:
    """Montag bis Freitag je acht Stunden, 40-Stunden-Woche."""
    return Arbeitszeit(wochenarbeitszeit_min=2400, wochentag_soll=(480, 480, 480, 480, 480, 0, 0))


class TestTagessoll:
    def test_werktag_hat_acht_stunden(self):
        assert tagessoll(vollzeit(), MONTAG, feiertage=OHNE_FEIERTAGE) == 480

    def test_samstag_hat_kein_soll(self):
        samstag = MONTAG + timedelta(days=5)
        assert tagessoll(vollzeit(), samstag, feiertage=OHNE_FEIERTAGE) == 0

    def test_sonntag_hat_kein_soll(self):
        sonntag = MONTAG + timedelta(days=6)
        assert tagessoll(vollzeit(), sonntag, feiertage=OHNE_FEIERTAGE) == 0

    def test_freitag_kann_kuerzer_sein(self):
        arbeitszeit = Arbeitszeit(wochenarbeitszeit_min=2280, wochentag_soll=(480, 480, 480, 480, 360, 0, 0))
        freitag = MONTAG + timedelta(days=4)
        assert tagessoll(arbeitszeit, freitag, feiertage=OHNE_FEIERTAGE) == 360

    def test_feiertag_setzt_das_soll_auf_null(self):
        kalender = FesterKalender(MONTAG)
        assert tagessoll(vollzeit(), MONTAG, feiertage=kalender) == 0

    def test_feiertag_an_einem_ohnehin_freien_tag_bleibt_null(self):
        samstag = MONTAG + timedelta(days=5)
        kalender = FesterKalender(samstag)
        assert tagessoll(vollzeit(), samstag, feiertage=kalender) == 0

    def test_ganzer_urlaubstag_setzt_das_soll_auf_null(self):
        urlaub = Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=2)
        assert tagessoll(vollzeit(), MONTAG, feiertage=OHNE_FEIERTAGE, abwesenheiten=[urlaub]) == 0

    def test_halber_urlaubstag_halbiert_das_soll(self):
        urlaub = Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=1)
        assert tagessoll(vollzeit(), MONTAG, feiertage=OHNE_FEIERTAGE, abwesenheiten=[urlaub]) == 240

    def test_krankheit_setzt_das_soll_auf_null(self):
        krank = Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.KRANK, halbtage=2)
        assert tagessoll(vollzeit(), MONTAG, feiertage=OHNE_FEIERTAGE, abwesenheiten=[krank]) == 0

    def test_krankheit_kann_das_soll_unberuehrt_lassen(self):
        # Wer krank arbeitet, soll das Soll behalten — eine Einstellung, kein Zwang.
        arbeitszeit = Arbeitszeit(
            wochenarbeitszeit_min=2400,
            wochentag_soll=(480, 480, 480, 480, 480, 0, 0),
            krankheit_setzt_soll_auf_null=False,
        )
        krank = Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.KRANK, halbtage=2)
        assert tagessoll(arbeitszeit, MONTAG, feiertage=OHNE_FEIERTAGE, abwesenheiten=[krank]) == 480

    def test_freizeitausgleich_setzt_das_soll_auf_null(self):
        ausgleich = Abwesenheit(
            datum=MONTAG, art=AbwesenheitsArt.FREIZEITAUSGLEICH, halbtage=2
        )
        assert tagessoll(vollzeit(), MONTAG, feiertage=OHNE_FEIERTAGE, abwesenheiten=[ausgleich]) == 0

    def test_abwesenheit_an_einem_anderen_tag_wirkt_nicht(self):
        dienstag = MONTAG + timedelta(days=1)
        urlaub = Abwesenheit(datum=dienstag, art=AbwesenheitsArt.URLAUB, halbtage=2)
        assert tagessoll(vollzeit(), MONTAG, feiertage=OHNE_FEIERTAGE, abwesenheiten=[urlaub]) == 480

    def test_feiertag_gewinnt_gegen_halben_urlaubstag(self):
        # Beides trifft zu: das Ergebnis bleibt null, nicht ein Viertel-Soll.
        kalender = FesterKalender(MONTAG)
        urlaub = Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=1)
        assert tagessoll(vollzeit(), MONTAG, feiertage=kalender, abwesenheiten=[urlaub]) == 0

    def test_leere_abwesenheitsliste_ist_erlaubt(self):
        assert tagessoll(vollzeit(), MONTAG, feiertage=OHNE_FEIERTAGE) == 480


class TestWochensoll:
    def test_woche_montag_bis_sonntag(self):
        assert wochensoll(vollzeit(), MONTAG, feiertage=OHNE_FEIERTAGE) == 2400

    def test_feiertag_senkt_das_wochensoll(self):
        kalender = FesterKalender(MONTAG + timedelta(days=2))
        assert wochensoll(vollzeit(), MONTAG, feiertage=kalender) == 2400 - 480

    def test_urlaubswoche_hat_kein_soll(self):
        urlaub = [
            Abwesenheit(datum=MONTAG + timedelta(days=i), art=AbwesenheitsArt.URLAUB, halbtage=2)
            for i in range(5)
        ]
        assert wochensoll(vollzeit(), MONTAG, feiertage=OHNE_FEIERTAGE, abwesenheiten=urlaub) == 0


class TestUeberstundenkonto:
    def test_ohne_abweichung_bleibt_das_konto_null(self):
        # Fünf Tage je acht Stunden erfasst — genau das Soll.
        verlauf = ueberstundenkonto_verlauf(
            vollzeit(),
            [(MONTAG + timedelta(days=i), 480) for i in range(5)],
            feiertage=OHNE_FEIERTAGE,
        )
        assert verlauf[-1][1] == 0

    def test_mehrarbeit_fuellt_das_konto(self):
        verlauf = ueberstundenkonto_verlauf(
            vollzeit(),
            [(MONTAG, 600)],  # zehn statt acht Stunden
            feiertage=OHNE_FEIERTAGE,
        )
        assert verlauf[-1][1] == 120

    def test_minderarbeit_zehrt_am_konto(self):
        verlauf = ueberstundenkonto_verlauf(
            vollzeit(),
            [(MONTAG, 240)],  # nur vier Stunden
            feiertage=OHNE_FEIERTAGE,
        )
        assert verlauf[-1][1] == -240

    def test_konto_summiert_sich_ueber_mehrere_tage(self):
        verlauf = ueberstundenkonto_verlauf(
            vollzeit(),
            [(MONTAG, 600), (MONTAG + timedelta(days=1), 360)],
            feiertage=OHNE_FEIERTAGE,
        )
        assert verlauf[0][1] == 120
        assert verlauf[1][1] == 0  # +120 und −120 heben sich auf

    def test_startbestand_wird_mitgefuehrt(self):
        arbeitszeit = Arbeitszeit(
            wochenarbeitszeit_min=2400,
            wochentag_soll=(480, 480, 480, 480, 480, 0, 0),
            ueberstunden_start_min=600,  # zehn Stunden aus der Zeit davor
        )
        verlauf = ueberstundenkonto_verlauf(arbeitszeit, [(MONTAG, 480)], feiertage=OHNE_FEIERTAGE)
        assert verlauf[-1][1] == 600

    def test_feiertag_erzeugt_kein_minus(self):
        # An einem Feiertag wird nicht gearbeitet — das Soll ist dort aber null,
        # also entsteht auch kein Minus auf dem Konto.
        kalender = FesterKalender(MONTAG)
        verlauf = ueberstundenkonto_verlauf(vollzeit(), [], feiertage=kalender, tage=[MONTAG])
        assert verlauf[-1][1] == 0

    def test_urlaubstag_erzeugt_kein_minus(self):
        urlaub = Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=2)
        verlauf = ueberstundenkonto_verlauf(
            vollzeit(), [], feiertage=OHNE_FEIERTAGE, tage=[MONTAG], abwesenheiten=[urlaub]
        )
        assert verlauf[-1][1] == 0

    def test_verlauf_ist_nach_datum_sortiert(self):
        # Bewusst in falscher Reihenfolge übergeben.
        verlauf = ueberstundenkonto_verlauf(
            vollzeit(),
            [(MONTAG + timedelta(days=2), 600), (MONTAG, 600)],
            feiertage=OHNE_FEIERTAGE,
        )
        daten = [tag for tag, _ in verlauf]
        assert daten == sorted(daten)
        assert verlauf[-1][1] == 240

    def test_ohne_tage_ist_der_verlauf_leer(self):
        assert ueberstundenkonto_verlauf(vollzeit(), [], feiertage=OHNE_FEIERTAGE) == []

    def test_ergebnis_enthaelt_stundenwerte_je_tag(self):
        verlauf = ueberstundenkonto_verlauf(vollzeit(), [(MONTAG, 600)], feiertage=OHNE_FEIERTAGE)
        tag, konto = verlauf[0]
        assert tag == MONTAG
        assert konto == 120


class TestZusammenspiel:
    def test_urlaubswoche_mit_halbem_tag(self):
        # Vier volle Tage plus ein halber Urlaubstag: vier mal acht plus vier Stunden Soll.
        urlaub = Abwesenheit(datum=MONTAG + timedelta(days=4), art=AbwesenheitsArt.URLAUB, halbtage=1)
        assert wochensoll(vollzeit(), MONTAG, feiertage=OHNE_FEIERTAGE, abwesenheiten=[urlaub]) == 1920 + 240

    def test_kalender_erfuellt_das_protokoll(self):
        assert isinstance(FesterKalender(), FeiertagsProvider)
