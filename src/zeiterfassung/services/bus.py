"""Zentraler Signal-Bus.

Die Ansichten kennen sich gegenseitig nicht. Ändert sich etwas, meldet der Dienst
das hier — jede Ansicht liest danach selbst neu aus der Datenbank.

Die Signale tragen bewusst **keine Daten**, sondern nur die Nachricht „hier hat sich
etwas geändert". Sonst wanderten Datenkopien durch die Gegend, die veralten können;
so bleibt die Datenbank die einzige Quelle der Wahrheit. Bei der Datenmenge einer
Zeiterfassung kostet ein vollständiger Neuaufbau keinerlei spürbare Zeit.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class AppSignale(QObject):
    """Meldet Änderungen an den Datenbeständen."""

    projekte_geaendert = Signal()
    eintraege_geaendert = Signal()
    abwesenheiten_geaendert = Signal()
    einstellungen_geaendert = Signal()

    #: Die Datenbank wurde ausgetauscht oder neu geladen (Sicherung eingespielt,
    #: Datenverzeichnis gewechselt). Alle Ansichten müssen vollständig neu aufbauen.
    daten_neu_geladen = Signal()

    #: Bitte das Fenster nach vorn holen und den heutigen Tag zeigen — ausgelöst
    #: vom globalen Tastenkürzel oder aus dem Tray-Menü.
    heute_angefordert = Signal()

    #: Der Nutzer hat einen anderen Darstellungsmodus gewählt („system", „hell"
    #: oder „dunkel"). Die Oberfläche soll ihn sofort anwenden.
    darstellung_geaendert = Signal(str)

    #: Die Tastenkürzel wurden geändert und müssen neu gesetzt werden.
    tastenkuerzel_geaendert = Signal()

    #: Der Nutzer hat ein anderes systemweites Tastenkürzel gewählt.
    globaler_hotkey_geaendert = Signal(str)

    #: Rückmeldung des Hotkey-Dienstes: Grund und Meldung für die Oberfläche.
    hotkey_status_geaendert = Signal(str, str)

    #: Jemand nimmt gerade ein Tastenkürzel auf und braucht die Tasten für sich.
    #: Solange das gilt, ist das systemweite Kürzel außer Betrieb — sonst löst
    #: genau die Kombination aus, die der Nutzer gerade drückt.
    hotkey_ausgesetzt = Signal(bool)

    #: Der Autostart-Wunsch hat sich geändert.
    autostart_geaendert = Signal(bool)

    #: Eine Meldung für die Statusleiste, zusammen mit der Anzeigedauer in
    #: Millisekunden.
    status_meldung = Signal(str, int)
