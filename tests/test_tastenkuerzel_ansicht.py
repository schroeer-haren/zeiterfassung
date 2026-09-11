"""Tests für den Reiter „Tastenkürzel".

Zwei gemeldete Punkte stehen hier:

1. Wer eine Kombination aufnimmt, die schon gilt, **löst sie aus** — das Fenster
   springt mitten in der Aufnahme nach vorn. Das Feld muss deshalb melden, wann
   es die Tasten braucht, damit das systemweite Kürzel so lange ruht.
2. Zwei Aktionen mit derselben Kombination fielen erst beim Speichern auf. Jetzt
   werden die betroffenen Felder beim Tippen rot.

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
    from zeiterfassung.ui.tastenkuerzel_ansicht import TastenkuerzelAnsicht

    a = TastenkuerzelAnsicht(kontext)
    a.show()
    yield a
    a.deleteLater()


class TestAufnahme:
    """Solange aufgenommen wird, ruht das systemweite Kürzel."""

    def test_der_fokus_meldet_die_aufnahme(self, ansicht):
        from PySide6.QtWidgets import QApplication

        gemeldet: list[bool] = []
        ansicht.kontext.bus.hotkey_ausgesetzt.connect(gemeldet.append)

        feld = next(iter(ansicht._felder.values()))
        feld.setFocus()
        QApplication.processEvents()

        assert gemeldet == [True], (
            "die Aufnahme wird nicht gemeldet — die gedrückte Kombination löst aus"
        )


class TestKonflikte:
    """Doppelt belegte Kürzel werden rot markiert."""

    def test_ein_widerspruch_ist_sofort_sichtbar(self, ansicht):
        from PySide6.QtGui import QKeySequence

        felder = list(ansicht._felder.values())
        felder[0].setKeySequence(QKeySequence("Ctrl+Alt+J"))
        felder[1].setKeySequence(QKeySequence("Ctrl+Alt+J"))

        assert felder[0].hat_konflikt is True
        assert felder[1].hat_konflikt is True, (
            "nur ein Feld markiert — es bliebe offen, mit welchem es sich stößt"
        )
        assert felder[2].hat_konflikt is False

    def test_die_markierung_verschwindet_wieder(self, ansicht):
        from PySide6.QtGui import QKeySequence

        felder = list(ansicht._felder.values())
        felder[0].setKeySequence(QKeySequence("Ctrl+Alt+J"))
        felder[1].setKeySequence(QKeySequence("Ctrl+Alt+J"))

        felder[1].setKeySequence(QKeySequence("Ctrl+Alt+K"))

        assert felder[0].hat_konflikt is False
        assert felder[1].hat_konflikt is False

    def test_leere_kuerzel_sind_kein_widerspruch(self, ansicht):
        """Mehrere Aktionen ohne Kürzel sind völlig in Ordnung."""
        from PySide6.QtGui import QKeySequence

        for feld in ansicht._felder.values():
            feld.setKeySequence(QKeySequence())

        assert not any(feld.hat_konflikt for feld in ansicht._felder.values())
