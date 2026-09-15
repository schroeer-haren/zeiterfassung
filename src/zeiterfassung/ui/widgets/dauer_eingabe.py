"""Ein Eingabefeld für eine Dauer.

Versteht sowohl ``8:00`` als auch ``8`` und ``7,5``. Die Umrechnung liegt in
``domain.zeit`` und ist dort geprüft — hier geht es nur um die Bedienung.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLineEdit

from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.domain.zeit import formatiere_dauer, parse_dauer


class DauerEingabe(QLineEdit):
    """Ein Eingabefeld, das eine Dauer als Minuten führt."""

    wert_geaendert = Signal(int)

    def __init__(self, minuten: int = 0, parent=None):
        super().__init__(parent)
        self._minuten = minuten
        self.setPlaceholderText("H:MM")
        self.setMaxLength(6)
        self.setFixedWidth(78)
        self.setToolTip("Eingabe als 8:00, 8 oder 7,5 — alles bedeutet dasselbe Maß in Stunden.")
        self.setze_minuten(minuten)

    def minuten(self) -> int:
        """Der aktuelle Wert in Minuten — aus dem Text, siehe ``ZeitEingabe.minuten``."""
        gelesen = self._lese_eingabe()
        return self._minuten if gelesen is None else gelesen

    def setze_minuten(self, minuten: int) -> None:
        self._minuten = minuten
        self.setText(formatiere_dauer(minuten))

    def _lese_eingabe(self) -> int | None:
        try:
            return parse_dauer(self.text())
        except ValidierungsFehler:
            return None

    def pruefe(self) -> str | None:
        """Gibt eine Fehlermeldung zurück, wenn die Eingabe unbrauchbar ist."""
        if self._lese_eingabe() is None:
            return f"„{self.text()}“ ist keine gültige Dauer. Erwartet wird etwa 8:00 oder 7,5."
        return None

    def focusOutEvent(self, ereignis) -> None:  # noqa: N802 — Qt-Vorgabe
        gelesen = self._lese_eingabe()
        if gelesen is not None:
            self._minuten = gelesen
            self.setText(formatiere_dauer(gelesen))
            self.wert_geaendert.emit(gelesen)
        super().focusOutEvent(ereignis)

    def keyPressEvent(self, ereignis) -> None:  # noqa: N802 — Qt-Vorgabe
        text = ereignis.text()
        # Steuerzeichen durchlassen — Begründung in ``ZeitEingabe.keyPressEvent``.
        if text and text.isprintable() and not (text.isdigit() or text in (":", ".", ",")):
            ereignis.ignore()
            return
        super().keyPressEvent(ereignis)
