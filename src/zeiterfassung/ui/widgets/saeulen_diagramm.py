"""Säulendiagramm mit Soll-Markierung — für „Ist und Soll pro Woche".

Je Zeitabschnitt steht eine Säule für die geleistete Zeit; dahinter zeigt ein
hellerer Balken das Soll. Weicht beides voneinander ab, ist das auf einen Blick
sichtbar, ohne dass man Zahlen vergleichen muss.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter

from zeiterfassung.domain.skala import achsen_ticks, position, wertebereich
from zeiterfassung.ui.styling import gedaempfte_farbe_aktuell
from zeiterfassung.ui.widgets.diagramm_basis import DiagrammWidget


@dataclass(frozen=True, slots=True)
class Saeule:
    """Ein Zeitabschnitt im Säulendiagramm."""

    bezeichnung: str
    ist: float
    soll: float = 0.0
    farbe: str = "#3B82F6"


class SaeulenDiagramm(DiagrammWidget):
    """Zeigt je Abschnitt eine Säule für Ist und einen Schatten für das Soll."""

    #: Mindestbreite je Säule samt Abstand.
    MINDESTBREITE = 46

    def __init__(self, parent=None):
        super().__init__(parent)
        self._saeulen: list[Saeule] = []
        self._einheit = "h"

    def setze_daten(self, saeulen: Sequence[Saeule], *, einheit: str = "h") -> None:
        self._saeulen = list(saeulen)
        self._einheit = einheit
        self.update()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 — Qt-Vorgabe
        """Die kleinste sinnvolle Größe.

        Je Säule wird eine Mindestbreite reserviert, damit die Beschriftungen darunter
        Platz haben. Bewusst ohne Rückgriff auf ``super()`` — die Basisklasse greift
        auf ``sizeHint`` zu, und ein gegenseitiger Aufruf endet in einer Endlosschleife.
        """
        breite = max(240, len(self._saeulen) * self.MINDESTBREITE + self.RAND_LINKS + self.RAND_RECHTS)
        return QSize(breite, 180)

    def sizeHint(self) -> QSize:  # noqa: N802 — Qt-Vorgabe
        return QSize(max(320, len(self._saeulen) * self.MINDESTBREITE), 220)

    def zeichne(self, maler: QPainter) -> None:
        if not self._saeulen:
            self._leerer_zustand(maler)
            return

        alle_werte = [saeule.ist for saeule in self._saeulen] + [
            saeule.soll for saeule in self._saeulen
        ]
        min_wert, max_wert = wertebereich(alle_werte)
        # Etwas Luft nach oben, damit die höchste Säule nicht am Rand klebt.
        max_wert = max_wert * 1.1 if max_wert > 0 else 1.0

        flaeche = self.zeichenflaeche()
        ticks = achsen_ticks(min_wert, max_wert, 4)

        # Die Werte werden bereits in der Einheit übergeben, in der sie angezeigt
        # werden sollen (Stunden). Hier darf deshalb nicht noch einmal umgerechnet
        # werden — sonst stünde an der Achse 0,667 statt 40.
        self._raster_und_achse(
            maler,
            ticks,
            min_wert,
            max_wert,
            formatiere=lambda wert: f"{wert:g}",
        )

        grundlinie = position(0.0, min_wert, max_wert, flaeche.height()) + flaeche.top()
        anzahl = len(self._saeulen)
        spaltenbreite = flaeche.width() / anzahl
        balkenbreite = min(38.0, spaltenbreite * 0.55)

        schrift = QFont(self.font())
        schrift.setPointSizeF(max(7.5, schrift.pointSizeF() - 1))
        maler.setFont(schrift)
        masse = QFontMetrics(schrift)

        for nummer, saeule in enumerate(self._saeulen):
            mitte = flaeche.left() + spaltenbreite * (nummer + 0.5)
            links = mitte - balkenbreite / 2

            # Soll als heller Balken im Hintergrund.
            if saeule.soll > 0:
                soll_oben = position(saeule.soll, min_wert, max_wert, flaeche.height()) + flaeche.top()
                maler.setPen(Qt.PenStyle.NoPen)
                farbe = QColor(saeule.farbe)
                farbe.setAlpha(60)
                maler.setBrush(farbe)
                maler.drawRoundedRect(
                    QRectF(links, soll_oben, balkenbreite, max(1.0, grundlinie - soll_oben)), 3, 3
                )

            # Ist als kräftige Säule davor.
            if saeule.ist > 0:
                ist_oben = position(saeule.ist, min_wert, max_wert, flaeche.height()) + flaeche.top()
                maler.setBrush(QColor(saeule.farbe))
                maler.drawRoundedRect(
                    QRectF(links, ist_oben, balkenbreite, max(1.0, grundlinie - ist_oben)), 3, 3
                )

            # Beschriftung unter der Grundlinie, notfalls abgeschnitten.
            beschriftung = saeule.bezeichnung
            while beschriftung and masse.horizontalAdvance(beschriftung) > spaltenbreite - 4:
                beschriftung = beschriftung[:-1]
            self._text(
                maler,
                QPointF(mitte - masse.horizontalAdvance(beschriftung) / 2, grundlinie + 6),
                beschriftung,
            )

        # Grundlinie zuletzt, damit sie über den Säulen liegt.
        maler.setPen(self._stift("#9CA3AF", 1.0))
        maler.drawLine(
            QPointF(flaeche.left(), grundlinie), QPointF(flaeche.right(), grundlinie)
        )
