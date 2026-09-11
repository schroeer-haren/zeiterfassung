"""Umstellbare Tastenkürzel.

Die Kürzel liegen in der Datenbank, damit jeder sie an seine Gewohnheiten anpassen
kann. Gespeichert wird nur, was vom Standard abweicht — dadurch bleiben spätere
Verbesserungen an den Vorgaben wirksam.

**Zur Schreibweise:** ``Ctrl`` bedeutet in Qt auf jeder Plattform die übliche
Befehlstaste — unter macOS ist das ⌘, unter Windows und Linux Strg. Deshalb steht
hier überall ``Ctrl`` und nicht etwa ``Meta``; die Anzeige übersetzt Qt selbst.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from zeiterfassung.db import repo_einstellungen
from zeiterfassung.domain.fehler import DomaenenFehler

#: Präfix der Einstellungsschlüssel in der Datenbank.
PRAEFIX = "kuerzel."


def _modifikatoren() -> frozenset:
    """Die Tasten, die für sich genommen nichts auslösen."""
    from PySide6.QtCore import Qt

    return frozenset(
        {
            Qt.Key.Key_Control,
            Qt.Key.Key_Shift,
            Qt.Key.Key_Alt,
            Qt.Key.Key_Meta,
            Qt.Key.Key_AltGr,
            Qt.Key.Key_unknown,
        }
    )


_MODIFIKATOREN = _modifikatoren()


@dataclass(frozen=True, slots=True)
class KuerzelDefinition:
    """Eine Aktion und ihr voreingestelltes Tastenkürzel."""

    kennung: str
    beschreibung: str
    standard: str
    bereich: str


#: Alle Aktionen mit Vorgabe. Die Reihenfolge bestimmt die Anzeige.
STANDARD_KUERZEL: tuple[KuerzelDefinition, ...] = (
    # -- Zeiteinträge
    KuerzelDefinition("eintrag.neu", "Neuen Eintrag erfassen", "Ctrl+N", "Zeiteinträge"),
    KuerzelDefinition(
        "eintrag.bearbeiten", "Ausgewählten Eintrag bearbeiten", "Ctrl+E", "Zeiteinträge"
    ),
    KuerzelDefinition(
        "eintrag.loeschen", "Ausgewählten Eintrag löschen", "Ctrl+Backspace", "Zeiteinträge"
    ),
    # -- Navigation
    KuerzelDefinition("tag.heute", "Zum heutigen Tag springen", "Ctrl+T", "Navigation"),
    KuerzelDefinition("tag.zurueck", "Einen Tag zurück", "Ctrl+Left", "Navigation"),
    KuerzelDefinition("tag.vor", "Einen Tag vor", "Ctrl+Right", "Navigation"),
    KuerzelDefinition("woche.zurueck", "Eine Woche zurück", "Ctrl+Up", "Navigation"),
    KuerzelDefinition("woche.vor", "Eine Woche vor", "Ctrl+Down", "Navigation"),
    # -- Reiter
    KuerzelDefinition("ansicht.heute", "Reiter „Heute“", "Ctrl+1", "Ansicht"),
    KuerzelDefinition("ansicht.woche", "Reiter „Woche“", "Ctrl+2", "Ansicht"),
    KuerzelDefinition("ansicht.projekte", "Reiter „Projekte“", "Ctrl+3", "Ansicht"),
    KuerzelDefinition("ansicht.statistik", "Reiter „Statistik“", "Ctrl+4", "Ansicht"),
    KuerzelDefinition("ansicht.urlaub", "Reiter „Urlaub“", "Ctrl+5", "Ansicht"),
    KuerzelDefinition(
        "ansicht.einstellungen", "Reiter „Einstellungen“", "Ctrl+6", "Ansicht"
    ),
    KuerzelDefinition(
        "ansicht.kuerzel", "Übersicht der Tastenkürzel", "Ctrl+Shift+K", "Ansicht"
    ),
    # -- Projekte und Daten
    KuerzelDefinition("projekt.neu", "Neues Projekt anlegen", "Ctrl+Shift+N", "Projekte"),
    KuerzelDefinition("daten.sichern", "Sicherung anlegen", "Ctrl+S", "Daten"),
    KuerzelDefinition("daten.exportieren", "Excel-Export", "Ctrl+Shift+E", "Daten"),
    # „Schließen" heißt hier bewusst nur: aus dem Weg. Die Zeiterfassung läuft
    # den ganzen Tag mit; beendet wird über ``datei.beenden``.
    KuerzelDefinition("datei.schliessen", "Fenster schließen", "Ctrl+W", "Allgemein"),
    KuerzelDefinition("datei.beenden", "Anwendung beenden", "Ctrl+Q", "Allgemein"),
)


def finde_kuerzel(kennung: str) -> KuerzelDefinition | None:
    """Sucht die Definition zu einer Kennung."""
    for kuerzel in STANDARD_KUERZEL:
        if kuerzel.kennung == kennung:
            return kuerzel
    return None


def lade_kuerzel(conn: sqlite3.Connection) -> dict[str, str]:
    """Liest alle Kürzel — gespeicherte Werte, sonst die Vorgaben."""
    gespeichert = repo_einstellungen.alle(conn)
    ergebnis: dict[str, str] = {}
    for kuerzel in STANDARD_KUERZEL:
        wert = gespeichert.get(f"{PRAEFIX}{kuerzel.kennung}")
        ergebnis[kuerzel.kennung] = wert if isinstance(wert, str) else kuerzel.standard
    return ergebnis


def kuerzel_je_kennung(conn: sqlite3.Connection) -> dict[str, str]:
    """Dasselbe wie :func:`lade_kuerzel` — der sprechende Name für die Oberfläche."""
    return lade_kuerzel(conn)


def speichere_kuerzel(conn: sqlite3.Connection, kennung: str, sequenz: str) -> None:
    """Merkt sich ein geändertes Kürzel.

    Ein leerer Wert ist zulässig: Die Aktion hat dann kein Kürzel und bleibt über
    das Menü erreichbar.
    """
    if finde_kuerzel(kennung) is None:
        raise DomaenenFehler(f"Unbekannte Aktion: {kennung}")

    repo_einstellungen.schreiben(conn, f"{PRAEFIX}{kennung}", sequenz)


def setze_zurueck(conn: sqlite3.Connection) -> None:
    """Stellt alle Kürzel auf die Vorgaben zurück."""
    for kuerzel in STANDARD_KUERZEL:
        repo_einstellungen.schreiben(conn, f"{PRAEFIX}{kuerzel.kennung}", kuerzel.standard)


def pruefe_kuerzel(
    kennung: str,
    sequenz: str,
    belegte: dict[str, str],
) -> str | None:
    """Prüft ein Kürzel und gibt eine Fehlermeldung zurück, falls es untauglich ist.

    Geprüft wird gegen die bereits belegten Kürzel: Zwei Aktionen mit derselben
    Tastenkombination wären nicht mehr auseinanderzuhalten.
    """
    from PySide6.QtGui import QKeySequence

    if not sequenz:
        return None

    folge = QKeySequence(sequenz)

    if folge.count() == 0 or not folge.toString():
        return f"„{sequenz}“ lässt sich nicht als Tastenkombination lesen."


    # Eine Kombination aus lauter Steuerungstasten löst nichts aus. Geprüft wird
    # über die Tastencodes und nicht über den Text — sonst ginge „Ctrl+Shift"
    # durch, weil „Shift" kein Pluszeichen mehr enthält.
    hat_echte_taste = False
    for index in range(folge.count()):
        kombination = folge[index]
        if kombination.key() == 0:
            return f"„{sequenz}“ enthält eine unbekannte Taste."
        if kombination.key() not in _MODIFIKATOREN:
            hat_echte_taste = True

    if not hat_echte_taste:
        return "Bitte zusätzlich eine Taste angeben, nicht nur die Steuerungstasten."

    for andere_kennung, andere_sequenz in belegte.items():
        if andere_kennung == kennung or not andere_sequenz:
            continue
        if QKeySequence(andere_sequenz) == folge:
            definiert = finde_kuerzel(andere_kennung)
            name = definiert.beschreibung if definiert else andere_kennung
            return f"Dieses Kürzel ist bereits belegt mit „{name}“."

    return None
