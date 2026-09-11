"""Datensicherung: anlegen, auflisten, wiederherstellen.

Gesichert wird über die Sicherungsfunktion von SQLite und **nicht** durch Kopieren
der Datei. Bei aktiviertem WAL-Modus liegen Teile der Daten noch in der
``-wal``-Datei; eine reine Dateikopie wäre unvollständig und im schlimmsten Fall
nicht zu öffnen. Die Sicherungsfunktion erzeugt dagegen einen in sich stimmigen
Stand, auch während die Anwendung läuft.
"""

from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from zeiterfassung.domain.fehler import DomaenenFehler
from zeiterfassung.pfade import backup_verzeichnis, datenbank_pfad, stelle_sicher
from zeiterfassung.services.backup_rotation import zu_loeschende

#: Wie viele Sicherungen standardmäßig aufbewahrt werden.
STANDARD_BEHALTEN = 30

#: Namensanfang der Sicherungsdateien.
PRAEFIX = "zeiterfassung_"

#: Namensanfang der Sicherung, die vor dem Einspielen angelegt wird.
PRAEFIX_VOR_WIEDERHERSTELLUNG = "vor-wiederherstellung_"


def _zeitstempel() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H%M%S")


def _freier_name(ordner: Path, praefix: str) -> Path:
    """Findet einen noch freien Dateinamen.

    Zwei Sicherungen innerhalb derselben Sekunde kommen vor. Ohne diese Prüfung
    überschriebe die zweite die erste — und ausgerechnet die ältere wäre dann weg.
    """
    basis = f"{praefix}{_zeitstempel()}"
    ziel = ordner / f"{basis}.db"
    zaehler = 1
    while ziel.exists():
        ziel = ordner / f"{basis}_{zaehler}.db"
        zaehler += 1
    return ziel


def _kopiere_datenbank(quelle: sqlite3.Connection, ziel: Path) -> None:
    """Schreibt den Stand einer Verbindung in eine neue Datei."""
    ziel_verbindung = sqlite3.connect(ziel)
    try:
        quelle.backup(ziel_verbindung)
    finally:
        ziel_verbindung.close()


def liste_sicherungen(ordner: Path | None = None) -> list[Path]:
    """Alle Sicherungen, die neueste zuerst."""
    verzeichnis = ordner or backup_verzeichnis()
    if not verzeichnis.exists():
        return []

    dateien = [pfad for pfad in verzeichnis.glob("*.db") if pfad.is_file()]
    dateien.sort(key=lambda pfad: (pfad.stat().st_mtime, pfad.name), reverse=True)
    return dateien


def rotiere(ordner: Path, behalten: int = STANDARD_BEHALTEN) -> list[Path]:
    """Löscht überzählige Sicherungen und gibt die gelöschten Pfade zurück."""
    vorhandene = liste_sicherungen(ordner)
    nach_name = {pfad.name: pfad for pfad in vorhandene}
    angaben = [(pfad.name, pfad.stat().st_mtime) for pfad in vorhandene]

    geloescht: list[Path] = []
    for name in zu_loeschende(angaben, behalten):
        pfad = nach_name.get(name)
        if pfad is None:
            continue
        pfad.unlink(missing_ok=True)
        geloescht.append(pfad)
    return geloescht


def erstelle_sicherung(
    *,
    conn: sqlite3.Connection | None = None,
    ziel_ordner: Path | None = None,
    behalten: int = STANDARD_BEHALTEN,
) -> Path:
    """Legt eine Sicherung an und gibt ihren Pfad zurück.

    Ohne ``conn`` wird die Datenbank selbst geöffnet und danach wieder geschlossen.
    """
    ordner = stelle_sicher(ziel_ordner or backup_verzeichnis())
    ziel = _freier_name(ordner, PRAEFIX)

    eigene_verbindung = conn is None
    if conn is None:
        conn = sqlite3.connect(datenbank_pfad())
    try:
        _kopiere_datenbank(conn, ziel)
    finally:
        if eigene_verbindung:
            conn.close()

    rotiere(ordner, behalten)
    return ziel


def stelle_wieder_her(
    sicherung: Path,
    *,
    ziel: Path | None = None,
    behalten: int = STANDARD_BEHALTEN,
) -> Path | None:
    """Spielt eine Sicherung ein und gibt die Sicherung des vorherigen Stands zurück.

    Vor dem Überschreiben wird der aktuelle Stand beiseitegelegt. Ohne das wäre ein
    versehentliches Einspielen einer alten Sicherung nicht mehr rückgängig zu machen.

    Der Aufrufer muss sicherstellen, dass keine offene Verbindung mehr auf die
    Zieldatei zeigt.
    """
    if not sicherung.exists():
        raise DomaenenFehler(f"Die Sicherung {sicherung} existiert nicht.")

    ziel = ziel or datenbank_pfad()

    sicherung_vorher: Path | None = None
    if ziel.exists():
        ordner = stelle_sicher(backup_verzeichnis(ziel.parent))
        sicherung_vorher = _freier_name(ordner, PRAEFIX_VOR_WIEDERHERSTELLUNG)
        quelle = sqlite3.connect(ziel)
        try:
            _kopiere_datenbank(quelle, sicherung_vorher)
        finally:
            quelle.close()

    # Reste des WAL-Modus entfernen: Bliebe eine alte ``-wal``-Datei liegen, mischte
    # SQLite deren Transaktionen in die wiederhergestellte Datei — der Stand wäre
    # dann weder der alte noch der neue.
    for endung in ("-wal", "-shm"):
        rest = Path(f"{ziel}{endung}")
        if rest.exists():
            rest.unlink()

    shutil.copy2(sicherung, ziel)

    if sicherung_vorher is not None:
        rotiere(sicherung_vorher.parent, behalten)
    return sicherung_vorher
