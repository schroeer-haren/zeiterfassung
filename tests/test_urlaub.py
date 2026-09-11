"""Tests für die Urlaubsrechnung.

Urlaub wird in halben Tagen als Ganzzahl gerechnet (1 = halber Tag, 2 = ganzer Tag).
Fließkommazahlen entstehen nur in der Anzeige — die ``*_tage``-Eigenschaften teilen
durch zwei, und weil jedes Vielfache von 0,5 binär exakt ist, driftet dabei nichts.

Stichtag der meisten Tests ist der 1. Juli 2026: Was am oder vor diesem Tag liegt,
gilt als genommen, was danach liegt, als geplant.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.domain.modelle import HALBTAGE_PRO_TAG, Urlaubskonto
from zeiterfassung.domain.urlaub import (
    UrlaubsUebersicht,
    berechne_uebersicht,
    monatsverteilung,
    uebertrag_ins_folgejahr,
    urlaubstage_im_zeitraum,
)
from zeiterfassung.konstanten import AbwesenheitsArt

JAHR = 2026
STICHTAG = date(2026, 7, 1)


def _reihe(start: date, anzahl: int) -> list[date]:
    """``anzahl`` aufeinanderfolgende Tage ab ``start``."""
    return [start + timedelta(days=versatz) for versatz in range(anzahl)]


class TestUebersichtRechnung:
    def test_anspruch_uebertrag_genommen_geplant(self, abwesenheit_fabrik):
        # Konto 2026: 60 Halbtage Anspruch (=30 Tage) + 5 Halbtage Übertrag (=2,5 Tage)
        #   verfügbar:            60 + 5        = 65 Halbtage
        # 11 genommene Tage (Juni, vor dem Stichtag) = 22 Halbtage
        #  5 geplante Tage (August, nach dem Stichtag) = 10 Halbtage
        # Rest = 65 − 22 − 10                       = 33 Halbtage = 16,5 Tage
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=60, uebertrag_halbtage=5)
        abwesenheiten = [
            *(abwesenheit_fabrik(datum=tag) for tag in _reihe(date(2026, 6, 1), 11)),
            *(abwesenheit_fabrik(datum=tag) for tag in _reihe(date(2026, 8, 3), 5)),
        ]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.jahr == JAHR
        assert uebersicht.anspruch_halbtage == 60
        assert uebersicht.uebertrag_halbtage == 5
        assert uebersicht.genommen_halbtage == 22
        assert uebersicht.geplant_halbtage == 10
        assert uebersicht.rest_halbtage == 33
        assert uebersicht.rest_tage == 16.5

    def test_tageswerte_teilen_durch_zwei(self, abwesenheit_fabrik):
        # Konto 2026: 60 / 5 / 22 / 10 Halbtage → 30,0 / 2,5 / 11,0 / 5,0 Tage
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=60, uebertrag_halbtage=5)
        abwesenheiten = [
            *(abwesenheit_fabrik(datum=tag) for tag in _reihe(date(2026, 6, 1), 11)),
            *(abwesenheit_fabrik(datum=tag) for tag in _reihe(date(2026, 8, 3), 5)),
        ]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.anspruch_tage == 30.0
        assert uebersicht.uebertrag_tage == 2.5
        assert uebersicht.genommen_tage == 11.0
        assert uebersicht.geplant_tage == 5.0

    def test_halbe_tage_sind_ganzzahlig(self, abwesenheit_fabrik):
        # Ein halber Tag ist 1 Halbtag, kein 0,5-Wert. Der Rest bleibt glatt.
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=3, uebertrag_halbtage=0)
        abwesenheiten = [abwesenheit_fabrik(datum=date(2026, 3, 2), halbtage=1)]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.genommen_halbtage == 1
        assert uebersicht.rest_halbtage == 2
        assert uebersicht.rest_tage == 1.0


class TestStichtag:
    def test_abwesenheit_genau_am_stichtag_ist_genommen(self, abwesenheit_fabrik):
        # Der Stichtag selbst gehört noch zum Genommenen — erst der Folgetag ist geplant.
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=10)
        abwesenheiten = [abwesenheit_fabrik(datum=STICHTAG)]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.genommen_halbtage == 2
        assert uebersicht.geplant_halbtage == 0

    def test_tag_nach_dem_stichtag_ist_geplant(self, abwesenheit_fabrik):
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=10)
        abwesenheiten = [abwesenheit_fabrik(datum=STICHTAG + timedelta(days=1))]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.genommen_halbtage == 0
        assert uebersicht.geplant_halbtage == 2

    def test_stichtag_grenzt_die_beiden_toepfe(self, abwesenheit_fabrik):
        # 30.06. → genommen, 01.07. (Stichtag) → genommen, 02.07. → geplant
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=6)
        abwesenheiten = [
            abwesenheit_fabrik(datum=date(2026, 6, 30)),
            abwesenheit_fabrik(datum=date(2026, 7, 1)),
            abwesenheit_fabrik(datum=date(2026, 7, 2)),
        ]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.genommen_halbtage == 4
        assert uebersicht.geplant_halbtage == 2


class TestNurUrlaubZaehlt:
    def test_krankheit_und_freizeitausgleich_verbrauchen_keinen_urlaub(self, abwesenheit_fabrik):
        # Drei Abwesenheiten am selben Tag — nur die Urlaubsart belastet das Konto.
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=10)
        abwesenheiten = [
            abwesenheit_fabrik(datum=date(2026, 3, 2), art=AbwesenheitsArt.KRANK),
            abwesenheit_fabrik(datum=date(2026, 3, 3), art=AbwesenheitsArt.FREIZEITAUSGLEICH),
            abwesenheit_fabrik(datum=date(2026, 3, 4), art=AbwesenheitsArt.URLAUB),
        ]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.genommen_halbtage == 2
        assert uebersicht.geplant_halbtage == 0
        assert uebersicht.rest_halbtage == 8

    def test_abwesenheiten_aus_einem_anderen_jahr_zaehlen_nicht(self, abwesenheit_fabrik):
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=10)
        abwesenheiten = [
            abwesenheit_fabrik(datum=date(2025, 12, 29)),
            abwesenheit_fabrik(datum=date(2027, 1, 4)),
            abwesenheit_fabrik(datum=date(2026, 5, 4)),
        ]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.genommen_halbtage == 2
        assert uebersicht.geplant_halbtage == 0
        assert uebersicht.rest_halbtage == 8


class TestHalbeTage:
    def test_vier_halbe_tage_sind_zwei_tage(self, abwesenheit_fabrik):
        # 4 × 1 Halbtag = 4 Halbtage = 2 Tage Verbrauch.
        # Rest = 10 − 4 = 6 Halbtage = 3,0 Tage
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=10)
        abwesenheiten = [
            abwesenheit_fabrik(datum=tag, halbtage=1) for tag in _reihe(date(2026, 3, 2), 4)
        ]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.genommen_halbtage == 4
        assert uebersicht.rest_halbtage == 6
        assert uebersicht.rest_tage == 3.0

    def test_halbe_tage_als_geplant(self, abwesenheit_fabrik):
        # Nach dem Stichtag zählen halbe Tage in den geplanten Topf.
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=4)
        abwesenheiten = [
            abwesenheit_fabrik(datum=tag, halbtage=1) for tag in _reihe(date(2026, 8, 3), 2)
        ]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.genommen_halbtage == 0
        assert uebersicht.geplant_halbtage == 2
        assert uebersicht.rest_halbtage == 2


class TestUeberziehung:
    def test_mehr_genommen_als_vorhanden(self, abwesenheit_fabrik):
        # Anspruch 4, genommen 6 → Rest = 4 − 6 = −2 Halbtage (−1,0 Tag)
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=4)
        abwesenheiten = [abwesenheit_fabrik(datum=tag) for tag in _reihe(date(2026, 3, 2), 3)]

        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.rest_halbtage == -2
        assert uebersicht.rest_tage == -1.0
        assert uebersicht.ist_ueberzogen is True

    def test_nicht_ueberzogen_bei_null_rest(self):
        uebersicht = UrlaubsUebersicht(
            jahr=JAHR,
            anspruch_halbtage=4,
            uebertrag_halbtage=0,
            genommen_halbtage=4,
            geplant_halbtage=0,
        )

        assert uebersicht.rest_halbtage == 0
        assert uebersicht.ist_ueberzogen is False


class TestUebertrag:
    def test_ohne_deckelung_zaehlt_der_volle_rest(self, abwesenheit_fabrik):
        # Anspruch 60 + Übertrag 5 − genommen 22 − geplant 10 = 33 Halbtage
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=60, uebertrag_halbtage=5)
        abwesenheiten = [
            *(abwesenheit_fabrik(datum=tag) for tag in _reihe(date(2026, 6, 1), 11)),
            *(abwesenheit_fabrik(datum=tag) for tag in _reihe(date(2026, 8, 3), 5)),
        ]
        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebertrag_ins_folgejahr(uebersicht) == 33

    def test_deckelung_kuerzt_den_uebertrag(self, abwesenheit_fabrik):
        # Höchstens 5 Tage Übertrag = 10 Halbtage, der Rest von 33 wird gekappt.
        uebersicht = UrlaubsUebersicht(
            jahr=JAHR,
            anspruch_halbtage=60,
            uebertrag_halbtage=5,
            genommen_halbtage=22,
            geplant_halbtage=10,
        )

        assert uebertrag_ins_folgejahr(uebersicht, maximal_halbtage=10) == 10

    def test_deckelung_erhoeht_den_uebertrag_nicht(self):
        # Ein Deckel ist eine Obergrenze, keine Auffüllung.
        uebersicht = UrlaubsUebersicht(jahr=JAHR, anspruch_halbtage=6)

        assert uebertrag_ins_folgejahr(uebersicht, maximal_halbtage=10) == 6

    def test_deckel_auf_null(self):
        uebersicht = UrlaubsUebersicht(jahr=JAHR, anspruch_halbtage=6)

        assert uebertrag_ins_folgejahr(uebersicht, maximal_halbtage=0) == 0

    def test_unterdeckung_wird_nicht_uebertragen(self, abwesenheit_fabrik):
        # Rest −2 Halbtage → Übertrag 0, ein Minus wandert nicht ins Folgejahr.
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=4)
        abwesenheiten = [abwesenheit_fabrik(datum=tag) for tag in _reihe(date(2026, 3, 2), 3)]
        uebersicht = berechne_uebersicht(konto, abwesenheiten, stichtag=STICHTAG)

        assert uebersicht.rest_halbtage == -2
        assert uebertrag_ins_folgejahr(uebersicht) == 0
        assert uebertrag_ins_folgejahr(uebersicht, maximal_halbtage=10) == 0

    def test_negativer_deckel_ist_ungueltig(self):
        uebersicht = UrlaubsUebersicht(jahr=JAHR, anspruch_halbtage=6)

        with pytest.raises(ValidierungsFehler):
            uebertrag_ins_folgejahr(uebersicht, maximal_halbtage=-1)


class TestZeitraum:
    def test_ueber_den_jahreswechsel_hinweg(self, abwesenheit_fabrik):
        # 30.12.2026 + 02.01.2027 liegen im Zeitraum, der 10.01.2027 nicht.
        # 2 + 2 = 4 Halbtage
        abwesenheiten = [
            abwesenheit_fabrik(datum=date(2026, 12, 30)),
            abwesenheit_fabrik(datum=date(2027, 1, 2)),
            abwesenheit_fabrik(datum=date(2027, 1, 10)),
        ]

        assert (
            urlaubstage_im_zeitraum(abwesenheiten, date(2026, 12, 29), date(2027, 1, 3)) == 4
        )

    def test_grenzen_gehoeren_dazu(self, abwesenheit_fabrik):
        # Der Zeitraum ist geschlossen: von und bis zählen mit.
        abwesenheiten = [
            abwesenheit_fabrik(datum=date(2026, 5, 4)),
            abwesenheit_fabrik(datum=date(2026, 5, 6)),
        ]

        assert urlaubstage_im_zeitraum(abwesenheiten, date(2026, 5, 4), date(2026, 5, 6)) == 4

    def test_halbe_tage_und_fremde_arten(self, abwesenheit_fabrik):
        # Zwei halbe Urlaubstage = 2 Halbtage; Krankheit im Zeitraum zählt nicht.
        abwesenheiten = [
            abwesenheit_fabrik(datum=date(2026, 5, 4), halbtage=1),
            abwesenheit_fabrik(datum=date(2026, 5, 5), halbtage=1),
            abwesenheit_fabrik(datum=date(2026, 5, 6), art=AbwesenheitsArt.KRANK),
            abwesenheit_fabrik(
                datum=date(2026, 5, 7), art=AbwesenheitsArt.FREIZEITAUSGLEICH
            ),
        ]

        assert urlaubstage_im_zeitraum(abwesenheiten, date(2026, 5, 1), date(2026, 5, 31)) == 2

    def test_einzelner_tag(self, abwesenheit_fabrik):
        abwesenheiten = [abwesenheit_fabrik(datum=date(2026, 5, 4))]

        assert urlaubstage_im_zeitraum(abwesenheiten, date(2026, 5, 4), date(2026, 5, 4)) == 2

    def test_von_nach_bis_ist_ungueltig(self, abwesenheit_fabrik):
        with pytest.raises(ValidierungsFehler):
            urlaubstage_im_zeitraum([], date(2026, 7, 2), date(2026, 7, 1))


class TestMonatsverteilung:
    def test_monate_mit_urlaub(self, abwesenheit_fabrik):
        # Januar 2, März 4 (zwei Tage), Dezember 2 Halbtage.
        # Nur Monate mit Urlaub tauchen auf — der Rest steht nicht mit 0 drin.
        abwesenheiten = [
            abwesenheit_fabrik(datum=date(2026, 1, 12)),
            abwesenheit_fabrik(datum=date(2026, 3, 2)),
            abwesenheit_fabrik(datum=date(2026, 3, 3)),
            abwesenheit_fabrik(datum=date(2026, 12, 24), halbtage=1),
            abwesenheit_fabrik(datum=date(2026, 12, 31), halbtage=1),
        ]

        assert monatsverteilung(abwesenheiten, JAHR) == {1: 2, 3: 4, 12: 2}

    def test_andere_jahre_und_arten_werden_ignoriert(self, abwesenheit_fabrik):
        abwesenheiten = [
            abwesenheit_fabrik(datum=date(2026, 4, 1)),
            abwesenheit_fabrik(datum=date(2025, 4, 1)),
            abwesenheit_fabrik(datum=date(2027, 4, 1)),
            abwesenheit_fabrik(datum=date(2026, 4, 2), art=AbwesenheitsArt.KRANK),
        ]

        assert monatsverteilung(abwesenheiten, JAHR) == {4: 2}


class TestLeereEingaben:
    def test_uebersicht_ohne_abwesenheiten(self):
        # Ohne Abwesenheiten ist der Rest der volle Anspruch samt Übertrag.
        konto = Urlaubskonto(jahr=JAHR, anspruch_halbtage=60, uebertrag_halbtage=5)

        uebersicht = berechne_uebersicht(konto, [], stichtag=STICHTAG)

        assert uebersicht.genommen_halbtage == 0
        assert uebersicht.geplant_halbtage == 0
        assert uebersicht.rest_halbtage == 65
        assert uebersicht.rest_tage == 32.5
        assert uebersicht.ist_ueberzogen is False

    def test_leeres_konto(self):
        uebersicht = berechne_uebersicht(Urlaubskonto(jahr=JAHR), [], stichtag=STICHTAG)

        assert uebersicht.rest_halbtage == 0
        assert uebersicht.rest_tage == 0.0

    def test_zeitraum_ohne_abwesenheiten(self):
        assert urlaubstage_im_zeitraum([], date(2026, 1, 1), date(2026, 12, 31)) == 0

    def test_monatsverteilung_ohne_abwesenheiten(self):
        assert monatsverteilung([], JAHR) == {}
