"""Tests für das Skript, das unter Windows die Startmenü-Verknüpfung anlegt.

Windows lässt sich hier nicht starten. Geprüft wird deshalb, *was* das Skript
täte: der erzeugte PowerShell-Aufruf, der Ort der Verknüpfung, die Behandlung
von Sonderzeichen im Pfad — und dass der Trockenlauf nichts ausführt.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

WERKZEUG = (
    Path(__file__).resolve().parent.parent
    / "werkzeuge"
    / "erzeuge_startmenue_eintrag.py"
)


class _FakeErgebnis:
    """Steht für das Ergebnis eines ``subprocess.run``."""

    returncode = 0


@pytest.fixture(scope="module")
def startmenue():
    """Lädt das Skript — ``werkzeuge`` ist kein Paket und nicht importierbar."""
    spezifikation = importlib.util.spec_from_file_location(
        "erzeuge_startmenue_eintrag", WERKZEUG
    )
    modul = importlib.util.module_from_spec(spezifikation)
    spezifikation.loader.exec_module(modul)
    return modul


@pytest.fixture
def nichts_ausfuehren(monkeypatch, startmenue):
    """Lässt jeden Aufruf von PowerShell scheitern."""

    def _verboten(*_args, **_kwargs):
        raise AssertionError("Hier darf nichts ausgeführt werden")

    monkeypatch.setattr(startmenue.subprocess, "run", _verboten)


class TestVerknuepfung:
    """Wo die Verknüpfung liegt."""

    def test_liegt_im_startmenue_des_benutzers(self, startmenue, monkeypatch, tmp_path):
        monkeypatch.setenv("APPDATA", str(tmp_path))

        assert startmenue.verknuepfung_pfad() == (
            tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            / "Zeiterfassung.lnk"
        )

    def test_ohne_appdata_nur_benannt(self, startmenue, monkeypatch):
        """Auf fremden Systemen wird der Ort nur benannt, nicht beschrieben."""
        monkeypatch.delenv("APPDATA", raising=False)

        assert str(startmenue.verknuepfung_pfad()).startswith("%APPDATA%")

    def test_anderer_ordner_geht_vor(self, startmenue, tmp_path):
        assert startmenue.verknuepfung_pfad(tmp_path) == tmp_path / "Zeiterfassung.lnk"


class TestPowerShell:
    """Was das Skript in PowerShell bewirkt."""

    def test_setzt_ziel_symbol_und_beschreibung(self, startmenue):
        text = startmenue.powershell_skript(
            verknuepfung=Path("/start/Zeiterfassung.lnk"),
            ziel=Path("/start/zeiterfassung.exe"),
            argumente=[],
            symbol=Path("/start/icon.ico"),
        )

        assert "TargetPath = '/start/zeiterfassung.exe'" in text
        assert "IconLocation = '/start/icon.ico'" in text
        assert "Description = 'Zeiterfassung'" in text
        assert text.rstrip().endswith("$verknuepfung.Save()")

    def test_argumente_landen_im_aufruf(self, startmenue):
        """Ohne Launcher startet die Anwendung als Modul — dann mit Argumenten."""
        text = startmenue.powershell_skript(
            verknuepfung=Path("/start/Zeiterfassung.lnk"),
            ziel=Path("/start/pythonw.exe"),
            argumente=["-m", "zeiterfassung"],
            symbol=Path("/start/icon.ico"),
        )

        assert "Arguments = '-m zeiterfassung'" in text

    def test_apostroph_im_pfad_bricht_nichts(self, startmenue):
        """PowerShell verdoppelt den Apostroph — sonst endet die Zeichenkette."""
        assert startmenue.ps("/Users/D'Angelo/app.exe") == "'/Users/D''Angelo/app.exe'"

    def test_entfernen_ist_wiederholbar(self, startmenue):
        text = startmenue.entfernen_skript(Path("/start/Zeiterfassung.lnk"))

        # Eine fehlende Verknüpfung darf kein Fehler sein.
        assert "Test-Path" in text
        assert "Remove-Item" in text

    def test_symbol_ist_die_windows_datei(self, startmenue):
        from zeiterfassung.ui.symbole import RESSOURCEN

        assert startmenue.symbol_datei() == RESSOURCEN / "icon.ico"
        assert startmenue.symbol_datei().is_file()


class TestAblauf:
    """Was beim Aufruf geschieht — und was nicht."""

    def test_trockenlauf_fuehrt_nichts_aus(
        self, startmenue, nichts_ausfuehren, capsys, tmp_path
    ):
        assert startmenue.main(["--trockenlauf", "--ordner", str(tmp_path)]) == 0

        ausgabe = capsys.readouterr().out
        assert "IconLocation" in ausgabe
        assert "$verknuepfung.Save()" in ausgabe

    def test_trockenlauf_zeigt_das_entfernen(
        self, startmenue, nichts_ausfuehren, capsys, tmp_path
    ):
        assert startmenue.main(
            ["--entfernen", "--trockenlauf", "--ordner", str(tmp_path)]
        ) == 0

        assert "Remove-Item" in capsys.readouterr().out

    def test_auf_mac_und_linux_passiert_nichts(
        self, startmenue, nichts_ausfuehren, capsys, monkeypatch, tmp_path
    ):
        monkeypatch.setattr(startmenue.sys, "platform", "darwin")

        assert startmenue.main(["--ordner", str(tmp_path)]) == 1
        assert "Windows" in capsys.readouterr().err

    def test_unter_windows_wird_powershell_gerufen(
        self, startmenue, monkeypatch, tmp_path
    ):
        monkeypatch.setattr(startmenue.sys, "platform", "win32")
        monkeypatch.setenv("APPDATA", str(tmp_path))
        gerufen: list[list[str]] = []

        def _merken(befehl, **_kwargs):
            gerufen.append(befehl)
            return _FakeErgebnis()

        monkeypatch.setattr(startmenue.subprocess, "run", _merken)

        assert startmenue.main([]) == 0
        assert gerufen[0][:2] == ["powershell", "-NoProfile"]
        assert "$verknuepfung.Save()" in gerufen[0][-1]

    def test_ohne_appdata_wird_nicht_geschrieben(
        self, startmenue, nichts_ausfuehren, monkeypatch, capsys, tmp_path
    ):
        monkeypatch.setattr(startmenue.sys, "platform", "win32")
        monkeypatch.delenv("APPDATA", raising=False)

        assert startmenue.main(["--ordner", str(tmp_path)]) == 1
        assert "APPDATA" in capsys.readouterr().err
