"""Tests für die Datenklassen, besonders für die Überlappungsprüfung.

Angrenzende Blöcke (8–11 und 11–12) sind der Normalfall und dürfen **nicht** als
Überlappung gelten — sonst wäre jede lückenlose Tagesplanung eine Warnung.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from zeiterfassung.domain.modelle import Arbeitszeit, Projekt
from zeiterfassung.konstanten import AbwesenheitsArt


class TestZeiteintrag:
    def test_dauer(self, eintrag_fabrik):
        assert eintrag_fabrik(von=480, bis=660).dauer_min == 180

    def test_folgetag_bei_block_ueber_mitternacht(self, eintrag_fabrik):
        eintrag = eintrag_fabrik(von=1320, bis=120)
        assert eintrag.folgetag is True
        assert eintrag.dauer_min == 240

    def test_effektives_ende_bei_normalem_block(self, eintrag_fabrik):
        assert eintrag_fabrik(von=480, bis=660).effektives_ende == 660

    def test_effektives_ende_ueber_mitternacht(self, eintrag_fabrik):
        # 02:00 am Folgetag ist 1560 Minuten nach Mitternacht des Starttages.
        assert eintrag_fabrik(von=1320, bis=120).effektives_ende == 1560


class TestUeberlappung:
    def test_angrenzende_bloecke_ueberlappen_nicht(self, eintrag_fabrik):
        vormittag = eintrag_fabrik(von=480, bis=660)  # 8–11
        mittag = eintrag_fabrik(von=660, bis=720)  # 11–12
        assert vormittag.ueberlappt(mittag) is False
        assert mittag.ueberlappt(vormittag) is False

    def test_echte_ueberlappung_wird_erkannt(self, eintrag_fabrik):
        erster = eintrag_fabrik(von=480, bis=660)  # 8–11
        zweiter = eintrag_fabrik(von=600, bis=720)  # 10–12
        assert erster.ueberlappt(zweiter) is True
        assert zweiter.ueberlappt(erster) is True

    def test_umfasster_block_ueberlappt(self, eintrag_fabrik):
        lang = eintrag_fabrik(von=480, bis=720)  # 8–12
        kurz = eintrag_fabrik(von=540, bis=600)  # 9–10
        assert lang.ueberlappt(kurz) is True

    def test_gleicher_zeitraum_ueberlappt(self, eintrag_fabrik):
        assert eintrag_fabrik(von=480, bis=660).ueberlappt(eintrag_fabrik(von=480, bis=660))

    def test_verschiedene_tage_ueberlappen_nicht(self, eintrag_fabrik):
        montag = date(2026, 9, 7)
        erster = eintrag_fabrik(datum=montag, von=480, bis=660)
        zweiter = eintrag_fabrik(datum=montag + timedelta(days=1), von=480, bis=660)
        assert erster.ueberlappt(zweiter) is False

    def test_block_ueber_mitternacht_ueberlappt_folgeeintrag(self, eintrag_fabrik):
        # 22:00–02:00 und ein Block, der am selben Tag um 01:00 beginnt, gibt es
        # nicht — der Folgetag hat ein eigenes Datum. Geprüft wird hier, dass ein
        # langer Abendblock mit einem späten Abendblock kollidiert.
        nacht = eintrag_fabrik(von=1320, bis=120)  # 22–02
        spaet = eintrag_fabrik(von=1380, bis=1439)  # 23–23:59
        assert nacht.ueberlappt(spaet) is True


class TestProjekt:
    def test_passt_zu_findet_im_namen(self, projekt_fabrik):
        assert projekt_fabrik(name="Webseite").passt_zu("web") is True

    def test_passt_zu_ist_unabhaengig_von_grossschreibung(self, projekt_fabrik):
        # "Webseite" und "WEBSITE" sind verschiedene Wörter — die Großschreibung
        # darf trotzdem keinen Unterschied machen.
        assert projekt_fabrik(name="Webseite").passt_zu("WEBSEITE") is True
        assert projekt_fabrik(name="Meeting").passt_zu("meeting") is True

    def test_passt_zu_findet_in_der_beschreibung(self, projekt_fabrik):
        projekt = projekt_fabrik(name="Sonstiges", beschreibung="Fortbildung Python")
        assert projekt.passt_zu("python") is True

    def test_leerer_suchbegriff_passt_immer(self, projekt_fabrik):
        assert projekt_fabrik(name="Webseite").passt_zu("   ") is True

    def test_nicht_gefundener_begriff(self, projekt_fabrik):
        assert projekt_fabrik(name="Webseite").passt_zu("Meeting") is False


class TestArbeitszeit:
    def test_summe_der_wochentage(self):
        arbeitszeit = Arbeitszeit(wochentag_soll=(480, 480, 480, 480, 480, 0, 0))
        assert arbeitszeit.summe_wochentag_soll == 2400

    def test_standard_ist_die_40_stunden_woche(self):
        assert Arbeitszeit().wochenarbeitszeit_min == 2400
        assert Arbeitszeit().summe_wochentag_soll == 2400
        assert Arbeitszeit().weicht_von_wochenarbeitszeit_ab is False

    def test_abweichung_wird_erkannt(self):
        arbeitszeit = Arbeitszeit(wochenarbeitszeit_min=2400, wochentag_soll=(480, 480, 480, 480, 360, 0, 0))
        assert arbeitszeit.weicht_von_wochenarbeitszeit_ab is True

    def test_soll_fuer_einzelnen_wochentag(self):
        arbeitszeit = Arbeitszeit(wochentag_soll=(480, 480, 480, 480, 360, 0, 0))
        assert arbeitszeit.soll_fuer_wochentag(1) == 480  # Montag
        assert arbeitszeit.soll_fuer_wochentag(5) == 360  # Freitag
        assert arbeitszeit.soll_fuer_wochentag(6) == 0  # Samstag

    def test_ungueltiger_wochentag_wirft(self):
        with pytest.raises(ValueError):
            Arbeitszeit().soll_fuer_wochentag(0)
        with pytest.raises(ValueError):
            Arbeitszeit().soll_fuer_wochentag(8)

    def test_neue_wochenarbeitszeit_verteilt_sich_auf_fuenf_tage(self):
        arbeitszeit = Arbeitszeit().mit_wochenarbeitszeit(2000)
        assert arbeitszeit.wochenarbeitszeit_min == 2000
        assert arbeitszeit.summe_wochentag_soll == 2000
        assert arbeitszeit.wochentag_soll[:5] == (400, 400, 400, 400, 400)

    def test_verteilung_erhaelt_eine_vier_tage_woche(self):
        # Wer an vier Tagen arbeitet, bekommt die neue Zeit auf vier Tage —
        # der freie Tag bleibt frei.
        arbeitszeit = Arbeitszeit(wochentag_soll=(600, 600, 600, 600, 0, 0, 0))
        neu = arbeitszeit.mit_wochenarbeitszeit(2000)
        assert neu.wochentag_soll[4:] == (0, 0, 0)
        assert neu.summe_wochentag_soll == 2000

    def test_ungerade_verteilung_geht_ohne_rest_auf(self):
        arbeitszeit = Arbeitszeit().mit_wochenarbeitszeit(2001)
        assert arbeitszeit.summe_wochentag_soll == 2001

    def test_verteilung_ohne_arbeitstage_faellt_auf_fuenf_zurueck(self):
        arbeitszeit = Arbeitszeit(wochentag_soll=(0, 0, 0, 0, 0, 0, 0))
        neu = arbeitszeit.mit_wochenarbeitszeit(2400)
        assert neu.summe_wochentag_soll == 2400


class TestAbwesenheit:
    def test_ganzer_tag(self, abwesenheit_fabrik):
        assert abwesenheit_fabrik(halbtage=2).ist_ganzer_tag is True
        assert abwesenheit_fabrik(halbtage=2).anteil == 1.0

    def test_halber_tag(self, abwesenheit_fabrik):
        assert abwesenheit_fabrik(halbtage=1).ist_ganzer_tag is False
        assert abwesenheit_fabrik(halbtage=1).anteil == 0.5

    def test_arten_bezeichnung(self):
        assert AbwesenheitsArt.URLAUB.bezeichnung == "Urlaub"
        assert AbwesenheitsArt.KRANK.bezeichnung == "Krankheit"
        assert AbwesenheitsArt.FREIZEITAUSGLEICH.bezeichnung == "Freizeitausgleich"


class TestProjektSumme:
    def test_stunden_dezimal(self, projekt_fabrik):
        from zeiterfassung.domain.modelle import ProjektSumme

        assert ProjektSumme(projekt=projekt_fabrik(), minuten=510).stunden_dezimal == 8.5


class TestTagesWert:
    def test_saldo(self):
        from zeiterfassung.domain.modelle import TagesWert

        assert TagesWert(datum=date(2026, 9, 7), ist_min=480, soll_min=480).saldo_min == 0
        assert TagesWert(datum=date(2026, 9, 7), ist_min=600, soll_min=480).saldo_min == 120
        assert TagesWert(datum=date(2026, 9, 7), ist_min=0, soll_min=480).saldo_min == -480
