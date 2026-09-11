"""Ein Feld zur Aufnahme eines Tastenkürzels.

Zwei Eigenheiten, die ein einfaches ``QKeySequenceEdit`` nicht kennt:

**Solange aufgenommen wird, ist das globale Kürzel außer Betrieb.** Sonst löst
genau die Kombination, die der Nutzer gerade drückt — dieselbe, die schon gilt —
die Anwendung aus: Das Fenster kommt nach vorn und springt auf „Heute", mitten in
der Aufnahme. Das Feld meldet deshalb, wann es die Tasten für sich braucht.

**Doppelt belegte Kürzel werden rot markiert.** Ein Kürzel, das zwei Aktionen
auslösen soll, ist keine Kleinigkeit: Qt führt dann nur eine aus, und welche das
ist, hängt an der Reihenfolge. Bisher fiel das erst beim Speichern auf, mit einer
Meldung. Rot sieht man beim Tippen.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QFocusEvent
from PySide6.QtWidgets import QKeySequenceEdit, QWidget

from zeiterfassung.ui.styling import FARBE_FEHLER

#: Der Rahmen eines widersprüchlich belegten Feldes. Nur der Rahmen, nicht die
#: Schrift: Die muss in beiden Erscheinungsbildern aus der Palette kommen.
_KONFLIKT_STIL = (
    "QKeySequenceEdit {"
    f" border: 2px solid {FARBE_FEHLER};"
    " border-radius: 4px;"
    "}"
)

_KONFLIKT_HINWEIS = (
    "Dieses Kürzel ist doppelt vergeben. Von zwei Aktionen mit derselben "
    "Tastenkombination führt Qt nur eine aus — und welche, hängt an der "
    "Reihenfolge."
)


class KuerzelEingabe(QKeySequenceEdit):
    """Ein Eingabefeld, das meldet, wann es Tasten aufnimmt."""

    #: ``True``, sobald das Feld die Tasten braucht — ``False``, wenn es sie
    #: wieder freigibt.
    aufnahme = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._konflikt = False
        #: Damit der ursprüngliche Hinweis zurückkommt, wenn der Konflikt behoben
        #: ist — sonst bliebe die Warnung im Tooltip stehen.
        self._hinweis_vorher = ""

    def focusInEvent(self, ereignis: QFocusEvent) -> None:
        super().focusInEvent(ereignis)
        self.aufnahme.emit(True)

    def focusOutEvent(self, ereignis: QFocusEvent) -> None:
        super().focusOutEvent(ereignis)
        self.aufnahme.emit(False)

    def markiere_konflikt(self, konflikt: bool) -> None:
        """Rahmt das Feld rot ein, wenn dieses Kürzel doppelt vergeben ist."""
        if konflikt == self._konflikt:
            return
        self._konflikt = konflikt

        if konflikt:
            self._hinweis_vorher = self.toolTip()
            self.setStyleSheet(_KONFLIKT_STIL)
            self.setToolTip(_KONFLIKT_HINWEIS)
        else:
            self.setStyleSheet("")
            self.setToolTip(self._hinweis_vorher)

    @property
    def hat_konflikt(self) -> bool:
        return self._konflikt
