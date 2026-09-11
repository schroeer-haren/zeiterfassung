"""Autostart für macOS, Windows und Linux.

Die Anwendung muss nicht mit dem Betriebssystem starten — sie ist auch ohne
Autostart vollständig benutzbar. Dieses Modul ist deshalb eigenständig: Es kennt
weder die Oberfläche noch die Einstellungen und wird von niemandem vorausgesetzt.

**Die Inhalte kommen aus** :mod:`zeiterfassung.services.autostart_inhalt`. Hier
steht nur, wohin sie gehören und wie sie an- und abgeschaltet werden. Dadurch
bleibt die Textbauerei plattformunabhängig prüfbar, und dieses Modul beschränkt
sich auf das, was wirklich Systemberührung ist.

**Der Zustand wird immer beim System erfragt** (Datei da? Registry-Eintrag da?)
und niemals aus den Einstellungen abgeleitet. Sonst driftet beides auseinander,
sobald jemand die Datei von Hand löscht — und die Einstellungsseite zeigte einen
Autostart an, den es nicht mehr gibt.

Alle Fehler der Systemaufrufe werden zu :class:`~zeiterfassung.domain.fehler.
DomaenenFehler` mit einer verständlichen deutschen Meldung. Die Oberfläche muss
dadurch nichts über ``launchctl``, ``winreg`` oder ``.desktop``-Dateien wissen.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from zeiterfassung.domain.fehler import DomaenenFehler
from zeiterfassung.konstanten import BUNDLE_ID
from zeiterfassung.pfade import stelle_sicher
from zeiterfassung.services import autostart_inhalt

__all__ = [
    "LABEL_MACOS",
    "NAME_LINUX",
    "SCHLUESSEL_WINDOWS",
    "WERT_WINDOWS",
    "AutostartBackend",
    "KeinAutostart",
    "LinuxAutostart",
    "MacAutostart",
    "WindowsAutostart",
    "backend",
    "ermittle_programm",
    "ist_gebuendelt",
]

_LOG = logging.getLogger(__name__)

#: Name des LaunchAgents unter macOS. Umgekehrte Domain-Schreibweise, wie sie
#: ``launchd`` erwartet — dieselbe Kennung, unter der die Anwendung auch sonst
#: beim System auftritt.
LABEL_MACOS = BUNDLE_ID

#: Anzeigename des Eintrags unter Linux und Windows.
NAME_LINUX = "Zeiterfassung"

#: Dateiname des Freedesktop-Eintrags unter ``~/.config/autostart``.
DATEINAME_LINUX = "zeiterfassung.desktop"

#: Wertname unter ``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run``.
WERT_WINDOWS = "Zeiterfassung"

#: Registry-Schlüssel für den Autostart des angemeldeten Benutzers.
SCHLUESSEL_WINDOWS = r"Software\Microsoft\Windows\CurrentVersion\Run"

#: Name des Moduls, das ohne Launcher gestartet wird.
MODUL = "zeiterfassung"


class AutostartBackend(Protocol):
    """Was jede Umsetzung können muss.

    Die Schnittstelle ist absichtlich klein: an-, abschalten und nachsehen, ob
    der Eintrag da ist. Wie das im Einzelnen geschieht — Datei, Plist oder
    Registry — geht die Oberfläche nichts an.
    """

    def ist_aktiv(self) -> bool:
        """Fragt das System, ob der Autostart gerade eingerichtet ist."""
        ...

    def aktiviere(self, programm: Path, argumente: Sequence[str]) -> None:
        """Richtet den Autostart ein — auch mehrfach aufrufbar."""
        ...

    def deaktiviere(self) -> None:
        """Entfernt den Autostart. Ein fehlender Eintrag ist kein Fehler."""
        ...

    @property
    def beschreibung(self) -> str:
        """Wie der Eintrag heißt, in der Sprache des jeweiligen Systems."""
        ...


def backend(plattform: str | None = None) -> AutostartBackend:
    """Wählt die Umsetzung passend zur Plattform.

    Ohne Angabe gilt :data:`sys.platform`. Der Parameter ist für die Tests da:
    Auf einem macOS-Rechner lässt sich sonst nicht prüfen, was unter Linux oder
    Windows gewählt würde.
    """
    gewaehlt = sys.platform if plattform is None else plattform
    if gewaehlt == "darwin":
        return MacAutostart()
    if gewaehlt.startswith("win"):
        return WindowsAutostart()
    if gewaehlt.startswith("linux"):
        return LinuxAutostart()
    return KeinAutostart()


def ermittle_programm(
    executable: str | os.PathLike[str] | None = None,
) -> tuple[Path, list[str]]:
    """Findet das Startkommando der eigenen Anwendung.

    **Nicht** über :func:`shutil.which`: Der Suchpfad des angemeldeten Prozesses
    enthält unter macOS mit zsh meist kein ``~/.local/bin``, und dann würde ein
    vorhandenes Programm nicht gefunden. Verlässlich ist der Blick neben den
    laufenden Interpreter: ``uv`` und ``pipx`` legen den Launcher genau dorthin,
    wo auch das ``python`` liegt, mit dem die Anwendung gerade läuft.

    Fehlt der Launcher — etwa im Quellbaum oder in einer Umgebung ohne
    ``gui-scripts`` —, wird der Interpreter selbst gestartet und die Anwendung
    als Modul aufgerufen. Beide Wege führen zum selben Programm.

    **In einem gebündelten Programm entfällt beides.** Dort zeigt
    ``sys.executable`` auf die Anwendung selbst; es gibt keinen Interpreter
    daneben und nichts als Modul aufzurufen. Wichtig ist vor allem, dass **keine
    Argumente** angehängt werden: Das eingefrorene Programm würde ``-m`` als
    Dateinamen deuten, und der Fehler träte beim Anmelden auf, wo niemand ihn
    sieht.
    """
    if ist_gebuendelt():
        laufend = Path(executable) if executable is not None else Path(sys.executable)
        return laufend, []

    interpret = Path(executable) if executable is not None else Path(sys.executable)

    for name in _launcher_namen():
        launcher = interpret.parent / name
        if launcher.exists():
            return launcher, []

    # ``-m zeiterfassung`` statt eines festen Skriptpfads: So bleibt der Aufruf
    # auch dann gültig, wenn die Anwendung als Paket installiert ist.
    return interpret, ["-m", MODUL]


def ist_gebuendelt() -> bool:
    """Sagt, ob der Code aus einem PyInstaller-Bündel läuft.

    ``sys.frozen`` setzt der Bootloader, ``sys._MEIPASS`` ist der Ordner mit den
    entpackten Teilen. Beide Merkmale gemeinsam sind eindeutig — ``frozen`` allein
    setzen auch andere Werkzeuge.
    """
    return bool(getattr(sys, "frozen", False)) and hasattr(sys, "_MEIPASS")


def _launcher_namen() -> tuple[str, ...]:
    """Wie der Launcher neben dem Interpreter heißt.

    Unter Windows erzeugt ``gui-scripts`` eine ``.exe``; der Namenszusatz wird
    deshalb zuerst probiert, der name ohne Zusatz bleibt als Rückfall.
    """
    if os.name == "nt":
        return (f"{MODUL}.exe", MODUL)
    return (MODUL,)


class KeinAutostart:
    """Leere Umsetzung für Systeme ohne bekannten Autostart.

    Sie wirft nicht, sondern tut nichts. Auf einem unbekannten System soll die
    Anwendung starten und bedienbar bleiben; die Einstellungsseite zeigt dann
    eben „nicht unterstützt" an, statt eine Fehlermeldung zu produzieren.
    """

    @property
    def beschreibung(self) -> str:
        return "Autostart wird auf diesem System nicht unterstützt"

    def ist_aktiv(self) -> bool:
        return False

    def aktiviere(self, programm: Path, argumente: Sequence[str]) -> None:
        """Tut nichts — es gibt kein System, das den Eintrag aufnehmen könnte."""

    def deaktiviere(self) -> None:
        """Tut nichts — es gibt nichts zu entfernen."""


class MacAutostart:
    """Anmeldeobjekt als LaunchAgent unter ``~/Library/LaunchAgents``.

    Der Agent wird über ``launchctl bootstrap user/<uid> <pfad>`` geladen —
    **nicht** über die früher übliche Domäne ``gui/<uid>``: Die schlägt auf
    aktuellen macOS-Fassungen fehl. Entladen wird über die Kennung
    (``bootout user/<uid>/<label>``), weil das auch dann funktioniert, wenn die
    Plist-Datei bereits verschwunden ist.
    """

    def __init__(self, plist_pfad: Path | None = None) -> None:
        self._plist_pfad = (
            Path(plist_pfad)
            if plist_pfad is not None
            else Path.home() / "Library" / "LaunchAgents" / f"{LABEL_MACOS}.plist"
        )

    @property
    def pfad(self) -> Path:
        """Die Datei, die den Autostart ausmacht."""
        return self._plist_pfad

    @property
    def beschreibung(self) -> str:
        return "Anmeldeobjekt (macOS)"

    def inhalt(self, programm: Path, argumente: Sequence[str]) -> str:
        """Der Plist-Inhalt, der geschrieben würde."""
        return autostart_inhalt.launch_agent_plist(
            programm=programm, argumente=argumente, label=LABEL_MACOS
        )

    def ist_aktiv(self) -> bool:
        """Ob die Plist-Datei existiert — genau das ist der Autostart."""
        try:
            return self._plist_pfad.exists()
        except OSError as fehler:
            raise DomaenenFehler(
                f"Der Autostart-Eintrag {self._plist_pfad} ließ sich nicht prüfen: {fehler}"
            ) from fehler

    def aktiviere(self, programm: Path, argumente: Sequence[str]) -> None:
        """Schreibt die Plist und lädt den Agent.

        Die Datei wird zuerst geschrieben und danach geladen: Das Entladen einer
        bereits laufenden Fassung gelingt auch dann, wenn die Datei schon
        ersetzt wurde, und beim ersten Aktivieren ist gar nichts geladen.
        """
        self._schreibe(self.inhalt(programm, argumente))
        # Ein eventuell geladener Agent verhindert das erneute Laden — deshalb
        # zuerst entladen. Beim ersten Mal ist der Dienst unbekannt, also wird
        # ein Fehler hier bewusst übergangen.
        self._entlade()
        ergebnis = self._rufe_launchctl(
            "bootstrap", f"user/{self._benutzer_id()}", str(self._plist_pfad)
        )
        if ergebnis.returncode != 0:
            raise DomaenenFehler(
                "Der Autostart ließ sich nicht einrichten. Der Eintrag liegt unter "
                f"{self._plist_pfad}, ist aber nicht geladen ({_ausgabe(ergebnis)})."
            )

    def deaktiviere(self) -> None:
        """Entlädt den Agent und löscht die Plist-Datei."""
        self._entlade()
        try:
            self._plist_pfad.unlink(missing_ok=True)
        except OSError as fehler:
            raise DomaenenFehler(
                f"Der Autostart-Eintrag {self._plist_pfad} ließ sich nicht löschen: {fehler}"
            ) from fehler

    # -- Innereien ------------------------------------------------------------

    def _schreibe(self, inhalt: str) -> None:
        try:
            stelle_sicher(self._plist_pfad)
            self._plist_pfad.write_text(inhalt, encoding="utf-8")
        except OSError as fehler:
            raise DomaenenFehler(
                f"Der Autostart-Eintrag {self._plist_pfad} ließ sich nicht schreiben: {fehler}"
            ) from fehler

    def _entlade(self) -> None:
        """Entlädt eine geladene Fassung. Fehler sind hier erwartet.

        Ist der Dienst nicht geladen, meldet ``launchctl`` einen Fehler —
        das ist der Normalfall beim ersten Aktivieren und beim Abschalten eines
        Autostarts, den es nie gab. Beides darf nicht als Störung erscheinen.
        """
        try:
            self._rufe_launchctl("bootout", f"user/{self._benutzer_id()}/{LABEL_MACOS}")
        except OSError as fehler:
            _LOG.debug("launchctl bootout nicht möglich: %s", fehler)

    def _rufe_launchctl(self, *argumente: str) -> subprocess.CompletedProcess:
        """Ruft ``launchctl`` auf. Eigene Methode, damit Tests sie ersetzen können."""
        try:
            return subprocess.run(
                ["launchctl", *argumente],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as fehler:
            raise DomaenenFehler(
                f"„launchctl“ ließ sich nicht ausführen: {fehler}"
            ) from fehler

    @staticmethod
    def _benutzer_id() -> int:
        return os.getuid()


class WindowsAutostart:
    """Eintrag in der Registry unter ``HKCU\\...\\Run``.

    Der Schlüssel gehört dem angemeldeten Benutzer; es sind keine
    Administratorrechte nötig. Der Wert ist der fertige Befehl aus
    :func:`~zeiterfassung.services.autostart_inhalt.windows_befehl`.
    """

    def __init__(self, wertname: str = WERT_WINDOWS) -> None:
        self._wertname = wertname

    @property
    def wertname(self) -> str:
        """Name des Registry-Werts."""
        return self._wertname

    @property
    def beschreibung(self) -> str:
        return "Autostart-Eintrag in der Registry (Windows)"

    def inhalt(self, programm: Path, argumente: Sequence[str]) -> str:
        """Der Befehl, der in die Registry geschrieben würde."""
        return autostart_inhalt.windows_befehl(programm=programm, argumente=argumente)

    def ist_aktiv(self) -> bool:
        """Ob der Registry-Wert vorhanden ist."""
        winreg = _winreg()
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SCHLUESSEL_WINDOWS) as schluessel:
                wert, _ = winreg.QueryValueEx(schluessel, self._wertname)
        except FileNotFoundError:
            # Weder Schlüssel noch Wert vorhanden — der Normalfall ohne Autostart.
            return False
        except OSError as fehler:
            raise DomaenenFehler(
                f"Der Autostart-Eintrag ließ sich nicht prüfen: {fehler}"
            ) from fehler
        return bool(wert)

    def aktiviere(self, programm: Path, argumente: Sequence[str]) -> None:
        winreg = _winreg()
        try:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, SCHLUESSEL_WINDOWS, 0, winreg.KEY_SET_VALUE
            ) as schluessel:
                winreg.SetValueEx(
                    schluessel,
                    self._wertname,
                    0,
                    winreg.REG_SZ,
                    self.inhalt(programm, argumente),
                )
        except OSError as fehler:
            raise DomaenenFehler(
                f"Der Autostart ließ sich nicht eintragen: {fehler}"
            ) from fehler

    def deaktiviere(self) -> None:
        winreg = _winreg()
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, SCHLUESSEL_WINDOWS, 0, winreg.KEY_SET_VALUE
            ) as schluessel:
                winreg.DeleteValue(schluessel, self._wertname)
        except FileNotFoundError:
            # Schon weg — genau das war das Ziel.
            return
        except OSError as fehler:
            raise DomaenenFehler(
                f"Der Autostart ließ sich nicht entfernen: {fehler}"
            ) from fehler


class LinuxAutostart:
    """Freedesktop-Eintrag unter ``~/.config/autostart``.

    ``XDG_CONFIG_HOME`` wird bewusst nicht ausgewertet: Der Autostart-Ordner
    liegt bei allen gängigen Arbeitsumgebungen an dieser Stelle, und ein
    abweichend gesetzter Wert führte nur dazu, dass der Eintrag dort landete, wo
    ihn niemand erwartet.
    """

    def __init__(self, desktop_pfad: Path | None = None) -> None:
        self._desktop_pfad = (
            Path(desktop_pfad)
            if desktop_pfad is not None
            else Path.home() / ".config" / "autostart" / DATEINAME_LINUX
        )

    @property
    def pfad(self) -> Path:
        """Die Datei, die den Autostart ausmacht."""
        return self._desktop_pfad

    @property
    def beschreibung(self) -> str:
        return "Autostart-Eintrag (Linux)"

    def inhalt(self, programm: Path, argumente: Sequence[str]) -> str:
        """Der Inhalt der ``.desktop``-Datei, die geschrieben würde."""
        return autostart_inhalt.desktop_eintrag(
            programm=programm, argumente=argumente, name=NAME_LINUX
        )

    def ist_aktiv(self) -> bool:
        try:
            return self._desktop_pfad.exists()
        except OSError as fehler:
            raise DomaenenFehler(
                f"Der Autostart-Eintrag {self._desktop_pfad} ließ sich nicht prüfen: {fehler}"
            ) from fehler

    def aktiviere(self, programm: Path, argumente: Sequence[str]) -> None:
        try:
            stelle_sicher(self._desktop_pfad)
            self._desktop_pfad.write_text(
                self.inhalt(programm, argumente), encoding="utf-8"
            )
        except OSError as fehler:
            raise DomaenenFehler(
                f"Der Autostart-Eintrag {self._desktop_pfad} ließ sich nicht schreiben: "
                f"{fehler}"
            ) from fehler

    def deaktiviere(self) -> None:
        try:
            self._desktop_pfad.unlink(missing_ok=True)
        except OSError as fehler:
            raise DomaenenFehler(
                f"Der Autostart-Eintrag {self._desktop_pfad} ließ sich nicht löschen: "
                f"{fehler}"
            ) from fehler


def _winreg():
    """Importiert ``winreg`` erst bei Bedarf.

    Das Modul gibt es nur unter Windows; ein Import am Dateianfang würde den
    Autostart auf allen anderen Systemen unbenutzbar machen — auch auf macOS,
    wo die Umsetzung nur ausgewählt und beschrieben, aber nie ausgeführt wird.
    """
    try:
        import winreg
    except ImportError as fehler:  # pragma: no cover — nur außerhalb von Windows
        raise DomaenenFehler(
            "Der Autostart über die Registry gibt es nur unter Windows."
        ) from fehler
    return winreg


def _ausgabe(ergebnis: subprocess.CompletedProcess) -> str:
    """Die Fehlerausgabe eines Systemaufrufs, kurz und lesbar."""
    text = (ergebnis.stderr or ergebnis.stdout or "").strip()
    return text.splitlines()[-1] if text else f"Rückgabewert {ergebnis.returncode}"
