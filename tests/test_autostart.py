"""Tests für die Auswahl und die Pfadlogik des Autostarts.

Geprüft wird, welches Backend auf welcher Plattform gewählt wird, welchen Pfad es
verwaltet und welche Inhalte es erzeugt. Das echte System bleibt unangetastet:
Alle Zieldateien liegen in ``tmp_path``, die Aufrufe von ``launchctl`` sind durch
einen Stummel ersetzt. Die Windows-Umsetzung wird nur auf ihre Beschreibung, den
Wertnamen und den erzeugten Befehl geprüft — die Registry fasst der Test nicht an.
"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from zeiterfassung.domain.fehler import DomaenenFehler
from zeiterfassung.services import autostart_inhalt
from zeiterfassung.system.autostart import (
    LABEL_MACOS,
    WERT_WINDOWS,
    KeinAutostart,
    LinuxAutostart,
    MacAutostart,
    WindowsAutostart,
    backend,
    ermittle_programm,
)

PROGRAMM = Path("/opt/Zeiterfassung/zeiterfassung")
ARGUMENTE = ["--hintergrund"]


class LaunchctlStummel:
    """Ersetzt ``launchctl``: zeichnet auf, was aufgerufen worden wäre.

    Damit lässt sich die Reihenfolge von Entladen, Schreiben und Laden prüfen,
    ohne dass der Test einen echten LaunchAgent anlegt oder lädt.
    """

    def __init__(self, rueckgabe: int = 0) -> None:
        self.rueckgabe = rueckgabe
        self.aufrufe: list[tuple[str, ...]] = []

    def __call__(self, *argumente: str) -> subprocess.CompletedProcess:
        self.aufrufe.append(tuple(argumente))
        return subprocess.CompletedProcess(argumente, self.rueckgabe, "", "")


class TestErmittleProgramm:
    """Das eigene Startkommando finden — ohne ``shutil.which``."""

    def test_liefert_einen_existierenden_pfad(self):
        programm, argumente = ermittle_programm()
        assert programm.exists(), f"{programm} gibt es nicht"
        assert isinstance(argumente, list)

    def test_argumente_sind_plausibel(self):
        """Entweder der Launcher ohne Argumente oder das Modul als Argument."""
        _, argumente = ermittle_programm()
        assert argumente in ([], ["-m", "zeiterfassung"])

    def test_ohne_launcher_faellt_auf_den_modulaufruf_zurueck(self, tmp_path):
        interpret = tmp_path / "python3"
        interpret.write_text("")

        programm, argumente = ermittle_programm(interpret)

        assert programm == interpret
        assert argumente == ["-m", "zeiterfassung"]

    def test_im_buendel_ist_das_programm_die_app_selbst(self, tmp_path, monkeypatch):
        """In einem gebündelten Programm gibt es keinen Interpreter zum Aufrufen.

        ``sys.executable`` zeigt dort auf die Anwendung selbst. Hinge man ``-m
        zeiterfassung`` an, bekäme das eingefrorene Programm dieses Argument zu
        sehen — es würde als Dateiname gedeutet, und der Start scheiterte beim
        Anmelden, ohne dass jemand dabei ist, der es bemerkt.
        """
        from zeiterfassung.system import autostart

        programm = tmp_path / "Zeiterfassung"
        programm.write_text("#!/bin/sh\n", encoding="utf-8")

        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

        gefunden, argumente = autostart.ermittle_programm(programm)

        assert gefunden == programm
        assert argumente == [], f"dem Bündel wurden Argumente angehängt: {argumente}"

    def test_im_buendel_wird_kein_launcher_nebenan_gesucht(self, tmp_path, monkeypatch):
        """Sonst würde ein zufällig danebenliegendes Programm gestartet."""
        from zeiterfassung.system import autostart

        programm = tmp_path / "Zeiterfassung"
        programm.write_text("#!/bin/sh\n", encoding="utf-8")
        (tmp_path / "zeiterfassung").write_text("etwas anderes", encoding="utf-8")

        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

        gefunden, _ = autostart.ermittle_programm(programm)
        assert gefunden == programm

    def test_findet_den_launcher_neben_dem_interpreter(self, tmp_path):
        interpret = tmp_path / "python3"
        interpret.write_text("")
        launcher = tmp_path / "zeiterfassung"
        launcher.write_text("")

        programm, argumente = ermittle_programm(interpret)

        assert programm == launcher
        assert argumente == []

    def test_findet_den_launcher_auch_ohne_eintrag_im_suchpfad(
        self, tmp_path, monkeypatch
    ):
        """Genau der Fall, an dem ``shutil.which`` scheitert.

        Unter macOS mit zsh liegt ``~/.local/bin`` meist nicht im Suchpfad des
        angemeldeten Prozesses. Deshalb wird der Launcher neben dem laufenden
        Interpreter gesucht und nicht über die Umgebungsvariable PATH.
        """
        leerer_suchpfad = tmp_path / "leer"
        leerer_suchpfad.mkdir()
        monkeypatch.setenv("PATH", str(leerer_suchpfad))
        assert shutil.which("zeiterfassung") is None

        interpret = tmp_path / "python3"
        interpret.write_text("")
        launcher = tmp_path / "zeiterfassung"
        launcher.write_text("")

        programm, _ = ermittle_programm(interpret)

        assert programm == launcher


class TestBackendAuswahl:
    """Welches Backend gehört zu welcher Plattform?"""

    def test_macos(self):
        gewaehlt = backend("darwin")
        assert isinstance(gewaehlt, MacAutostart)
        assert gewaehlt.beschreibung == "Anmeldeobjekt (macOS)"

    def test_dieses_system(self):
        assert type(backend()) is type(backend(sys.platform))

    def test_windows(self):
        gewaehlt = backend("win32")
        assert isinstance(gewaehlt, WindowsAutostart)
        assert "Windows" in gewaehlt.beschreibung

    def test_linux(self):
        gewaehlt = backend("linux")
        assert isinstance(gewaehlt, LinuxAutostart)
        assert "Linux" in gewaehlt.beschreibung

    def test_freiebsd_ist_leer(self):
        gewaehlt = backend("freebsd13")
        assert isinstance(gewaehlt, KeinAutostart)

    def test_unbekanntes_system_ist_immer_inaktiv(self):
        gewaehlt = backend("plan9")
        assert gewaehlt.ist_aktiv() is False

    def test_unbekanntes_system_tut_beim_schalten_nichts(self):
        """Ein leeres Backend wirft nicht — die Oberfläche bleibt bedienbar."""
        gewaehlt = backend("plan9")
        gewaehlt.aktiviere(PROGRAMM, ARGUMENTE)
        gewaehlt.deaktiviere()
        assert gewaehlt.ist_aktiv() is False

    def test_unbekanntes_system_erklaert_sich(self):
        assert backend("plan9").beschreibung


class TestMacBackend:
    """LaunchAgent: Pfad, Inhalt und die Reihenfolge der launchctl-Aufrufe."""

    @pytest.fixture
    def plist_pfad(self, tmp_path) -> Path:
        return tmp_path / "LaunchAgents" / f"{LABEL_MACOS}.plist"

    @pytest.fixture
    def launchctl(self, monkeypatch) -> LaunchctlStummel:
        return LaunchctlStummel()

    @pytest.fixture
    def eigenes_backend(self, plist_pfad, launchctl, monkeypatch) -> MacAutostart:
        eigenes = MacAutostart(plist_pfad=plist_pfad)
        monkeypatch.setattr(eigenes, "_rufe_launchctl", launchctl)
        return eigenes

    def test_vorgabepfad_liegt_in_den_launch_agents(self):
        erwartet = Path.home() / "Library" / "LaunchAgents" / f"{LABEL_MACOS}.plist"
        assert MacAutostart().pfad == erwartet

    def test_ist_aktiv_fragt_das_dateisystem(self, eigenes_backend):
        assert eigenes_backend.ist_aktiv() is False
        eigenes_backend.pfad.parent.mkdir(parents=True, exist_ok=True)
        eigenes_backend.pfad.write_text("")
        assert eigenes_backend.ist_aktiv() is True

    def test_ist_aktiv_haengt_nicht_an_den_einstellungen(self, eigenes_backend):
        """Wird die Datei von Hand gelöscht, ist der Zustand sofort wieder aus."""
        eigenes_backend.pfad.parent.mkdir(parents=True, exist_ok=True)
        eigenes_backend.pfad.write_text("")
        assert eigenes_backend.ist_aktiv() is True
        eigenes_backend.pfad.unlink()
        assert eigenes_backend.ist_aktiv() is False

    def test_aktiviere_schreibt_die_plist(self, eigenes_backend):
        eigenes_backend.aktiviere(PROGRAMM, ARGUMENTE)

        daten = plistlib.loads(eigenes_backend.pfad.read_bytes())
        assert daten["Label"] == LABEL_MACOS
        assert daten["ProgramArguments"] == [str(PROGRAMM), *ARGUMENTE]
        assert daten["RunAtLoad"] is True
        assert daten["LimitLoadToSessionType"] == "Aqua"

    def test_aktiviere_laedt_ueber_user_und_nicht_ueber_gui(self, eigenes_backend, launchctl):
        """``gui/<uid>`` schlägt auf aktuellen macOS-Fassungen fehl."""
        eigenes_backend.aktiviere(PROGRAMM, ARGUMENTE)

        assert launchctl.aufrufe[-1] == (
            "bootstrap",
            f"user/{os.getuid()}",
            str(eigenes_backend.pfad),
        )

    def test_aktiviere_entlaedt_zuerst_eine_alte_fassung(self, eigenes_backend, launchctl):
        eigenes_backend.aktiviere(PROGRAMM, ARGUMENTE)
        assert launchctl.aufrufe[0] == ("bootout", f"user/{os.getuid()}/{LABEL_MACOS}")

    def test_deaktiviere_entlaedt_und_loescht(self, eigenes_backend, launchctl):
        eigenes_backend.aktiviere(PROGRAMM, ARGUMENTE)

        eigenes_backend.deaktiviere()

        assert launchctl.aufrufe[-1] == ("bootout", f"user/{os.getuid()}/{LABEL_MACOS}")
        assert not eigenes_backend.pfad.exists()

    def test_deaktiviere_ohne_datei_ist_kein_fehler(self, eigenes_backend):
        eigenes_backend.deaktiviere()
        assert eigenes_backend.ist_aktiv() is False

    def test_fehlgeschlagenes_bootstrap_wird_gemeldet(self, plist_pfad, monkeypatch):
        fehlerhaft = LaunchctlStummel(rueckgabe=5)
        eigenes = MacAutostart(plist_pfad=plist_pfad)
        monkeypatch.setattr(eigenes, "_rufe_launchctl", fehlerhaft)

        with pytest.raises(DomaenenFehler) as fehler:
            eigenes.aktiviere(PROGRAMM, ARGUMENTE)

        assert str(fehler.value)

    def test_unbeschreibbarer_pfad_wird_gemeldet(self, tmp_path):
        """Ein Fehler beim Schreiben kommt als DomaenenFehler bei der Oberfläche an."""
        blockiert = tmp_path / "keine-ordner"
        blockiert.write_text("eine Datei, kein Ordner")
        eigenes = MacAutostart(plist_pfad=blockiert / "unter" / "x.plist")

        with pytest.raises(DomaenenFehler):
            eigenes.aktiviere(PROGRAMM, ARGUMENTE)


class TestLinuxBackend:
    """Freedesktop-Eintrag unter ``~/.config/autostart``."""

    @pytest.fixture
    def eigenes_backend(self, tmp_path) -> LinuxAutostart:
        return LinuxAutostart(
            desktop_pfad=tmp_path / "autostart" / "zeiterfassung.desktop"
        )

    def test_vorgabepfad(self):
        erwartet = Path.home() / ".config" / "autostart" / "zeiterfassung.desktop"
        assert LinuxAutostart().pfad == erwartet

    def test_ist_aktiv_fragt_das_dateisystem(self, eigenes_backend):
        assert eigenes_backend.ist_aktiv() is False
        eigenes_backend.pfad.parent.mkdir(parents=True, exist_ok=True)
        eigenes_backend.pfad.write_text("")
        assert eigenes_backend.ist_aktiv() is True

    def test_aktiviere_schreibt_den_desktop_eintrag(self, eigenes_backend):
        eigenes_backend.aktiviere(PROGRAMM, ARGUMENTE)

        inhalt = eigenes_backend.pfad.read_text()
        assert inhalt == autostart_inhalt.desktop_eintrag(
            programm=PROGRAMM, argumente=ARGUMENTE, name="Zeiterfassung"
        )

    def test_deaktiviere_loescht_die_datei(self, eigenes_backend):
        eigenes_backend.aktiviere(PROGRAMM, ARGUMENTE)

        eigenes_backend.deaktiviere()

        assert not eigenes_backend.pfad.exists()

    def test_deaktiviere_ohne_datei_ist_kein_fehler(self, eigenes_backend):
        eigenes_backend.deaktiviere()
        assert eigenes_backend.ist_aktiv() is False


class TestWindowsBackend:
    """Registry-Eintrag — hier wird nur der erzeugte Befehl geprüft."""

    def test_wertname(self):
        assert WindowsAutostart().wertname == WERT_WINDOWS

    def test_beschreibung_nennt_windows(self):
        assert "Windows" in WindowsAutostart().beschreibung

    def test_befehl_quotet_program_files(self):
        programm = Path(r"C:\Program Files\Zeiterfassung\zeiterfassung.exe")

        befehl = WindowsAutostart().inhalt(programm, ["--hintergrund"])

        assert befehl == autostart_inhalt.windows_befehl(
            programm=programm, argumente=["--hintergrund"]
        )
        assert befehl.startswith('"C:\\Program Files')
