"""Tests für die Systemhüllen der Verknüpfung.

Diese Tests dürfen **nichts** am System verändern: kein Bündel in ``~/Applications``,
keine Verknüpfung im Startmenü, kein Eintrag in der Anwendungsübersicht, kein
``lsregister``. Alles, was nach außen geht, ist ausgetauscht oder in einen
temporären Ordner umgeleitet.

Geprüft wird, dass die richtigen Dateien am richtigen Ort entstehen und dass sich
alles wieder entfernen lässt — die Inhalte selbst sind in
``test_verknuepfung_inhalt.py`` geprüft.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from zeiterfassung.domain.fehler import DomaenenFehler
from zeiterfassung.system import verknuepfung as modul

AUSFUEHRBAR = Path("/home/anna/.local/bin/zeiterfassung")


@pytest.fixture(autouse=True)
def kein_lsregister(monkeypatch):
    """Verhindert, dass ein Test die LaunchServices-Datenbank dieses Rechners anfasst."""
    monkeypatch.setattr(modul, "MAC_LSREGISTER", "/gibt/es/nicht/lsregister")


@pytest.fixture(autouse=True)
def keine_systembefehle(monkeypatch):
    """Fängt alle Aufrufe ab, die etwas am System tun könnten.

    Die Tests prüfen damit auch, **dass** der Aufruf kommt — aber ohne Wirkung.
    """
    gerufen: list[list[str]] = []

    def merke(befehl, **_kwargs):
        gerufen.append(list(befehl))

        class Ergebnis:
            returncode = 0
            stdout = ""
            stderr = ""

        return Ergebnis()

    monkeypatch.setattr(modul.subprocess, "run", merke)
    monkeypatch.setattr(modul.shutil, "which", lambda _name: None)
    return gerufen


class TestAuswahl:
    def test_macos(self):
        assert isinstance(modul.backend("darwin"), modul.MacVerknuepfung)

    def test_windows(self):
        assert isinstance(modul.backend("win32"), modul.WindowsVerknuepfung)

    def test_linux(self):
        assert isinstance(modul.backend("linux"), modul.LinuxVerknuepfung)

    def test_unbekanntes_system(self):
        """Lieber ehrlich nichts tun als etwas Falsches."""
        gewaehlt = modul.backend("irgendein-system")
        assert isinstance(gewaehlt, modul.KeineVerknuepfung)
        assert gewaehlt.ist_eingerichtet() is False

    def test_das_unbekannte_system_erklaert_sich(self):
        with pytest.raises(DomaenenFehler) as fehler:
            modul.backend("irgendein-system").richte_ein(AUSFUEHRBAR)
        assert "Kommando" in str(fehler.value)


class TestMac:
    @pytest.fixture
    def eintrag(self, tmp_path):
        return modul.MacVerknuepfung(basis=tmp_path / "Applications")

    def test_vor_dem_einrichten_ist_nichts_da(self, eintrag):
        assert eintrag.ist_eingerichtet() is False

    def test_das_buendel_entsteht(self, eintrag):
        eintrag.richte_ein(AUSFUEHRBAR)

        assert eintrag.ist_eingerichtet() is True
        assert (eintrag.ort / "Contents" / "Info.plist").is_file()
        assert (eintrag.ort / "Contents" / "MacOS" / "Zeiterfassung").is_file()
        assert (eintrag.ort / "Contents" / "Resources" / "icon.icns").is_file()

    def test_der_starter_ist_ausfuehrbar(self, eintrag):
        """Ohne Ausführungsrecht startet das Bündel nicht — und zwar ohne Meldung."""
        eintrag.richte_ein(AUSFUEHRBAR)
        rechte = os.stat(eintrag.ort / "Contents" / "MacOS" / "Zeiterfassung").st_mode
        assert rechte & stat.S_IXUSR, "dem Starter fehlt das Ausführungsrecht"

    def test_der_starter_zeigt_auf_das_kommando(self, eintrag):
        eintrag.richte_ein(AUSFUEHRBAR)
        inhalt = (eintrag.ort / "Contents" / "MacOS" / "Zeiterfassung").read_text(
            encoding="utf-8"
        )
        assert str(AUSFUEHRBAR) in inhalt
        assert inhalt.startswith("#!/bin/sh")

    def test_die_plist_ist_lesbar(self, eintrag):
        import plistlib

        eintrag.richte_ein(AUSFUEHRBAR)
        roh = (eintrag.ort / "Contents" / "Info.plist").read_bytes()
        assert plistlib.loads(roh)["CFBundleExecutable"] == "Zeiterfassung"

    def test_ein_zweiter_lauf_ueberschreibt_sauber(self, eintrag):
        """Sonst bliebe eine alte Fassung mit derselben Kennung daneben liegen."""
        eintrag.richte_ein(AUSFUEHRBAR)
        eintrag.richte_ein(Path("/woanders/zeiterfassung"))

        inhalt = (eintrag.ort / "Contents" / "MacOS" / "Zeiterfassung").read_text(
            encoding="utf-8"
        )
        assert "/woanders/zeiterfassung" in inhalt
        assert str(AUSFUEHRBAR) not in inhalt

    def test_entfernen_raeumt_das_buendel_weg(self, eintrag):
        eintrag.richte_ein(AUSFUEHRBAR)
        eintrag.entferne()
        assert not eintrag.ort.exists()
        assert eintrag.ist_eingerichtet() is False

    def test_entfernen_ohne_buendel_ist_kein_fehler(self, eintrag):
        eintrag.entferne()

    def test_ein_halb_angelegtes_buendel_gilt_nicht_als_eingerichtet(self, eintrag):
        """Fehlt ein Teil, ist das Bündel unbrauchbar — dann lieber „nicht da"."""
        eintrag.richte_ein(AUSFUEHRBAR)
        (eintrag.ort / "Contents" / "Info.plist").unlink()
        assert eintrag.ist_eingerichtet() is False

    def test_die_beschreibung_nennt_den_ort(self, eintrag):
        assert "Applications" in eintrag.beschreibung


class TestLinux:
    @pytest.fixture
    def eintrag(self, tmp_path):
        return modul.LinuxVerknuepfung(datenordner=tmp_path / "share")

    def test_vor_dem_einrichten_ist_nichts_da(self, eintrag):
        assert eintrag.ist_eingerichtet() is False

    def test_der_eintrag_entsteht(self, eintrag):
        from zeiterfassung.services import verknuepfung_inhalt

        eintrag.richte_ein(AUSFUEHRBAR)

        assert eintrag.ist_eingerichtet() is True
        assert eintrag.ort.name == verknuepfung_inhalt.LINUX_DATEINAME
        assert "applications" in eintrag.ort.parts

    def test_der_eintrag_zeigt_auf_das_kommando(self, eintrag):
        eintrag.richte_ein(AUSFUEHRBAR)
        inhalt = eintrag.ort.read_text(encoding="utf-8")
        assert f"Exec={AUSFUEHRBAR}" in inhalt

    def test_die_symbole_landen_im_hicolor_baum(self, eintrag, tmp_path):
        from zeiterfassung.services import verknuepfung_inhalt

        eintrag.richte_ein(AUSFUEHRBAR)

        for kante in (16, 48, 512):
            ziel = (
                tmp_path
                / "share"
                / "icons"
                / "hicolor"
                / f"{kante}x{kante}"
                / "apps"
                / "zeiterfassung.png"
            )
            assert ziel.is_file(), f"Symbol {kante} fehlt"
        assert 1024 not in verknuepfung_inhalt.LINUX_SYMBOLGROESSEN

    def test_entfernen_raeumt_alles_weg(self, eintrag, tmp_path):
        eintrag.richte_ein(AUSFUEHRBAR)
        eintrag.entferne()

        assert not eintrag.ort.exists()
        for kante in (16, 48, 512):
            rest = (
                tmp_path
                / "share"
                / "icons"
                / "hicolor"
                / f"{kante}x{kante}"
                / "apps"
                / "zeiterfassung.png"
            )
            assert not rest.exists(), f"Symbol {kante} blieb liegen"

    def test_entfernen_ohne_eintrag_ist_kein_fehler(self, eintrag):
        eintrag.entferne()

    def test_die_beschreibung_nennt_die_uebersicht(self, eintrag):
        assert "übersicht" in eintrag.beschreibung.lower()


class TestWindows:
    @pytest.fixture
    def eintrag(self, tmp_path, monkeypatch):
        monkeypatch.setattr(modul, "_powershell_pfad", lambda: Path("/powershell.exe"))
        return modul.WindowsVerknuepfung(ordner=tmp_path / "Start Menu" / "Programs")

    def test_vor_dem_einrichten_ist_nichts_da(self, eintrag):
        assert eintrag.ist_eingerichtet() is False

    def test_die_powershell_wird_gerufen(self, eintrag, keine_systembefehle):
        eintrag.richte_ein(AUSFUEHRBAR)

        assert keine_systembefehle, "die PowerShell wurde nicht aufgerufen"
        befehl = keine_systembefehle[0]
        assert befehl[0].endswith("powershell.exe")
        assert "-EncodedCommand" in befehl
        # Ohne dieses Merkmal blitzte ein Konsolenfenster auf.
        assert "-NonInteractive" in befehl

    def test_das_skript_wird_kodiert_uebergeben(self, eintrag, keine_systembefehle):
        import base64

        eintrag.richte_ein(AUSFUEHRBAR)

        befehl = keine_systembefehle[0]
        kodiert = befehl[befehl.index("-EncodedCommand") + 1]
        skript = base64.b64decode(kodiert).decode("utf-16-le")
        assert "WScript.Shell" in skript

    def test_der_ordner_entsteht(self, eintrag):
        eintrag.richte_ein(AUSFUEHRBAR)
        assert eintrag.ort.parent.is_dir()
        assert eintrag.ort.name == "Zeiterfassung.lnk"

    def test_eine_fehlende_powershell_wird_erklaert(self, monkeypatch, tmp_path):
        monkeypatch.setattr(modul, "_powershell_pfad", lambda: None)
        eintrag = modul.WindowsVerknuepfung(ordner=tmp_path / "Programs")

        with pytest.raises(DomaenenFehler) as fehler:
            eintrag.richte_ein(AUSFUEHRBAR)
        assert "PowerShell" in str(fehler.value)

    def test_entfernen_loescht_die_verknuepfung(self, eintrag):
        eintrag.ort.parent.mkdir(parents=True, exist_ok=True)
        eintrag.ort.write_text("vorgabe", encoding="utf-8")

        eintrag.entferne()
        assert not eintrag.ort.exists()
        assert eintrag.ist_eingerichtet() is False

    def test_entfernen_ohne_verknuepfung_ist_kein_fehler(self, eintrag):
        eintrag.entferne()

    def test_die_beschreibung_nennt_das_startmenue(self, eintrag):
        assert "Startmenü" in eintrag.beschreibung


class TestSymboleAusserhalbDesWerkzeugordners:
    """Die Symbole dürfen nicht im Werkzeugverzeichnis liegen bleiben.

    Ein ``uv tool uninstall`` räumt das Verzeichnis weg — die Verknüpfung stünde
    danach ohne Symbol da.
    """

    def test_windows_legt_das_symbol_neben_die_daten(self, tmp_path, monkeypatch):
        monkeypatch.setattr(modul, "_powershell_pfad", lambda: Path("/powershell.exe"))

        daten = tmp_path / "Daten"
        monkeypatch.setattr("zeiterfassung.pfade.datenverzeichnis", lambda: daten)

        eintrag = modul.WindowsVerknuepfung(ordner=tmp_path / "Programs")
        kopiert = eintrag._symbol_ziel(AUSFUEHRBAR)

        assert kopiert is not None
        assert kopiert.is_file()
        assert daten in kopiert.parents, "das Symbol liegt nicht im Datenordner"
