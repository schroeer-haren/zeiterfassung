"""Urlaubsanspruch und Übertrag eines Jahres eintragen.

Beides wird in **Tagen** angegeben, nicht in Halbtagen: Niemand sagt „ich habe
24 Halbtage Urlaub". Geführt wird es trotzdem in Halbtagen, weil 0,5 binär nicht
exakt ist und sich über Jahre zu Fehlern summiert — die Umrechnung geschieht
deshalb genau einmal, an der Grenze zur Oberfläche.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.domain.modelle import HALBTAGE_PRO_TAG, Urlaubskonto
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar


def _tage_feld() -> QDoubleSpinBox:
    """Ein Feld für eine Anzahl Urlaubstage, halbe Tage möglich."""
    feld = QDoubleSpinBox()
    feld.setDecimals(1)
    feld.setSingleStep(0.5)
    feld.setRange(-365.0, 365.0)
    feld.setSuffix(" Tage")

    from PySide6.QtGui import QFontMetrics

    # Gemessen statt geraten: Eine feste Breite wäre bei einer anderen
    # Schriftgröße zu knapp, und der Wert wäre abgeschnitten.
    feld.setFixedWidth(QFontMetrics(feld.font()).horizontalAdvance("365,0 Tage") + 40)
    return feld


class UrlaubsanspruchDialog(QDialog):
    """Fragt Anspruch und Übertrag ab."""

    def __init__(self, kontext: Kontext, *, konto: Urlaubskonto, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        self._konto = konto

        self.setWindowTitle(f"Urlaubsanspruch {konto.jahr}")
        self.setMinimumWidth(420)
        self._baue_oberflaeche()
        mache_tab_erreichbar(self)

    def _baue_oberflaeche(self) -> None:
        layout = QVBoxLayout(self)

        hinweis = QLabel(
            f"Der Anspruch für {self._konto.jahr}. Der Übertrag kommt aus dem "
            "Vorjahr und steht in dessen Zeile."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        layout.addWidget(hinweis)

        formular = QFormLayout()

        self.feld_anspruch = _tage_feld()
        self.feld_anspruch.setValue(self._konto.anspruch_halbtage / HALBTAGE_PRO_TAG)
        formular.addRow("Anspruch im Jahr", self.feld_anspruch)

        self.feld_uebertrag = _tage_feld()
        self.feld_uebertrag.setValue(self._konto.uebertrag_halbtage / HALBTAGE_PRO_TAG)
        formular.addRow("Übertrag aus dem Vorjahr", self.feld_uebertrag)

        layout.addLayout(formular)

        knoepfe = QDialogButtonBox()
        knoepfe.addButton("Speichern", QDialogButtonBox.ButtonRole.AcceptRole)
        knoepfe.addButton("Abbrechen", QDialogButtonBox.ButtonRole.RejectRole)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        layout.addWidget(knoepfe)

    # -- Werte ----------------------------------------------------------------

    def _als_halbtage(self, feld: QDoubleSpinBox) -> int:
        """Rechnet die Eingabe in Halbtage um.

        Gerundet wird auf halbe Tage: Das Feld lässt zwar eine Schrittweite von
        0,5 zu, aber nichts hindert daran, 7,3 einzutippen. Ohne Rundung stünde
        in der Datenbank ein Wert, den die Anzeige nicht wiederhergibt.
        """
        return round(feld.value() * HALBTAGE_PRO_TAG)

    def anspruch_halbtage(self) -> int:
        return self._als_halbtage(self.feld_anspruch)

    def uebertrag_halbtage(self) -> int:
        return self._als_halbtage(self.feld_uebertrag)
