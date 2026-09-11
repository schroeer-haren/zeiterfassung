"""Die Datenbank öffnen und dabei auf den neuesten Stand bringen.

Diese Stelle ist der einzige Weg, auf dem die Anwendung eine Datenbank öffnet. Sie
kümmert sich um drei Dinge, die sonst leicht vergessen werden:

1. **Migrationen laufen automatisch.** Nach einem Programmupdate steht das Schema
   einen Schritt weiter; der Nutzer soll davon nichts merken müssen.
2. **Vor jeder Migration wird gesichert.** Eine Migration kann fehlschlagen oder
   sich als falsch erweisen. Ohne Sicherung wären die Daten dann weg — und
   ausgerechnet die Daten, die seit Monaten gepflegt wurden.
3. **Eine zu neue Datenbank wird abgelehnt.** Stammt die Datei aus einer neueren
   Programmversion, könnte dieses Programm Spalten überschreiben, die es nicht
   kennt. Lieber ein klarer Abbruch als stiller Datenverlust.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from zeiterfassung.db import verbindung
from zeiterfassung.db.migrationen import (
    aktuelle_version,
    hoechste_bekannte_version,
    migriere,
)
from zeiterfassung.pfade import backup_verzeichnis, stelle_sicher


@dataclass(frozen=True, slots=True)
class StartErgebnis:
    """Was beim Öffnen der Datenbank passiert ist."""

    version: int
    vorherige_version: int
    migriert: bool
    sicherung: Path | None = None


def _hat_inhalt(conn: sqlite3.Connection) -> bool:
    """Sagt, ob die Datenbank schon Tabellen enthält.

    Eine Datei kann existieren, ohne je benutzt worden zu sein (etwa nach einem
    abgebrochenen ersten Start). Dann gibt es nichts zu sichern.
    """
    zeile = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'"
    ).fetchone()
    return int(zeile[0]) > 0


def _sichere_vor_migration(
    conn: sqlite3.Connection, ziel_ordner: Path, vorherige_version: int
) -> Path:
    """Schreibt eine konsistente Kopie der Datenbank.

    Bewusst über die Sicherungsfunktion von SQLite und nicht durch Kopieren der
    Datei: Bei aktiviertem WAL-Modus bestehen Teile der Daten noch in der
    ``-wal``-Datei, eine reine Dateikopie wäre also unvollständig.
    """
    zeitstempel = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    ziel = stelle_sicher(ziel_ordner / f"vor-migration-v{vorherige_version}_{zeitstempel}.db")

    ziel_verbindung = sqlite3.connect(ziel)
    try:
        conn.backup(ziel_verbindung)
    finally:
        ziel_verbindung.close()

    return ziel


def oeffne_datenbank(
    pfad: Path,
    *,
    sicherungsordner: Path | None = None,
) -> tuple[sqlite3.Connection, StartErgebnis]:
    """Öffnet die Datenbank und bringt sie auf den aktuellen Schemastand.

    Gibt die offene Verbindung und ein Ergebnisobjekt zurück. Die Verbindung gehört
    dem Aufrufer, er muss sie schließen.
    """
    ist_neu = not pfad.exists()
    conn = verbindung.oeffne(pfad)
    try:
        vorherige_version = aktuelle_version(conn)
        hoechste = hoechste_bekannte_version()

        sicherung: Path | None = None
        if vorherige_version < hoechste and not ist_neu and _hat_inhalt(conn):
            # Eine bestehende Datenbank mit Inhalt wird zuerst gesichert. Eine
            # frische Datei und eine leere Datenbank brauchen keine Sicherung —
            # es gäbe nichts zu verlieren.
            ordner = sicherungsordner or backup_verzeichnis(pfad.parent)
            sicherung = _sichere_vor_migration(conn, ordner, vorherige_version)

        version = migriere(conn)
    except Exception:
        conn.close()
        raise

    return conn, StartErgebnis(
        version=version,
        vorherige_version=vorherige_version,
        migriert=version != vorherige_version,
        sicherung=sicherung,
    )


def stelle_wieder_her_und_aktualisiere(
    sicherung: Path,
    *,
    ziel: Path | None = None,
    sicherungsordner: Path | None = None,
) -> StartErgebnis:
    """Spielt eine Sicherung ein und bringt sie auf den Schemastand des Programms.

    Einspielen und Migrieren gehören zusammen: Eine Sicherung kann aus einer
    älteren Programmversion stammen. Würde nur die Datei zurückkopiert, läge danach
    eine Datenbank mit veraltetem Schema auf der Platte — und jede Sitzung, die
    nicht sofort neu startet, arbeitet darauf.

    Der Aufrufer muss sicherstellen, dass keine offene Verbindung mehr auf die
    Zieldatei zeigt. Die zurückgegebene Verbindung ist bereits geschlossen; das
    Ergebnis beschreibt, was mit dem eingespielten Stand geschehen ist.
    """
    from zeiterfassung.domain.fehler import DomaenenFehler
    from zeiterfassung.pfade import datenbank_pfad
    from zeiterfassung.services.backup import stelle_wieder_her

    ziel = ziel or datenbank_pfad()
    vorheriger_stand = stelle_wieder_her(sicherung, ziel=ziel)

    # Über den regulären Weg öffnen: Er sichert vor der Migration und wendet die
    # ausstehenden Schritte an. Scheitert die Migration, liegt der eingespielte
    # Stand als „vor-migration"-Sicherung daneben und ist nicht verloren.
    try:
        conn, ergebnis = oeffne_datenbank(ziel, sicherungsordner=sicherungsordner)
    except sqlite3.Error as fehler:
        # Die Datei ist an dieser Stelle bereits ersetzt. Ohne diesen Hinweis bliebe
        # vom Fehlschlag nur ein „disk I/O error" übrig — samt der Frage, wo der
        # vorherige Stand abgeblieben ist.
        hinweis = (
            f"Die eingespielte Sicherung ließ sich nicht öffnen: {fehler}\n\n"
            "Häufigste Ursache: Die Datenbank ist noch geöffnet. Bitte die Anwendung "
            "beenden und erneut versuchen."
        )
        if vorheriger_stand is not None:
            hinweis += f"\n\nDer Stand vor dem Einspielen liegt in:\n{vorheriger_stand}"
        raise DomaenenFehler(hinweis) from fehler

    conn.close()
    return ergebnis
