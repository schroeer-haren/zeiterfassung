"""Bootstrap-Konfiguration außerhalb der Datenbank.

Der Datenordner steht in der Datenbank, die Datenbank liegt im Datenordner —
das ist ein Henne-Ei-Problem. Deshalb liegt genau eine Angabe in einer kleinen
JSON-Datei im Standardverzeichnis der Plattform (siehe
:func:`zeiterfassung.pfade.config_pfad`): der Pfad zum Datenverzeichnis.

Ist die Datei nicht lesbar, wird sie stillschweigend durch die Vorgabewerte
ersetzt. Ein kaputter Eintrag darf die Anwendung nie am Start hindern.

Alle Funktionen nehmen ein optionales ``pfad`` entgegen. Damit schreiben Tests
in ein temporäres Verzeichnis, statt das echte Benutzerverzeichnis anzufassen.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from zeiterfassung import pfade

__all__ = [
    "BootstrapConfig",
    "effektives_datenverzeichnis",
    "laden",
    "speichern",
]

_log = logging.getLogger(__name__)

#: Schlüssel in der JSON-Datei.
_SCHLUESSEL_DATENVERZEICHNIS = "datenverzeichnis"


@dataclass
class BootstrapConfig:
    """Die Angaben, die vor dem Öffnen der Datenbank gebraucht werden.

    ``datenverzeichnis`` ist ``None``, solange der Standardordner der Plattform
    verwendet wird.
    """

    datenverzeichnis: Path | None = None


def laden(pfad: Path | None = None) -> BootstrapConfig:
    """Liest die Konfiguration. Fehlt oder bricht sie, gilt die Vorgabe."""
    ziel = Path(pfad) if pfad is not None else pfade.config_pfad()
    try:
        rohdaten = json.loads(ziel.read_text(encoding="utf-8"))
    except FileNotFoundError:
        # Erster Start: noch nichts gespeichert.
        return BootstrapConfig()
    except (OSError, ValueError) as fehler:
        _log.warning(
            "Konfiguration %s ist nicht lesbar (%s) — es gelten die Vorgabewerte.",
            ziel,
            fehler,
        )
        return BootstrapConfig()

    if not isinstance(rohdaten, dict):
        _log.warning("Konfiguration %s enthält kein Objekt — Vorgabewerte gelten.", ziel)
        return BootstrapConfig()

    wert = rohdaten.get(_SCHLUESSEL_DATENVERZEICHNIS)
    if not isinstance(wert, str) or not wert.strip():
        return BootstrapConfig()
    return BootstrapConfig(datenverzeichnis=Path(wert))


def speichern(config: BootstrapConfig, pfad: Path | None = None) -> Path:
    """Schreibt die Konfiguration und gibt den Pfad der Datei zurück.

    Geschrieben wird über eine Zwischendatei: Bricht der Vorgang ab, bleibt die
    bisherige Konfiguration erhalten, statt halb geschrieben zu werden.
    """
    ziel = Path(pfad) if pfad is not None else pfade.config_pfad()
    pfade.stelle_sicher(ziel)

    datenverzeichnis = config.datenverzeichnis
    inhalt = {
        _SCHLUESSEL_DATENVERZEICHNIS: str(datenverzeichnis) if datenverzeichnis else None,
    }
    zwischen = ziel.with_name(f"{ziel.name}.tmp")
    zwischen.write_text(
        json.dumps(inhalt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    zwischen.replace(ziel)
    return ziel


def effektives_datenverzeichnis(
    config: BootstrapConfig, pfad: Path | None = None
) -> Path:
    """Das tatsächlich zu verwendende Datenverzeichnis.

    ``pfad`` ist die Vorgabe, falls in der Konfiguration keines gesetzt ist;
    ohne Angabe ist das der Standardordner der Plattform.
    """
    if config.datenverzeichnis is not None:
        return Path(config.datenverzeichnis)
    return Path(pfad) if pfad is not None else pfade.datenverzeichnis()
