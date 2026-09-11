"""Tests für die Projektliste.

Der eine Fehler, um den es hier geht, ist derselbe wie in der Tagesansicht und
wurde dort gemessen: **Ein Doppelklick meldet auf macOS zwei Signale.** Qt sendet
``doubleClicked`` und danach — wenn kein Editor startet und der Stil keine
Einzelklick-Aktivierung will — zusätzlich ``activated``. Hingen beide am selben
Bearbeiten-Schalter, öffnete ein Doppelklick den Dialog zweimal: Der zweite Aufruf
läuft erst nach dem Schließen des ersten, also auf einer inzwischen neu
aufgebauten Liste.

Die Tests fassen nichts am echten Datenordner an.
"""

from __future__ import annotations

import os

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

    from zeiterfassung.ui.projekt_ansicht import ProjektAnsicht

    a = ProjektAnsicht(kontext)
    a.resize(800, 400)
    a.show()
    QApplication.processEvents()
    yield a
    a.deleteLater()


def _projekte(kontext, namen=("Webseite", "Meeting", "Wartung")):
    from zeiterfassung.db import repo_projekte
    from zeiterfassung.domain.modelle import Projekt

    return [
        repo_projekte.anlegen(kontext.conn, Projekt(name=name)) for name in namen
    ]


def _doppelklick(tabelle, zeile: int) -> None:
    """Stellt einen echten Doppelklick auf dieser Zeile nach.

    ``QTest.mouseDClick`` allein genügt nicht: Es schickt nur das
    Doppelklick-Ereignis, und Qt verwirft das, wenn nicht vorher auf dieselbe
    Stelle gedrückt wurde. Bei einem echten Doppelklick kommt der zweite Druck
    als Doppelklick-Ereignis an, ohne dass die Taste vorher losgelassen wird.

    Die Zeile muss dafür **sichtbar** sein. Ist sie es nicht, gibt ``visualRect``
    ein leeres Rechteck zurück, der Klick landete bei (0, 0) — also auf der ersten
    Zeile — und der Test prüfte etwas anderes als er behauptet. Deshalb wird hier
    abgebrochen statt still danebengegriffen.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    rechteck = tabelle.visualRect(tabelle.model().index(zeile, 0))
    assert not rechteck.isEmpty(), (
        f"Zeile {zeile} ist nicht sichtbar — der Klick träfe die falsche Zeile. "
        f"Die Tabelle hat {tabelle.viewport().height()} px Höhe."
    )
    mitte = rechteck.center()
    QTest.mousePress(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)
    QTest.mouseRelease(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)
    QTest.mousePress(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)
    QTest.mouseDClick(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)


@pytest.fixture
def dialoge(monkeypatch):
    """Ersetzt den Projektdialog durch einen, der nur mitschreibt.

    Der echte Dialog läuft mit ``exec()`` in einer eigenen Ereignisschleife; ein
    Test bliebe dort stehen, bis jemand klickt. Gezählt wird ohnehin etwas
    anderes: wie oft ein Doppelklick ihn öffnet.
    """
    from zeiterfassung.ui import projekt_ansicht

    geoeffnet: list = []

    class Stellvertreter:
        def __init__(self, kontext, projekt=None, **werte):
            self.projekt = projekt
            geoeffnet.append(projekt)

        def exec(self):
            return 0

    monkeypatch.setattr(projekt_ansicht, "ProjektDialog", Stellvertreter)
    return geoeffnet


class TestDoppelklick:
    def test_ein_doppelklick_oeffnet_genau_einen_dialog(
        self, kontext, ansicht, dialoge
    ):
        """Zwei Dialoge hintereinander sind der gemeldete Fehler in anderer Form."""
        _projekte(kontext)
        ansicht.aktualisieren()

        _doppelklick(ansicht.tabelle, 1)

        assert len(dialoge) == 1, (
            f"ein Doppelklick öffnete {len(dialoge)} Dialoge: "
            f"{[p.name if p else None for p in dialoge]}"
        )

    def test_der_dialog_gehoert_zur_angeklickten_zeile(self, kontext, ansicht, dialoge):
        """Nicht gegen die Anlegereihenfolge prüfen — die Liste ist alphabetisch."""
        from PySide6.QtCore import Qt

        _projekte(kontext)
        ansicht.aktualisieren()

        zeile = 2
        erwartet = ansicht.tabelle.item(zeile, 1).data(Qt.ItemDataRole.UserRole)

        _doppelklick(ansicht.tabelle, zeile)

        assert len(dialoge) == 1
        assert dialoge[0] is not None
        assert dialoge[0].id == erwartet

    def test_ein_einfacher_klick_oeffnet_nichts(self, kontext, ansicht, dialoge):
        """Die Gegenprobe: Der Dialog gehört dem Doppelklick, nicht dem Klick."""
        _projekte(kontext)
        ansicht.aktualisieren()

        ansicht.tabelle.setCurrentCell(1, 1)

        assert dialoge == []
