"""Tests für den Programmstart.

Diese Datei gibt es wegen eines Fehlers, der kein Test gefunden hatte: Beim Einbau
von Tray und Hotkey ging ``return app.exec()`` verloren. Die Anwendung ließ sich
starten, das Fenster blitzte kurz auf und verschwand wieder — ohne Fehlermeldung,
ohne Eintrag im Protokoll. Von außen sah es aus, als starte das Programm gar nicht.

Der Kern: ``main()`` muss die Ereignisschleife starten. Kehrt es davor zurück, läuft
nichts. Das lässt sich prüfen, ohne eine Oberfläche zu zeigen.
"""

from __future__ import annotations

import os

import pytest

# Ohne Bildschirm — es geht um den Ablauf, nicht um die Darstellung.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    """Lenkt den Datenordner auf ein temporäres Verzeichnis um.

    Ohne das würde der Test im echten Datenordner arbeiten und dort womöglich
    eine Datenbank anlegen oder verändern.
    """
    from zeiterfassung import app as app_mod

    monkeypatch.setattr(app_mod, "effektives_datenverzeichnis", lambda _cfg: tmp_path)
    return tmp_path


@pytest.fixture(autouse=True)
def keine_einzelinstanz(monkeypatch):
    """Umgeht die Sperre für die Einzelinstanz.

    **Ohne diese Zeile hängt die Testsuite.** ``main()`` prüft, ob die Anwendung
    schon läuft, und zeigt sonst einen modalen Dialog. Während einer laufenden
    Anwendung — und die läuft beim Entwickeln ja — wartet der Test dann für immer
    auf eine Antwort, die niemand geben kann. Genau das ist passiert: Zwei
    Testläufe standen über eine Stunde.

    Die Sperre selbst wird in ``test_einzelinstanz`` geprüft; hier geht es nur um
    den Ablauf des Starts.
    """
    from zeiterfassung import app as app_mod

    # Ein Wahrheitswert, kein None: ``main()`` bricht ab, wenn die Sperre None ist —
    # das bedeutet dort „es läuft schon eine Instanz".
    monkeypatch.setattr(app_mod, "_sichere_einzelinstanz", lambda: object())


@pytest.fixture(autouse=True)
def protokoll_im_wegwerfordner(tmp_path, monkeypatch):
    """Schreibt das Protokoll in den Tempordner statt in den echten Datenordner."""
    from zeiterfassung import logging_setup

    monkeypatch.setattr(
        logging_setup, "richte_logging_ein", lambda **_k: tmp_path / "zeiterfassung.log"
    )


@pytest.fixture
def ohne_ereignisschleife(monkeypatch):
    """Ersetzt ``exec`` durch einen Aufruf, der sofort zurückkehrt.

    So lässt sich prüfen, *ob* die Ereignisschleife gestartet wird, ohne dass der
    Test darin hängen bleibt.
    """
    from PySide6.QtWidgets import QApplication

    aufrufe: list[int] = []
    monkeypatch.setattr(QApplication, "exec", lambda self: aufrufe.append(1) or 0)
    return aufrufe


class TestEreignisschleife:
    def test_main_startet_die_ereignisschleife(self, umgebung, ohne_ereignisschleife):
        """Genau der Fehler, der auftrat: exec() wurde nie aufgerufen."""
        from zeiterfassung.app import main

        main()

        assert ohne_ereignisschleife == [1], (
            "main() hat die Ereignisschleife nicht gestartet — die Anwendung würde "
            "sofort wieder beendet."
        )

    def test_main_gibt_den_code_der_ereignisschleife_zurueck(self, umgebung, monkeypatch):
        from PySide6.QtWidgets import QApplication

        from zeiterfassung.app import main

        monkeypatch.setattr(QApplication, "exec", lambda self: 7)
        assert main() == 7

    def test_main_legt_die_datenbank_an(self, umgebung, ohne_ereignisschleife):
        from zeiterfassung.app import main

        main()

        assert (umgebung / "zeiterfassung.db").exists()


class TestQuelltext:
    """Fängt ein fehlendes ``return app.exec()`` auch ohne laufende Anwendung."""

    def test_main_endet_mit_dem_start_der_schleife(self):
        """Ein Blick in den Quelltext — die letzte Anweisung muss exec() sein.

        Der Test oben führt main() aus; dieser hier sagt zusätzlich, *was* fehlt,
        wenn jemand die Zeile wieder entfernt.
        """
        import ast
        from pathlib import Path

        from zeiterfassung import app as app_mod

        quelle = Path(app_mod.__file__).read_text(encoding="utf-8")
        baum = ast.parse(quelle)

        hauptfunktion = next(
            knoten
            for knoten in baum.body
            if isinstance(knoten, ast.FunctionDef) and knoten.name == "main"
        )

        letzte = hauptfunktion.body[-1]
        assert isinstance(letzte, ast.Return), (
            "main() endet nicht mit einer Rückgabe — vermutlich fehlt "
            "„return app.exec()“."
        )
        assert "exec" in ast.unparse(letzte.value), (
            f"main() gibt {ast.unparse(letzte.value)!r} zurück statt des Ergebnisses "
            "der Ereignisschleife."
        )
