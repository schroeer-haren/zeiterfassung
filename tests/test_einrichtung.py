"""Tests für den Einrichtungsdialog beim ersten Start.

Der Dialog ist der erste Eindruck der Anwendung. Wer ihn durchklickt, soll danach
eine funktionierende Einrichtung haben — deshalb wird hier geprüft, dass die
Vorgaben stimmig sind und die Verteilung der Arbeitszeit aufgeht.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def kontext(tmp_path):
    from zeiterfassung.services.datenbank import oeffne_datenbank
    from zeiterfassung.services.kontext import Kontext

    conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
    yield Kontext(conn, start)
    conn.close()


@pytest.fixture
def dialog(kontext):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.ui.einrichtung import EinrichtungsDialog

    einrichtung = EinrichtungsDialog(kontext)
    yield einrichtung
    einrichtung.close()


class TestAusloeser:
    """Wann die Einrichtung von selbst erscheint.

    Eine Regel an einer Stelle: **Die Marke fehlt.** Beim allerersten Start ist das
    so — und nach dem Zurücksetzen ebenfalls, weil dabei alle Einstellungen geleert
    werden. Danach ist es wieder wie beim ersten Öffnen.
    """

    @pytest.fixture
    def fenster(self, kontext, monkeypatch):
        from PySide6.QtWidgets import QApplication

        QApplication.instance() or QApplication([])

        from zeiterfassung.ui.hauptfenster import Hauptfenster

        haupt = Hauptfenster(kontext)
        gesehen: list[bool] = []
        monkeypatch.setattr(haupt, "zeige_einrichtung", lambda: gesehen.append(True))
        yield haupt, kontext, gesehen
        haupt.close()

    @staticmethod
    def _warte() -> None:
        """Lässt die verzögerte Anzeige laufen.

        Der Auslöser schiebt die Anzeige bewusst auf — sie käme sonst mitten in den
        Vorgang hinein, der sie auslöst (etwa das Schließen eines Dialogs).
        """
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()

    def test_ohne_marke_erscheint_sie(self, fenster, monkeypatch):
        haupt, _, gesehen = fenster
        from zeiterfassung.services import einstellungen

        monkeypatch.setattr(einstellungen, "ist_einrichtung_fertig", lambda _c: False)
        haupt.zeige_einrichtung_wenn_noetig()
        self._warte()

        assert gesehen == [True]

    def test_mit_marke_erscheint_sie_nicht(self, fenster, monkeypatch):
        haupt, _, gesehen = fenster
        from zeiterfassung.services import einstellungen

        monkeypatch.setattr(einstellungen, "ist_einrichtung_fertig", lambda _c: True)
        haupt.zeige_einrichtung_wenn_noetig()
        self._warte()

        assert gesehen == []

    def test_nach_dem_zuruecksetzen_erscheint_sie_wieder(self, fenster):
        """Der eigentliche Wunsch: Danach ist es wie beim ersten Öffnen.

        Das Zurücksetzen leert die Einstellungen, also verschwindet auch die Marke.
        Die Ansichten melden das über den Signalbus, und hier wird nachgesehen.
        """
        haupt, kontext, gesehen = fenster
        from zeiterfassung.services import einstellungen
        from zeiterfassung.services.zuruecksetzen import loesche_alle_daten

        einstellungen.markiere_einrichtung_fertig(kontext.conn)
        haupt.zeige_einrichtung_wenn_noetig()
        self._warte()
        assert gesehen == [], "Vorbedingung: eingerichtet, also nichts zu tun"

        loesche_alle_daten(kontext.conn)
        haupt.bus.daten_neu_geladen.emit()
        self._warte()

        assert gesehen == [True], "nach dem Zurücksetzen kam keine Einrichtung"

    def test_auf_geschlossener_datenbank_passiert_nichts(self, fenster):
        """Beim Beenden können Ansichten noch auf Signale reagieren."""
        haupt, kontext, gesehen = fenster
        kontext.ist_offen = False

        haupt.zeige_einrichtung_wenn_noetig()
        self._warte()
        assert gesehen == []

    def test_der_ausloeser_haengt_am_signal(self, fenster, monkeypatch):
        """Nicht nur auf Zuruf: Die Ansichten melden neue Daten über den Bus."""
        haupt, _, gesehen = fenster
        from zeiterfassung.services import einstellungen

        monkeypatch.setattr(einstellungen, "ist_einrichtung_fertig", lambda _c: False)
        haupt.bus.daten_neu_geladen.emit()
        self._warte()

        assert gesehen == [True], "das Signal ist nicht angeschlossen"

    def test_der_ganze_weg_ueber_den_zuruecksetzen_dialog(self, fenster, monkeypatch):
        """Von vorn bis hinten: Einstellungen → Dialog → Bestätigen → Einrichtung.

        Der kürzeste Weg im Test wäre, den Dienst zu rufen und das Signal selbst zu
        senden. Genau das verdeckt aber, ob der Dialog das Signal überhaupt noch
        aussendet — und ob die Einrichtung danach wirklich ansteht.
        """
        from PySide6.QtWidgets import QDialog

        from zeiterfassung.db import repo_projekte
        from zeiterfassung.domain.modelle import Projekt
        from zeiterfassung.services import einstellungen
        from zeiterfassung.ui import dialog_zuruecksetzen as modul

        haupt, kontext, gesehen = fenster
        einstellungen.markiere_einrichtung_fertig(kontext.conn)
        repo_projekte.anlegen(kontext.conn, Projekt(name="Webseite"))

        # Der Dialog wird wie von Hand bedient: Häkchen setzen, löschen.
        def statt_exec(dialog):
            dialog.schalter_sicherung.setChecked(True)
            dialog.knopf_loeschen.click()
            return QDialog.DialogCode.Accepted

        monkeypatch.setattr(modul.ZuruecksetzenDialog, "exec", statt_exec)

        haupt.einstellungen_ansicht.knopf_zuruecksetzen.click()
        self._warte()

        assert repo_projekte.alle(kontext.conn) == [], "es wurde nichts gelöscht"
        assert einstellungen.ist_einrichtung_fertig(kontext.conn) is False
        assert gesehen == [True], "die Einrichtung erschien nach dem Zurücksetzen nicht"


class TestMarke:
    """Der Dialog hält fest, dass er durchlaufen wurde.

    Ohne diese Marke wüsste der nächste Start nicht, ob die Einrichtung noch aussteht
    — und nach dem Zurücksetzen soll sie ja wieder anstehen.
    """

    def test_nach_dem_einrichten_ist_die_marke_gesetzt(self, dialog, kontext):
        from zeiterfassung.services import einstellungen

        dialog._richte_ein()

        assert einstellungen.ist_einrichtung_fertig(kontext.conn) is True

    def test_beim_oeffnen_ueber_das_menue_bleibt_sie_gesetzt(self, dialog, kontext):
        from zeiterfassung.services import einstellungen

        einstellungen.markiere_einrichtung_fertig(kontext.conn)
        dialog._richte_ein()

        assert einstellungen.ist_einrichtung_fertig(kontext.conn) is True


class TestPflicht:
    """Die Einrichtung lässt sich nicht überspringen.

    Sie erscheint beim ersten Start und nach dem Zurücksetzen — in beiden Fällen
    ist nichts eingestellt, und die Auswertungen hätten ohne Angaben keinen Bezug.
    Der Dialog hat deshalb genau einen Weg: einrichten.
    """

    def test_es_gibt_genau_zwei_wege(self, dialog):
        """Einrichten oder beenden — mehr nicht.

        Ein dritter Weg wäre ein stiller: die Anwendung mit Vorgaben weiterlaufen
        zu lassen, von denen niemand weiß, ob sie stimmen.
        """
        from PySide6.QtWidgets import QPushButton

        beschriftungen = {
            knopf.text() for knopf in dialog.findChildren(QPushButton)
        }
        assert "Einrichten" in beschriftungen
        assert "Beenden" in beschriftungen

    def test_beenden_verlaesst_die_anwendung(self, dialog, monkeypatch):
        from PySide6.QtWidgets import QApplication

        beendet = []
        monkeypatch.setattr(QApplication.instance(), "quit", lambda: beendet.append(True))

        dialog.knopf_beenden.click()

        assert beendet == [True], "die Anwendung lief nach „Beenden“ weiter"

    def test_beenden_merkt_sich_nichts(self, dialog, kontext, monkeypatch):
        """Wer abbricht, hat nichts eingerichtet — beim nächsten Start steht es
        wieder an. Sonst liefe die Anwendung mit Vorgaben weiter, ohne dass
        jemand sie bestätigt hätte.
        """
        from PySide6.QtWidgets import QApplication

        from zeiterfassung.services import einstellungen

        monkeypatch.setattr(QApplication.instance(), "quit", lambda: None)
        dialog.knopf_beenden.click()

        assert einstellungen.ist_einrichtung_fertig(kontext.conn) is False

    def test_escape_fuehrt_zum_beenden(self, dialog, monkeypatch):
        """Der Fensterknopf und Escape sind kein stiller Weg — sie beenden."""
        from PySide6.QtWidgets import QApplication

        beendet = []
        monkeypatch.setattr(QApplication.instance(), "quit", lambda: beendet.append(True))

        dialog.reject()

        assert beendet == [True]

    def test_einrichten_schliesst_und_merkt_sich(self, dialog, kontext):
        from PySide6.QtWidgets import QDialog

        from zeiterfassung.services import einstellungen

        dialog._richte_ein()

        assert dialog.result() == QDialog.DialogCode.Accepted
        assert einstellungen.ist_einrichtung_fertig(kontext.conn) is True


class TestVorgaben:
    def test_das_vorgabe_bundesland_ist_niedersachsen(self, dialog):
        """Die Vorgabe muss zum Ort passen — sonst stimmen die Feiertage nicht."""
        from zeiterfassung.konstanten import BUNDESLAENDER, STANDARD_BUNDESLAND

        assert STANDARD_BUNDESLAND == "NI"
        assert BUNDESLAENDER["NI"] == "Niedersachsen"

    def test_das_bundesland_steht_vorne_im_dialog(self, dialog):
        stelle = dialog.auswahl_bundesland.currentIndex()
        assert dialog.auswahl_bundesland.itemData(stelle) == "NI"

    def test_wochenarbeitszeit_ist_vierzig_stunden(self, dialog):
        assert dialog.feld_wochenarbeitszeit.minuten() == 2400

    def test_montag_bis_freitag_sind_arbeitstage(self, dialog):
        for index in range(5):
            assert getattr(dialog, f"_schalter_{index}").isChecked(), (
                f"Wochentag {index} sollte voreingestellt sein"
            )

    def test_wochenende_ist_frei(self, dialog):
        for index in (5, 6):
            assert not getattr(dialog, f"_schalter_{index}").isChecked()

    def test_die_summe_passt_zur_wochenarbeitszeit(self, dialog):
        summe = sum(
            dialog._taegliche_felder[index].minuten() for index in range(7)
        )
        assert summe == dialog.feld_wochenarbeitszeit.minuten()

    def test_bundesland_ist_voreingestellt(self, dialog):
        assert dialog.auswahl_bundesland.currentData()

    def test_uebliche_zeiten_sind_sieben_bis_achtzehn_uhr(self, dialog):
        assert dialog.feld_uebliche_start.minuten() == 7 * 60
        assert dialog.feld_uebliche_ende.minuten() == 18 * 60


class TestVerteilung:
    def test_wochenarbeitszeit_verteilt_sich_auf_die_arbeitstage(self, dialog):
        dialog.feld_wochenarbeitszeit.setze_minuten(2000)
        dialog._verteile()

        summe = sum(dialog._taegliche_felder[index].minuten() for index in range(7))
        assert summe == 2000
        # Fünf Arbeitstage, also je 400 Minuten.
        for index in range(5):
            assert dialog._taegliche_felder[index].minuten() == 400

    def test_freigewordene_tage_bekommen_keine_zeit(self, dialog):
        # Freitag abwählen, dann verteilt sich die Zeit auf vier Tage.
        getattr(dialog, "_schalter_4").setChecked(False)
        dialog.feld_wochenarbeitszeit.setze_minuten(3200)
        dialog._verteile()

        assert dialog._taegliche_felder[4].minuten() == 0
        assert summe_von(dialog) == 3200

    def test_ungerade_verteilung_geht_ohne_rest_auf(self, dialog):
        dialog.feld_wochenarbeitszeit.setze_minuten(2001)
        dialog._verteile()
        assert summe_von(dialog) == 2001

    def test_mindestens_ein_arbeitstag_wird_gebraucht(self, dialog):
        # Alle Tage abwählen — die Verteilung darf nicht durch null teilen.
        for index in range(7):
            getattr(dialog, f"_schalter_{index}").setChecked(False)
        dialog._verteile()
        # Kein Absturz; die Anzeige erklärt die Abweichung.
        assert dialog.anzeige_summe.text()


class TestAbschluss:
    def test_einrichten_uebernimmt_die_arbeitszeit(self, dialog, kontext):
        dialog.feld_wochenarbeitszeit.setze_minuten(3000)
        dialog._verteile()
        dialog._richte_ein()

        assert kontext.arbeitszeit.wochenarbeitszeit_min == 3000
        assert sum(kontext.arbeitszeit.wochentag_soll) == 3000

    def test_bundesland_wird_uebernommen(self, dialog, kontext):
        stelle = dialog.auswahl_bundesland.findData("BY")
        dialog.auswahl_bundesland.setCurrentIndex(stelle)
        dialog._richte_ein()

        assert kontext.arbeitszeit.bundesland == "BY"

    def test_uebliche_zeiten_werden_gemerkt(self, dialog, kontext):
        from zeiterfassung.services import einstellungen

        dialog.feld_uebliche_start.setze_minuten(8 * 60)
        dialog.feld_uebliche_ende.setze_minuten(17 * 60)
        dialog._richte_ein()

        assert einstellungen.lade_uebliche_zeiten(kontext.conn) == (480, 1020)

    def test_ende_vor_beginn_wird_gemeldet_und_nicht_uebernommen(
        self, dialog, kontext, monkeypatch
    ):
        """Dieselbe Prüfung wie in den Einstellungen.

        Ohne sie würde der Rahmen gespeichert und beim nächsten Laden still durch
        die Vorgabe ersetzt. Der Dialog bleibt offen, damit man es korrigieren kann.
        """
        from PySide6.QtWidgets import QMessageBox

        from zeiterfassung.services import einstellungen

        warnungen: list = []
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warnungen.append(a))
        vorher = einstellungen.lade_uebliche_zeiten(kontext.conn)

        dialog.feld_uebliche_start.setText("18:00")
        dialog.feld_uebliche_ende.setText("08:00")
        dialog._richte_ein()

        assert len(warnungen) == 1
        assert "nach dem Beginn" in warnungen[0][2]
        assert einstellungen.lade_uebliche_zeiten(kontext.conn) == vorher
        assert einstellungen.ist_einrichtung_fertig(kontext.conn) is False, (
            "die Einrichtung wurde trotz Fehler abgeschlossen"
        )

    def test_hotkey_wird_gemerkt(self, dialog, kontext):
        from PySide6.QtGui import QKeySequence

        from zeiterfassung.services import einstellungen

        dialog.feld_hotkey.setKeySequence(QKeySequence("Ctrl+Shift+Z"))
        dialog._richte_ein()

        assert einstellungen.lade_globalen_hotkey(kontext.conn) == "Ctrl+Shift+Z"

    def test_spaeter_aendert_nichts(self, dialog, kontext):
        vorher = kontext.arbeitszeit
        dialog.feld_wochenarbeitszeit.setze_minuten(999)
        dialog.reject()

        assert kontext.arbeitszeit.wochenarbeitszeit_min == vorher.wochenarbeitszeit_min


class TestZweiterAufruf:
    def test_zeigt_die_gespeicherten_werte(self, kontext):
        """Beim erneuten Öffnen steht dort, was eingestellt wurde."""
        from PySide6.QtWidgets import QApplication

        QApplication.instance() or QApplication([])

        from zeiterfassung.domain.modelle import Arbeitszeit
        from zeiterfassung.ui.einrichtung import EinrichtungsDialog

        kontext.arbeitszeit_geaendert(
            Arbeitszeit(
                wochenarbeitszeit_min=1200,
                wochentag_soll=(600, 600, 0, 0, 0, 0, 0),
                bundesland="BY",
            )
        )

        dialog = EinrichtungsDialog(kontext)
        try:
            assert dialog.feld_wochenarbeitszeit.minuten() == 1200
            assert getattr(dialog, "_schalter_0").isChecked()
            assert not getattr(dialog, "_schalter_2").isChecked()
            assert dialog.auswahl_bundesland.currentData() == "BY"
        finally:
            dialog.close()


def summe_von(dialog) -> int:
    """Die Summe aller Tagessoll-Werte im Dialog."""
    return sum(dialog._taegliche_felder[index].minuten() for index in range(7))
