"""Tests für den Abwesenheitsstreifen im Reiter „Heute".

Ein Urlaubstag sieht in der Tabelle aus wie ein Tag, an dem nur noch nichts
eingetragen wurde: leere Zeilen, Ist 0:00. Dass an ihm **kein Soll** anfällt,
stand bisher nur als kleiner Hinweis neben den Knöpfen unten rechts — leicht zu
übersehen. Wer ihn übersieht, sucht den Fehler bei der Sollarbeitszeit.

Deshalb steht die Abwesenheit jetzt als Streifen zwischen Datumskopf und
Tabelle: an der Stelle, an der man beim Lesen des Tages ohnehin vorbeikommt.

Die Tests fassen nichts am echten Datenordner an.
"""

from __future__ import annotations

import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def kontext(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.services.datenbank import oeffne_datenbank
    from zeiterfassung.services.kontext import Kontext

    conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
    yield Kontext(conn, start)
    conn.close()


@pytest.fixture
def ansicht(kontext):
    from zeiterfassung.ui.tag_ansicht import TagAnsicht

    a = TagAnsicht(kontext)
    # Gezeigt, nicht nur gebaut: ``isVisible()`` ist bei einem Widget ohne
    # sichtbaren Vorfahren immer falsch, und der Test liefe ins Leere.
    a.show()
    yield a
    a.deleteLater()


def _abwesenheit(kontext, tag: date, art=None, halbtage: int = 2, notiz: str = ""):
    from zeiterfassung.db import repo_abwesenheiten
    from zeiterfassung.domain.modelle import Abwesenheit
    from zeiterfassung.konstanten import AbwesenheitsArt

    return repo_abwesenheiten.anlegen(
        kontext.conn,
        Abwesenheit(
            datum=tag,
            art=art or AbwesenheitsArt.URLAUB,
            halbtage=halbtage,
            notiz=notiz,
        ),
    )


class TestBeschreibung:
    """Die Texte des Streifens — reine Rechnung, ohne Fenster prüfbar."""

    def _beschreibe(self, abwesenheiten, soll_min):
        from zeiterfassung.ui.tag_ansicht import beschreibe_abwesenheiten

        return beschreibe_abwesenheiten(abwesenheiten, soll_min)

    def _urlaub(self, halbtage: int = 2, notiz: str = ""):
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt

        return Abwesenheit(
            datum=date(2026, 9, 11),
            art=AbwesenheitsArt.URLAUB,
            halbtage=halbtage,
            notiz=notiz,
        )

    def test_ohne_abwesenheit_gibt_es_keinen_text(self):
        assert self._beschreibe([], 480) is None

    def test_der_titel_nennt_die_art(self):
        titel, _ = self._beschreibe([self._urlaub()], 0)
        assert "Urlaub" in titel

    def test_der_titel_nennt_den_umfang(self):
        titel, _ = self._beschreibe([self._urlaub()], 0)
        assert "ganzer Tag" in titel

        titel, _ = self._beschreibe([self._urlaub(halbtage=1)], 240)
        assert "halber Tag" in titel

    def test_ohne_soll_wird_das_ausdruecklich_gesagt(self):
        """Das ist der Punkt: Der Tag zählt nicht als Arbeitszeit."""
        _, erklaerung = self._beschreibe([self._urlaub()], 0)
        assert "Soll" in erklaerung
        assert "keine" in erklaerung.lower()

    def test_mit_halbem_soll_steht_die_zahl_da(self):
        _, erklaerung = self._beschreibe([self._urlaub(halbtage=1)], 240)
        assert "4:00" in erklaerung

    def test_eine_notiz_wird_mitgenommen(self):
        _, erklaerung = self._beschreibe([self._urlaub(notiz="Sommerurlaub")], 0)
        assert "Sommerurlaub" in erklaerung

    def test_mehrere_abwesenheiten_stehen_nebeneinander(self):
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt

        beide = [
            self._urlaub(halbtage=1),
            Abwesenheit(
                datum=date(2026, 9, 11), art=AbwesenheitsArt.KRANK, halbtage=1
            ),
        ]
        titel, _ = self._beschreibe(beide, 0)

        assert "Urlaub" in titel
        assert "Krankheit" in titel


class TestStreifen:
    @pytest.fixture
    def heute(self, ansicht):
        return ansicht.aktueller_tag()

    def test_ohne_abwesenheit_ist_er_unsichtbar(self, ansicht, heute):
        ansicht.aktualisieren()
        assert not ansicht.streifen_abwesenheit.isVisible()

    def test_mit_urlaub_ist_er_sichtbar(self, kontext, ansicht, heute):
        _abwesenheit(kontext, heute)
        ansicht.aktualisieren()

        assert ansicht.streifen_abwesenheit.isVisible()
        assert "Urlaub" in ansicht.streifen_titel.text()

    def test_er_verschwindet_wieder(self, kontext, ansicht, heute):
        """Nach dem Löschen darf nichts stehenbleiben, was nicht mehr stimmt."""
        from zeiterfassung.db import repo_abwesenheiten

        eintrag = _abwesenheit(kontext, heute)
        ansicht.aktualisieren()
        assert ansicht.streifen_abwesenheit.isVisible()

        repo_abwesenheiten.loeschen(kontext.conn, eintrag.id)
        ansicht.aktualisieren()

        assert not ansicht.streifen_abwesenheit.isVisible()

    def test_er_steht_zwischen_kopfzeile_und_tabelle(self, ansicht):
        """Genau darum ging es: an der Stelle, an der man vorbeikommt."""
        layout = ansicht.layout()
        streifen = layout.indexOf(ansicht.streifen_abwesenheit)
        tabelle = layout.indexOf(ansicht.tabelle)

        assert streifen > 0, "der Streifen steht noch vor dem Datumskopf"
        assert streifen < tabelle, "der Streifen steht unterhalb der Tabelle"

    def test_der_streifen_traegt_die_farbe_der_art(self, kontext, ansicht, heute):
        """Die Farbe unterscheidet Urlaub von Krankheit auf einen Blick."""
        from zeiterfassung.konstanten import AbwesenheitsArt

        _abwesenheit(kontext, heute, art=AbwesenheitsArt.URLAUB)
        ansicht.aktualisieren()
        urlaub = ansicht.streifen_abwesenheit.styleSheet()

        assert urlaub, "der Streifen hat keine eigene Darstellung"
        assert "border-left" in urlaub, "ohne farbige Kante hebt er sich kaum ab"


class TestFarben:
    def test_jede_art_hat_eine_eigene_farbe(self):
        from zeiterfassung.konstanten import AbwesenheitsArt
        from zeiterfassung.ui.styling import farbe_fuer_abwesenheit

        farben = {art: farbe_fuer_abwesenheit(art) for art in AbwesenheitsArt}
        assert len(set(farben.values())) == len(farben), (
            f"zwei Arten teilen sich eine Farbe: {farben}"
        )

    def test_freizeitausgleich_verwechselt_sich_nicht_mit_dem_saldo(self):
        """Grün und Rot sind im Programm für Ist und Saldo belegt."""
        from zeiterfassung.konstanten import AbwesenheitsArt
        from zeiterfassung.ui.styling import (
            FARBE_NEGATIV,
            FARBE_POSITIV,
            farbe_fuer_abwesenheit,
        )

        for art in AbwesenheitsArt:
            assert farbe_fuer_abwesenheit(art) not in (FARBE_POSITIV, FARBE_NEGATIV)
