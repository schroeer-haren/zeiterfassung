"""Die Arbeitszeit-Einstellungen lesen und schreiben.

Die Werte liegen als JSON in der ``einstellung``-Tabelle. Fehlt ein Wert oder ist er
unlesbar, gilt die Voreinstellung — eine kaputte Zeile darf die Anwendung nicht
lahmlegen.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from zeiterfassung.db import repo_einstellungen
from zeiterfassung.domain.fehler import DomaenenFehler
from zeiterfassung.domain.modelle import (
    Arbeitszeit,
    HALBTAGE_PRO_TAG,
    STANDARD_WOCHENARBEITSZEIT,
)
from zeiterfassung.konstanten import (
    DARSTELLUNGS_MODI,
    STANDARD_BUNDESLAND,
    STANDARD_DARSTELLUNG,
)

#: Schluessel in der Einstellungstabelle.
SCHLUESSEL_WOCHENARBEITSZEIT = "arbeitszeit.wochenarbeitszeit_min"
SCHLUESSEL_WOCHENTAG_SOLL = "arbeitszeit.wochentag_soll"
SCHLUESSEL_BUNDESLAND = "arbeitszeit.bundesland"
SCHLUESSEL_URLAUBSANSPRUCH = "urlaub.anspruch_halbtage"
SCHLUESSEL_UEBERTRAG = "urlaub.uebertrag_halbtage"
SCHLUESSEL_UEBERSTUNDEN_START = "arbeitszeit.ueberstunden_start_min"
SCHLUESSEL_KRANKHEIT_NULL = "arbeitszeit.krankheit_setzt_soll_auf_null"
SCHLUESSEL_BACKUP_INTERVALL = "backup.intervall_stunden"
SCHLUESSEL_BACKUP_ALTER = "backup.max_alter_tage"

#: Marke, dass die Einrichtung durchlaufen wurde. Sie fehlt beim allerersten Start
#: und nach dem Zurücksetzen — in beiden Fällen läuft die Einrichtung erneut.
SCHLUESSEL_EINRICHTUNG_FERTIG = "einrichtung.abgeschlossen"
SCHLUESSEL_HOTKEY = "hotkey.fenster_oeffnen"
SCHLUESSEL_AUTOSTART = "autostart.aktiv"
SCHLUESSEL_DARSTELLUNG = "darstellung.modus"
SCHLUESSEL_UEBLICHE_START = "arbeitszeit.uebliche_start_min"
SCHLUESSEL_UEBLICHE_ENDE = "arbeitszeit.uebliche_ende_min"

#: Voreinstellungen für Werte, die nicht zur Arbeitszeit gehören.
STANDARD_BACKUP_INTERVALL_STUNDEN = 24
#: Wie alt eine Sicherung standardmäßig höchstens werden darf, in Tagen. Ohne
#: Grenze würde der Ordner durch die automatischen Sicherungen stetig wachsen.
STANDARD_BACKUP_ALTER_TAGE = 90
STANDARD_HOTKEY = ""

#: Der übliche Arbeitsrahmen: 7:00 bis 18:00. Er dient als Vorbelegung neuer
#: Einträge und als Anhaltspunkt für die Tagesansicht.
STANDARD_UEBLICHE_START = 7 * 60
STANDARD_UEBLICHE_ENDE = 18 * 60


def _als_liste(wert: Any, laenge: int, vorgabe: tuple[int, ...]) -> tuple[int, ...]:
    """Wandelt einen gespeicherten Wert in eine Liste fester Länge um."""
    if not isinstance(wert, (list, tuple)) or len(wert) != laenge:
        return vorgabe
    try:
        return tuple(int(eintrag) for eintrag in wert)
    except (TypeError, ValueError):
        return vorgabe


def lade_arbeitszeit(conn: sqlite3.Connection) -> Arbeitszeit:
    """Liest die Arbeitszeit-Einstellungen aus der Datenbank."""
    vorgabe = Arbeitszeit()

    wochenarbeitszeit = repo_einstellungen.lesen(
        conn, SCHLUESSEL_WOCHENARBEITSZEIT, vorgabe.wochenarbeitszeit_min
    )
    wochentag_soll = _als_liste(
        repo_einstellungen.lesen(conn, SCHLUESSEL_WOCHENTAG_SOLL, None),
        7,
        vorgabe.wochentag_soll,
    )

    try:
        wochenarbeitszeit = int(wochenarbeitszeit)
    except (TypeError, ValueError):
        wochenarbeitszeit = STANDARD_WOCHENARBEITSZEIT

    bundesland = repo_einstellungen.lesen(conn, SCHLUESSEL_BUNDESLAND, STANDARD_BUNDESLAND)
    if not isinstance(bundesland, str):
        bundesland = STANDARD_BUNDESLAND

    return Arbeitszeit(
        wochenarbeitszeit_min=wochenarbeitszeit,
        wochentag_soll=wochentag_soll,
        bundesland=bundesland,
        urlaubsanspruch_halbtage=_als_zahl(
            conn, SCHLUESSEL_URLAUBSANSPRUCH, 30 * HALBTAGE_PRO_TAG
        ),
        uebertrag_halbtage=_als_zahl(conn, SCHLUESSEL_UEBERTRAG, 0),
        ueberstunden_start_min=_als_zahl(conn, SCHLUESSEL_UEBERSTUNDEN_START, 0),
        krankheit_setzt_soll_auf_null=bool(
            repo_einstellungen.lesen(conn, SCHLUESSEL_KRANKHEIT_NULL, True)
        ),
    )


def _als_zahl(conn: sqlite3.Connection, schluessel: str, vorgabe: int) -> int:
    """Liest eine Zahl und fällt bei unbrauchbaren Werten auf die Vorgabe zurück."""
    wert = repo_einstellungen.lesen(conn, schluessel, vorgabe)
    try:
        return int(wert)
    except (TypeError, ValueError):
        return vorgabe


def speichere_arbeitszeit(conn: sqlite3.Connection, arbeitszeit: Arbeitszeit) -> None:
    """Schreibt die Arbeitszeit-Einstellungen in die Datenbank."""
    repo_einstellungen.schreiben(
        conn, SCHLUESSEL_WOCHENARBEITSZEIT, int(arbeitszeit.wochenarbeitszeit_min)
    )
    repo_einstellungen.schreiben(
        conn, SCHLUESSEL_WOCHENTAG_SOLL, list(arbeitszeit.wochentag_soll)
    )
    repo_einstellungen.schreiben(conn, SCHLUESSEL_BUNDESLAND, arbeitszeit.bundesland)
    repo_einstellungen.schreiben(
        conn, SCHLUESSEL_URLAUBSANSPRUCH, int(arbeitszeit.urlaubsanspruch_halbtage)
    )
    repo_einstellungen.schreiben(conn, SCHLUESSEL_UEBERTRAG, int(arbeitszeit.uebertrag_halbtage))
    repo_einstellungen.schreiben(
        conn, SCHLUESSEL_UEBERSTUNDEN_START, int(arbeitszeit.ueberstunden_start_min)
    )
    repo_einstellungen.schreiben(
        conn, SCHLUESSEL_KRANKHEIT_NULL, bool(arbeitszeit.krankheit_setzt_soll_auf_null)
    )


def lade_darstellung(conn: sqlite3.Connection) -> str:
    """Der gewählte Darstellungsmodus — „system", „hell" oder „dunkel".

    Ein unbekannter Wert fällt auf die Vorgabe zurück, statt die Oberfläche mit
    einer unbrauchbaren Angabe zu starten.
    """
    wert = repo_einstellungen.lesen(conn, SCHLUESSEL_DARSTELLUNG, STANDARD_DARSTELLUNG)
    if wert not in DARSTELLUNGS_MODI:
        return STANDARD_DARSTELLUNG
    return str(wert)


def speichere_darstellung(conn: sqlite3.Connection, modus: str) -> None:
    """Merkt sich den gewählten Darstellungsmodus."""
    if modus not in DARSTELLUNGS_MODI:
        modus = STANDARD_DARSTELLUNG
    repo_einstellungen.schreiben(conn, SCHLUESSEL_DARSTELLUNG, modus)


def lade_uebliche_zeiten(conn: sqlite3.Connection) -> tuple[int, int]:
    """Der übliche Arbeitsbeginn und das übliche Ende, in Minuten seit Mitternacht.

    Damit ist der Rahmen gemeint, in dem gearbeitet wird — etwa 7:00 bis 18:00. Ein
    neuer Zeiteintrag beginnt mit dieser Startzeit, sodass für den häufigsten Fall
    nur noch das Ende anzupassen ist.
    """
    start = _als_zahl(conn, SCHLUESSEL_UEBLICHE_START, STANDARD_UEBLICHE_START)
    ende = _als_zahl(conn, SCHLUESSEL_UEBLICHE_ENDE, STANDARD_UEBLICHE_ENDE)

    start = max(0, min(start, 1439))
    ende = max(0, min(ende, 1440))
    if ende <= start:
        # Ein Ende vor dem Beginn ist keine Zeitspanne — dann gilt die Vorgabe.
        return (STANDARD_UEBLICHE_START, STANDARD_UEBLICHE_ENDE)
    return (start, ende)


def speichere_uebliche_zeiten(conn: sqlite3.Connection, start: int, ende: int) -> None:
    """Merkt sich den üblichen Arbeitsrahmen."""
    repo_einstellungen.schreiben(conn, SCHLUESSEL_UEBLICHE_START, int(start))
    repo_einstellungen.schreiben(conn, SCHLUESSEL_UEBLICHE_ENDE, int(ende))


def lade_globalen_hotkey(conn: sqlite3.Connection) -> str:
    """Das systemweit gültige Tastenkürzel, das das Fenster nach vorn holt.

    Ein leerer Wert bedeutet: kein globaler Hotkey. Die Anwendung bleibt über das
    Tray-Symbol und das Menü erreichbar.
    """
    wert = repo_einstellungen.lesen(conn, SCHLUESSEL_HOTKEY, STANDARD_HOTKEY)
    return wert if isinstance(wert, str) else STANDARD_HOTKEY


def speichere_globalen_hotkey(conn: sqlite3.Connection, sequenz: str) -> None:
    """Merkt sich das systemweit gültige Tastenkürzel."""
    repo_einstellungen.schreiben(conn, SCHLUESSEL_HOTKEY, sequenz)


def lade_autostart_aktiv(conn: sqlite3.Connection) -> bool:
    """Ob die Anwendung beim Anmelden starten soll.

    Das ist nur der **Wunsch** des Nutzers. Ob der Eintrag tatsächlich besteht,
    ermittelt die Autostart-Umsetzung durch Nachsehen beim System — sonst driftet
    der angezeigte Zustand, sobald jemand die Datei von Hand löscht.
    """
    return bool(repo_einstellungen.lesen(conn, SCHLUESSEL_AUTOSTART, False))


def speichere_autostart_aktiv(conn: sqlite3.Connection, aktiv: bool) -> None:
    repo_einstellungen.schreiben(conn, SCHLUESSEL_AUTOSTART, bool(aktiv))


def lade_backup_intervall(conn: sqlite3.Connection) -> int:
    """Abstand zwischen zwei automatischen Sicherungen in Stunden."""
    return _als_zahl(conn, SCHLUESSEL_BACKUP_INTERVALL, STANDARD_BACKUP_INTERVALL_STUNDEN)


def ist_einrichtung_fertig(conn: sqlite3.Connection) -> bool:
    """Sagt, ob die Einrichtung schon einmal durchlaufen wurde.

    Bewusst eine Einstellung und **nicht** „die Datenbankdatei war neu": Genau daran
    scheiterte es vorher. Nach dem Zurücksetzen gibt es die Datei weiterhin, und der
    erste Start wurde nicht mehr erkannt — die Einrichtung lief nicht erneut, obwohl
    nichts mehr eingestellt war.

    Als Einstellung verschwindet die Marke beim Zurücksetzen von selbst. Danach ist
    es wieder wie beim allerersten Öffnen.
    """
    return bool(_als_zahl(conn, SCHLUESSEL_EINRICHTUNG_FERTIG, 0))


def markiere_einrichtung_fertig(conn: sqlite3.Connection) -> None:
    """Hält fest, dass die Einrichtung durchlaufen wurde.

    Wird auch gesetzt, wenn der Dialog weggeklickt wurde — sonst käme er bei jedem
    Start wieder, und das wäre aufdringlich.
    """
    repo_einstellungen.schreiben(conn, SCHLUESSEL_EINRICHTUNG_FERTIG, 1)


def lade_backup_alter(conn: sqlite3.Connection) -> int:
    """Wie alt eine Sicherung höchstens werden darf, in Tagen.

    Das ist die Regel, nach der alte Sicherungen entfernt werden. Eine negative
    Angabe wird wie die Vorgabe behandelt: Sie hieße „alles ist zu alt" und würde
    beim nächsten Sichern den ganzen Ordner leeren.
    """
    tage = _als_zahl(conn, SCHLUESSEL_BACKUP_ALTER, STANDARD_BACKUP_ALTER_TAGE)
    return tage if tage >= 0 else STANDARD_BACKUP_ALTER_TAGE


def speichere_backup_alter(conn: sqlite3.Connection, tage: int) -> None:
    """Speichert die Altersgrenze. Negative Angaben werden nicht übernommen."""
    if tage < 0:
        raise DomaenenFehler("Die Aufbewahrungsdauer darf nicht negativ sein.")
    repo_einstellungen.schreiben(conn, SCHLUESSEL_BACKUP_ALTER, int(tage))
