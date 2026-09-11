"""Tests: Die Tabulatortaste erreicht jedes Bedienelement.

**Warum es diese Tests gibt.** Gemeldet war: „Beim neuen Eintrag hinzufügen, wenn
ich durchtabbe, komme ich nicht zum combo box fürs projekt." Die Ursache liegt
nicht im Dialog, sondern in Qt. Die Fokusreihenfolge überspringt jedes
Bedienelement, dessen Fokusrichtlinie zu knapp gesetzt ist. Wie knapp, das hängt
am System:

    uint focus_flag = qt_tab_all_widgets() ? Qt::TabFocus : Qt::StrongFocus;

So steht es in ``QApplicationPrivate::focusNextPrevChild_helper``
(``qtbase/src/widgets/kernel/qapplication.cpp``). Verlangt wird also entweder nur
das Tabulator-Bit — das ist der Fall, wenn ``QStyleHints.tabFocusBehavior()``
„alle Bedienelemente" meldet — oder die **StrongFocus**-Maske, und das ist jeder
andere Wert. Ein ``QComboBox`` trägt von Haus aus nur ``TabFocus`` (gemessen: 1)
und fällt damit durch, sobald das System „Textfelder und Listen" meldet (auf dem
Entwicklungsrechner: 3). Erreichbar sind dann nur noch Richtlinien mit dem
StrongFocus-Bit (gemessen: 11 und 15).

**Warum das offscreen gemessen werden kann.** Die Offscreen-Plattform meldet von
sich aus „alle Bedienelemente" (255) — deshalb ist der Fehler in der
Testumgebung nicht zu sehen, und ein Test ohne die Zeile unten wäre grün, ohne
etwas zu prüfen. Der Test stellt den strengen Wert darum selbst ein
(``strenges_tabverhalten``). Die Offscreen-Plattform nimmt ihn an: Die
Reihenfolge richtet sich danach, nachgemessen mit und ohne Korrektur — ohne sie
fehlt ``feld_projekt`` in der Reihe.

**Was geprüft wird.** Nicht die Richtlinie an sich, sondern die Wirkung: Wer
durchtabbt, kommt an. Dazu kommt eine Prüfung aller Fenster auf die Richtlinie —
für die Fenster, in denen eine Tabelle den Tabulator für die Zellnavigation
verbraucht und ein Durchtabben deshalb nicht bis ans Ende kommt.

Der echte Datenordner bleibt unberührt: Die Datenbank liegt in ``tmp_path``.
"""

from __future__ import annotations

import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

MONTAG = date(2026, 9, 7)


@pytest.fixture
def kontext(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.services.datenbank import oeffne_datenbank
    from zeiterfassung.services.kontext import Kontext

    conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
    yield Kontext(conn, start)
    conn.close()


@pytest.fixture(autouse=True)
def sicherungen_im_wegwerfordner(tmp_path, monkeypatch):
    """Lenkt die Sicherungen um.

    Der Sicherungsdialog und der Zurücksetzen-Dialog zeigen die vorhandenen
    Stände an; ohne diese Zeile wären das die echten. Die Sicherung des
    Hauptfensters läuft über einen Zeitgeber — auch sie schriebe sonst in den
    echten Datenordner.
    """
    from zeiterfassung.services import backup

    monkeypatch.setattr(backup, "backup_verzeichnis", lambda: tmp_path / "sicherungen")


@pytest.fixture
def strenges_tabverhalten():
    """Meldet „nur Textfelder und Listen" — der Fall, in dem der Fehler auftrat.

    Muss gestellt werden: Die Offscreen-Plattform meldet „alle", und dann ist
    jedes Bedienelement erreichbar, gleich welche Richtlinie es trägt. Der
    vorherige Wert kommt danach zurück, damit die Einstellung nicht in andere
    Testdateien leckt.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    hinweise = QApplication.styleHints()
    vorher = hinweise.tabFocusBehavior()
    hinweise.setTabFocusBehavior(Qt.TabFocusBehavior.TabFocusTextControls)
    yield
    hinweise.setTabFocusBehavior(vorher)


def _name(fenster, widget) -> str:
    """Der Attributname des Bedienelements — sonst der Klassenname."""
    for name, wert in vars(fenster).items():
        if wert is widget:
            return name
    return type(widget).__name__


def _tabbe_durch(fenster, start, schritte: int = 8) -> list[str]:
    """Drückt Tab und zählt auf, wer den Fokus bekommt. Der Start zählt nicht mit.

    ``QTest.keyClick`` scheidet aus: Es verlangt ein aktives Fenster und bricht
    sonst mit einer Zusicherung ab. Ein selbst gebautes Tastenereignis kommt auch
    ohne aus — und nur so lässt sich das hier ohne Fenster auf dem Bildschirm
    prüfen.
    """
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication

    namen: list[str] = []
    start.setFocus()
    QApplication.processEvents()

    aktuell = start
    for _ in range(schritte):
        QApplication.sendEvent(
            aktuell,
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_Tab,
                Qt.KeyboardModifier.NoModifier,
                "\t",
            ),
        )
        QApplication.processEvents()
        aktuell = QApplication.focusWidget() or fenster.focusWidget()
        if aktuell is None:
            break
        namen.append(_name(fenster, aktuell))
    return namen


def _schwache_richtlinien(fenster) -> list[str]:
    """Bedienelemente, die die Tabulatortaste nicht erreichen würde.

    Beschriftungen bleiben außen vor: Sie tragen ``NoFocus`` und sollen auch
    nicht in der Reihe stehen. Alles andere braucht das StrongFocus-Bit.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QWidget

    schwach = []
    for element in fenster.findChildren(QWidget):
        richtlinie = element.focusPolicy()
        if richtlinie == Qt.FocusPolicy.NoFocus:
            continue
        if (richtlinie & Qt.FocusPolicy.StrongFocus) != Qt.FocusPolicy.StrongFocus:
            schwach.append(f"{_name(fenster, element)} ({int(richtlinie)})")
    return schwach


class TestEintragsdialog:
    """Der gemeldete Fall."""

    @pytest.fixture
    def dialog(self, kontext):
        from zeiterfassung.db import repo_projekte
        from zeiterfassung.domain.modelle import Projekt
        from zeiterfassung.ui.dialog_eintrag import EintragDialog

        repo_projekte.anlegen(kontext.conn, Projekt(name="Webseite"))

        gebaut = EintragDialog(kontext, datum=MONTAG)
        gebaut.show()
        yield gebaut
        gebaut.close()

    def test_projektauswahl_wird_beim_durchtabben_erreicht(
        self, dialog, strenges_tabverhalten
    ):
        """Von „Von" aus muss das Kombinationsfeld vor der Notiz kommen."""
        erreicht = _tabbe_durch(dialog, dialog.feld_von)

        assert "feld_projekt" in erreicht, (
            "Das Projekt-Kombinationsfeld wurde übersprungen: " + " -> ".join(erreicht)
        )
        assert erreicht.index("feld_projekt") < erreicht.index("feld_notiz")


class TestAbwesenheitsdialog:
    """Dieselbe Ursache, zwei Kombinationsfelder — die Art und der Umfang."""

    @pytest.fixture
    def dialog(self, kontext):
        from zeiterfassung.ui.dialog_abwesenheit import AbwesenheitDialog

        gebaut = AbwesenheitDialog(kontext, datum=MONTAG)
        gebaut.show()
        yield gebaut
        gebaut.close()

    def test_art_und_umfang_werden_beim_durchtabben_erreicht(
        self, dialog, strenges_tabverhalten
    ):
        # Vom Datumsfeld aus: Es behält den Fokus über zwei Drücke — ein
        # Qt-Internum der Drehfelder (``qt_spinbox_lineedit``), das mit der
        # Fokusrichtlinie nichts zu tun hat. Die Schrittzahl deckt es ab.
        erreicht = _tabbe_durch(dialog, dialog.feld_datum, schritte=10)

        assert "auswahl_art" in erreicht, " -> ".join(erreicht)
        assert "auswahl_umfang" in erreicht, " -> ".join(erreicht)


def _eintrag(kontext):
    from zeiterfassung.ui.dialog_eintrag import EintragDialog

    return EintragDialog(kontext, datum=MONTAG)


def _abwesenheit(kontext):
    from zeiterfassung.ui.dialog_abwesenheit import AbwesenheitDialog

    return AbwesenheitDialog(kontext, datum=MONTAG)


def _projekt(kontext):
    from zeiterfassung.ui.dialog_projekt import ProjektDialog

    return ProjektDialog(kontext)


def _urlaubszeitraum(kontext):
    from zeiterfassung.ui.dialog_urlaubszeitraum import UrlaubszeitraumDialog

    return UrlaubszeitraumDialog(kontext)


def _urlaubsanspruch(kontext):
    from zeiterfassung.domain.modelle import Urlaubskonto
    from zeiterfassung.ui.dialog_urlaubsanspruch import UrlaubsanspruchDialog

    return UrlaubsanspruchDialog(
        kontext, konto=Urlaubskonto(jahr=MONTAG.year, anspruch_halbtage=60)
    )


def _sicherung(kontext):
    from zeiterfassung.ui.dialog_sicherung import SicherungDialog

    return SicherungDialog(kontext)


def _zuruecksetzen(kontext):
    from zeiterfassung.ui.dialog_zuruecksetzen import ZuruecksetzenDialog

    return ZuruecksetzenDialog(kontext)


def _einstellungen(kontext):
    from zeiterfassung.ui.einstellungen_ansicht import EinstellungenAnsicht

    return EinstellungenAnsicht(kontext)


def _einrichtung(kontext):
    from zeiterfassung.ui.einrichtung import EinrichtungsDialog

    return EinrichtungsDialog(kontext)


def _projekt_ansicht(kontext):
    from zeiterfassung.ui.projekt_ansicht import ProjektAnsicht

    return ProjektAnsicht(kontext)


def _urlaub_ansicht(kontext):
    from zeiterfassung.ui.urlaub_ansicht import UrlaubAnsicht

    return UrlaubAnsicht(kontext)


def _woche_ansicht(kontext):
    from zeiterfassung.ui.woche_ansicht import WochenAnsicht

    return WochenAnsicht(kontext)


def _statistik_ansicht(kontext):
    from zeiterfassung.ui.statistik_ansicht import StatistikAnsicht

    return StatistikAnsicht(kontext)


def _tastenkuerzel_ansicht(kontext):
    from zeiterfassung.ui.tastenkuerzel_ansicht import TastenkuerzelAnsicht

    return TastenkuerzelAnsicht(kontext)


def _hauptfenster(kontext):
    from zeiterfassung.ui.hauptfenster import Hauptfenster

    return Hauptfenster(kontext)


#: Alle Fenster mit Formularfeldern. Die Tagesansicht steht nicht als eigener
#: Eintrag darin: Sie hat keine solchen Felder, und der Reiter „Heute" steckt
#: ohnehin im Hauptfenster mit drin.
FENSTER = [
    ("Eintragsdialog", _eintrag),
    ("Abwesenheitsdialog", _abwesenheit),
    ("Projektdialog", _projekt),
    ("Urlaubszeitraumdialog", _urlaubszeitraum),
    ("Urlaubsanspruchdialog", _urlaubsanspruch),
    ("Sicherungsdialog", _sicherung),
    ("Zurücksetzen-Dialog", _zuruecksetzen),
    ("Einstellungen", _einstellungen),
    ("Einrichtungsdialog", _einrichtung),
    ("Projektliste", _projekt_ansicht),
    ("Urlaubsansicht", _urlaub_ansicht),
    ("Wochenansicht", _woche_ansicht),
    ("Statistik", _statistik_ansicht),
    ("Tastenkürzel", _tastenkuerzel_ansicht),
    ("Hauptfenster", _hauptfenster),
]


class TestFokusrichtlinien:
    """Jedes Fenster einzeln — hier zählt die Richtlinie, nicht der Durchlauf."""

    @pytest.mark.parametrize("name, bau", FENSTER, ids=[name for name, _ in FENSTER])
    def test_alle_bedienelemente_tragen_strong_focus(self, kontext, name, bau):
        fenster = bau(kontext)
        try:
            schwach = _schwache_richtlinien(fenster)
        finally:
            fenster.close()
            fenster.deleteLater()

        assert schwach == [], (
            f"{name}: nicht erreichbar mit der Tabulatortaste: {schwach}"
        )
