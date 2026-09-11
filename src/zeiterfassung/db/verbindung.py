"""Verbindungsaufbau zur SQLite-Datei.

Hier — und nur hier — wird festgelegt, wie eine Verbindung eingerichtet wird:
Zeilen als :class:`sqlite3.Row`, Fremdschlüssel an, WAL-Modus, ``busy_timeout``.

**Fremdschlüssel gelten pro Verbindung.** SQLite kennt keinen globalen Schalter:
Wer eine neue Verbindung öffnet und ``PRAGMA foreign_keys`` vergisst, hat still
wirkungslose Fremdschlüssel und kann verwaiste Zeilen anlegen. Deshalb setzt jede
Verbindung über :func:`oeffne` und :func:`oeffne_im_speicher` die PRAGMAs erneut.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from zeiterfassung.domain.fehler import ValidierungsFehler

#: Zeitlimit in Millisekunden, wenn eine andere Verbindung gerade schreibt.
BUSY_TIMEOUT_MS = 5000


def jetzt_iso() -> str:
    """Der aktuelle Zeitpunkt als ISO-Zeichenkette in UTC.

    Alle ``angelegt_am``/``geaendert_am``-Spalten tragen genau dieses Format.
    """
    return datetime.now(timezone.utc).isoformat()


def als_datum(wert: date | datetime | str) -> date:
    """Macht aus ``date``, ``datetime`` oder ``'YYYY-MM-DD'`` ein :class:`datetime.date`.

    Die Repositories nehmen damit sowohl echte Datumsobjekte als auch die
    ISO-Zeichenketten an, wie sie in der Datenbank stehen.
    """
    if isinstance(wert, datetime):
        return wert.date()
    if isinstance(wert, date):
        return wert
    if isinstance(wert, str):
        try:
            return date.fromisoformat(wert.strip())
        except ValueError as fehler:
            raise ValidierungsFehler(f"„{wert}“ ist kein gültiges Datum (erwartet JJJJ-MM-TT).") from fehler
    raise ValidierungsFehler(f"„{wert!r}“ ist kein gültiges Datum.")


def _konfiguriere(verbindung: sqlite3.Connection) -> None:
    """Setzt Zeilenfabrik und PRAGMAs einer frisch geöffneten Verbindung."""
    verbindung.row_factory = sqlite3.Row
    verbindung.execute("PRAGMA journal_mode=WAL")
    verbindung.execute("PRAGMA foreign_keys=ON")
    verbindung.execute("PRAGMA synchronous=NORMAL")
    verbindung.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")


def oeffne(pfad: str | Path) -> sqlite3.Connection:
    """Öffnet (oder erzeugt) die Datenbankdatei und richtet die Verbindung ein.

    Fehlende Elternordner werden angelegt, damit ein frischer Rechner ohne
    vorbereiteten Datenordner funktioniert.
    """
    ziel = Path(pfad)
    if ziel.parent and not ziel.parent.exists():
        ziel.parent.mkdir(parents=True, exist_ok=True)

    verbindung = sqlite3.connect(str(ziel))
    _konfiguriere(verbindung)
    return verbindung


def oeffne_im_speicher() -> sqlite3.Connection:
    """Öffnet eine Datenbank im Arbeitsspeicher — dieselbe Einrichtung wie :func:`oeffne`.

    Für Tests: schnell, ohne Dateisystem. Die Datenbank verschwindet mit der
    Verbindung, und das Schema fehlt noch — ``migriere`` legt es an.
    """
    verbindung = sqlite3.connect(":memory:")
    _konfiguriere(verbindung)
    return verbindung
