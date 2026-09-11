"""Tests für den Reiter „Woche".

Die sieben Tageskästen stehen untereinander, jeder mit Kopfzeile, Tabelle und
Tagesbilanz. Die Tabellen sollen die Breite ihres Kastens ausfüllen; die letzte
Spalte ist dafür auf Stretch gesetzt und nimmt den Rest der Breite ein.

Der Fallstrick, an dem das scheiterte: ``resizeColumnsToContents`` setzt **jede**
Spalte auf ihre Inhaltsbreite — auch die Stretch-Spalte. Nachgezogen wird sie erst
beim nächsten echten Größenwechsel des Kopfes. Da die Tabelle ihre Breite behält,
blieb die Lücke stehen, und die Tabelle endete nach etwa einem Drittel des Kastens.

Die Tests fassen nichts am echten Datenordner an.
"""

from __future__ import annotations

import os
from datetime import date, timedelta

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
    from PySide6.QtWidgets import QApplication

    from zeiterfassung.ui.woche_ansicht import WochenAnsicht

    w = WochenAnsicht(kontext)
    # Eine feste Breite, damit die Zahlen vergleichbar sind, und gezeigt, nicht
    # nur gebaut: Vor dem ersten Layout gibt es keine Spaltenbreiten zu messen.
    w.resize(1000, 700)
    w.show()
    QApplication.processEvents()
    yield w
    w.deleteLater()


def _fuelle_woche(kontext, *, eintraege_je_tag: int = 2) -> None:
    """Legt je Tag ein paar Einträge an — der Normalfall einer gefüllten Woche."""
    from zeiterfassung.db import repo_eintraege, repo_projekte
    from zeiterfassung.domain.modelle import Projekt, Zeiteintrag
    from zeiterfassung.ui.woche_ansicht import _montag_von

    projekt = repo_projekte.anlegen(
        kontext.conn, Projekt(name="Webseite Neubau", farbe="#3366CC")
    )
    montag = _montag_von(date.today())
    for tag in range(7):
        for nummer in range(eintraege_je_tag):
            repo_eintraege.anlegen(
                kontext.conn,
                Zeiteintrag(
                    datum=montag + timedelta(days=tag),
                    start_min=8 * 60 + nummer * 150,
                    ende_min=8 * 60 + nummer * 150 + 120,
                    projekt_id=projekt.id,
                    notiz=f"Besprechung Runde {nummer}",
                ),
            )


def _neu_aufbauen(ansicht) -> None:
    """Baut die Ansicht zweimal neu auf — so, wie es die Anwendung tut.

    Der zweite Durchlauf ist der Regelfall: Jede Änderung an Einträgen löst einen
    Neuaufbau aus. Genau dabei blieb die Stretch-Spalte zuvor stehen, weil die
    Tabelle bereits ihre endgültige Breite hatte und kein Größenwechsel mehr folgte.
    """
    from PySide6.QtWidgets import QApplication

    ansicht.aktualisieren()
    QApplication.processEvents()
    ansicht.aktualisieren()
    QApplication.processEvents()


class TestSpaltenbreite:
    def test_die_spalten_fuellen_den_kasten(self, kontext, ansicht):
        """Der gemeldete Fehler: rechts neben der letzten Spalte blieb der Kasten leer."""
        from zeiterfassung.ui.woche_ansicht import SPALTEN

        _fuelle_woche(kontext)
        _neu_aufbauen(ansicht)

        for block in ansicht.bloecke:
            tabelle = block.tabelle
            breiten = [tabelle.columnWidth(spalte) for spalte in range(len(SPALTEN))]
            luecke = tabelle.viewport().width() - sum(breiten)
            assert luecke <= 2, (
                f"{block.datum}: rechts bleiben {luecke} px leer, "
                f"die Tabelle endet bei {sum(breiten)} von "
                f"{tabelle.viewport().width()} px — Spalten: {breiten}"
            )

    def test_keine_spalte_wird_dabei_zu_schmal(self, kontext, ansicht):
        """Die Breite darf nicht dadurch entstehen, dass Inhalt abgeschnitten wird."""
        from zeiterfassung.ui.woche_ansicht import SPALTEN

        _fuelle_woche(kontext)
        _neu_aufbauen(ansicht)

        for block in ansicht.bloecke:
            tabelle = block.tabelle
            for spalte in range(len(SPALTEN) - 1):
                noetig = tabelle.sizeHintForColumn(spalte)
                assert tabelle.columnWidth(spalte) >= noetig, (
                    f"{block.datum}, Spalte „{SPALTEN[spalte]}“: "
                    f"{tabelle.columnWidth(spalte)} px breit, "
                    f"der Inhalt braucht {noetig} px"
                )

    def test_die_letzte_spalte_nimmt_den_rest(self, kontext, ansicht):
        """Sie ist die Stretch-Spalte — das ist die Grundlage der beiden Tests oben."""
        from PySide6.QtWidgets import QHeaderView

        from zeiterfassung.ui.woche_ansicht import SPALTEN

        _fuelle_woche(kontext)
        _neu_aufbauen(ansicht)

        letzte = len(SPALTEN) - 1
        for block in ansicht.bloecke:
            kopf = block.tabelle.horizontalHeader()
            assert kopf.sectionResizeMode(letzte) == QHeaderView.ResizeMode.Stretch


class TestDoppelklick:
    """Ein Doppelklick darf den Eintragsdialog nur **einmal** öffnen.

    ``doubleClicked`` und ``itemActivated`` melden auf macOS beide denselben
    Doppelklick, nacheinander. Wären beide angeschlossen, öffnete der erste Aufruf
    den Dialog und der zweite liefe danach — auf der Tabelle, die der Dialog beim
    Speichern neu aufgebaut hat.
    """

    @pytest.fixture
    def geoeffnete_dialoge(self, monkeypatch):
        """Zählt die geöffneten Dialoge, statt sie wirklich zu zeigen."""
        from zeiterfassung.ui import woche_ansicht as modul

        geoeffnet: list[date] = []

        class ZaehlDialog:
            def __init__(self, kontext, *, datum=None, eintrag=None, vorschlag=None,
                         fokus=None, parent=None):
                geoeffnet.append(datum)
                self.fokus = fokus

            def exec(self) -> int:
                return 0

        monkeypatch.setattr(modul, "EintragDialog", ZaehlDialog)
        return geoeffnet

    def _doppelklicke(self, tabelle) -> None:
        """Ein echter Doppelklick: zweimal drücken, dazwischen loslassen.

        ``QTest.mouseDClick`` allein schickt nur das Doppelklick-Ereignis; die
        Ansicht braucht die Druckfolge davor, sonst entsteht kein Doppelklick.
        """
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication

        mitte = tabelle.visualItemRect(tabelle.item(0, 0)).center()
        QTest.mousePress(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)
        QTest.mouseRelease(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)
        QTest.mousePress(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)
        QTest.mouseDClick(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)
        QApplication.processEvents()

    def test_er_oeffnet_den_dialog_nur_einmal(self, kontext, ansicht, geoeffnete_dialoge):
        from PySide6.QtWidgets import QApplication

        _fuelle_woche(kontext)
        ansicht.aktualisieren()
        QApplication.processEvents()

        block = ansicht.bloecke[0]
        self._doppelklicke(block.tabelle)

        assert len(geoeffnete_dialoge) == 1, (
            f"der Dialog ging {len(geoeffnete_dialoge)}-mal auf: {geoeffnete_dialoge}"
        )
        assert geoeffnete_dialoge[0] == block.datum, (
            "der Dialog gehört zum angeklickten Tag"
        )


class TestFokusAusDerSpalte:
    """Auch hier bestimmt die angeklickte Spalte, wo der Fokus landet."""

    @pytest.fixture
    def geoeffnete_dialoge(self, monkeypatch):
        from zeiterfassung.ui import woche_ansicht as modul

        geoeffnet: list = []

        class ZaehlDialog:
            def __init__(self, kontext, *, datum=None, eintrag=None, vorschlag=None,
                         fokus=None, parent=None):
                self.fokus = fokus
                geoeffnet.append(self)

            def exec(self) -> int:
                return 0

        monkeypatch.setattr(modul, "EintragDialog", ZaehlDialog)
        return geoeffnet

    def test_eine_notizspalte_fokussiert_das_notizfeld(
        self, kontext, ansicht, geoeffnete_dialoge
    ):
        from PySide6.QtWidgets import QApplication

        _fuelle_woche(kontext)
        ansicht.aktualisieren()
        QApplication.processEvents()

        block = ansicht.bloecke[0]
        spalte = 4  # Notiz
        ansicht._doppelklick(block, block.tabelle.item(0, spalte))

        assert geoeffnete_dialoge[-1].fokus == "feld_notiz"

    def test_ohne_element_bleibt_es_beim_bisherigen(self, kontext, ansicht, geoeffnete_dialoge):
        """Der Weg über den Kalenderknopf hat keine Spalte."""
        from PySide6.QtWidgets import QApplication

        _fuelle_woche(kontext)
        ansicht.aktualisieren()
        QApplication.processEvents()

        ansicht._doppelklick(ansicht.bloecke[0])

        assert geoeffnete_dialoge[-1].fokus is None
