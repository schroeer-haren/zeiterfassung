"""Deutsche Beschriftungen für die Standarddialoge von Qt.

Ohne diesen Schritt bleiben die eingebauten Dialoge englisch — beim Datumsdialog
steht dann „Cancel" statt „Abbrechen". Die eigene Oberfläche ist ohnehin deutsch;
hier geht es nur um das, was Qt selbst beisteuert.
"""

from __future__ import annotations

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QApplication

#: Wird am Objekt festgehalten: Ein QTranslator, der nur lokal existiert, wird vom
#: Garbage Collector abgeräumt und die Übersetzung verschwindet wieder.
_translator: QTranslator | None = None


def installiere_deutsche_uebersetzung(app: QApplication) -> bool:
    """Setzt die Locale auf Deutsch und lädt die Qt-Übersetzungen.

    Gibt zurück, ob eine Übersetzungsdatei gefunden wurde. Fehlt sie (das kommt je
    nach Installation vor), bleibt die Anwendung trotzdem benutzbar — dann sind nur
    die Qt-Standarddialoge englisch.
    """
    global _translator

    QLocale.setDefault(QLocale(QLocale.Language.German, QLocale.Country.Germany))

    pfad = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    _translator = QTranslator(app)
    if _translator.load("qtbase_de", pfad):
        app.installTranslator(_translator)
        return True

    _translator = None
    return False


def formatiere_datum(datum, mit_wochentag: bool = False) -> str:
    """Formatiert ein Datum auf Deutsch, z. B. ``11.09.2026`` oder ``Donnerstag, 11.09.2026``."""
    from zeiterfassung.konstanten import WOCHENTAGE

    text = datum.strftime("%d.%m.%Y")
    if mit_wochentag:
        return f"{WOCHENTAGE[datum.weekday()]}, {text}"
    return text
