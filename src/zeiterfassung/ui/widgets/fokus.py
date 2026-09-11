"""Sorgt dafür, dass die Tabulatortaste jedes Bedienelement erreicht.

**Warum das nötig ist.** macOS kennt die Systemeinstellung „Full Keyboard
Access". Qt liest sie und legt sie in ``QStyleHints.tabFocusBehavior()`` ab — auf
dem Entwicklungsrechner mit dem Wert 3, also „Textfelder und Listen". Steht sie
so, dann überspringt Qt beim Tabben jedes Bedienelement, dessen Fokusrichtlinie
nicht **StrongFocus** enthält. ``QComboBox`` trägt von Haus aus aber nur
``TabFocus`` (gemessen: 1) und ist damit mit der Tabulatortaste nicht zu
erreichen. Genau daran scheiterte die Projektauswahl im Eintragsdialog: Datum,
Von, Bis und Notiz wurden erreicht, das Kombinationsfeld nicht.

Ein Kombinationsfeld *ist* eine Liste — die Einstellung „Textfelder und Listen"
will es also erreichbar haben. Ein Fehler von Qt ist das nicht: Es fragt die
Fokusrichtlinie ab, und die ist zu knapp gesetzt. Nachzulesen in
``QApplicationPrivate::focusNextPrevChild_helper``:

    uint focus_flag = qt_tab_all_widgets() ? Qt::TabFocus : Qt::StrongFocus;

Nur wenn das System „alle Bedienelemente" meldet, genügt also das
Tabulator-Bit (1); sonst ist die StrongFocus-Maske Pflicht, und die trägt nur,
wer 11 oder 15 hat.

**Auch Qt-Interna gehören dazu.** Gesetzt wird über alle Kindelemente, nicht nur
über die namentlich bekannten. Das ist Absicht: Die Reiterleiste ist der
``focusProxy`` des ``QTabWidget`` und trug von Haus aus ebenfalls nur
``TabFocus`` — mit der Korrektur ist sie erreichbar, vorher fehlte sie im
Durchlauf. Dasselbe gilt für die beiden ``QToolButton`` im Hauptfenster.

**Warum am Widget und nicht über den globalen Schalter.**
``QStyleHints.setTabFocusBehavior()`` ließe sich einmal für die ganze Anwendung
auf „alle Bedienelemente" stellen. Das hätte einen stillen Fehlerfall: Die
Plattform darf den Wert jederzeit wieder überschreiben, und dann fiele die
Bedienbarkeit ohne jede Meldung zurück. Die Richtlinie am Widget kann niemand
zurücknehmen; sie gilt auch dann, wenn ein Test ein Fenster ohne den
Anwendungsschalter aufbaut.

**Der Aufruf gehört ans Ende des Aufbaus**, einmal je Fenster. Dadurch steht die
Regel an einer Stelle statt bei jedem einzelnen Bedienelement, und ein später
hinzugefügtes ist automatisch mit dabei.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget


def mache_tab_erreichbar(wurzel: QWidget) -> None:
    """Gibt allen Bedienelementen unter ``wurzel`` die Richtlinie StrongFocus.

    Beschriftungen bleiben außen vor: Sie tragen ``NoFocus`` und sollen auch
    weiterhin nicht in der Reihe stehen. Wer StrongFocus schon hat, bleibt
    unangetastet — ein Drehfeld behält damit sein ``WheelFocus``, das zusätzlich
    das Mausrad einschließt.
    """
    for element in wurzel.findChildren(QWidget):
        richtlinie = element.focusPolicy()
        if richtlinie == Qt.FocusPolicy.NoFocus:
            continue
        if (richtlinie & Qt.FocusPolicy.StrongFocus) == Qt.FocusPolicy.StrongFocus:
            continue
        element.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
