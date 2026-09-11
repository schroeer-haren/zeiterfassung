"""Farben, Schriften und das Erscheinungsbild der Anwendung.

Die Anwendung muss mit hellem **und** dunklem Erscheinungsbild zurechtkommen — das
Betriebssystem gibt es vor, und ein Programm, das dem Nutzer die Schrift unleserlich
macht, ist unbrauchbar. Deshalb gilt hier eine Regel:

**Keine Farben fest verdrahten, wo Text oder Flächen betroffen sind.** Alles, was
gelesen werden muss, kommt aus der Palette des Systems. Nur drei Dinge haben feste
Farben: die Projektfarben (sie sind Inhalt, keine Zierde), die Bedeutungsträger
Grün/Rot/Gelb (sie sollen in beiden Erscheinungsbildern gleich bedeuten) und die
Abwesenheitsarten (sie unterscheiden Urlaub, Krankheit und Freizeitausgleich).
Feste Farbe heißt dabei nicht feste Schrift: Gefärbt werden Kanten und Gründen, und
zwar durchscheinend — die Schriftfarbe kommt weiter aus der Palette.

Die Entscheidung „hell oder dunkel" und die daraus abgeleiteten Grautöne sind reine
Funktionen über einen Helligkeitswert — dadurch lassen sie sich prüfen, ohne ein
Fenster zu öffnen.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from zeiterfassung.konstanten import (
    DARSTELLUNGS_MODI,
    MINUTEN_PRO_STUNDE,
    MODUS_BEZEICHNUNGEN,
    MODUS_DUNKEL,
    MODUS_HELL,
    MODUS_SYSTEM,
    AbwesenheitsArt,
)

#: Farben, die neuen Projekten reihum zugeteilt werden.
PROJEKTFARBEN = (
    "#3B82F6",  # Blau
    "#10B981",  # Grün
    "#F59E0B",  # Bernstein
    "#EF4444",  # Rot
    "#8B5CF6",  # Violett
    "#EC4899",  # Pink
    "#14B8A6",  # Türkis
    "#F97316",  # Orange
    "#6366F1",  # Indigo
    "#84CC16",  # Limette
)

#: Bedeutungsträger — in beiden Erscheinungsbildern dieselbe Bedeutung.
FARBE_POSITIV = "#10B981"
FARBE_NEGATIV = "#EF4444"
FARBE_WARNUNG = "#F59E0B"
FARBE_ERFOLG = "#10B981"
FARBE_FEHLER = "#EF4444"

#: Farben der Abwesenheitsarten. Sie färben die Kante und den Grund des
#: Streifens im Tageskopf, **nicht** die Schrift: Der Text bleibt in der
#: Schriftfarbe der Palette und ist damit in beiden Erscheinungsbildern lesbar.
#:
#: Grün und Rot bleiben außen vor — die sind im Programm für Saldo und Ist
#: belegt, und ein Urlaubstag ist weder ein Plus noch ein Minus.
FARBEN_ABWESENHEIT = {
    AbwesenheitsArt.URLAUB: "#3B82F6",  # Blau
    AbwesenheitsArt.KRANK: "#EC4899",  # Pink
    AbwesenheitsArt.FREIZEITAUSGLEICH: "#8B5CF6",  # Violett
}


#: Ein Feiertag ist keine Abwesenheit, die jemand beantragt hat — er gilt für
#: alle. Deshalb eine eigene Farbe und nicht eine aus der Reihe darüber.
FARBE_FEIERTAG = "#14B8A6"  # Türkis


def farbe_fuer_abwesenheit(art: AbwesenheitsArt) -> str:
    """Die Farbe einer Abwesenheitsart."""
    return FARBEN_ABWESENHEIT.get(art, "#6B7280")

#: Ab dieser Helligkeit (0–255) gilt eine Oberfläche als hell.
HELLIGKEITSSCHWELLE = 128


def projektfarbe(index: int) -> str:
    """Gibt eine Projektfarbe für einen laufenden Index zurück."""
    return PROJEKTFARBEN[index % len(PROJEKTFARBEN)]


def farbe_fuer_saldo(minuten: int) -> str:
    """Färbt einen Saldo ein: Plus grün, Minus rot, null neutral."""
    if minuten > 0:
        return FARBE_POSITIV
    if minuten < 0:
        return FARBE_NEGATIV
    return neutrale_farbe(erkenne_dunkel())


def formatiere_saldo(minuten: int) -> str:
    """Formatiert einen Saldo mit ausdrücklichem Vorzeichen.

    Ein Pluszeichen ist hier wichtig: „+3:00" und „3:00" bedeuten Verschiedenes.
    """
    vorzeichen = "+" if minuten > 0 else ("-" if minuten < 0 else "±")
    betrag = abs(minuten)
    return f"{vorzeichen}{betrag // MINUTEN_PRO_STUNDE}:{betrag % MINUTEN_PRO_STUNDE:02d}"


# -- Erscheinungsbild ---------------------------------------------------------


def ist_dunkel(helligkeit: int) -> bool:
    """Sagt, ob eine Fläche mit dieser Helligkeit als dunkel gilt."""
    return helligkeit < HELLIGKEITSSCHWELLE


def rasterfarbe(dunkel: bool) -> str:
    """Linienfarbe für Raster und Rahmen."""
    return "#3F3F46" if dunkel else "#D1D5DB"


def gedaempfte_farbe(dunkel: bool) -> str:
    """Farbe für Nebentext, der zurücktreten soll, aber lesbar bleiben muss."""
    return "#A1A1AA" if dunkel else "#6B7280"


def neutrale_farbe(dunkel: bool) -> str:
    """Farbe für einen Saldo von null."""
    return "#A1A1AA" if dunkel else "#6B7280"


def fensterfarbe(dunkel: bool) -> str:
    """Flächenfarbe des Fensters — dieselbe, die die Palette für ``Window`` setzt."""
    return "#202124" if dunkel else "#F5F6F8"


def schriftfarbe(dunkel: bool) -> str:
    """Schriftfarbe auf Fensterflächen — entspricht ``WindowText`` der Palette."""
    return "#E8EAED" if dunkel else "#18191B"


def erkenne_dunkel() -> bool:
    """Erkennt am System, ob dunkel dargestellt wird."""
    app = QApplication.instance()
    if app is None:
        return False
    return ist_dunkel(app.palette().color(QPalette.ColorRole.Window).lightness())


def rasterfarbe_aktuell() -> str:
    """Rasterfarbe für das aktuelle Erscheinungsbild."""
    return rasterfarbe(erkenne_dunkel())


def gedaempfte_farbe_aktuell() -> str:
    """Nebentextfarbe für das aktuelle Erscheinungsbild."""
    return gedaempfte_farbe(erkenne_dunkel())


def farbe_mit_alpha(farbe: str, alpha: int) -> QColor:
    """Erzeugt eine Farbe mit Transparenz — für Flächen hinter Text."""
    ergebnis = QColor(farbe)
    ergebnis.setAlpha(alpha)
    return ergebnis


def als_rgba(farbe: str, alpha: int) -> str:
    """Dieselbe Farbe als Text für ein Stylesheet.

    Ein Stylesheet nimmt keine ``QColor`` entgegen. Die durchscheinende
    Schreibweise ist hier Absicht: Der Grund des Streifens legt sich über die
    Fensterfläche, und die ist im hellen Erscheinungsbild hell und im dunklen
    dunkel — dieselbe Farbe wirkt dadurch in beiden richtig, ohne dass hier
    zwischen ihnen unterschieden werden müsste.
    """
    color = farbe_mit_alpha(farbe, alpha)
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {alpha / 255:.3f})"


def erzeuge_stylesheet(dunkel: bool | None = None) -> str:
    """Baut das Stylesheet für das angegebene oder erkannte Erscheinungsbild.

    Verwendet durchgehend Palettenrollen (``palette(text)``, ``palette(base)`` …).
    Qt löst sie zur Laufzeit auf — dadurch stimmen Schrift- und Flächenfarben auch
    dann, wenn der Nutzer das Erscheinungsbild im Betrieb umstellt.
    """
    if dunkel is None:
        dunkel = erkenne_dunkel()

    raster = rasterfarbe(dunkel)
    gedaempft = gedaempfte_farbe(dunkel)
    hervorhebung = "#93C5FD" if dunkel else "#3B82F6"
    hover = "rgba(255, 255, 255, 0.07)" if dunkel else "rgba(0, 0, 0, 0.05)"
    auswahl = "rgba(59, 130, 246, 0.35)" if dunkel else "rgba(59, 130, 246, 0.18)"
    # Die Reiterleiste bekommt feste Farben statt Palettenrollen: macOS zeichnet sie
    # sonst nativ im Erscheinungsbild des Systems, und im erzwungenen hellen Modus
    # bliebe ein dunkler Balken mit dunkler Schrift stehen.
    fenster = fensterfarbe(dunkel)
    schrift = schriftfarbe(dunkel)

    return f"""
QMainWindow, QDialog {{
    background: palette(window);
    color: palette(window-text);
}}

QWidget {{
    color: palette(window-text);
}}

QTabWidget::pane {{
    border: 1px solid {raster};
    border-radius: 6px;
    top: -1px;
}}

/* Ohne diese Zeile zeichnet macOS die Leiste hinter den Reitern in der Farbe des
   System-Erscheinungsbilds. Im erzwungenen hellen Modus bliebe dann ein dunkler
   Balken mit dunkler Schrift stehen — unlesbar.

   Die Grundlinie trennt die Reiterleiste sichtbar vom Inhalt darunter. Ohne sie
   gehen Reiter und Seite ineinander über, und man sieht nicht, wo die Navigation
   aufhört. ``drawBase`` wird dabei abgeschaltet, sonst zeichnet Qt seine eigene
   Linie darunter und es entstünde ein Doppelstrich. */
QTabWidget::tab-bar {{
    background: {fenster};
}}

QTabBar {{
    background: {fenster};
    border-bottom: 1px solid {raster};
    qproperty-drawBase: 0;
}}

/* Alle Reiter halten unten Platz für die Markierung frei — auch die nicht
   gewählten. Läge sie nur am gewählten Reiter, würde die Leiste beim Wechseln um
   zwei Pixel springen. Zurückgenommene Reiter treten über die Schriftfarbe zurück,
   nicht über den Kontrast: Sie müssen lesbar bleiben. */
QTabBar::tab {{
    padding: 9px 18px;
    margin-right: 2px;
    border: 1px solid transparent;
    border-bottom: 2px solid transparent;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    background: {fenster};
    color: {gedaempft};
}}

/* Der ausgewaehlte Reiter hebt sich durch eine hellere Flaeche ab, traegt die
   Markierungsfarbe an der Unterkante und behaelt eine Schriftfarbe, die dazu
   passt. */
QTabBar::tab:selected {{
    background: {"#2F3033" if dunkel else "#FFFFFF"};
    color: {schrift};
    border-color: {raster};
    border-bottom-color: {hervorhebung};
    font-weight: 600;
}}

QTabBar::tab:hover:!selected {{
    background: {hover};
    color: {schrift};
    border-bottom-color: {raster};
}}

QTableView, QTreeView, QListView, QTableWidget, QTableCornerButton::section {{
    background: palette(base);
    alternate-background-color: palette(alternate-base);
    color: palette(text);
    gridline-color: {raster};
    selection-background-color: {auswahl};
    selection-color: palette(text);
}}

QHeaderView::section {{
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid {raster};
    border-right: 1px solid {raster};
    font-weight: 600;
    background: palette(window);
    color: palette(window-text);
}}

QGroupBox {{
    font-weight: 600;
    border: 1px solid {raster};
    border-radius: 6px;
    margin-top: 14px;
    padding-top: 10px;
    color: palette(window-text);
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: palette(window-text);
}}

QPushButton {{
    padding: 6px 14px;
    border: 1px solid {raster};
    border-radius: 5px;
    background: palette(button);
    color: palette(button-text);
}}

QPushButton:hover {{
    background: {hover};
}}

QPushButton:disabled {{
    color: {gedaempft};
    border-color: {raster};
}}

QPushButton:default {{
    border-color: {hervorhebung};
}}

/* Der Fokus muss deutlich sichtbar sein — die Anwendung laesst sich vollstaendig
   mit der Tastatur bedienen, und wer das tut, muss jederzeit erkennen, wo er
   gerade steht. */
QPushButton:focus {{
    border: 2px solid {hervorhebung};
    padding: 5px 13px;
}}

QCheckBox:focus, QRadioButton:focus {{
    color: {hervorhebung};
}}

QTableView:focus, QTableWidget:focus, QTreeView:focus, QListView:focus {{
    border: 2px solid {hervorhebung};
}}

QLineEdit, QTimeEdit, QSpinBox, QComboBox, QDateEdit, QPlainTextEdit, QTextEdit {{
    padding: 5px 7px;
    border: 1px solid {raster};
    border-radius: 5px;
    background: palette(base);
    color: palette(text);
    selection-background-color: {auswahl};
    selection-color: palette(text);
}}

QLineEdit:focus, QTimeEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus,
QKeySequenceEdit:focus {{
    border: 2px solid {hervorhebung};
    padding: 4px 6px;
}}

QKeySequenceEdit {{
    padding: 5px 7px;
    border: 1px solid {raster};
    border-radius: 5px;
    background: palette(base);
    color: palette(text);
}}

QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
    color: {gedaempft};
}}

QComboBox QAbstractItemView {{
    background: palette(base);
    color: palette(text);
    selection-background-color: {auswahl};
    selection-color: palette(text);
}}

QCheckBox, QRadioButton, QLabel {{
    color: palette(window-text);
}}

QCheckBox:disabled, QRadioButton:disabled, QLabel:disabled {{
    color: {gedaempft};
}}

QStatusBar {{
    color: {gedaempft};
}}

QStatusBar::item {{
    border: none;
}}

QMenu {{
    background: palette(base);
    color: palette(text);
    border: 1px solid {raster};
}}

QMenu::item:selected {{
    background: {auswahl};
    color: palette(text);
}}

QCalendarWidget QWidget {{
    background: palette(base);
    color: palette(text);
}}

QScrollBar {{
    background: palette(window);
}}

QToolTip {{
    background: palette(base);
    color: palette(text);
    border: 1px solid {raster};
}}
"""


# -- Darstellungsmodus --------------------------------------------------------

MODUS_SYSTEM = MODUS_SYSTEM
MODUS_HELL = MODUS_HELL
MODUS_DUNKEL = MODUS_DUNKEL
DARSTELLUNGS_MODI = DARSTELLUNGS_MODI
MODUS_BEZEICHNUNGEN = MODUS_BEZEICHNUNGEN


def modus_ist_dunkel(modus: str, system_dunkel: bool) -> bool:
    """Sagt, ob bei diesem Modus dunkel dargestellt wird.

    Reine Funktion — dadurch lässt sich die Entscheidung prüfen, ohne eine
    Oberfläche aufzubauen. Unbekannte Werte verhalten sich wie „System".
    """
    if modus == MODUS_HELL:
        return False
    if modus == MODUS_DUNKEL:
        return True
    return system_dunkel


def helle_palette() -> QPalette:
    """Eine helle Palette für den erzwungenen hellen Modus."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(245, 246, 248))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(24, 25, 27))
    palette.setColor(QPalette.ColorRole.Base, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(249, 250, 251))
    palette.setColor(QPalette.ColorRole.Text, QColor(24, 25, 27))
    palette.setColor(QPalette.ColorRole.Button, QColor(240, 241, 243))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(24, 25, 27))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(59, 130, 246))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(24, 25, 27))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(120, 122, 127))
    _setze_inaktive_farben(palette, QColor(150, 152, 157))
    return palette


def dunkle_palette() -> QPalette:
    """Eine dunkle Palette für den erzwungenen dunklen Modus."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(32, 33, 36))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(232, 234, 237))
    palette.setColor(QPalette.ColorRole.Base, QColor(24, 25, 27))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(38, 39, 42))
    palette.setColor(QPalette.ColorRole.Text, QColor(232, 234, 237))
    palette.setColor(QPalette.ColorRole.Button, QColor(45, 46, 49))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(232, 234, 237))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(59, 130, 246))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(45, 46, 49))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(232, 234, 237))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(150, 152, 157))
    _setze_inaktive_farben(palette, QColor(120, 122, 127))
    return palette


def _setze_inaktive_farben(palette: QPalette, farbe: QColor) -> None:
    """Setzt die Schriftfarbe für nicht bedienbare Elemente.

    Ohne das zeichnet Qt inaktive Beschriftungen mit einer festen dunklen Farbe,
    die im dunklen Erscheinungsbild verschwindet.
    """
    gruppe = QPalette.ColorGroup.Disabled
    for rolle in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(gruppe, rolle, farbe)


def wende_darstellung_an(
    app: QApplication,
    modus: str,
    *,
    systempalette: QPalette | None = None,
) -> bool:
    """Setzt Style, Palette und Stylesheet passend zum gewählten Modus.

    Gibt zurück, ob dunkel dargestellt wird. Bei ``MODUS_SYSTEM`` wird die
    übergebene Systempalette wiederhergestellt — sie muss vor dem ersten Umschalten
    gemerkt worden sein, sonst bleibt eine zuvor erzwungene Palette stehen.
    """
    system_dunkel = erkenne_dunkel()
    dunkel = modus_ist_dunkel(modus, system_dunkel)

    if modus == MODUS_HELL:
        app.setPalette(helle_palette())
    elif modus == MODUS_DUNKEL:
        app.setPalette(dunkle_palette())
    elif systempalette is not None:
        app.setPalette(systempalette)

    app.setStyleSheet(erzeuge_stylesheet(dunkel))
    return dunkel


def benutze_fusion_style(app: QApplication) -> None:
    """Legt den plattformunabhängigen Zeichenstil „Fusion" fest.

    Nötig, weil die native Darstellung von macOS eigene Vorstellungen mitbringt:
    Sie zeichnet die Leiste hinter den Reitern im Erscheinungsbild des Systems,
    unabhängig davon, welche Farben das Stylesheet vorgibt. Im erzwungenen hellen
    Modus bliebe dort ein dunkler Balken mit dunkler Schrift stehen.

    Fusion verhält sich auf macOS, Windows und Linux gleich und befolgt die
    Stylesheets vollständig — was zugleich der Anforderung nach einem
    plattformübergreifend einheitlichen Erscheinungsbild entgegenkommt.
    """
    app.setStyle("Fusion")


#: Rückwärtskompatibler Name — wird beim Start einmal ausgewertet.
STYLESHEET = erzeuge_stylesheet()
