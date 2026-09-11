"""Gemeinsame Grundlage der selbstgezeichneten Diagramme.

Die Diagramme sind bewusst von Hand gezeichnet statt mit einem Diagrammpaket: Für
Balken und Linien ist der Aufwand gering, die Darstellung fügt sich in das
Farbschema ein, und die Achsenrechnung liegt getrennt in ``domain/skala.py`` und ist
damit prüfbar.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from zeiterfassung.ui.styling import (
    gedaempfte_farbe_aktuell,
    rasterfarbe_aktuell,
)


class DiagrammWidget(QWidget):
    """Basisklasse mit Achsen, Raster und Beschriftungen."""

    #: Rand um die eigentliche Zeichenfläche, damit Beschriftungen Platz haben.
    RAND_OBEN = 16
    RAND_RECHTS = 16
    RAND_UNTEN = 34
    RAND_LINKS = 64

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(180)
        # Ohne diese Angabe zeichnet Qt den Hintergrund nicht mit und die Fläche
        # bliebe durchsichtig.
        self.setAutoFillBackground(False)

    # -- Geometrie ------------------------------------------------------------

    def zeichenflaeche(self) -> QRectF:
        """Der Bereich, in dem die Daten liegen — ohne die Ränder für Beschriftung."""
        return QRectF(
            self.RAND_LINKS,
            self.RAND_OBEN,
            max(1.0, self.width() - self.RAND_LINKS - self.RAND_RECHTS),
            max(1.0, self.height() - self.RAND_OBEN - self.RAND_UNTEN),
        )

    # -- Zeichenhelfer --------------------------------------------------------

    def _stift(self, farbe: str | QColor, breite: float = 1.0, gestrichelt: bool = False) -> QPen:
        """Erzeugt einen Stift, der auf Bildschirmen mit hoher Auflösung scharf bleibt.

        Ein kosmetischer Stift behält seine Breite in Gerätepixeln. Ohne das werden
        dünne Linien auf Retina-Bildschirmen unscharf oder doppelt breit.
        """
        stift = QPen(QColor(farbe))
        stift.setWidthF(breite)
        stift.setCosmetic(True)
        if gestrichelt:
            stift.setStyle(Qt.PenStyle.DashLine)
        return stift

    def _text(
        self,
        maler: QPainter,
        position: QPointF,
        text: str,
        *,
        ausrichtung: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft,
        farbe: str | None = None,
        fett: bool = False,
    ) -> None:
        """Zeichnet einen Text an der angegebenen Stelle."""
        schrift = QFont(self.font())
        schrift.setBold(fett)
        schrift.setPointSizeF(max(7.5, schrift.pointSizeF() - 1))
        maler.setFont(schrift)
        maler.setPen(QColor(farbe or gedaempfte_farbe_aktuell()))

        breite = QFontMetrics(schrift).horizontalAdvance(text) + 4
        maler.drawText(
            QRectF(position.x(), position.y(), breite, 20),
            ausrichtung | Qt.AlignmentFlag.AlignVCenter,
            text,
        )

    def _raster_und_achse(
        self,
        maler: QPainter,
        ticks: list[float],
        min_wert: float,
        max_wert: float,
        *,
        formatiere=lambda wert: f"{wert:g}",
    ) -> None:
        """Zeichnet waagerechte Rasterlinien mit Beschriftung."""
        flaeche = self.zeichenflaeche()
        nennwert = max_wert - min_wert or 1.0

        for tick in ticks:
            anteil = (tick - min_wert) / nennwert
            y = flaeche.bottom() - anteil * flaeche.height()

            ist_null = abs(tick) < 1e-9
            maler.setPen(self._stift(rasterfarbe_aktuell() if not ist_null else "#9CA3AF", 1.0))
            maler.drawLine(QPointF(flaeche.left(), y), QPointF(flaeche.right(), y))

            self._text(
                maler,
                QPointF(4, y - 10),
                formatiere(tick),
                ausrichtung=Qt.AlignmentFlag.AlignRight,
            )

    def _leerer_zustand(self, maler: QPainter, text: str = "Keine Daten im Zeitraum") -> None:
        """Schreibt einen Hinweis, wenn es nichts zu zeichnen gibt."""
        flaeche = self.zeichenflaeche()
        schrift = QFont(self.font())
        schrift.setPointSizeF(max(9.0, schrift.pointSizeF()))
        maler.setFont(schrift)
        maler.setPen(QColor(gedaempfte_farbe_aktuell()))
        maler.drawText(flaeche, Qt.AlignmentFlag.AlignCenter, text)

    def paintEvent(self, ereignis) -> None:  # noqa: N802 — Qt-Vorgabe
        maler = QPainter(self)
        maler.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        maler.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self.zeichne(maler)
        maler.end()

    def zeichne(self, maler: QPainter) -> None:
        """Zeichnet den Inhalt. Wird von den abgeleiteten Klassen gefüllt."""
        raise NotImplementedError
