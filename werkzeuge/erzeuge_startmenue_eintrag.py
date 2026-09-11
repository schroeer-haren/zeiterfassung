"""Legt unter Windows eine Verknüpfung im Startmenü an.

``uv tool install .`` legt das Kommando nur in einem Verzeichnis im Suchpfad ab:
im Startmenü erscheint davon nichts, und ohne Eintrag gibt es dort auch kein
Symbol. Eine Verknüpfung lässt sich dagegen mit einem eigenen Symbol versehen
(``IconLocation``) — sie zeigt dann das Logo der Anwendung.

Das Symbol der ``.exe`` selbst ist auf diesem Weg nicht zu erreichen: Es steckt
als Ressource in der Datei, die ``uv`` als Launcher anlegt, und lässt sich zur
Laufzeit nicht austauschen. Deshalb führt der Weg über die Verknüpfung. Das
Symbol in der Taskleiste setzt die Anwendung dagegen selbst (siehe
``zeiterfassung.app.setze_app_user_model_id``).

Aufruf::

    uv run python werkzeuge/erzeuge_startmenue_eintrag.py
    uv run python werkzeuge/erzeuge_startmenue_eintrag.py --trockenlauf
    uv run python werkzeuge/erzeuge_startmenue_eintrag.py --entfernen

Angelegt wird die Verknüpfung dort, wo auch das übrige Startmenü des
angemeldeten Benutzers liegt. Sie zeigt auf denselben Launcher, den auch der
Autostart benutzt.

Auf macOS und Linux gibt es kein Startmenü; das Skript sagt das und tut nichts.
Ein ``--trockenlauf`` ist trotzdem überall möglich — er zeigt nur, was
geschehen würde.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from zeiterfassung.konstanten import APP_NAME
from zeiterfassung.system.autostart import ermittle_programm
from zeiterfassung.ui.symbole import RESSOURCEN

#: Name der Verknüpfung im Startmenü.
DATEINAME = f"{APP_NAME}.lnk"


def startmenue_ordner() -> Path:
    """Der Startmenü-Ordner des angemeldeten Benutzers.

    Fehlt ``APPDATA`` — auf einem fremden System oder im Trockenlauf —, wird der
    übliche Ort nur benannt; geschrieben wird dort nichts.
    """
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return Path("%APPDATA%") / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def verknuepfung_pfad(ordner: Path | None = None) -> Path:
    """Wo die Verknüpfung liegt. Ohne Angabe im Startmenü des Benutzers."""
    return (ordner or startmenue_ordner()) / DATEINAME


def symbol_datei() -> Path:
    """Die Symboldatei für Windows."""
    return RESSOURCEN / "icon.ico"


def ps(wert: object) -> str:
    """Ein Argument für PowerShell in einfache Anführungszeichen setzen.

    Ein Apostroph im Pfad — etwa in ``C:\\Users\\D'Angelo`` — beendet die
    Zeichenkette sonst vorzeitig; PowerShell verdoppelt ihn stattdessen.
    """
    return "'" + str(wert).replace("'", "''") + "'"


def powershell_skript(
    verknuepfung: Path, ziel: Path, argumente: list[str], symbol: Path
) -> str:
    """Das PowerShell-Skript, das die Verknüpfung anlegt.

    Über die COM-Schnittstelle von Windows selbst, also ohne ein zusätzliches
    Paket wie ``pywin32``. Ein erneuter Aufruf überschreibt die Verknüpfung.
    """
    return "\n".join(
        [
            "$shell = New-Object -ComObject WScript.Shell",
            f"$verknuepfung = $shell.CreateShortcut({ps(verknuepfung)})",
            f"$verknuepfung.TargetPath = {ps(ziel)}",
            f"$verknuepfung.Arguments = {ps(' '.join(argumente))}",
            f"$verknuepfung.WorkingDirectory = {ps(ziel.parent)}",
            f"$verknuepfung.IconLocation = {ps(symbol)}",
            f"$verknuepfung.Description = {ps(APP_NAME)}",
            "$verknuepfung.Save()",
        ]
    )


def entfernen_skript(verknuepfung: Path) -> str:
    """Das PowerShell-Skript, das die Verknüpfung wieder entfernt.

    Eine fehlende Verknüpfung ist kein Fehler — das Skript ist wiederholbar.
    """
    return "\n".join(
        [
            f"$pfad = {ps(verknuepfung)}",
            "if (Test-Path -LiteralPath $pfad) { Remove-Item -LiteralPath $pfad }",
        ]
    )


def _fuehre_aus(skript: str) -> int:
    """Führt ein PowerShell-Skript aus und gibt dessen Rückgabewert zurück."""
    ergebnis = subprocess.run(  # noqa: S603 — fester Aufruf, kein Shell-String
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", skript],
        check=False,
    )
    if ergebnis.returncode != 0:
        print(
            "PowerShell hat die Verknüpfung nicht angelegt "
            f"(Rückgabewert {ergebnis.returncode}).",
            file=sys.stderr,
        )
    return ergebnis.returncode


def _baue_skript(args: argparse.Namespace) -> str:
    """Das Skript für den gewählten Auftrag."""
    verknuepfung = verknuepfung_pfad(args.ordner)

    if args.entfernen:
        return entfernen_skript(verknuepfung)

    ziel, argumente = ermittle_programm()
    symbol = symbol_datei()
    if not ziel.exists():
        raise SystemExit(f"Das Programm {ziel} gibt es nicht.")
    if not symbol.is_file():
        raise SystemExit(
            f"Die Symboldatei {symbol} fehlt — ohne sie hätte die Verknüpfung "
            "kein eigenes Symbol."
        )
    return powershell_skript(verknuepfung, ziel, argumente, symbol)


def main(argv: list[str] | None = None) -> int:
    """Legt die Verknüpfung an oder entfernt sie wieder."""
    leser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    leser.add_argument(
        "--entfernen", action="store_true", help="Die Verknüpfung wieder entfernen"
    )
    leser.add_argument(
        "--trockenlauf",
        action="store_true",
        help="Nur zeigen, was geschehen würde — nichts ausführen",
    )
    leser.add_argument(
        "--ordner", type=Path, default=None, help="Anderer Zielordner als das Startmenü"
    )
    args = leser.parse_args(argv)

    skript = _baue_skript(args)

    # Der Trockenlauf ändert nichts und ist deshalb auf jedem System erlaubt —
    # so lässt sich der Aufruf auch dort ansehen, wo es kein Startmenü gibt.
    if args.trockenlauf:
        print(skript)
        return 0

    if sys.platform != "win32":
        print(
            "Dieses Skript gehört zu Windows: Nur dort gibt es das Startmenü. "
            "Mit --trockenlauf lässt sich der Aufruf trotzdem ansehen.",
            file=sys.stderr,
        )
        return 1

    if not os.environ.get("APPDATA"):
        print(
            "Die Umgebungsvariable APPDATA fehlt — ohne sie ist der "
            "Startmenü-Ordner nicht zu finden.",
            file=sys.stderr,
        )
        return 1

    rueckgabe = _fuehre_aus(skript)
    if rueckgabe == 0:
        verknuepfung = verknuepfung_pfad(args.ordner)
        print(
            f"Verknüpfung entfernt: {verknuepfung}"
            if args.entfernen
            else f"Verknüpfung angelegt: {verknuepfung}"
        )
    return rueckgabe


if __name__ == "__main__":
    raise SystemExit(main())
