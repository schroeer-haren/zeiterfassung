"""Die Anwendung in die Systemsuche eintragen — macOS, Windows, Linux.

Ein Kommando im Suchpfad findet keine Systemsuche. Spotlight durchsucht seinen
Index, die Windows-Suche das Startmenü, GNOME die ``.desktop``-Einträge — und
``~/.local/bin`` kommt in keinem davon vor. Dieses Modul legt an, was dort erwartet
wird: ein App-Bündel, eine Verknüpfung, eine Desktopdatei.

**Die Inhalte kommen aus** :mod:`zeiterfassung.services.verknuepfung_inhalt`. Hier
steht nur, wohin sie gehören und wie sie angemeldet werden. Dadurch bleibt die
Textbauerei plattformunabhängig prüfbar, und dieses Modul beschränkt sich auf das,
was wirklich Systemberührung ist — wie beim Autostart.

**Der Zustand wird immer beim System erfragt** (Datei da?) und niemals aus einer
Einstellung abgeleitet. Sonst driftet beides auseinander, sobald jemand das Bündel
von Hand löscht — und die Einstellungsseite zeigte einen Eintrag an, den es nicht
mehr gibt.

Alle Fehler der Systemaufrufe werden zu :class:`~zeiterfassung.domain.fehler.
DomaenenFehler` mit einer verständlichen deutschen Meldung. Die Oberfläche muss
dadurch nichts über ``launchd``, PowerShell oder ``.desktop``-Dateien wissen.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Protocol

from zeiterfassung.domain.fehler import DomaenenFehler
from zeiterfassung.konstanten import APP_ID, APP_NAME
from zeiterfassung.pfade import RESSOURCEN
from zeiterfassung.services import verknuepfung_inhalt

__all__ = [
    "MAC_LSREGISTER",
    "VerknuepfungBackend",
    "KeineVerknuepfung",
    "LinuxVerknuepfung",
    "MacVerknuepfung",
    "WindowsVerknuepfung",
    "backend",
]

_LOG = logging.getLogger(__name__)

#: Das Werkzeug, mit dem macOS neue Bündel in seine Datenbank aufnimmt. Der Pfad ist
#: nicht im Suchpfad, deshalb steht er hier vollständig.
MAC_LSREGISTER = (
    "/System/Library/Frameworks/CoreServices.framework/Frameworks/"
    "LaunchServices.framework/Support/lsregister"
)


class VerknuepfungBackend(Protocol):
    """Was jede Umsetzung können muss.

    Absichtlich klein: einrichten, entfernen, nachsehen und sagen, wo es liegt.
    Wie das im Einzelnen geschieht — Bündel, Verknüpfung oder Desktopdatei — geht
    die Oberfläche nichts an.
    """

    def ist_eingerichtet(self) -> bool:
        """Fragt das System, ob der Eintrag gerade besteht."""
        ...

    def richte_ein(self, ausfuehrbar: Path) -> None:
        """Legt den Eintrag an — auch mehrfach aufrufbar."""
        ...

    def entferne(self) -> None:
        """Entfernt den Eintrag. Ein fehlender Eintrag ist kein Fehler."""
        ...

    @property
    def ort(self) -> Path:
        """Wo der Eintrag liegt."""
        ...

    @property
    def beschreibung(self) -> str:
        """Wie der Eintrag heißt, in der Sprache des jeweiligen Systems."""
        ...


def backend(plattform: str | None = None) -> VerknuepfungBackend:
    """Wählt die Umsetzung passend zur Plattform.

    Ohne Angabe gilt :data:`sys.platform`. Der Parameter ist für die Tests da: Auf
    einem macOS-Rechner lässt sich sonst nicht prüfen, was unter Linux oder Windows
    gewählt würde.
    """
    gewaehlt = sys.platform if plattform is None else plattform
    if gewaehlt == "darwin":
        return MacVerknuepfung()
    if gewaehlt.startswith("win"):
        return WindowsVerknuepfung()
    if gewaehlt.startswith("linux"):
        return LinuxVerknuepfung()
    return KeineVerknuepfung()


def _symbol_quelldatei() -> Path:
    """Die Symboldatei, die in den Eintrag kopiert wird.

    Kopiert wird aus den Paketdaten — nicht per Pfad verwiesen: Das Bündel liegt im
    Benutzerverzeichnis, die Paketdaten liegen im Werkzeugverzeichnis, und das räumt
    ein ``uv tool uninstall`` weg.
    """
    name = "icon.icns" if sys.platform == "darwin" else "icon.ico"
    quelle = RESSOURCEN / name
    if not quelle.is_file():
        # Ohne Symbol ist der Eintrag immer noch brauchbar — er bekommt dann das
        # Standardsymbol. Ein Abbruch wäre unverhältnismäßig.
        _LOG.warning("Symbol %s nicht gefunden, der Eintrag bekommt das Standardsymbol", quelle)
        return RESSOURCEN / "icon.png"
    return quelle


class MacVerknuepfung:
    """Ein App-Bündel unter ``~/Applications``.

    Ohne Administratorrechte möglich, und Spotlights App-Ansicht durchsucht diesen
    Ordner. Ein Bündel irgendwo im Projektbaum würde zwar auch gefunden, aber nicht
    in der App-Ansicht erscheinen — beide Wege sollen denselben Ort sehen.
    """

    def __init__(self, basis: Path | None = None) -> None:
        self._basis = basis

    @property
    def ort(self) -> Path:
        return verknuepfung_inhalt.mac_buendel(self._basis)

    @property
    def beschreibung(self) -> str:
        return f"App-Bündel unter {self.ort.parent}"

    def ist_eingerichtet(self) -> bool:
        # Beide Teile müssen da sein: Ohne Info.plist ist das Bündel unbrauchbar,
        # ohne Starter startet es nicht.
        return (
            verknuepfung_inhalt.mac_plist_pfad(self._basis).is_file()
            and verknuepfung_inhalt.mac_starter_pfad(self._basis).is_file()
        )

    def richte_ein(self, ausfuehrbar: Path) -> None:
        from zeiterfassung import __version__

        buendel = self.ort
        starter_pfad = verknuepfung_inhalt.mac_starter_pfad(self._basis)
        plist_pfad = verknuepfung_inhalt.mac_plist_pfad(self._basis)

        # Ein vorhandenes Bündel wird zuerst entfernt: Läge eine ältere Fassung
        # daneben, könnte macOS auf die falsche stoßen (gleiche Kennung, andere Datei).
        if buendel.exists():
            shutil.rmtree(buendel)

        starter_pfad.parent.mkdir(parents=True, exist_ok=True)
        starter_pfad.write_text(
            verknuepfung_inhalt.mac_starter(ausfuehrbar=ausfuehrbar), encoding="utf-8"
        )
        # Ohne Ausführungsrecht startet das Bündel nicht — und zwar ohne Meldung.
        starter_pfad.chmod(0o755)

        plist_pfad.write_text(
            verknuepfung_inhalt.mac_info_plist(
                name=APP_NAME,
                version=__version__,
                ausfuehrbar=verknuepfung_inhalt.MAC_STARTERNAME,
            ),
            encoding="utf-8",
        )

        symbol = verknuepfung_inhalt.mac_symbol_pfad(self._basis)
        symbol.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(_symbol_quelldatei(), symbol)

        self._melde_an()

    def entferne(self) -> None:
        buendel = self.ort
        if buendel.exists():
            shutil.rmtree(buendel)
        self._melde_ab()

    # -- Anmeldung bei LaunchServices -----------------------------------------

    def _lsregister(self, *argumente: str) -> None:
        """Ruft ``lsregister`` auf, wenn es vorhanden ist.

        Fehlt das Werkzeug, ist das kein Fehler: macOS nimmt neue Bündel im
        Benutzerordner von selbst auf, es dauert nur wenige Sekunden länger.
        """
        if not Path(MAC_LSREGISTER).is_file():
            return
        try:
            subprocess.run(
                [MAC_LSREGISTER, *argumente],
                capture_output=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as fehler:
            _LOG.warning("lsregister %s fehlgeschlagen: %s", argumente, fehler)

    def _melde_an(self) -> None:
        self._lsregister("-f", str(self.ort))

    def _melde_ab(self) -> None:
        self._lsregister("-gc")


class WindowsVerknuepfung:
    """Eine Verknüpfung im Startmenü des angemeldeten Benutzers.

    Kein Administratorrecht nötig, und das Startmenü zählt diesen Ordner unmittelbar
    auf — es braucht dafür keinen Suchindex. Dasselbe Verfahren benutzen die
    Benutzer-Installer von VS Code und Chrome.
    """

    def __init__(self, ordner: Path | None = None) -> None:
        self._ordner = ordner

    @property
    def ort(self) -> Path:
        return verknuepfung_inhalt.windows_verknuepfung(self._ordner)

    @property
    def beschreibung(self) -> str:
        return "Verknüpfung im Startmenü"

    def ist_eingerichtet(self) -> bool:
        return self.ort.is_file()

    def richte_ein(self, ausfuehrbar: Path) -> None:
        self.ort.parent.mkdir(parents=True, exist_ok=True)

        skript = verknuepfung_inhalt.windows_skript()
        umgebung = verknuepfung_inhalt.windows_umgebung(
            verknuepfung=self.ort,
            ziel=ausfuehrbar,
            symbol=self._symbol_ziel(ausfuehrbar),
            beschreibung="Arbeitszeit erfassen und auswerten",
        )
        self._powershell(skript, umgebung)
        self._melde()

    def entferne(self) -> None:
        self.ort.unlink(missing_ok=True)
        _windows_shell_benachrichtigen(self.ort, angelegt=False)

    def _symbol_ziel(self, ausfuehrbar: Path) -> Path | None:
        """Kopiert das Symbol neben die Daten und gibt den Pfad zurück.

        **Nicht** in das Werkzeugverzeichnis: Das räumt ein ``uv tool uninstall``
        weg, und die Verknüpfung stünde danach ohne Symbol da.
        """
        from zeiterfassung.pfade import datenverzeichnis, stelle_sicher

        quelle = _symbol_quelldatei()
        if not quelle.is_file():
            return None
        ziel = stelle_sicher(datenverzeichnis() / quelle.name)
        try:
            shutil.copy2(quelle, ziel)
        except OSError as fehler:
            _LOG.warning("Symbol konnte nicht kopiert werden: %s", fehler)
            return None
        return ziel

    def _powershell(self, skript: str, umgebung: dict[str, str]) -> None:
        """Führt das Skript aus und reicht die Werte über die Umgebung durch.

        ``-EncodedCommand`` statt eines Skriptpfads: Damit wird der Text nicht ein
        zweites Mal von der Kommandozeile geparst, und Umlaute wie Anführungszeichen
        kommen unverändert an.
        """
        programm = _powershell_pfad()
        if programm is None:
            raise DomaenenFehler(
                "Die PowerShell wurde nicht gefunden. Ohne sie lässt sich die "
                "Verknüpfung im Startmenü nicht anlegen."
            )

        try:
            ergebnis = subprocess.run(
                [
                    str(programm),
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-EncodedCommand",
                    verknuepfung_inhalt.windows_kodiere(skript),
                ],
                env={**os.environ, **umgebung},
                capture_output=True,
                text=True,
                timeout=120,
                # Ohne dieses Merkmal blitzte ein Konsolenfenster auf — die
                # Anwendung selbst hat ja keines.
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired) as fehler:
            raise DomaenenFehler(f"Die Verknüpfung ließ sich nicht anlegen: {fehler}") from fehler

        if ergebnis.returncode != 0:
            meldung = (ergebnis.stderr or ergebnis.stdout or "").strip()
            raise DomaenenFehler(meldung or "Die Verknüpfung ließ sich nicht anlegen.")

    def _melde(self) -> None:
        _windows_shell_benachrichtigen(self.ort, angelegt=True)


def _powershell_pfad() -> Path | None:
    """Findet die PowerShell.

    Vollständig statt über den Suchpfad: ``powershell.exe`` liegt im Systemordner,
    und der Suchpfad eines gestarteten Prozesses ist nicht immer verlässlich.
    """
    system = os.environ.get("SystemRoot", r"C:\Windows")
    kandidat = Path(system) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if kandidat.is_file():
        return kandidat
    return None


def _windows_shell_benachrichtigen(pfad: Path, *, angelegt: bool) -> None:
    """Sagt dem Explorer, dass sich etwas geändert hat.

    Ohne diesen Anstoß bleibt die neue Verknüpfung je nach Windows-Fassung eine
    Weile unsichtbar. Schlägt der Aufruf fehl, ist das kein Grund abzubrechen — er
    beschleunigt nur.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        SHCNE_CREATE, SHCNE_DELETE = 0x00000002, 0x00000004
        SHCNF_PATH, SHCNF_FLUSH = 0x0005, 0x1000

        ctypes.windll.shell32.SHChangeNotify(
            SHCNE_CREATE if angelegt else SHCNE_DELETE,
            SHCNF_PATH | SHCNF_FLUSH,
            ctypes.c_wchar_p(str(pfad)),
            None,
        )
    except Exception as fehler:  # noqa: BLE001 — beschleunigt nur, bricht nichts
        _LOG.warning("SHChangeNotify fehlgeschlagen: %s", fehler)


class LinuxVerknuepfung:
    """Eine ``.desktop``-Datei im Anwendungsordner des Benutzers.

    Ausführbar machen ist nicht nötig — für einen Eintrag in der Übersicht genügt
    das Ablegen. Die Symbole liegen im ``hicolor``-Baum, damit die Übersicht sie in
    der passenden Größe findet.
    """

    def __init__(self, datenordner: Path | None = None) -> None:
        self._datenordner = datenordner

    def _daten(self) -> Path:
        if self._datenordner is not None:
            return self._datenordner
        return verknuepfung_inhalt.linux_datenordner()

    @property
    def ort(self) -> Path:
        return self._daten() / "applications" / verknuepfung_inhalt.LINUX_DATEINAME

    @property
    def beschreibung(self) -> str:
        return "Eintrag in der Anwendungsübersicht"

    def ist_eingerichtet(self) -> bool:
        return self.ort.is_file()

    def richte_ein(self, ausfuehrbar: Path) -> None:
        self.ort.parent.mkdir(parents=True, exist_ok=True)
        self.ort.write_text(
            verknuepfung_inhalt.linux_eintrag(
                ausfuehrbar=ausfuehrbar,
                kommentar="Arbeitszeit erfassen und auswerten",
            ),
            encoding="utf-8",
        )
        self._lege_symbole_ab()
        self._melde()

    def entferne(self) -> None:
        self.ort.unlink(missing_ok=True)
        for kante in verknuepfung_inhalt.LINUX_SYMBOLGROESSEN:
            (self._symbolpfad(kante)).unlink(missing_ok=True)
        self._melde()

    def _symbolpfad(self, kante: int) -> Path:
        return (
            self._daten()
            / "icons"
            / "hicolor"
            / f"{kante}x{kante}"
            / "apps"
            / f"{APP_ID}.png"
        )

    def _lege_symbole_ab(self) -> None:
        """Kopiert die Symbole in den ``hicolor``-Baum.

        Der Dateiname muss dem ``Icon=``-Eintrag entsprechen — die Übersicht sucht
        dort nach ``zeiterfassung.png``.
        """
        for kante in verknuepfung_inhalt.LINUX_SYMBOLGROESSEN:
            quelle = RESSOURCEN / f"icon_{kante}.png"
            if not quelle.is_file():
                continue
            ziel = self._symbolpfad(kante)
            ziel.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(quelle, ziel)

    def _melde(self) -> None:
        """Stößt die Caches an — mehr nicht.

        Die Übersichten überwachen ihre Ordner selbst und übernehmen neue Einträge
        nach wenigen Sekunden. Fehlt eines der Werkzeuge, ist das kein Fehler.
        """
        ordner = str(self.ort.parent)
        for befehl in (
            ["update-desktop-database", ordner],
            ["gtk-update-icon-cache", "-f", "-t", str(self._daten() / "icons" / "hicolor")],
        ):
            if shutil.which(befehl[0]) is None:
                continue
            try:
                subprocess.run(befehl, capture_output=True, timeout=30, check=False)
            except (OSError, subprocess.TimeoutExpired) as fehler:
                _LOG.warning("%s fehlgeschlagen: %s", befehl[0], fehler)


class KeineVerknuepfung:
    """Für Systeme, die keine der drei Umsetzungen kennen.

    Die Anwendung bleibt über ihr Kommando benutzbar; nur der Eintrag in der Suche
    entfällt.
    """

    @property
    def ort(self) -> Path:
        return Path()

    @property
    def beschreibung(self) -> str:
        return "Auf diesem System nicht verfügbar"

    def ist_eingerichtet(self) -> bool:
        return False

    def richte_ein(self, ausfuehrbar: Path) -> None:
        raise DomaenenFehler(
            "Auf diesem System lässt sich die Anwendung nicht in die Suche eintragen. "
            "Sie bleibt über das Kommando „zeiterfassung“ startbar."
        )

    def entferne(self) -> None:
        return None
