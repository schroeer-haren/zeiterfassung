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

# Diese Datei führt ``app.main()`` wirklich aus. Das hinterlässt ein offenes
# Fenster samt Zeitgeber, der 400 ms später die Einrichtung öffnen will — siehe
# ``conftest.setze_einrichtungsmarke``. Ohne die Entschärfung stürzt das den
# nächsten Test in einen Hänger, der mit dieser Datei nichts zu tun hat.
pytestmark = pytest.mark.usefixtures("einrichtung_abgeschlossen")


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


class TestZurueckgelassenerZeitgeber:
    """Der Zeitgeber, den ``main()`` hinterlässt — und seine Wirkung auf andere.

    ``main()`` plant die Einrichtung mit 400 ms Verzögerung. Der Zeitgeber hängt
    an der Anwendung und überlebt den Test. Öffnet er später, startet er eine
    eigene Ereignisschleife — und die Suite bleibt an einer Stelle stehen, die
    mit der Ursache nichts zu tun hat. Genau das ist passiert: Zwei Testläufe
    standen über eine Stunde, und die Suche führte zur falschen Datei.

    Die beiden Tests hier gehören zusammen: der erste zeigt, dass der Zeitgeber
    überhaupt zuschlägt, der zweite, dass die Marke ihn entschärft.
    """

    @staticmethod
    def _fange_dialoge(monkeypatch) -> list[int]:
        """Ersetzt das Öffnen des Einrichtungsdialogs durch ein Mitschreiben.

        Ersetzt wird ``exec``, nicht der Dialog: So lässt sich zählen, dass er
        geöffnet **würde** — ohne dass eine Ereignisschleife den Test anhält.
        """
        from zeiterfassung.ui import einrichtung as modul

        geoeffnet: list[int] = []
        monkeypatch.setattr(
            modul.EinrichtungsDialog, "exec", lambda self: geoeffnet.append(1) or 0
        )
        return geoeffnet

    def test_ohne_marke_oeffnet_der_zeitgeber_die_einrichtung(
        self, umgebung, ohne_ereignisschleife, monkeypatch
    ):
        """Die Gegenprobe: Ohne diese Erkenntnis wäre der zweite Test wertlos."""
        from PySide6.QtTest import QTest

        from zeiterfassung.app import main

        geoeffnet = self._fange_dialoge(monkeypatch)

        main()
        QTest.qWait(600)  # länger als die 400 ms

        assert geoeffnet, (
            "der Zeitgeber hat die Einrichtung nicht geöffnet — dann prüft der "
            "zweite Test nichts"
        )

    def test_mit_marke_bleibt_sie_zu(
        self, umgebung, ohne_ereignisschleife, monkeypatch
    ):
        """Die Wirkung der Entschärfung — noch im Test nachgestellt."""
        from PySide6.QtTest import QTest

        from conftest import setze_einrichtungsmarke
        from zeiterfassung.app import main

        geoeffnet = self._fange_dialoge(monkeypatch)

        main()
        setze_einrichtungsmarke(umgebung)
        QTest.qWait(600)

        assert not geoeffnet
