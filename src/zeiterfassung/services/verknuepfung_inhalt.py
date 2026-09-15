"""Inhalte der Systemverknüpfungen für macOS, Linux und Windows.

Eine Verknüpfung ist der Unterschied zwischen „ein Kommando, das im Suchpfad liegt"
und „ein Programm, das die Systemsuche findet". Die drei Systeme erwarten dafür
völlig verschiedene Dinge — ein Bündel, eine ``.desktop``-Datei, eine ``.lnk`` —,
aber alle drei brauchen dieselben Angaben: Name, Kennung, Ziel, Symbol.

Dieses Modul baut diese Inhalte. Es schreibt **nichts** und ruft **nichts** auf;
das besorgt :mod:`zeiterfassung.system.verknuepfung`. Dadurch lässt sich auf jedem
System prüfen, was unter den anderen beiden entstünde — sonst könnte man die
Windows-Verknüpfung nur auf Windows prüfen, und Fehler darin fielen erst beim
Nutzer auf.

**Pfade werden nirgends von Hand gequotet.** Sie werden als einzelne Werte
weitergereicht; die Anführungszeichen setzt die Stelle, die sie einsetzt. Genau hier
entstehen sonst die Fehler, denn Pfade enthalten Leerzeichen (``Start Menu``,
``Application Support``), Umlaute und gelegentlich Anführungszeichen.
"""

from __future__ import annotations

import base64
import os
from collections.abc import Callable
from pathlib import Path

from zeiterfassung.konstanten import APP_ID, APP_NAME, BUNDLE_ID

#: Präfix aller Umgebungsvariablen, über die das Windows-Skript seine Werte bekommt.
#: Verhindert, dass versehentlich eine gleichnamige Variable überschrieben wird.
UMGEBUNGSPRAEFIX = "ZF_"

#: Die PowerShell-Werte, die das Skript erwartet. Der Index am Ende gehört zu
#: ``IconLocation`` dazu: Die Angabe lautet „Datei,Index", und ein zweites Argument
#: würde als weitere Befehlszeilenoption gelesen.
WINDOWS_UMGEBUNG = {
    "VERKNUEPFUNG": "ZF_LNK",
    "ZIEL": "ZF_ZIEL",
    "ARBEITSVERZEICHNIS": "ZF_ARBEITSVERZEICHNIS",
    "BESCHREIBUNG": "ZF_BESCHREIBUNG",
    "SYMBOL": "ZF_SYMBOL",
}

#: Der feste Skripttext für Windows. Die Werte kommen über die Umgebung herein —
#: damit steht nichts im Text, was gequotet werden müsste.
WINDOWS_SKRIPT = r"""
$ErrorActionPreference = 'Stop'
$wsh = New-Object -ComObject WScript.Shell
$lnk = $wsh.CreateShortcut($env:ZF_LNK)
$lnk.TargetPath       = $env:ZF_ZIEL
$lnk.WorkingDirectory = $env:ZF_ARBEITSVERZEICHNIS
$lnk.Description      = $env:ZF_BESCHREIBUNG
$lnk.IconLocation     = $env:ZF_SYMBOL + ',0'
$lnk.Save()
[System.Runtime.InteropServices.Marshal]::ReleaseComObject($wsh) | Out-Null
"""


def windows_skript() -> str:
    """Das PowerShell-Skript, das die Startmenü-Verknüpfung anlegt.

    Bewusst ein fester Text: Alle veränderlichen Angaben kommen über die Umgebung.
    Damit gibt es keine Stelle, an der ein Nutzername oder ein Pfad mit Leerzeichen
    den Skripttext zerlegen könnte.
    """
    return WINDOWS_SKRIPT.strip()


def windows_umgebung(
    *,
    verknuepfung: Path,
    ziel: Path,
    symbol: Path | None,
    beschreibung: str,
    arbeitsverzeichnis: Path | None = None,
) -> dict[str, str]:
    """Die Werte, die das Skript über die Umgebung bekommt.

    ``symbol`` bekommt den Index ``,0`` angehängt: ``IconLocation`` erwartet
    „Datei,Index" als **einen** Wert. Ohne den Index nimmt Windows zwar meist das
    erste Symbol, aber nicht auf jedem System.
    """
    werte = {
        WINDOWS_UMGEBUNG["VERKNUEPFUNG"]: str(verknuepfung),
        WINDOWS_UMGEBUNG["ZIEL"]: str(ziel),
        WINDOWS_UMGEBUNG["ARBEITSVERZEICHNIS"]: str(arbeitsverzeichnis or ziel.parent),
        WINDOWS_UMGEBUNG["BESCHREIBUNG"]: beschreibung,
    }
    if symbol is not None:
        werte[WINDOWS_UMGEBUNG["SYMBOL"]] = f"{symbol},0"
    else:
        # Ohne eigenen Wert fiele PowerShell auf eine leere Zeichenkette und die
        # Verknüpfung bekäme das Standardsymbol des Ziels.
        werte[WINDOWS_UMGEBUNG["SYMBOL"]] = str(ziel)
    return werte


def windows_kodiere(skript: str) -> str:
    """Kodiert ein Skript für ``powershell.exe -EncodedCommand``.

    PowerShell erwartet Base64 über **UTF-16LE**, nicht über UTF-8. Über die
    Kommandozeile übergeben würde PowerShell den Rumpf als Skripttext lesen und
    dabei ein zweites Mal quoten — bei Umlauten und Anführungszeichen geht das
    schief. Kodiert entfällt das vollständig.
    """
    return base64.b64encode(skript.encode("utf-16-le")).decode("ascii")


def startmenue_ordner(
    *,
    registry_lesen: Callable[[str], str | None] | None = None,
) -> Path:
    """Der Startmenüordner des angemeldeten Benutzers.

    **Nicht** über ``%APPDATA%``: Der Ordner kann per Richtlinie auf eine
    Netzwerkfreigabe umgeleitet sein, dann zeigt die Umgebungsvariable woandershin
    als der Explorer. Verlässlich ist der Eintrag ``Programs`` unter den
    „User Shell Folders", den der Explorer selbst benutzt.

    ``registry_lesen`` ist für die Tests da — auf einem macOS-Rechner lässt sich sonst
    nicht prüfen, was unter Windows herauskäme.
    """
    if registry_lesen is None:
        registry_lesen = _registry_lesen

    roh = registry_lesen("Programs")
    if roh:
        # Der Wert ist REG_EXPAND_SZ: Er kann %USERPROFILE% & Co. enthalten.
        return Path(os.path.expandvars(roh))

    # Kein Eintrag — dann wenigstens der übliche Ort, statt die Einrichtung scheitern
    # zu lassen. Das kommt auf Systemen ohne Explorer-Profil vor.
    basis = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(basis) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def _registry_lesen(name: str) -> str | None:
    """Liest einen Wert aus den „User Shell Folders" der Registry.

    Gibt ``None`` zurück, wenn der Schlüssel oder der Wert fehlt — und ebenso auf
    Systemen, die keine Registry haben.
    """
    try:
        import winreg
    except ImportError:
        return None

    pfad = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, pfad) as schluessel:
            wert, _typ = winreg.QueryValueEx(schluessel, name)
    except OSError:
        return None
    return str(wert) if wert else None


def windows_verknuepfung(basis: Path | None = None) -> Path:
    """Der Pfad der Startmenü-Verknüpfung.

    Der Name darf **nicht** auf einen Eintrag wie „Setup", „Install" oder „Readme"
    lauten — solche Verknüpfungen blendet das Startmenü aus. „Zeiterfassung" ist
    unbedenklich.
    """
    ordner = basis if basis is not None else startmenue_ordner()
    return ordner / f"{APP_NAME}.lnk"


# -- Wohin das fertige Programm kommt -----------------------------------------

#: Unterordner im Benutzerprofil, in dem das gebaute Programm liegt.
#:
#: Bewusst ein fester Ort und nicht der Projektordner: Der Autostart-Eintrag und
#: die Verknüpfung zeigen darauf, und beide müssen ein Programm finden, das
#: liegen bleibt. Ein Pfad im Projektbaum verschwindet beim nächsten Aufräumen.
PROGRAMMORDNER_MACOS = ("Applications",)
PROGRAMMORDNER_WINDOWS = ("AppData", "Local", "Programs")
# Nicht ``.local/share``: Dort liegt unter Linux der Datenordner
# (``~/.local/share/Zeiterfassung``), und Einrichten wie Entfernen löschen den
# Programmordner vollständig — mitsamt Datenbank und Sicherungen.
PROGRAMMORDNER_LINUX = (".local", "opt")


def programmordner(plattform: str | None = None, zuhause: Path | None = None) -> Path:
    """Wo das gebaute Programm abgelegt wird.

    ``zuhause`` ist für die Tests da — sonst ließe sich der Pfad nicht prüfen,
    ohne im echten Benutzerprofil zu schreiben.
    """
    import sys as _sys

    gewaehlt = _sys.platform if plattform is None else plattform
    basis = zuhause if zuhause is not None else Path.home()

    if gewaehlt == "darwin":
        return basis.joinpath(*PROGRAMMORDNER_MACOS)
    if gewaehlt.startswith("win"):
        return basis.joinpath(*PROGRAMMORDNER_WINDOWS)
    return basis.joinpath(*PROGRAMMORDNER_LINUX)


def programmpfad(plattform: str | None = None, zuhause: Path | None = None) -> Path:
    """Der volle Pfad, unter dem das Programm nach dem Einrichten steht.

    Auf macOS ist das das fertige Bündel, auf Windows und Linux der Ordner mit
    dem Programm darin. Verknüpfung und Autostart zeigen auf das Ausführbare
    **innerhalb** davon — siehe :func:`ausfuehrbar`.
    """
    import sys as _sys

    gewaehlt = _sys.platform if plattform is None else plattform
    ordner = programmordner(gewaehlt, zuhause)

    if gewaehlt == "darwin":
        return ordner / f"{APP_NAME}.app"
    return ordner / APP_NAME


def ausfuehrbar(pfad: Path, plattform: str | None = None) -> Path:
    """Das startbare Programm innerhalb des abgelegten Ordners.

    Auf macOS liegt es im Bündel unter ``Contents/MacOS``. Eine Verknüpfung oder
    ein Autostart-Eintrag, der auf den **Bündelordner** zeigt, startet nichts —
    der Eintrag muss auf das Programm darin zeigen.
    """
    import sys as _sys

    gewaehlt = _sys.platform if plattform is None else plattform
    if gewaehlt == "darwin":
        return pfad / "Contents" / "MacOS" / APP_NAME
    if gewaehlt.startswith("win"):
        return pfad / f"{APP_NAME}.exe"
    return pfad / APP_NAME


# -- macOS --------------------------------------------------------------------

#: Name des ausführbaren Starters im Bündel. Muss dem ``CFBundleExecutable``
#: entsprechen — heißt die Datei anders, findet macOS sie nicht und meldet
#: „the application cannot be opened because its executable is missing".
MAC_STARTERNAME = APP_NAME

#: Ordner, in dem die Bündel liegen. Im Benutzerverzeichnis, damit keine
#: Administratorrechte nötig sind — und weil die App-Ansicht dort nachsieht.
MAC_ANWENDUNGSORDNER = "Applications"





def mac_buendel(basis: Path | None = None) -> Path:
    """Der Pfad des App-Bündels."""
    ordner = basis if basis is not None else Path.home() / MAC_ANWENDUNGSORDNER
    return ordner / f"{APP_NAME}.app"


def mac_starter_pfad(basis: Path | None = None) -> Path:
    """Wo das Startskript im Bündel liegt."""
    return mac_buendel(basis) / "Contents" / "MacOS" / MAC_STARTERNAME


def mac_plist_pfad(basis: Path | None = None) -> Path:
    """Wo die ``Info.plist`` liegt."""
    return mac_buendel(basis) / "Contents" / "Info.plist"


# -- Linux --------------------------------------------------------------------

#: Größen, die in den ``hicolor``-Symbolbaum wandern. Die Liste folgt dem, was
#: ``hicolor`` kennt: **1024 fehlt dort**, und ein Verzeichnis dafür würde von der
#: Symbolsuche nie gelesen. Fehlende Zwischengrößen sind unkritisch — die Suche nimmt
#: die nächstgelegene.
LINUX_SYMBOLGROESSEN = (16, 24, 32, 48, 64, 128, 256, 512)

#: Name der Eintragsdatei. Die Spezifikation verlangt einen gültigen D-Bus-Namen,
#: also mindestens einen Punkt — deshalb die Kennung und nicht „zeiterfassung".
LINUX_DATEINAME = f"{BUNDLE_ID}.desktop"

#: Was Qt unter Wayland als App-Kennung meldet. Muss dem Dateinamen ohne Endung
#: entsprechen, sonst findet die Sitzung das Fenster nicht zum Eintrag.
LINUX_APP_KENNUNG = BUNDLE_ID

#: Version der Desktop-Entry-Spezifikation, mit der die Datei übereinstimmt — **nicht**
#: die Version dieses Programms.
LINUX_SPEZIFIKATIONSVERSION = "1.5"

#: Suchbegriffe für die Anwendungsübersicht. GNOME durchsucht Name, ``Keywords`` und
#: ``GenericName`` — die Beschreibung dagegen nicht.
LINUX_SUCHBEGRIFFE = (
    "Zeit",
    "Zeiterfassung",
    "Arbeitszeit",
    "Stempeluhr",
    "Stunden",
    "Projekt",
    "Urlaub",
)


def linux_datenordner() -> Path:
    """``$XDG_DATA_HOME`` mit der Vorgabe ``~/.local/share``.

    Die XDG-Regel ist ausdrücklich: Eine leere Variable zählt wie eine fehlende.
    """
    gesetzt = os.environ.get("XDG_DATA_HOME", "").strip()
    if gesetzt:
        return Path(gesetzt)
    return Path.home() / ".local" / "share"


def linux_eintragsdatei() -> Path:
    """Wo die ``.desktop``-Datei liegt."""
    return linux_datenordner() / "applications" / LINUX_DATEINAME


def linux_symbolpfad(kante: int) -> Path:
    """Wo das Symbol einer Größe im ``hicolor``-Baum liegt."""
    return linux_datenordner() / "icons" / "hicolor" / f"{kante}x{kante}" / "apps" / f"{APP_ID}.png"


def linux_eintrag(*, ausfuehrbar: Path, kommentar: str) -> str:
    """Der Inhalt der ``.desktop``-Datei.

    ``Exec`` bekommt den **vollen Pfad**. Das ist die wichtigste Zeile: Die grafische
    Sitzung baut ihren Suchpfad selbst zusammen und hat ``~/.local/bin`` meist nicht
    dabei — stünde hier nur der Programmname, würde der Eintrag angezeigt und beim
    Anklicken lautlos nichts tun.

    Ein Feldcode wie ``%U`` gehört **nicht** ans Ende: Der ist für Dateiöffner
    gedacht, und die Anwendung nimmt keine Dateien entgegen.
    """
    return "\n".join(
        [
            "[Desktop Entry]",
            "Type=Application",
            f"Version={LINUX_SPEZIFIKATIONSVERSION}",
            f"Name={APP_NAME}",
            f"Comment={kommentar}",
            f"Exec={desktop_argument(ausfuehrbar)}",
            # Fehlt das Ziel, blendet die Sitzung den Eintrag aus. Ohne diese Zeile
            # bliebe nach einem Entfernen ein Eintrag stehen, der nichts tut.
            f"TryExec={desktop_argument(ausfuehrbar)}",
            f"Icon={APP_ID}",
            "Terminal=false",
            "Categories=Office;ProjectManagement;",
            f"Keywords={';'.join(LINUX_SUCHBEGRIFFE)};",
            "StartupNotify=true",
            # Ohne diese Zuordnung erscheint beim Start ein zweites, generisches
            # Symbol in der Leiste.
            f"StartupWMClass={APP_NAME}",
            "",
        ]
    )


def desktop_argument(pfad: Path) -> str:
    """Formatiert einen Pfad als Argument für eine ``.desktop``-Datei.

    Es gibt dort keine Shell, die Anführungszeichen auflösen könnte — sie sind
    deshalb Teil der Angabe und **müssen** gesetzt werden, sobald der Pfad ein
    Leerzeichen enthält. Innerhalb der Anführungszeichen sind Backslash,
    Anführungszeichen, Backtick und Dollar zu maskieren.
    """
    text = str(pfad)
    if not any(zeichen in text for zeichen in ' \t"\'\\<>~|&;$*?#()'):
        return text

    maskiert = text.replace("\\", "\\\\").replace('"', '\\"')
    maskiert = maskiert.replace("`", "\\`").replace("$", "\\$")
    return f'"{maskiert}"'
