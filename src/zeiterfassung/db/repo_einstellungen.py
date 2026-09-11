"""Repository für Einstellungen — Schlüssel-Wert-Paare als JSON.

Gespeichert wird JSON, nicht der nackte Text: So lässt sich später auch eine
Liste (etwa die Sollzeit je Wochentag) oder ein Objekt ablegen, ohne das Schema
zu ändern. Beim Lesen wird dekodiert; ist ein Wert unlesbar, kommt die Vorgabe
zurück — eine kaputte Zeile darf die Anwendung nicht lahmlegen.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from zeiterfassung.db.verbindung import jetzt_iso


def _dekodiere(text: str, vorgabe: Any) -> Any:
    """JSON-Text zu einem Wert — oder die Vorgabe, wenn er unlesbar ist."""
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return vorgabe


def lesen(conn: sqlite3.Connection, schluessel: str, vorgabe: Any = None) -> Any:
    """Den Wert eines Schlüssels oder die Vorgabe, wenn er fehlt oder kaputt ist."""
    zeile = conn.execute(
        "SELECT wert FROM einstellung WHERE schluessel = ?", (schluessel,)
    ).fetchone()
    if zeile is None:
        return vorgabe
    return _dekodiere(zeile["wert"], vorgabe)


def schreiben(conn: sqlite3.Connection, schluessel: str, wert: Any) -> None:
    """Setzt einen Wert — vorhanden oder nicht."""
    text = json.dumps(wert, ensure_ascii=False)
    with conn:
        conn.execute(
            "INSERT INTO einstellung (schluessel, wert, geaendert_am) VALUES (?, ?, ?)"
            " ON CONFLICT(schluessel) DO UPDATE SET"
            "   wert = excluded.wert,"
            "   geaendert_am = excluded.geaendert_am",
            (schluessel, text, jetzt_iso()),
        )


def alle(conn: sqlite3.Connection) -> dict[str, Any]:
    """Alle Einstellungen als Wörterbuch.

    Unlesbare Werte werden übersprungen statt zu fliegen: Eine einzelne kaputte
    Zeile soll nicht die ganze Konfiguration unlesbar machen.
    """
    ergebnis: dict[str, Any] = {}
    for zeile in conn.execute(
        "SELECT schluessel, wert FROM einstellung ORDER BY schluessel"
    ):
        try:
            ergebnis[zeile["schluessel"]] = json.loads(zeile["wert"])
        except (ValueError, TypeError):
            continue
    return ergebnis
