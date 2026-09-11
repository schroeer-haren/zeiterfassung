"""Plattformübergreifende Pfade der Anwendung.

Alle Verzeichnisse kommen aus :mod:`platformdirs`. Damit gibt es keine eigenen
Fallunterscheidungen für macOS, Linux und Windows, und die Pfade folgen den
Gepflogenheiten des jeweiligen Systems:

* macOS: ``~/Library/Application Support/Zeiterfassung``
* Linux: ``~/.local/share/Zeiterfassung``
* Windows: das Anwendungsdaten-Verzeichnis des angemeldeten Benutzers

Das Datenverzeichnis ist umstellbar (siehe :mod:`zeiterfassung.config`). Alle
Funktionen, die davon abhängen, nehmen deshalb ein optionales ``basis``
entgegen: Ohne Angabe gilt das Standardverzeichnis der Plattform, mit Angabe
das übergebene Verzeichnis.
"""

from __future__ import annotations

import sys
from pathlib import Path

import platformdirs

from zeiterfassung.konstanten import (
    APP_NAME,
    BACKUP_ORDNER,
    CONFIG_DATEINAME,
    DB_DATEINAME,
    LOG_DATEINAME,
)

__all__ = [
    "backup_verzeichnis",
    "beschreibe_plattform",
    "config_pfad",
    "datenbank_pfad",
    "datenverzeichnis",
    "log_pfad",
    "stelle_sicher",
]


#: Die Paketdaten mit den Symbolen. Bewusst hier und nicht in ``ui/symbole``: Auch
#: die Systemhüllen brauchen den Pfad — ein App-Bündel und eine Verknüpfung bekommen
#: ihr Symbol aus denselben Dateien —, und ``system/`` soll nichts aus ``ui/``
#: importieren.
RESSOURCEN = Path(__file__).resolve().parent / "ressourcen"


def datenverzeichnis() -> Path:
    """Das Standard-Datenverzeichnis der Anwendung.

    Das ist der Ausgangspunkt aller anderen Pfade: Datenbank, Backups, Log und
    die Bootstrap-Konfiguration liegen hier, solange der Ordner nicht über die
    ``config.json`` umgestellt wurde.

    ``appauthor=False`` und ``roaming=True`` sind für Windows wichtig: Ohne sie
    hängt platformdirs den Anwendungsnamen ein zweites Mal an und legt die Daten
    unter ``%LOCALAPPDATA%`` statt unter ``%APPDATA%`` ab. Auf macOS und Linux
    ändern beide Angaben nichts.
    """
    return Path(platformdirs.user_data_dir(APP_NAME, appauthor=False, roaming=True))


def datenbank_pfad(basis: Path | None = None) -> Path:
    """Pfad zur SQLite-Datenbank."""
    return _basis(basis) / DB_DATEINAME


def backup_verzeichnis(basis: Path | None = None) -> Path:
    """Ordner für die Datenbank-Sicherungen."""
    return _basis(basis) / BACKUP_ORDNER


def log_pfad(basis: Path | None = None) -> Path:
    """Pfad zur Logdatei."""
    return _basis(basis) / LOG_DATEINAME


def config_pfad() -> Path:
    """Pfad zur Bootstrap-Konfiguration — immer im Standardverzeichnis.

    Diese Datei ist der Anker: In ihr steht, wo die Daten tatsächlich liegen.
    Läge sie selbst im umgestellten Ordner, wäre der eingestellte Pfad nach
    einem Umzug nicht mehr auffindbar — Henne und Ei.
    """
    return datenverzeichnis() / CONFIG_DATEINAME


def stelle_sicher(pfad: Path) -> Path:
    """Legt fehlende Elternordner an und gibt *pfad* unverändert zurück.

    Endet *pfad* auf eine Datei (also auf einen Namen mit Endung), werden nur
    die Elternordner erzeugt; sonst gilt *pfad* selbst als Ordner und wird
    angelegt. Bereits vorhandene Ordner sind kein Fehler.
    """
    ziel = Path(pfad)
    ordner = ziel.parent if ziel.suffix else ziel
    ordner.mkdir(parents=True, exist_ok=True)
    return ziel


def beschreibe_plattform() -> str:
    """Kurzer, deutscher Name des Betriebssystems für die Einstellungsseite."""
    if sys.platform == "darwin":
        return "macOS"
    if sys.platform.startswith("win"):
        return "Windows"
    if sys.platform.startswith("linux"):
        return "Linux"
    if sys.platform.startswith("freebsd"):
        return "FreeBSD"
    return f"Unbekannte Plattform ({sys.platform})"


def _basis(basis: Path | None) -> Path:
    """Das übergebene Verzeichnis oder das Standard-Datenverzeichnis."""
    return Path(basis) if basis is not None else datenverzeichnis()
