"""Tests für die Inhalte der Systemverknüpfungen.

Wie beim Autostart gilt: Hier entstehen nur Texte und Dateiinhalte — angefangen
wird nichts. Dadurch lässt sich auf jedem der drei Systeme prüfen, was unter den
anderen beiden geschrieben würde.

Geprüft wird vor allem das, was beim Bauen leicht schiefgeht: Anführungszeichen,
Leerzeichen in Pfaden, Umlaute und die Frage, ob eine Datei auch wieder entfernt
werden kann.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from zeiterfassung.services import verknuepfung_inhalt

#: Ein Pfad mit Leerzeichen und Umlauten — beides kommt in echten Nutzerprofilen vor.
HEIKLES_ZIEL = Path("/Users/Anna Müller/.local/bin/zeiterfassung")
HEIKLES_SYMBOL = Path("/Users/Anna Müller/Library/Application Support/Zeiterfassung/icon.ico")


class TestWindowsSkript:
    """Das PowerShell-Skript, das die Startmenü-Verknüpfung anlegt.

    Die Werte stehen bewusst **nicht** im Skripttext, sondern kommen über
    Umgebungsvariablen. Damit gibt es nichts zu quoten: Der Pfad zum Startmenü
    enthält ein Leerzeichen („Start Menu"), und Nutzernamen enthalten Leerzeichen,
    Umlaute und Anführungszeichen.
    """

    def test_das_skript_ist_fester_text(self):
        skript = verknuepfung_inhalt.windows_skript()
        assert HEIKLES_ZIEL.name not in skript
        assert "$env:" in skript, "die Werte müssen über die Umgebung kommen"

    def test_das_skript_legt_eine_verknuepfung_an(self):
        skript = verknuepfung_inhalt.windows_skript()
        assert "WScript.Shell" in skript
        assert "CreateShortcut" in skript
        assert ".Save()" in skript

    def test_das_skript_beendet_sich_selbst_nicht_mit_fehler(self):
        """Ein fehlender ReleaseComObject-Aufruf hinterlässt einen hängenden Prozess."""
        skript = verknuepfung_inhalt.windows_skript()
        assert "ReleaseComObject" in skript

    def test_das_skript_setzt_kein_fenster_voraus(self):
        """Die Anwendung hat kein Konsolenfenster — ein Skript mit Rückfragen bliebe stehen."""
        skript = verknuepfung_inhalt.windows_skript()
        assert "Read-Host" not in skript
        assert "Pause" not in skript


class TestWindowsUmgebung:
    """Die Werte, die das Skript über die Umgebung bekommt."""

    @pytest.fixture
    def umgebung(self):
        return verknuepfung_inhalt.windows_umgebung(
            verknuepfung=Path("C:/Start Menu/Programs/Zeiterfassung.lnk"),
            ziel=Path("C:/Users/Anna/.local/bin/zeiterfassung.exe"),
            symbol=HEIKLES_SYMBOL,
            beschreibung="Arbeitszeit erfassen",
        )

    def test_alle_werte_stehen_drin(self, umgebung):
        assert len(umgebung) >= 4
        for wert in umgebung.values():
            assert isinstance(wert, str)

    def test_das_symbol_bekommt_den_index(self, umgebung):
        """``IconLocation`` erwartet „Datei,Index" — der Index gehört in denselben Wert.

        Ein separates Argument würde als weitere Befehlszeilenoption gelesen und die
        Verknüpfung bekäme gar kein Symbol.
        """
        symbol = umgebung["ZF_SYMBOL"]
        assert symbol.endswith(",0")
        assert HEIKLES_SYMBOL.name in symbol

    def test_das_ziel_bleibt_unveraendert(self, umgebung):
        """Der Pfad wird nicht von Hand gequotet — das erledigt die Übergabe."""
        assert umgebung["ZF_ZIEL"] == "C:/Users/Anna/.local/bin/zeiterfassung.exe"
        assert '"' not in umgebung["ZF_ZIEL"]

    def test_die_schluessel_sind_gueltige_umgebungsnamen(self, umgebung):
        import re

        for name in umgebung:
            assert re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name), name
            # Der Präfix verhindert, dass etwas anderes versehentlich überschrieben wird.
            assert name.startswith("ZF_")


class TestWindowsKodierung:
    """``-EncodedCommand`` erwartet Base64 über UTF-16LE.

    Über die Kommandozeile würde PowerShell den Rumpf als Skripttext lesen und dabei
    erneut quoten. Kodiert entfällt das — Umlaute und Anführungszeichen kommen an,
    wie sie gemeint sind.
    """

    def test_die_kodierung_ist_base64(self):
        import base64

        kodiert = verknuepfung_inhalt.windows_kodiere("Write-Output 'ä'")
        roh = base64.b64decode(kodiert, validate=True)
        assert roh, "die Kodierung ist kein gültiges Base64"

    def test_umlaute_ueberstehen_die_kodierung(self):
        import base64

        text = "Umlaute: äöüß — und ein „Anführungszeichen“"
        kodiert = verknuepfung_inhalt.windows_kodiere(text)
        zurueck = base64.b64decode(kodiert).decode("utf-16-le")
        assert zurueck == text

    def test_die_kodierung_ist_utf16_kleinspeichernd(self):
        """UTF-16**BE** würde von PowerShell falsch gelesen — dann kommt Kauderwelsch an."""
        import base64

        kodiert = verknuepfung_inhalt.windows_kodiere("A")
        roh = base64.b64decode(kodiert)
        assert roh == b"A\x00", "nicht UTF-16LE"


class TestStartmenueordner:
    """Der Ort der Verknüpfung darf nicht fest verdrahtet sein.

    ``%APPDATA%`` kann per Richtlinie auf eine Netzwerkfreigabe umgeleitet sein. Wer
    ihn aus der Umgebung liest, legt die Verknüpfung dann an der falschen Stelle ab.
    """

    def test_der_registry_eintrag_schlaegt_die_umgebungsvariable(self, monkeypatch):
        """``%APPDATA%`` kann umgeleitet sein — der Explorer-Eintrag ist verlässlich.

        Ohne diesen Vorrang landete die Verknüpfung bei umgeleiteten Profilen in
        einem Ordner, den das Startmenü gar nicht liest.
        """
        monkeypatch.setenv("APPDATA", "C:/Umgeleitet/AppData")

        ordner = verknuepfung_inhalt.startmenue_ordner(
            registry_lesen=lambda name: "D:/Startmenue/Programs" if name == "Programs" else None
        )
        assert ordner == Path("D:/Startmenue/Programs")

    def test_ein_leerer_wert_faellt_auf_die_umgebung_zurueck(self, monkeypatch):
        """Findet sich in der Registry nichts, darf die Einrichtung nicht scheitern."""
        monkeypatch.setenv("APPDATA", "C:/Users/Anna/AppData/Roaming")

        ordner = verknuepfung_inhalt.startmenue_ordner(registry_lesen=lambda _name: None)
        assert ordner.name == "Programs"
        assert "Start Menu" in str(ordner)

    def test_ohne_alles_bleibt_es_bei_einem_brauchbaren_pfad(self, monkeypatch):
        monkeypatch.delenv("APPDATA", raising=False)
        ordner = verknuepfung_inhalt.startmenue_ordner(registry_lesen=lambda _name: None)
        assert ordner.is_absolute()
        assert ordner.name == "Programs"


class TestMacStarter:
    """Das Skript im Inneren des App-Bündels."""

    @pytest.fixture
    def starter(self):
        return verknuepfung_inhalt.mac_starter(
            ausfuehrbar=Path("/Users/anna/.local/share/uv/tools/zeiterfassung/bin/zeiterfassung")
        )

    def test_beginnt_mit_einer_shebang(self, starter):
        assert starter.startswith("#!/bin/sh")

    def test_ruft_das_programm_ueber_exec_auf(self, starter):
        """Ohne ``exec`` bliebe ``/bin/sh`` der eigentliche App-Prozess.

        Die Anwendung wäre dann ein Kindprozess der Shell — Dock, Fensterzuordnung
        und die Bedienungshilfen-Freigabe hängen aber am App-Prozess selbst.
        """
        assert "exec " in starter, "ohne exec bleibt die Shell der App-Prozess"

    def test_nennt_den_absoluten_pfad(self, starter):
        """Von Finder gestartete Programme erben den Suchpfad von ``launchd``.

        Der enthält ``~/.local/bin`` nicht — ein blanker Programmname würde
        scheitern, und zwar ohne jede Fehlermeldung.
        """
        assert "zeiterfassung" in starter
        assert "exec /" in starter or 'exec "/' in starter

    def test_reicht_argumente_durch(self, starter):
        assert '"$@"' in starter

    def test_setzt_die_umgebung_nicht_ueber_launchd(self, starter):
        """``LSEnvironment`` gehört nicht in die ``Info.plist``.

        Gemessen: Ein Bündel mit ``LSEnvironment`` lässt sich nicht mehr starten
        (Fehler −54), sobald das Ausführbare ein Skript ist.
        """
        assert "LSEnvironment" not in starter
        assert "PATH=" not in starter.replace("#!/bin/sh", "")

    def test_pfade_mit_leerzeichen_werden_gequotet(self):
        starter = verknuepfung_inhalt.mac_starter(
            ausfuehrbar=Path("/Users/Anna Müller/Meine App/zeiterfassung")
        )
        assert '"/Users/Anna Müller/Meine App/zeiterfassung"' in starter


class TestMacInfoPlist:
    """Die ``Info.plist`` des App-Bündels."""

    @pytest.fixture
    def plist(self):
        return verknuepfung_inhalt.mac_info_plist(
            name="Zeiterfassung", version="1.0", ausfuehrbar="Zeiterfassung"
        )

    def test_ist_eine_gueltige_plist(self, plist):
        import plistlib

        gelesen = plistlib.loads(plist.encode("utf-8"))
        assert gelesen["CFBundlePackageType"] == "APPL"

    def test_nennt_das_ausfuehrbare_programm(self, plist):
        """Fehlt der Schlüssel, rät macOS aus dem Bündelnamen — und liegt oft falsch."""
        import plistlib

        assert plistlib.loads(plist.encode())["CFBundleExecutable"] == "Zeiterfassung"

    def test_traegt_die_gemeinsame_kennung(self, plist):
        import plistlib

        from zeiterfassung.konstanten import BUNDLE_ID

        assert plistlib.loads(plist.encode())["CFBundleIdentifier"] == BUNDLE_ID

    def test_ist_hochaufloesend(self, plist):
        """Ohne diesen Schlüssel skaliert macOS das Fenster auf Retina hoch — unscharf.

        Der Wert muss als Wahrheitswert dastehen, nicht als Zeichenkette „True".
        """
        import plistlib

        assert plistlib.loads(plist.encode())["NSHighResolutionCapable"] is True

    def test_hat_keinen_ls_environment_eintrag(self, plist):
        """Gemessen: bricht den Start eines Skript-Bündels."""
        assert "LSEnvironment" not in plist

    def test_ist_keine_hintergrund_app(self, plist):
        """``LSUIElement`` würde den Eintrag aus Dock und App-Ansicht entfernen."""
        assert "LSUIElement" not in plist

    def test_verweist_auf_das_symbol(self, plist):
        import plistlib

        assert plistlib.loads(plist.encode())["CFBundleIconFile"] == "icon"

    def test_die_version_steht_drin(self, plist):
        import plistlib

        gelesen = plistlib.loads(plist.encode())
        assert gelesen["CFBundleShortVersionString"] == "1.0"
        assert "CFBundleVersion" in gelesen

    def test_umlaute_bleiben_erhalten(self):
        plist = verknuepfung_inhalt.mac_info_plist(
            name="Zeiterfassung für Büro", version="1.0", ausfuehrbar="Zeiterfassung"
        )
        import plistlib

        assert plistlib.loads(plist.encode())["CFBundleName"] == "Zeiterfassung für Büro"


class TestMacBuendel:
    def test_das_buendel_liegt_im_benutzerordner(self):
        """Kein Admin-Recht nötig, und die App-Ansicht durchsucht diesen Ort."""
        pfad = verknuepfung_inhalt.mac_buendel(basis=Path("/Users/anna/Applications"))
        assert pfad.name == "Zeiterfassung.app"
        assert "Applications" in pfad.parts

    def test_der_starter_heisst_wie_das_buendel(self):
        """Sonst findet macOS das Ausführbare nicht."""
        pfad = verknuepfung_inhalt.mac_buendel(basis=Path("/Users/anna/Applications"))
        assert pfad.stem == verknuepfung_inhalt.MAC_STARTERNAME

    def test_die_bestandteile_liegen_am_rechten_ort(self):
        """Die Ablage ist vorgeschrieben — macOS sucht genau dort."""
        basis = Path("/Users/anna/Applications")
        buendel = verknuepfung_inhalt.mac_buendel(basis)

        starter = verknuepfung_inhalt.mac_starter_pfad(basis)
        assert starter == buendel / "Contents" / "MacOS" / "Zeiterfassung"

        plist = verknuepfung_inhalt.mac_plist_pfad(basis)
        assert plist == buendel / "Contents" / "Info.plist"

        symbol = verknuepfung_inhalt.mac_symbol_pfad(basis)
        assert symbol == buendel / "Contents" / "Resources" / "icon.icns"


class TestLinuxEintrag:
    """Die ``.desktop``-Datei für die Anwendungsübersicht."""

    @pytest.fixture
    def eintrag(self):
        return verknuepfung_inhalt.linux_eintrag(
            ausfuehrbar=Path("/home/anna/.local/bin/zeiterfassung"),
            kommentar="Lokale Zeiterfassung",
        )

    def test_ist_eine_anwendungsdatei(self, eintrag):
        assert eintrag.startswith("[Desktop Entry]")
        assert "Type=Application" in eintrag

    def test_der_name_steht_drin(self, eintrag):
        from zeiterfassung.konstanten import APP_NAME

        assert f"Name={APP_NAME}" in eintrag

    def test_das_ausfuehrbare_programm_steht_mit_vollem_pfad(self, eintrag):
        """Der häufigste Fehler überhaupt.

        Die grafische Sitzung baut ihren Suchpfad selbst zusammen und hat
        ``~/.local/bin`` meist nicht dabei. Stünde hier nur ``zeiterfassung``, würde
        der Eintrag angezeigt und beim Anklicken lautlos nichts tun.
        """
        zeile = _zeile(eintrag, "Exec")
        assert zeile.startswith("/"), f"Exec ist kein voller Pfad: {zeile}"
        assert zeile == "/home/anna/.local/bin/zeiterfassung"

    def test_kein_feldcode_am_ende(self, eintrag):
        """``%U``/``%F`` sind für Dateiöffner gedacht, nicht als Verzierung.

        Die Anwendung nimmt keine Dateien entgegen; ein angehängter Feldcode wäre
        schlicht falsch und verwirrt die Sitzung.
        """
        ziel = _zeile(eintrag, "Exec")
        for code in ("%U", "%F", "%u", "%f", "%i", "%c"):
            assert not ziel.endswith(code), f"Feldcode {code} gehört hier nicht hin"

    def test_es_oeffnet_sich_kein_terminal(self, eintrag):
        assert "Terminal=false" in eintrag

    def test_die_kategorie_ist_buero(self, eintrag):
        """Ohne Hauptkategorie landet der Eintrag in einem Auffanguntermenü."""
        kategorien = _zeile(eintrag, "Categories")
        assert kategorien.startswith("Office;")
        assert kategorien.endswith(";")

    def test_suchbegriffe_sind_hinterlegt(self, eintrag):
        """GNOME durchsucht Name, Keywords und GenericName — aber nicht Comment."""
        begriffe = _zeile(eintrag, "Keywords")
        assert "Zeiterfassung" in begriffe
        assert "Arbeitszeit" in begriffe
        assert begriffe.endswith(";")

    def test_das_fenster_wird_der_verknuepfung_zugeordnet(self, eintrag):
        """Sonst erscheint beim Start ein zweites, generisches Symbol in der Leiste."""
        from zeiterfassung.konstanten import APP_NAME

        assert _zeile(eintrag, "StartupWMClass") == APP_NAME

    def test_der_eintrag_verschwindet_wenn_es_ihn_nicht_mehr_gibt(self, eintrag):
        """``TryExec`` lässt die Sitzung den Eintrag ausblenden, wenn das Ziel fehlt.

        Nach einem ``uv tool uninstall`` bliebe sonst ein Eintrag stehen, der beim
        Anklicken nichts tut.
        """
        assert _zeile(eintrag, "TryExec") == _zeile(eintrag, "Exec")

    def test_das_symbol_wird_ueber_den_namen_verwiesen(self, eintrag):
        """Ein fester Pfad würde beim Verschieben des Datenordners brechen."""
        from zeiterfassung.konstanten import APP_ID

        assert _zeile(eintrag, "Icon") == APP_ID

    def test_die_versionsangabe_ist_die_der_spezifikation(self, eintrag):
        """``Version`` ist **nicht** die Programmversion, sondern die der Spezifikation."""
        from zeiterfassung import __version__

        assert _zeile(eintrag, "Version") != __version__

    def test_pfade_mit_leerzeichen_werden_gequotet(self):
        """Linux-Desktopdateien kennen keine Shell — Anführungszeichen sind Pflicht."""
        eintrag = verknuepfung_inhalt.linux_eintrag(
            ausfuehrbar=Path("/home/anna/Persönliche Dateien/zeiterfassung"),
            kommentar="Test",
        )
        assert _zeile(eintrag, "Exec") == '"/home/anna/Persönliche Dateien/zeiterfassung"'

    def test_umlaute_bleiben_erhalten(self, eintrag):
        eintrag = verknuepfung_inhalt.linux_eintrag(
            ausfuehrbar=Path("/home/anna/.local/bin/zeiterfassung"),
            kommentar="Arbeitszeit erfassen — Übersicht",
        )
        assert "Übersicht" in eintrag


class TestLinuxSymbolgroessen:
    def test_die_groessen_passen_zum_schema(self):
        """``hicolor`` kennt bestimmte Größen; 1024 ist nicht dabei."""
        groessen = verknuepfung_inhalt.LINUX_SYMBOLGROESSEN
        assert 16 in groessen
        assert 512 in groessen
        assert 1024 not in groessen, "hicolor kennt diese Größe nicht"

    def test_die_groessen_sind_aufsteigend_und_eindeutig(self):
        groessen = verknuepfung_inhalt.LINUX_SYMBOLGROESSEN
        assert list(groessen) == sorted(set(groessen))

    def test_zu_jeder_groesse_gibt_es_ein_symbol(self):
        """Eine fehlende Datei würde die Einrichtung scheitern lassen."""
        from zeiterfassung.ui.symbole import RESSOURCEN

        for kante in verknuepfung_inhalt.LINUX_SYMBOLGROESSEN:
            assert (RESSOURCEN / f"icon_{kante}.png").is_file(), f"icon_{kante}.png fehlt"


class TestLinuxDateiname:
    def test_der_name_ist_ein_gueltiger_dbus_name(self):
        """Die Spezifikation verlangt mindestens einen Punkt im Dateinamen.

        Ein schlichter Name funktioniert in der Praxis zwar meist, aber dann weichen
        Wayland-App-Kennung und Dateiname voneinander ab.
        """
        assert "." in verknuepfung_inhalt.LINUX_DATEINAME
        assert verknuepfung_inhalt.LINUX_DATEINAME.endswith(".desktop")

    def test_dateiname_und_app_kennung_stimmen_ueberein(self):
        """QtWayland leitet die App-Kennung aus ``desktopFileName`` ab.

        Weichen beide voneinander ab, findet die Sitzung das Fenster nicht zum
        Eintrag — dieselbe Folge wie bei einem falschen ``StartupWMClass``.
        """
        ohne_endung = verknuepfung_inhalt.LINUX_DATEINAME.removesuffix(".desktop")
        assert ohne_endung == verknuepfung_inhalt.LINUX_APP_KENNUNG


class TestLinuxUmgebung:
    def test_der_datenordner_folgt_der_xdg_regel(self, monkeypatch):
        monkeypatch.setenv("XDG_DATA_HOME", "/home/anna/.local/share")
        assert verknuepfung_inhalt.linux_datenordner() == Path("/home/anna/.local/share")

    def test_ohne_variable_gilt_die_vorgabe(self, monkeypatch):
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
        assert verknuepfung_inhalt.linux_datenordner() == Path.home() / ".local" / "share"

    def test_eine_leere_variable_gilt_als_nicht_gesetzt(self, monkeypatch):
        """Die XDG-Regel sagt das ausdrücklich: leer zählt wie nicht vorhanden."""
        monkeypatch.setenv("XDG_DATA_HOME", "")
        assert verknuepfung_inhalt.linux_datenordner() == Path.home() / ".local" / "share"

    def test_die_eintragsdatei_liegt_unter_applications(self):
        from zeiterfassung.konstanten import BUNDLE_ID

        datei = verknuepfung_inhalt.linux_eintragsdatei()
        assert datei.name == verknuepfung_inhalt.LINUX_DATEINAME
        assert "applications" in datei.parts
        assert BUNDLE_ID in verknuepfung_inhalt.LINUX_DATEINAME

    def test_die_symbole_liegen_im_hicolor_baum(self):
        for kante in (16, 512):
            ziel = verknuepfung_inhalt.linux_symbolpfad(kante)
            assert "hicolor" in ziel.parts
            assert f"{kante}x{kante}" in ziel.parts
            assert ziel.parent.name == "apps"


def _zeile(eintrag: str, schluessel: str) -> str:
    """Liest den Wert eines Schlüssels aus einer ``.desktop``-Datei."""
    for zeile in eintrag.splitlines():
        if zeile.startswith(f"{schluessel}="):
            return zeile.split("=", 1)[1]
    raise AssertionError(f"Schlüssel „{schluessel}“ fehlt in:\n{eintrag}")


class TestWindowsName:
    def test_der_name_ist_unbedenklich(self):
        """Das Startmenü blendet Verknüpfungen mit Namen wie „Setup" oder „Readme" aus.

        „Zeiterfassung" ist keiner davon — der Test hält das fest, damit der Name
        nicht später versehentlich ergänzt wird.
        """
        from zeiterfassung.konstanten import APP_NAME

        verboten = {
            "documentation", "help", "install", "more info",
            "read me", "read first", "readme", "remove", "setup", "support",
            "what's new",
        }
        name = verknuepfung_inhalt.windows_verknuepfung(Path("C:/Start Menu/Programs")).stem
        assert name == APP_NAME
        assert name.lower().strip() not in verboten
