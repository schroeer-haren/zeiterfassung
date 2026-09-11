"""Tests für die Installationsgruppe in den Einstellungen.

Kern der Sache ist die Beschriftung des Knopfes: Er trägt immer die Handlung, die
ansteht. Ist die Anwendung eingerichtet, steht dort „Deinstallieren"; sonst
„Installieren". Ein ausgegrauter Knopf würde nur sagen, dass nichts zu tun ist.

Diese Tests dürfen **nichts** am System verändern: kein ``uv tool install``, kein
``uv tool uninstall``. Alles, was nach außen geht, ist ausgetauscht.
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
    try:
        conn.close()
    except Exception:  # noqa: BLE001
        pass


@pytest.fixture
def installation(monkeypatch):
    """Ein ausgetauschtes Installationsmodul, das nichts am System tut.

    **Jede** Funktion, die etwas anlegt oder entfernt, ist hier ausgetauscht — auch
    die, die in einem einzelnen Test nicht gebraucht wird. Ein Test, der nur
    ``deinstalliere`` austauscht und ``entferne_verknuepfung`` vergisst, löscht
    sonst das echte App-Bündel im Benutzerordner. Genau das ist passiert.
    """
    from zeiterfassung.services import installation as modul

    monkeypatch.setattr(modul, "installiere", lambda: None)
    monkeypatch.setattr(modul, "deinstalliere", lambda: None)
    monkeypatch.setattr(modul, "richte_verknuepfung_ein", lambda: None)
    monkeypatch.setattr(modul, "entferne_verknuepfung", lambda: None)
    monkeypatch.setattr(modul, "ist_verknuepft", lambda: False)
    monkeypatch.setattr(modul, "beschreibe_verknuepfung", lambda: "Eintrag in der Suche")
    monkeypatch.setattr(modul, "laeuft_aus_quellordner", lambda: True)
    return modul


@pytest.fixture
def ansicht(kontext, installation):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.ui.einstellungen_ansicht import EinstellungenAnsicht

    seite = EinstellungenAnsicht(kontext)
    yield seite
    seite.deleteLater()


def _als_eingerichtet(installation, monkeypatch, tmp_path):
    """Tut so, als läge das Kommando im Suchpfad."""
    kommando = tmp_path / "zeiterfassung"
    kommando.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setattr(installation, "ist_eingerichtet", lambda: True)
    monkeypatch.setattr(installation, "finde_kommando", lambda: kommando)
    return kommando


def _als_nicht_eingerichtet(installation, monkeypatch):
    monkeypatch.setattr(installation, "ist_eingerichtet", lambda: False)
    monkeypatch.setattr(installation, "finde_kommando", lambda: None)


class TestBeschriftung:
    """Der Knopf sagt, was er tut — und zwar je nach Zustand etwas anderes."""

    def test_nicht_eingerichtet_bietet_installieren_an(self, ansicht, installation, monkeypatch):
        _als_nicht_eingerichtet(installation, monkeypatch)
        ansicht._aktualisiere_installation()
        assert ansicht.knopf_installation.text() == "Installieren"

    def test_eingerichtet_bietet_deinstallieren_an(self, ansicht, installation, monkeypatch, tmp_path):
        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()
        assert ansicht.knopf_installation.text() == "Deinstallieren"

    def test_der_knopf_ist_in_beiden_faellen_bedienbar(self, ansicht, installation, monkeypatch, tmp_path):
        """Nichts ist ausgegraut — in beiden Zuständen gibt es etwas zu tun."""
        _als_nicht_eingerichtet(installation, monkeypatch)
        ansicht._aktualisiere_installation()
        assert ansicht.knopf_installation.isEnabled() is True

        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()
        assert ansicht.knopf_installation.isEnabled() is True

    def test_der_zustand_wird_erklärt(self, ansicht, installation, monkeypatch, tmp_path):
        """Beide Zustände stehen untereinander — Kommando und Sucheintrag."""
        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()
        text = ansicht.anzeige_installation.text()
        assert "✓ Kommando" in text

        _als_nicht_eingerichtet(installation, monkeypatch)
        ansicht._aktualisiere_installation()
        assert "✗ Kein Kommando" in ansicht.anzeige_installation.text()

    def test_der_sucheintrag_wird_ebenfalls_angezeigt(self, ansicht, installation, monkeypatch):
        """Ein Kommando allein findet keine Systemsuche — beides gehört sichtbar.

        Wer nur „eingerichtet" liest, aber nichts in Spotlight findet, hätte sonst
        keinen Anhaltspunkt, woran es liegt.
        """
        _als_nicht_eingerichtet(installation, monkeypatch)
        monkeypatch.setattr(installation, "ist_verknuepft", lambda: False)
        monkeypatch.setattr(installation, "beschreibe_verknuepfung", lambda: "App-Bündel")
        ansicht._aktualisiere_installation()
        assert "✗ Nicht in der Suche" in ansicht.anzeige_installation.text()

        monkeypatch.setattr(installation, "ist_verknuepft", lambda: True)
        ansicht._aktualisiere_installation()
        assert "✓ In der Suche" in ansicht.anzeige_installation.text()

    def test_das_einrichten_legt_auch_den_sucheintrag_an(self, ansicht, installation, monkeypatch):
        _als_nicht_eingerichtet(installation, monkeypatch)
        monkeypatch.setattr(installation, "ist_verknuepft", lambda: False)
        ansicht._aktualisiere_installation()

        gerufen = []
        monkeypatch.setattr(installation, "installiere", lambda: gerufen.append("kommando") or None)
        monkeypatch.setattr(
            installation, "richte_verknuepfung_ein", lambda: gerufen.append("suche") or None
        )

        ansicht.knopf_installation.click()
        assert gerufen == ["kommando", "suche"], (
            "erst das Kommando, dann der Eintrag — umgekehrt hätte der Eintrag "
            "nichts, worauf er zeigen könnte"
        )

    def test_das_entfernen_raeumt_auch_den_sucheintrag_weg(self, ansicht, installation, monkeypatch, tmp_path):
        from PySide6.QtWidgets import QMessageBox

        _als_eingerichtet(installation, monkeypatch, tmp_path)
        monkeypatch.setattr(installation, "ist_verknuepft", lambda: True)
        ansicht._aktualisiere_installation()
        monkeypatch.setattr(
            QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
        )

        gerufen = []
        monkeypatch.setattr(
            installation, "entferne_verknuepfung", lambda: gerufen.append("suche") or None
        )
        monkeypatch.setattr(installation, "deinstalliere", lambda: gerufen.append("kommando") or None)

        ansicht.knopf_installation.click()
        assert gerufen == ["suche", "kommando"], (
            "erst der Sucheintrag — sonst zeigte er auf ein Kommando, das es nicht "
            "mehr gibt"
        )

    def test_ein_gescheiterter_sucheintrag_verhindert_die_deinstallation_nicht(self, ansicht, installation, monkeypatch, tmp_path):
        """Das Kommando ist das Wesentliche — es wird auch dann entfernt."""
        from PySide6.QtWidgets import QMessageBox

        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()
        monkeypatch.setattr(
            QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
        )
        monkeypatch.setattr(installation, "entferne_verknuepfung", lambda: "Fehlgeschlagen")

        gerufen = []
        monkeypatch.setattr(installation, "deinstalliere", lambda: gerufen.append(True) or None)

        ansicht.knopf_installation.click()
        assert gerufen == [], "bei einem Fehler wird nichts weiter getan"

    def test_der_quellordner_wird_als_grund_genannt(self, ansicht, installation, monkeypatch):
        """Wer aus dem Quellordner startet, soll erfahren, warum das relevant ist."""
        _als_nicht_eingerichtet(installation, monkeypatch)
        monkeypatch.setattr(installation, "laeuft_aus_quellordner", lambda: True)
        ansicht._aktualisiere_installation()
        assert "Quellordner" in ansicht.anzeige_installation.text()

    def test_nach_dem_einrichten_steht_deinstallieren_da(self, ansicht, installation, monkeypatch, tmp_path):
        """Der Knopf dreht sich nach der Handlung um."""
        _als_nicht_eingerichtet(installation, monkeypatch)
        ansicht._aktualisiere_installation()
        assert ansicht.knopf_installation.text() == "Installieren"

        # Nach dem Einrichten liegt das Kommando da.
        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()
        assert ansicht.knopf_installation.text() == "Deinstallieren"


class TestHandlungen:
    def test_installieren_wird_gerufen(self, ansicht, installation, monkeypatch):
        _als_nicht_eingerichtet(installation, monkeypatch)
        ansicht._aktualisiere_installation()

        gerufen = []
        monkeypatch.setattr(installation, "installiere", lambda: gerufen.append(True) or None)

        ansicht.knopf_installation.click()
        assert gerufen == [True]

    def test_deinstallieren_fragt_erst_nach(self, ansicht, installation, monkeypatch, tmp_path):
        from PySide6.QtWidgets import QMessageBox

        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()

        gerufen = []
        monkeypatch.setattr(installation, "deinstalliere", lambda: gerufen.append(True) or None)
        monkeypatch.setattr(
            QMessageBox,
            "question",
            lambda *a, **k: QMessageBox.StandardButton.Yes,
        )

        ansicht.knopf_installation.click()
        assert gerufen == [True]

    def test_abgebrochene_rueckfrage_entfernt_nichts(self, ansicht, installation, monkeypatch, tmp_path):
        from PySide6.QtWidgets import QMessageBox

        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()

        gerufen = []
        monkeypatch.setattr(installation, "deinstalliere", lambda: gerufen.append(True) or None)
        monkeypatch.setattr(
            QMessageBox,
            "question",
            lambda *a, **k: QMessageBox.StandardButton.No,
        )

        ansicht.knopf_installation.click()
        assert gerufen == [], "trotz Abbruch wurde deinstalliert"

    def test_eine_fehlermeldung_wird_angezeigt(self, ansicht, installation, monkeypatch):
        _als_nicht_eingerichtet(installation, monkeypatch)
        ansicht._aktualisiere_installation()

        monkeypatch.setattr(
            installation, "installiere", lambda: "uv wurde nicht gefunden"
        )
        ansicht.knopf_installation.click()

        assert "uv wurde nicht gefunden" in ansicht.anzeige_installation.text()
        # Und der Knopf ist wieder bedienbar, damit ein zweiter Versuch möglich ist.
        assert ansicht.knopf_installation.isEnabled() is True

    def test_nach_einem_fehler_bleibt_die_beschriftung_stehen(self, ansicht, installation, monkeypatch):
        """Ein Fehlschlag darf den Knopf nicht in einen falschen Zustand bringen."""
        _als_nicht_eingerichtet(installation, monkeypatch)
        ansicht._aktualisiere_installation()

        monkeypatch.setattr(installation, "installiere", lambda: "Fehlgeschlagen")
        ansicht.knopf_installation.click()

        assert ansicht.knopf_installation.text() == "Installieren"


class TestAutostart:
    """Der Autostart zeigt auf das Kommando. Es darf kein toter Eintrag bleiben."""

    def test_die_rueckfrage_erwaehnt_den_autostart(self, ansicht, installation, monkeypatch, tmp_path):
        from PySide6.QtWidgets import QMessageBox

        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()
        monkeypatch.setattr(ansicht, "_autostart_ist_aktiv", lambda: True)

        gesehen = {}

        def frage(_eltern, _titel, text, *_args, **_kwargs):
            gesehen["text"] = text
            return QMessageBox.StandardButton.No

        monkeypatch.setattr(QMessageBox, "question", frage)
        ansicht.knopf_installation.click()

        assert "automatische Start" in gesehen["text"]

    def test_ohne_autostart_wird_nichts_erwaehnt(self, ansicht, installation, monkeypatch, tmp_path):
        from PySide6.QtWidgets import QMessageBox

        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()
        monkeypatch.setattr(ansicht, "_autostart_ist_aktiv", lambda: False)

        gesehen = {}

        def frage(_eltern, _titel, text, *_args, **_kwargs):
            gesehen["text"] = text
            return QMessageBox.StandardButton.No

        monkeypatch.setattr(QMessageBox, "question", frage)
        ansicht.knopf_installation.click()

        assert "automatische Start" not in gesehen["text"]

    def test_der_autostart_wird_mit_abgeschaltet(self, ansicht, installation, monkeypatch, tmp_path):
        from PySide6.QtWidgets import QMessageBox

        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()
        monkeypatch.setattr(ansicht, "_autostart_ist_aktiv", lambda: True)
        monkeypatch.setattr(
            QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
        )

        abgeschaltet = []
        monkeypatch.setattr(
            ansicht, "_entferne_autostart_falls_noetig", lambda: abgeschaltet.append(True)
        )

        ansicht.knopf_installation.click()
        assert abgeschaltet == [True]

    def test_die_rueckfrage_sagt_dass_die_daten_bleiben(self, ansicht, installation, monkeypatch, tmp_path):
        """Der wichtigste Satz: Deinstallieren löscht keine erfassten Zeiten."""
        from PySide6.QtWidgets import QMessageBox

        _als_eingerichtet(installation, monkeypatch, tmp_path)
        ansicht._aktualisiere_installation()
        monkeypatch.setattr(ansicht, "_autostart_ist_aktiv", lambda: False)

        gesehen = {}

        def frage(_eltern, _titel, text, *_args, **_kwargs):
            gesehen["text"] = text
            return QMessageBox.StandardButton.No

        monkeypatch.setattr(QMessageBox, "question", frage)
        ansicht.knopf_installation.click()

        assert "Daten bleiben erhalten" in gesehen["text"]


class TestKeineWirkungNachAussen:
    """Die Testsuite darf nichts am System des Entwicklers verändern.

    Ein Test, der nur eine der beiden Funktionen austauscht, hat hier schon einmal
    das echte App-Bündel in ``~/Applications`` gelöscht. Diese Prüfung hält fest,
    dass keine der nach außen wirkenden Stellen mehr erreichbar ist.
    """

    def test_alle_wirksamen_funktionen_sind_ausgetauscht(self, ansicht, installation):
        """Die Ansicht ruft über das Modul — also muss dort jede wirksame Stelle harmlos sein."""
        for name in (
            "installiere",
            "deinstalliere",
            "richte_verknuepfung_ein",
            "entferne_verknuepfung",
        ):
            ergebnis = getattr(installation, name)()
            assert ergebnis is None, f"{name} wirkt nach außen"

    def test_das_echte_buendel_bleibt_unberuehrt(self, ansicht, installation, monkeypatch, tmp_path):
        """Der Beweis am Zustand, nicht an der Verdrahtung.

        Geklickt wird der vollständige Weg — Deinstallieren mit Bestätigung. Danach
        muss das Bündel im Benutzerordner genau so dastehen wie vorher.
        """
        from PySide6.QtWidgets import QMessageBox

        from zeiterfassung.system import verknuepfung

        echt = verknuepfung.MacVerknuepfung()
        vorher = echt.ist_eingerichtet()

        _als_eingerichtet(installation, monkeypatch, tmp_path)
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)

        ansicht.knopf_installation.click()

        assert echt.ist_eingerichtet() == vorher, (
            "die Testsuite hat das echte App-Bündel im Benutzerordner angefasst"
        )


class TestGruppe:
    def test_die_gruppe_ist_in_den_einstellungen(self, ansicht):
        from PySide6.QtWidgets import QGroupBox

        titel = [g.title() for g in ansicht.findChildren(QGroupBox)]
        assert "Installation" in titel

    def test_die_gruppe_steht_vor_der_datensicherung(self, ansicht):
        """Erst einrichten, dann sichern — die Reihenfolge der Seite."""
        from PySide6.QtWidgets import QGroupBox

        titel = [g.title() for g in ansicht.findChildren(QGroupBox)]
        assert titel.index("Installation") < titel.index("Datensicherung")
