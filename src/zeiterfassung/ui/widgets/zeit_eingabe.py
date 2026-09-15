"""Ein Eingabefeld für Uhrzeiten.

Qt bringt mit ``QTimeEdit`` bereits ein Feld mit — es kennt aber kein „24:00", weil
es einen Zeitpunkt und keine Tagesgrenze darstellt. Für die Endzeit eines Eintrags ist
24:00 jedoch ein legitimer und häufig gebrauchter Wert (eine Schicht bis Mitternacht).
Deshalb ein eigenes Feld auf Basis von ``parse_uhrzeit``: Es versteht „8:00", „800",
„8" und „24:00" und meldet Ungültiges verständlich.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLineEdit

from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.domain.zeit import formatiere_uhrzeit, parse_uhrzeit


class ZeitEingabe(QLineEdit):
    """Ein Eingabefeld, das eine Uhrzeit als Minuten seit Mitternacht führt."""

    wert_geaendert = Signal(int)

    def __init__(self, minuten: int = 0, *, erlaubt_24_uhr: bool = False, parent=None):
        super().__init__(parent)
        self._minuten = minuten
        self._erlaubt_24_uhr = erlaubt_24_uhr
        self.setPlaceholderText("HH:MM")
        self.setMaxLength(5)
        self.setFixedWidth(72)
        self.setAlignment(self.alignment())
        self.setze_minuten(minuten)

    def minuten(self) -> int:
        """Der aktuelle Wert in Minuten seit Mitternacht.

        Gelesen wird der Text, nicht der zuletzt übernommene Wert: Wer tippt und
        direkt Enter drückt, verlässt das Feld nie, und ``focusOutEvent`` läuft
        nicht. Gespeichert würde sonst, was vor dem Tippen dastand. Nur ein
        unlesbarer Text fällt auf den letzten gültigen Wert zurück.
        """
        gelesen = self._lese_eingabe()
        return self._minuten if gelesen is None else gelesen

    def setze_minuten(self, minuten: int) -> None:
        """Setzt den Wert und aktualisiert die Anzeige."""
        self._minuten = minuten
        self.setText(formatiere_uhrzeit(minuten))

    def _lese_eingabe(self) -> int | None:
        """Liest den eingetippten Text. Gibt ``None`` zurück, wenn er unbrauchbar ist."""
        try:
            minuten = parse_uhrzeit(self.text())
        except ValidierungsFehler:
            return None

        if minuten == 1440 and not self._erlaubt_24_uhr:
            return None
        return minuten

    def pruefe(self) -> str | None:
        """Prüft die Eingabe und gibt eine Fehlermeldung zurück, falls sie taugt.

        Wird vom Dialog abgefragt, damit die Meldung dort im Zusammenhang erscheint
        und nicht als kleiner roter Rahmen am Feld.
        """
        if self._lese_eingabe() is None:
            if self._erlaubt_24_uhr:
                return "Bitte eine Uhrzeit zwischen 00:00 und 24:00 angeben."
            return "Bitte eine Uhrzeit zwischen 00:00 und 23:59 angeben."
        return None

    def fokussiere_und_markiere(self) -> None:
        """Setzt den Fokus auf das Feld und wählt den Inhalt aus."""
        self.setFocus()
        self.selectAll()

    def focusOutEvent(self, ereignis) -> None:  # noqa: N802 — Qt-Vorgabe
        """Beim Verlassen wird die Eingabe vereinheitlicht, falls sie lesbar war."""
        gelesen = self._lese_eingabe()
        if gelesen is not None:
            self._minuten = gelesen
            self.setText(formatiere_uhrzeit(gelesen))
            self.wert_geaendert.emit(gelesen)
        super().focusOutEvent(ereignis)

    def keyPressEvent(self, ereignis) -> None:  # noqa: N802 — Qt-Vorgabe
        """Eingaben mit Doppelpunkt oder Ziffern durchlassen, Rest ignorieren."""
        text = ereignis.text()
        # Nur druckbare Zeichen prüfen: Unter Windows bringen Entf, Rücktaste und
        # Strg+A Steuerzeichen als Text mit (``\x7f``, ``\x08``, ``\x01``). Würden
        # die mitgefiltert, ließe sich im Feld nichts mehr löschen — auf dem Mac
        # fällt das nicht auf, weil der Text dort anders aussieht.
        if text and text.isprintable() and not (text.isdigit() or text in (":", ".", ",")):
            ereignis.ignore()
            return
        super().keyPressEvent(ereignis)
