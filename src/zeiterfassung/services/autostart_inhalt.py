"""Inhalte der Autostart-Einträge für macOS, Linux und Windows.

Hier entstehen nur Texte: kein Dateisystemzugriff, kein Aufruf von
``launchctl``, ``systemctl`` oder ``reg``. Das eigentliche Eintragen übernimmt
der Betriebssystem-Teil des Autostart-Dienstes. Dadurch lässt sich jeder
Eintrag auf jeder Plattform prüfen — der Windows-Befehl wird eben auch auf
macOS getestet.
"""

from __future__ import annotations

import plistlib
from collections.abc import Sequence
from pathlib import Path

__all__ = [
    "desktop_eintrag",
    "launch_agent_plist",
    "quote_argument",
    "windows_befehl",
]

#: Ohne diese Sitzungsart startet ein LaunchAgent ohne GUI-Session: Tray-Icon
#: und globaler Hotkey blieben wirkungslos.
AQUA_SITZUNG = "Aqua"


def launch_agent_plist(*, programm: Path, argumente: Sequence[str], label: str) -> str:
    """Inhalt eines macOS-LaunchAgents als XML-Plist.

    ``Label`` ist der eindeutige Name des Dienstes, ``ProgramArguments``
    enthält Programm und Argumente einzeln — eine Plist kennt keine
    Anführungszeichen, jedes Argument ist ein eigener Eintrag.

    ``KeepAlive`` bleibt aus: Nach einem Absturz soll die Anwendung nicht in
    einer Neustartschleife hängen.
    """
    inhalt = {
        "Label": label,
        "ProgramArguments": [str(programm), *(str(argument) for argument in argumente)],
        "RunAtLoad": True,
        "LimitLoadToSessionType": AQUA_SITZUNG,
        "KeepAlive": False,
    }
    return plistlib.dumps(inhalt).decode("utf-8")


def desktop_eintrag(*, programm: Path, argumente: Sequence[str], name: str) -> str:
    """Inhalt einer Freedesktop-``.desktop``-Datei für den Autostart.

    Die Datei gehört nach ``~/.config/autostart/<name>.desktop``.
    """
    befehl = " ".join(
        quote_argument(str(teil))
        for teil in (str(programm), *(str(argument) for argument in argumente))
    )
    zeilen = (
        "[Desktop Entry]",
        "Type=Application",
        f"Name={name}",
        f"Exec={befehl}",
        "Terminal=false",
        "X-GNOME-Autostart-enabled=true",
    )
    return "\n".join(zeilen) + "\n"


def windows_befehl(*, programm: Path, argumente: Sequence[str]) -> str:
    """Wert für ``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run``.

    Unter Windows liegt das Programm fast immer unter ``C:\\Program Files``.
    Ohne Anführungszeichen würde Windows den Befehl am ersten Leerzeichen
    abschneiden und den Start verweigern — deshalb wird jeder Teil einzeln
    quotiert.
    """
    return " ".join(
        quote_argument(str(teil))
        for teil in (str(programm), *(str(argument) for argument in argumente))
    )


def quote_argument(text: str) -> str:
    """Setzt *text* in Anführungszeichen, sobald das nötig ist.

    Nötig ist es bei Leerzeichen, Tabulatoren und Anführungszeichen im Text —
    genau der Fall ``C:\\Program Files\\Zeiterfassung``. Einfache Pfade bleiben
    unangetastet, damit die Einträge lesbar bleiben.

    Die Maskierung folgt der Windows-Regel: Ein Backslash vor einem
    Anführungszeichen wird verdoppelt, damit er dieses nicht selbst maskiert.
    Für ``.desktop``-Dateien ist dieselbe Schreibweise gültig.
    """
    if not text:
        return '""'
    if not any(zeichen.isspace() for zeichen in text) and '"' not in text:
        return text

    teile: list[str] = ['"']
    backslashes = 0
    for zeichen in text:
        if zeichen == "\\":
            backslashes += 1
            continue
        if zeichen == '"':
            teile.append("\\" * (backslashes * 2 + 1))
            teile.append('"')
        else:
            teile.append("\\" * backslashes)
            teile.append(zeichen)
        backslashes = 0
    # Backslashes am Ende verdoppeln, sonst würden sie das schließende
    # Anführungszeichen maskieren.
    teile.append("\\" * (backslashes * 2))
    teile.append('"')
    return "".join(teile)
