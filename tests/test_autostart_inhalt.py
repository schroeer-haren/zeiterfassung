"""Tests für die Inhalte der Autostart-Einträge.

Die Datei ist bewusst plattformunabhängig: Erzeugt werden nur Texte, damit
alles auch auf macOS geprüft werden kann, was später unter Windows landet.
"""

from __future__ import annotations

import plistlib
from pathlib import Path, PureWindowsPath

import pytest

from zeiterfassung.services import autostart_inhalt

LABEL = "de.zeiterfassung.agent"
PROGRAMM_MAC = Path("/Applications/Zeiterfassung.app/Contents/MacOS/Zeiterfassung")


def test_plist_ist_mit_plistlib_lesbar() -> None:
    text = autostart_inhalt.launch_agent_plist(
        programm=PROGRAMM_MAC, argumente=["--hintergrund"], label=LABEL
    )
    daten = plistlib.loads(text.encode("utf-8"))
    assert daten["Label"] == LABEL
    assert daten["ProgramArguments"] == [str(PROGRAMM_MAC), "--hintergrund"]


def test_plist_startet_mit_aqua_session() -> None:
    """Ohne LimitLoadToSessionType = Aqua fehlen Tray-Icon und Hotkey."""
    text = autostart_inhalt.launch_agent_plist(
        programm=PROGRAMM_MAC, argumente=[], label=LABEL
    )
    daten = plistlib.loads(text.encode("utf-8"))
    assert daten["LimitLoadToSessionType"] == "Aqua"


def test_plist_enthaelt_run_at_load_und_keep_alive() -> None:
    text = autostart_inhalt.launch_agent_plist(
        programm=PROGRAMM_MAC, argumente=["--hintergrund"], label=LABEL
    )
    daten = plistlib.loads(text.encode("utf-8"))
    assert daten["RunAtLoad"] is True
    assert daten["KeepAlive"] is False


def test_plist_ohne_argumente() -> None:
    text = autostart_inhalt.launch_agent_plist(
        programm=PROGRAMM_MAC, argumente=[], label=LABEL
    )
    daten = plistlib.loads(text.encode("utf-8"))
    assert daten["ProgramArguments"] == [str(PROGRAMM_MAC)]


def test_plist_argumente_mit_leerzeichen_bleiben_unquoted() -> None:
    """In einer Plist wird jedes Argument einzeln übergeben — ohne Quotes."""
    text = autostart_inhalt.launch_agent_plist(
        programm=Path("/opt/Mein Programm/zeiterfassung"),
        argumente=["--profil", "/pfad mit leerzeichen/profil.json"],
        label=LABEL,
    )
    daten = plistlib.loads(text.encode("utf-8"))
    assert daten["ProgramArguments"] == [
        "/opt/Mein Programm/zeiterfassung",
        "--profil",
        "/pfad mit leerzeichen/profil.json",
    ]


def test_plist_ist_xml() -> None:
    text = autostart_inhalt.launch_agent_plist(
        programm=PROGRAMM_MAC, argumente=[], label=LABEL
    )
    assert text.startswith("<?xml")
    assert "<plist" in text


def test_desktop_eintrag_enthaelt_die_sektion() -> None:
    text = autostart_inhalt.desktop_eintrag(
        programm=Path("/usr/bin/zeiterfassung"), argumente=["--hintergrund"], name="Zeiterfassung"
    )
    assert text.startswith("[Desktop Entry]")


def test_desktop_eintrag_enthaelt_pflichtfelder() -> None:
    text = autostart_inhalt.desktop_eintrag(
        programm=Path("/usr/bin/zeiterfassung"), argumente=["--hintergrund"], name="Zeiterfassung"
    )
    assert "Type=Application" in text
    assert "Name=Zeiterfassung" in text
    assert "Terminal=false" in text
    assert "X-GNOME-Autostart-enabled=true" in text
    assert "Exec=" in text


def test_desktop_eintrag_exec_zeile() -> None:
    text = autostart_inhalt.desktop_eintrag(
        programm=Path("/usr/bin/zeiterfassung"), argumente=["--hintergrund"], name="Zeiterfassung"
    )
    assert _exec_zeile(text) == "Exec=/usr/bin/zeiterfassung --hintergrund"


def test_desktop_eintrag_quotet_leerzeichen() -> None:
    text = autostart_inhalt.desktop_eintrag(
        programm=Path("/opt/Mein Programm/zeiterfassung"),
        argumente=["--profil", "/pfad mit leerzeichen/profil.json"],
        name="Zeiterfassung",
    )
    assert _exec_zeile(text) == (
        'Exec="/opt/Mein Programm/zeiterfassung" '
        '--profil "/pfad mit leerzeichen/profil.json"'
    )


def test_desktop_eintrag_endet_mit_zeilenumbruch() -> None:
    text = autostart_inhalt.desktop_eintrag(
        programm=Path("/usr/bin/zeiterfassung"), argumente=[], name="Zeiterfassung"
    )
    assert text.endswith("\n")


def test_windows_befehl_quotet_program_files() -> None:
    programm = PureWindowsPath(r"C:\Program Files\Zeiterfassung\zeiterfassung.exe")
    befehl = autostart_inhalt.windows_befehl(programm=programm, argumente=["--hintergrund"])
    assert befehl == '"C:\\Program Files\\Zeiterfassung\\zeiterfassung.exe" --hintergrund'


def test_windows_befehl_ohne_leerzeichen_bleibt_unquoted() -> None:
    programm = PureWindowsPath(r"C:\Zeiterfassung\zeiterfassung.exe")
    befehl = autostart_inhalt.windows_befehl(programm=programm, argumente=["--hintergrund"])
    assert befehl == "C:\\Zeiterfassung\\zeiterfassung.exe --hintergrund"


def test_windows_befehl_quotet_argumente_mit_leerzeichen() -> None:
    programm = PureWindowsPath(r"C:\Zeiterfassung\zeiterfassung.exe")
    befehl = autostart_inhalt.windows_befehl(
        programm=programm, argumente=[r"--profil", r"C:\Meine Daten\profil.json"]
    )
    assert befehl == (
        "C:\\Zeiterfassung\\zeiterfassung.exe --profil "
        '"C:\\Meine Daten\\profil.json"'
    )


def test_windows_befehl_ohne_argumente() -> None:
    programm = PureWindowsPath(r"C:\Zeiterfassung\zeiterfassung.exe")
    assert autostart_inhalt.windows_befehl(programm=programm, argumente=[]) == str(programm)


@pytest.mark.parametrize(
    ("text", "erwartet"),
    [
        ("/usr/bin/zeiterfassung", "/usr/bin/zeiterfassung"),
        ("--hintergrund", "--hintergrund"),
        ("", '""'),
        ("/opt/Mein Programm/app", '"/opt/Mein Programm/app"'),
        ("C:\\Program Files\\app.exe", '"C:\\Program Files\\app.exe"'),
        ('Er sagte "hallo"', '"Er sagte \\"hallo\\""'),
        ("mit\ttabulator", '"mit\ttabulator"'),
    ],
)
def test_quote_argument(text: str, erwartet: str) -> None:
    assert autostart_inhalt.quote_argument(text) == erwartet


def test_quote_argument_verdoppelt_schluss_backslash() -> None:
    """Sonst würde der Backslash das schließende Anführungszeichen maskieren."""
    assert autostart_inhalt.quote_argument("C:\\Ordner mit Leerzeichen\\") == (
        '"C:\\Ordner mit Leerzeichen\\\\"'
    )


def _exec_zeile(text: str) -> str:
    """Liefert die Exec-Zeile aus einem .desktop-Inhalt."""
    for zeile in text.splitlines():
        if zeile.startswith("Exec="):
            return zeile
    raise AssertionError(f"Keine Exec-Zeile gefunden in: {text!r}")
