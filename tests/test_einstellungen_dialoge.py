"""Tests für die Verdrahtung der Dialoge in der Einstellungsseite.

Die Dialoge selbst sind anderswo geprüft. Hier geht es um die Frage, ob die Knöpfe
der Einstellungsseite auch wirklich das tun, was auf ihnen steht — und ob die
Gefahrenzone tatsächlich nur das löscht, was sie löschen darf.

Der wichtigste Test dieser Datei ist
``test_die_sicherungen_ueberleben_das_zuruecksetzen``: Er ist die Absicherung des
Versprechens, das der Zurücksetzen-Dialog gibt.
"""

from __future__ import annotations

import os

import pytest

from PySide6.QtWidgets import QMessageBox

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def kontext(tmp_path):
    from zeiterfassung.services.datenbank import oeffne_datenbank
    from zeiterfassung.services.kontext import Kontext

    conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
    yield Kontext(conn, start)
    if kontext_offen(conn):
        conn.close()


def kontext_offen(conn) -> bool:
    """Nach einem Einspielen ist die Verbindung absichtlich geschlossen."""
    try:
        conn.execute("SELECT 1")
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.fixture
def gefuellt(kontext):
    """Ein Bestand, bei dem sich das Löschen deutlich bemerkbar macht."""
    from datetime import date

    from zeiterfassung.db import repo_eintraege, repo_projekte
    from zeiterfassung.domain.modelle import Projekt, Zeiteintrag

    webseite = repo_projekte.anlegen(kontext.conn, Projekt(name="Webseite"))
    repo_eintraege.anlegen(
        kontext.conn,
        Zeiteintrag(
            datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=webseite.id
        ),
    )
    return kontext


@pytest.fixture
def ansicht(gefuellt):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.ui.einstellungen_ansicht import EinstellungenAnsicht

    seite = EinstellungenAnsicht(gefuellt)
    yield seite
    seite.deleteLater()


class TestFelder:
    """Wie die Zahlenfelder aussehen.

    Ein Feld, das sich über die ganze Breite zieht, sieht aus wie ein Textfeld und
    lädt zum Vertippen ein. Die übrigen Zahlenfelder der Seite sind schmal; diese
    hier sollen es auch sein.
    """

    def test_das_alter_feld_bleibt_schmal(self, ansicht):
        feld = ansicht.feld_sicherungsalter
        assert feld.maximumWidth() <= 200, (
            f"das Feld zieht sich über die ganze Breite ({feld.maximumWidth()} px)"
        )

    def test_der_laengste_wert_passt_hinein(self, ansicht):
        """Schmal ja — aber abgeschnitten darf nichts sein.

        Gemessen wird die Breite des Textes in der Schrift des Feldes, nicht
        ``sizeHint``: Das gibt bei einem Drehfeld nur die Vorgabe der Plattform
        zurück und sagt nichts über den Inhalt.
        """
        from PySide6.QtGui import QFontMetrics

        feld = ansicht.feld_sicherungsalter
        feld.setValue(feld.maximum())
        masse = QFontMetrics(feld.font())
        text = masse.horizontalAdvance(feld.text())

        # Neben dem Text braucht es Platz für die beiden Pfeilknöpfe.
        assert text + 24 <= feld.width(), (
            f"„{feld.text()}“ braucht {text} px, das Feld ist {feld.width()} px breit"
        )

    def test_die_urlaubsfelder_bleiben_schmal(self, ansicht):
        from PySide6.QtGui import QFontMetrics

        for name in ("feld_urlaubsanspruch", "feld_uebertrag"):
            feld = getattr(ansicht, name)
            assert feld.maximumWidth() <= 200, (
                f"{name} zieht sich über die ganze Breite ({feld.maximumWidth()} px)"
            )

            feld.setValue(feld.maximum())
            masse = QFontMetrics(feld.font())
            assert masse.horizontalAdvance(feld.text()) + 24 <= feld.width(), (
                f"{name}: der längste Wert passt nicht hinein"
            )


class TestBetrieb:
    """Die Gruppe „Betrieb" — sie war gemeldet.

    Ein Knopf, der über die ganze Breite zieht und seinen Text mittig setzt,
    sieht neben den kompakten Knöpfen der übrigen Gruppen falsch aus.
    """

    def test_der_uebernehmen_knopf_zieht_nicht_ueber_die_breite(self, ansicht):
        """Direkt in die Formularzeile gesetzt, zöge er sich über die ganze Breite.

        Dagegen steht der Behälter mit einer Dehnung am Ende — der Knopf behält
        damit seine natürliche Breite.
        """
        from PySide6.QtWidgets import QApplication, QPushButton

        knopf = next(
            k for k in ansicht.findChildren(QPushButton) if k.text() == "Übernehmen"
        )
        ansicht.resize(900, 1600)
        ansicht.show()
        QApplication.processEvents()

        assert knopf.width() < 400, (
            f"der Knopf zieht über die ganze Breite ({knopf.width()} px)"
        )

    def test_der_hinweis_beginnt_links(self, ansicht):
        """Ein mittig gesetzter Hinweis liest sich schlechter als ein linksbündiger."""
        from PySide6.QtCore import Qt

        ausrichtung = ansicht.anzeige_hotkey.alignment()
        assert ausrichtung & Qt.AlignmentFlag.AlignLeft


class TestGefahrenzone:
    def test_die_gruppe_ist_vorhanden(self, ansicht):
        from PySide6.QtWidgets import QGroupBox

        titel = [g.title() for g in ansicht.findChildren(QGroupBox)]
        assert "Alle Daten zurücksetzen" in titel

    def test_der_knopf_oeffnet_den_dialog(self, ansicht, monkeypatch):
        """Der Knopf führt in den Dialog — und nicht direkt zum Löschen."""
        from PySide6.QtWidgets import QDialog

        from zeiterfassung.ui import dialog_zuruecksetzen as modul

        gesehen = {}

        def statt_exec(dialog):
            gesehen["geoeffnet"] = True
            # Abbrechen: Es darf nichts passiert sein.
            return QDialog.DialogCode.Rejected

        monkeypatch.setattr(modul.ZuruecksetzenDialog, "exec", statt_exec)
        ansicht.knopf_zuruecksetzen.click()

        assert gesehen.get("geoeffnet") is True

    def test_abbrechen_laesst_die_daten_unberuehrt(self, ansicht, monkeypatch):
        from PySide6.QtWidgets import QDialog

        from zeiterfassung.db import repo_projekte
        from zeiterfassung.ui import dialog_zuruecksetzen as modul

        monkeypatch.setattr(
            modul.ZuruecksetzenDialog, "exec", lambda dialog: QDialog.DialogCode.Rejected
        )
        ansicht.knopf_zuruecksetzen.click()

        assert len(repo_projekte.alle(ansicht.kontext.conn)) == 1

    def test_nur_das_haekchen_gibt_den_knopf_frei(self, ansicht):
        """Ein Häkchen genügt. Der Löschknopf bleibt bis dahin gesperrt."""
        from zeiterfassung.ui.dialog_zuruecksetzen import ZuruecksetzenDialog

        dialog = ZuruecksetzenDialog(ansicht.kontext, eltern=ansicht)
        try:
            assert dialog.knopf_loeschen.isEnabled() is False

            dialog.schalter_sicherung.setChecked(True)
            assert dialog.knopf_loeschen.isEnabled() is True

            # Und wieder abgewählt sperrt er erneut.
            dialog.schalter_sicherung.setChecked(False)
            assert dialog.knopf_loeschen.isEnabled() is False
        finally:
            dialog.deleteLater()

    def test_es_gibt_kein_eingabefeld_mehr(self, ansicht):
        """Das eingetippte Wort ist weg — die Bestätigung ist das Häkchen."""
        from PySide6.QtWidgets import QLineEdit

        from zeiterfassung.ui.dialog_zuruecksetzen import ZuruecksetzenDialog

        dialog = ZuruecksetzenDialog(ansicht.kontext, eltern=ansicht)
        try:
            assert dialog.findChildren(QLineEdit) == []
        finally:
            dialog.deleteLater()

    def test_der_dialog_hat_nur_einen_farbigen_rahmen(self, ansicht):
        """Der Dialog öffnet sich bereits aus der rot umrandeten Gefahrenzone.

        Ein zweiter farbiger Rahmen darin ergäbe zwei konkurrierende Umrandungen —
        das sieht nicht nach Warnung aus, sondern nach Versehen. Der Hinweis auf die
        Sicherungen bleibt deshalb ein schlichter Text.
        """
        from PySide6.QtWidgets import QFrame, QLabel

        from zeiterfassung.ui.dialog_zuruecksetzen import ZuruecksetzenDialog

        dialog = ZuruecksetzenDialog(ansicht.kontext, eltern=ansicht)
        try:
            assert isinstance(dialog.anzeige_sicherung, QLabel)

            for rahmen in dialog.findChildren(QFrame):
                stil = rahmen.styleSheet()
                assert "solid" not in stil, (
                    f"Ein Rahmen im Dialog trägt eine eigene Randfarbe: {stil}"
                )
        finally:
            dialog.deleteLater()

    def test_loeschen_ueber_die_einstellungen_raeumt_auf(self, ansicht, monkeypatch):
        """Der vollständige Weg: Knopf → Dialog → Bestätigung → leere Datenbank."""
        from datetime import date

        from PySide6.QtWidgets import QDialog

        from zeiterfassung.db import repo_eintraege, repo_projekte
        from zeiterfassung.ui import dialog_zuruecksetzen as modul

        freigegeben = {}

        def statt_exec(dialog):
            # Wie ein Mensch: Häkchen setzen, löschen.
            dialog.schalter_sicherung.setChecked(True)
            freigegeben["wert"] = dialog.knopf_loeschen.isEnabled()
            dialog.knopf_loeschen.click()
            return QDialog.DialogCode.Accepted

        monkeypatch.setattr(modul.ZuruecksetzenDialog, "exec", statt_exec)
        ansicht.knopf_zuruecksetzen.click()

        assert freigegeben["wert"] is True
        conn = ansicht.kontext.conn
        assert repo_projekte.alle(conn) == []
        assert repo_eintraege.fuer_zeitraum(conn, date(2020, 1, 1), date(2030, 1, 1)) == []

    def test_der_hotkey_wird_danach_abgemeldet(self, ansicht, monkeypatch):
        """Nach dem Zurücksetzen gilt die Vorgabe — und die ist: kein Hotkey.

        Die Einstellung verschwindet aus der Datenbank, der laufende Hotkey-Dienst
        merkt davon aber nichts. Ohne dieses Signal bliebe eine Tastenkombination
        aktiv, die es laut Einstellungen gar nicht mehr gibt.
        """
        from PySide6.QtWidgets import QDialog

        from zeiterfassung.services import einstellungen
        from zeiterfassung.ui import dialog_zuruecksetzen as modul

        einstellungen.speichere_globalen_hotkey(ansicht.kontext.conn, "<Control><Alt>T")

        gemeldet = []
        ansicht.kontext.bus.globaler_hotkey_geaendert.connect(gemeldet.append)

        def statt_exec(dialog):
            dialog.schalter_sicherung.setChecked(True)
            dialog.knopf_loeschen.click()
            return QDialog.DialogCode.Accepted

        monkeypatch.setattr(modul.ZuruecksetzenDialog, "exec", statt_exec)
        ansicht.knopf_zuruecksetzen.click()

        assert gemeldet == [""], "der Hotkey-Dienst wurde nicht auf die Vorgabe gesetzt"
        assert einstellungen.lade_globalen_hotkey(ansicht.kontext.conn) == ""

    def test_die_sicherungen_ueberleben_das_zuruecksetzen(self, ansicht, monkeypatch, tmp_path):
        """Das Versprechen des Dialogs, nachgeprüft.

        Der Dialog sagt zu, dass die Sicherungen erhalten bleiben. Wenn dieses
        Versprechen bricht, ist das Zurücksetzen endgültig — deshalb steht es hier.
        """
        from PySide6.QtWidgets import QDialog

        from zeiterfassung.db import repo_projekte
        from zeiterfassung.services.backup import erstelle_sicherung, liste_sicherungen
        from zeiterfassung.ui import dialog_zuruecksetzen as modul

        ordner = tmp_path / "sicherungen"
        erstelle_sicherung(conn=ansicht.kontext.conn, ziel_ordner=ordner)
        vorher = liste_sicherungen(ordner)
        assert len(vorher) == 1

        def statt_exec(dialog):
            dialog.schalter_sicherung.setChecked(True)
            dialog.knopf_loeschen.click()
            return QDialog.DialogCode.Accepted

        monkeypatch.setattr(modul.ZuruecksetzenDialog, "exec", statt_exec)
        ansicht.knopf_zuruecksetzen.click()

        # Erst prüfen, dass wirklich gelöscht wurde — sonst wäre der Test wertlos.
        assert repo_projekte.alle(ansicht.kontext.conn) == []

        assert liste_sicherungen(ordner) == vorher
        assert vorher[0].exists(), "die Sicherungsdatei wurde mitgelöscht"


class TestSicherungsdialog:
    def test_der_knopf_oeffnet_den_dialog(self, ansicht, monkeypatch):
        from zeiterfassung.ui import dialog_sicherung as modul

        gesehen = {}

        def statt_exec(dialog):
            gesehen["geoeffnet"] = True
            gesehen["kontext"] = dialog.kontext
            return 0

        monkeypatch.setattr(modul.SicherungDialog, "exec", statt_exec)
        ansicht.knopf_sicherungen.click()

        assert gesehen.get("geoeffnet") is True
        assert gesehen["kontext"] is ansicht.kontext

    def test_der_sicherungsdialog_bietet_alle_drei_handlungen(self, ansicht):
        """Anlegen, Einspielen und Ordner öffnen — alles im Dialog."""
        from zeiterfassung.ui.dialog_sicherung import SicherungDialog

        dialog = SicherungDialog(ansicht.kontext, eltern=ansicht)
        try:
            beschriftungen = {
                knopf.text() for knopf in dialog.findChildren(modul_knopf())
            }
            assert "Jetzt sichern" in beschriftungen
            assert "Wiederherstellen …" in beschriftungen
            assert "Ordner öffnen" in beschriftungen
        finally:
            dialog.deleteLater()

    def test_einspielen_ist_ohne_auswahl_gesperrt(self, ansicht):
        """Ohne Sicherung in der Liste gibt es nichts einzuspielen."""
        from zeiterfassung.ui.dialog_sicherung import SicherungDialog

        dialog = SicherungDialog(ansicht.kontext, eltern=ansicht)
        try:
            if dialog.tabelle.rowCount() == 0:
                assert dialog.knopf_einspielen.isEnabled() is False
        finally:
            dialog.deleteLater()

    def test_die_anwendung_wird_wirklich_neu_gestartet(self, ansicht, monkeypatch):
        """„Die Anwendung startet jetzt neu" muss auch stimmen.

        Der Dialog hat das früher nur angekündigt und sich dann beendet. Der Nutzer
        saß danach vor einem leeren Bildschirm, ohne dass etwas passierte.
        """
        from PySide6.QtWidgets import QApplication

        from zeiterfassung.services import neustart
        from zeiterfassung.ui.dialog_sicherung import SicherungDialog

        gerufen = []
        monkeypatch.setattr(
            neustart, "starte_installierte", lambda: gerufen.append(True) or None
        )
        monkeypatch.setattr(QApplication.instance(), "quit", lambda: gerufen.append("beendet"))

        dialog = SicherungDialog(ansicht.kontext, eltern=ansicht)
        try:
            dialog._starte_neu()
        finally:
            dialog.deleteLater()

        assert gerufen == [True, "beendet"], "es wurde nicht neu gestartet"

    def test_ohne_eingerichtete_fassung_wird_der_neustart_erklärt(self, ansicht, monkeypatch):
        """Läuft die Anwendung aus dem Quellordner, gibt es nichts zu starten."""
        from zeiterfassung.services import neustart
        from zeiterfassung.ui.dialog_sicherung import SicherungDialog

        monkeypatch.setattr(
            neustart, "starte_installierte", lambda: "keine eingerichtete Fassung"
        )
        gemeldet = []
        monkeypatch.setattr(
            QMessageBox,
            "information",
            lambda *args, **kwargs: gemeldet.append(args[2] if len(args) > 2 else ""),
        )

        dialog = SicherungDialog(ansicht.kontext, eltern=ansicht)
        try:
            dialog._starte_neu()
        finally:
            dialog.deleteLater()

        assert any("neu starten" in text.lower() for text in gemeldet)


class TestMeldungNachDemEinspielen:
    """Was nach dem Einspielen berichtet wird.

    Holt jemand eine Sicherung aus einer älteren Version zurück, wurden dabei
    Migrationen nachgeholt. Das gehört gesagt — sonst wundert man sich über einen
    Stand, der anders aussieht als erwartet.
    """

    @staticmethod
    def _dialog(ansicht):
        from zeiterfassung.ui.dialog_sicherung import SicherungDialog

        return SicherungDialog(ansicht.kontext, eltern=ansicht)

    def test_ohne_migration_bleibt_die_meldung_schlicht(self, ansicht):
        from zeiterfassung.services.datenbank import StartErgebnis

        dialog = self._dialog(ansicht)
        try:
            text = dialog._meldung(
                StartErgebnis(version=1, vorherige_version=1, migriert=False)
            )
        finally:
            dialog.deleteLater()

        assert "Die Sicherung wurde eingespielt." in text
        assert "älteren Programmversion" not in text
        assert "neu" in text.lower()

    def test_mit_migration_wird_sie_erwähnt(self, ansicht):
        from zeiterfassung.services.datenbank import StartErgebnis

        dialog = self._dialog(ansicht)
        try:
            text = dialog._meldung(
                StartErgebnis(version=2, vorherige_version=1, migriert=True)
            )
        finally:
            dialog.deleteLater()

        assert "älteren Programmversion" in text
        assert "1" in text and "2" in text
        assert "Migrationen wurden nachgeholt" in text

    def test_eine_vorherige_sicherung_wird_genannt(self, ansicht, tmp_path):
        from zeiterfassung.services.datenbank import StartErgebnis

        sicherung = tmp_path / "vor-migration-v1_2026-09-11_120000.db"
        dialog = self._dialog(ansicht)
        try:
            text = dialog._meldung(
                StartErgebnis(
                    version=2, vorherige_version=1, migriert=True, sicherung=sicherung
                )
            )
        finally:
            dialog.deleteLater()

        assert sicherung.name in text


def modul_knopf():
    from PySide6.QtWidgets import QPushButton

    return QPushButton


class TestHotkeyUebernehmen:
    """Ein leeres Kürzel ist kein Versehen, das man stillschweigend hinnehmen darf.

    Gemeldet war: „das globale Tastenkürzel funktioniert nicht." Im Bestand stand
    danach gar keines mehr — das Feld war leer, und „Übernehmen" hatte die Leere
    gespeichert. Von außen ist das nicht zu unterscheiden von „geht nicht": In
    beiden Fällen löst nichts aus.
    """

    def _setze(self, kontext, sequenz: str) -> None:
        from zeiterfassung.services import einstellungen

        einstellungen.speichere_globalen_hotkey(kontext.conn, sequenz)

    def _gespeichert(self, kontext) -> str:
        from zeiterfassung.services import einstellungen

        return einstellungen.lade_globalen_hotkey(kontext.conn)

    def test_ein_leeres_feld_fragt_nach(self, gefuellt, ansicht, monkeypatch):
        """Abgelehnt heißt: Das bisherige Kürzel bleibt, wo es war."""
        from PySide6.QtGui import QKeySequence

        self._setze(gefuellt, "Ctrl+Alt+T")
        ansicht.feld_hotkey.setKeySequence(QKeySequence())
        monkeypatch.setattr(
            QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No
        )

        ansicht._uebernehme_hotkey()

        assert self._gespeichert(gefuellt) == "Ctrl+Alt+T", (
            "das Kürzel wurde entfernt, obwohl die Rückfrage verneint wurde"
        )

    def test_bestaetigt_wird_es_entfernt(self, gefuellt, ansicht, monkeypatch):
        """Wer die Rückfrage bejaht, will das Kürzel loswerden."""
        from PySide6.QtGui import QKeySequence

        self._setze(gefuellt, "Ctrl+Alt+T")
        ansicht.feld_hotkey.setKeySequence(QKeySequence())
        monkeypatch.setattr(
            QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
        )

        ansicht._uebernehme_hotkey()

        assert self._gespeichert(gefuellt) == ""

    def test_ein_gefuelltes_feld_fragt_nicht(self, gefuellt, ansicht, monkeypatch):
        """Die Rückfrage gilt nur der Leere — sonst wäre sie nur im Weg."""
        from PySide6.QtGui import QKeySequence

        gefragt: list[str] = []
        monkeypatch.setattr(
            QMessageBox,
            "question",
            lambda *a, **k: gefragt.append("ja") or QMessageBox.StandardButton.Yes,
        )

        ansicht.feld_hotkey.setKeySequence(QKeySequence("Ctrl+Alt+X"))
        ansicht._uebernehme_hotkey()

        assert gefragt == [], "es wurde nachgefragt, obwohl das Feld gefüllt war"
        assert self._gespeichert(gefuellt) == "Ctrl+Alt+X"

    def test_kein_kuerzel_erscheint_nicht_in_gruen(self, ansicht):
        """Grün heißt „alles in Ordnung". Ein fehlendes Kürzel ist das nicht.

        Wer „Kein globales Tastenkürzel belegt" in Grün liest, hält es für eine
        Bestätigung — und sucht den Fehler anschließend überall sonst.
        """
        from zeiterfassung.system.hotkey import GRUND_KEIN_KUERZEL

        ansicht._zeige_hotkey_status(GRUND_KEIN_KUERZEL, "Kein globales Tastenkürzel belegt.")

        text = ansicht.anzeige_hotkey.text()
        assert "Kein globales Tastenkürzel belegt." in text
        assert "#10B981" not in text, "das fehlende Kürzel wird grün dargestellt"


class TestUeblicheArbeitszeit:
    """Gewünscht: Die übliche Startzeit war nur in der Einrichtung einstellbar.

    Sie bestimmt, womit ein neuer Tag vorgefüllt wird — und gehört deshalb
    dorthin, wo man sonst die Arbeitszeit einstellt.
    """

    def test_die_felder_zeigen_die_gespeicherten_werte(self, gefuellt):
        from PySide6.QtWidgets import QApplication

        QApplication.instance() or QApplication([])

        from zeiterfassung.services import einstellungen
        from zeiterfassung.ui.einstellungen_ansicht import EinstellungenAnsicht

        einstellungen.speichere_uebliche_zeiten(gefuellt.conn, 8 * 60 + 30, 17 * 60)
        seite = EinstellungenAnsicht(gefuellt)
        try:
            assert seite.feld_uebliche_start.minuten() == 8 * 60 + 30
            assert seite.feld_uebliche_ende.minuten() == 17 * 60
        finally:
            seite.deleteLater()

    def test_speichern_merkt_sich_die_zeiten(self, ansicht, monkeypatch):
        from zeiterfassung.services import einstellungen

        warnungen: list = []
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warnungen.append(a))

        ansicht.feld_uebliche_start.setText("09:15")
        ansicht.feld_uebliche_ende.setText("16:45")
        ansicht.speichern()

        assert warnungen == []
        assert einstellungen.lade_uebliche_zeiten(ansicht.kontext.conn) == (555, 1005)

    def test_ende_vor_beginn_wird_nicht_gespeichert(self, ansicht, monkeypatch):
        from zeiterfassung.services import einstellungen

        vorher = einstellungen.lade_uebliche_zeiten(ansicht.kontext.conn)
        warnungen: list = []
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warnungen.append(a))

        ansicht.feld_uebliche_start.setText("18:00")
        ansicht.feld_uebliche_ende.setText("08:00")
        ansicht.speichern()

        assert len(warnungen) == 1
        assert "nach dem Beginn" in warnungen[0][2]
        assert einstellungen.lade_uebliche_zeiten(ansicht.kontext.conn) == vorher
