"""Waagerechtes Balkendiagramm — für „Stunden pro Projekt".

Waagerecht deshalb, weil die Beschriftungen Projektnamen sind: Stehen sie unter
senkrechten Säulen, muss man sie drehen oder abschneiden.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter

from zeiterfassung.ui.styling import gedaempfte_farbe_aktuell
from zeiterfassung.ui.widgets.diagramm_basis import DiagrammWidget


@dataclass(frozen=True, slots=True)
class Balken:
    """Ein Eintrag im Balkendiagramm."""

    bezeichnung: str
    wert: float
    farbe: str = "#3B82F6"
    zusatz: str = ""


class BalkenDiagramm(DiagrammWidget):
    """Zeigt eine Reihe von Werten als waagerechte Balken."""

    #: Höhe eines Balkens samt Abstand zum nächsten.
    ZEILENHOEHE = 30
    BALKENHOEHE = 18

    def __init__(self, parent=None):
        super().__init__(parent)
        self._balken: list[Balken] = []
        self._einheit = "h"
        self._beschriftungsbreite = 120

    def setze_daten(self, balken: Sequence[Balken], *, einheit: str = "h") -> None:
        """Übernimmt die anzuzeigenden Werte und zeichnet neu."""
        self._balken = list(balken)
        self._einheit = einheit
        self._ermittle_beschriftungsbreite()
        self.setMinimumHeight(max(120, len(self._balken) * self.ZEILENHOEHE + 40))
        self.update()

    def _ermittle_beschriftungsbreite(self) -> None:
        """Reserviert links so viel Platz, wie die längste Beschriftung braucht."""
        schrift = QFont(self.font())
        schrift.setPointSizeF(max(7.5, schrift.pointSizeF() - 1))
        masse = QFontMetrics(schrift)
        self._beschriftungsbreite = max(
            (masse.horizontalAdvance(balken.bezeichnung) for balken in self._balken),
            default=80,
        )
        self._beschriftungsbreite = min(self._beschriftungsbreite + 16, max(80, self.width() // 2))

    def zeichenflaeche(self) -> QRectF:
        links = self._beschriftungsbreite
        # Rechts bleibt Platz für den Wert neben dem Balken.
        rechts = 72
        return QRectF(
            links,
            10,
            max(1.0, self.width() - links - rechts),
            max(1.0, self.height() - 20),
        )

    def zeichne(self, maler: QPainter) -> None:
        if not self._balken:
            self._leerer_zustand(maler)
            return

        flaeche = self.zeichenflaeche()
        groesster = max((balken.wert for balken in self._balken), default=0.0)
        if groesster <= 0:
            self._leerer_zustand(maler, "Keine Stunden erfasst")
            return

        schrift = QFont(self.font())
        schrift.setPointSizeF(max(7.5, schrift.pointSizeF() - 1))
        maler.setFont(schrift)

        zeilenhoehe = min(
            self.ZEILENHOEHE,
            flaeche.height() / max(1, len(self._balken)),
        )

        for nummer, balken in enumerate(self._balken):
            oben = flaeche.top() + nummer * zeilenhoehe
            breite = flaeche.width() * (balken.wert / groesster)

            # Beschriftung links, rechtsbündig an den Balken heran.
            maler.setPen(QColor(gedaempfte_farbe_aktuell()))
            maler.drawText(
                QRectF(4, oben, self._beschriftungsbreite - 12, zeilenhoehe),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                balken.bezeichnung,
            )

            balkenhoehe = min(self.BALKENHOEHE, zeilenhoehe - 6)
            rechteck = QRectF(
                flaeche.left(),
                oben + (zeilenhoehe - balkenhoehe) / 2,
                max(2.0, breite),
                balkenhoehe,
            )
            maler.setPen(Qt.PenStyle.NoPen)
            maler.setBrush(QColor(balken.farbe))
            maler.drawRoundedRect(rechteck, 3, 3)

            # Wert rechts neben dem Balken.
            beschriftung = f"{balken.wert:g} {self._einheit}"
            if balken.zusatz:
                beschriftung = f"{beschriftung}  {balken.zusatz}"
            self._text(
                maler,
                QPointF(rechteck.right() + 8, oben + zeilenhoehe / 2 - 10),
                beschriftung,
                farbe=gedaempfte_farbe_aktuell(),
            )
