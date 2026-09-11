"""Zentrale Konstanten der Anwendung."""

from __future__ import annotations

from enum import Enum

APP_NAME = "Zeiterfassung"
APP_ID = "zeiterfassung"
ORG_NAME = "Zeiterfassung"

#: Kennung in umgekehrter Domain-Schreibweise. Sie identifiziert die Anwendung
#: gegenüber dem Betriebssystem und steht an drei Stellen: als ``CFBundleIdentifier``
#: im macOS-Bündel, als ``AppUserModelID`` unter Windows und als Namensgeber des
#: Freedesktop-Eintrags unter Linux. Einmal festgelegt, darf sie sich nicht mehr
#: ändern — das System erkennt eine aktualisierte Fassung sonst als andere Anwendung.
BUNDLE_ID = "de.zeiterfassung.app"

DB_DATEINAME = "zeiterfassung.db"
BACKUP_ORDNER = "backups"
CONFIG_DATEINAME = "config.json"
LOG_DATEINAME = "zeiterfassung.log"

MINUTEN_PRO_TAG = 1440
MINUTEN_PRO_STUNDE = 60

WOCHENTAGE = (
    "Montag",
    "Dienstag",
    "Mittwoch",
    "Donnerstag",
    "Freitag",
    "Samstag",
    "Sonntag",
)
WOCHENTAGE_KURZ = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")

#: ISO-Wochentag (1 = Montag) auf Index in WOCHENTAGE
WOCHENTAG_INDEX = {nr: nr - 1 for nr in range(1, 8)}

#: Alle Bundesländer für die Feiertagsberechnung (Kürzel nach ISO 3166-2:DE)
BUNDESLAENDER = {
    "BW": "Baden-Württemberg",
    "BY": "Bayern",
    "BE": "Berlin",
    "BB": "Brandenburg",
    "HB": "Bremen",
    "HH": "Hamburg",
    "HE": "Hessen",
    "MV": "Mecklenburg-Vorpommern",
    "NI": "Niedersachsen",
    "NW": "Nordrhein-Westfalen",
    "RP": "Rheinland-Pfalz",
    "SL": "Saarland",
    "SN": "Sachsen",
    "ST": "Sachsen-Anhalt",
    "SH": "Schleswig-Holstein",
    "TH": "Thüringen",
}

STANDARD_BUNDESLAND = "NI"


# -- Darstellung --------------------------------------------------------------

MODUS_SYSTEM = "system"
MODUS_HELL = "hell"
MODUS_DUNKEL = "dunkel"

#: Die wählbaren Darstellungsmodi in der Reihenfolge, in der sie erscheinen.
DARSTELLUNGS_MODI = (MODUS_SYSTEM, MODUS_HELL, MODUS_DUNKEL)

MODUS_BEZEICHNUNGEN = {
    MODUS_SYSTEM: "Wie das System",
    MODUS_HELL: "Immer hell",
    MODUS_DUNKEL: "Immer dunkel",
}

#: Vorgabe: Die Anwendung folgt dem Betriebssystem.
#: Vorgabe ist hell. „Wie das System“ bleibt wählbar, aber ein Programm, das
#: beim ersten Start ungefragt dunkel wird, überrascht mehr, als es nützt.
STANDARD_DARSTELLUNG = MODUS_HELL


class AbwesenheitsArt(str, Enum):
    """Art einer Abwesenheit."""

    URLAUB = "urlaub"
    KRANK = "krank"
    FREIZEITAUSGLEICH = "freizeitausgleich"

    @property
    def bezeichnung(self) -> str:
        return _ABWESENHEITS_BEZEICHNUNGEN[self]


_ABWESENHEITS_BEZEICHNUNGEN = {
    AbwesenheitsArt.URLAUB: "Urlaub",
    AbwesenheitsArt.KRANK: "Krankheit",
    AbwesenheitsArt.FREIZEITAUSGLEICH: "Freizeitausgleich",
}

#: Arten, die auf das Urlaubskonto einzahlen.
URLAUBSARTEN = (AbwesenheitsArt.URLAUB,)

#: Arten, die das Tagessoll auf null setzen.
SOLL_NULL_ARTEN = (
    AbwesenheitsArt.URLAUB,
    AbwesenheitsArt.KRANK,
    AbwesenheitsArt.FREIZEITAUSGLEICH,
)
