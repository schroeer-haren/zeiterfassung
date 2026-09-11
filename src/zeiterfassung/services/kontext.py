"""Der Laufzeit-Kontext: alles, was die Ansichten gemeinsam brauchen.

Statt dass jede Ansicht die Datenbank selbst öffnet und die Einstellungen selbst
liest, bekommt sie diesen Kontext. Das hält die Verbindung bei genau einer und sorgt
dafür, dass ein Wechsel des Bundeslandes überall gleichzeitig wirkt.
"""

from __future__ import annotations

import sqlite3

from PySide6.QtCore import QObject

from zeiterfassung.domain.feiertage import DeutschlandFeiertage, FeiertagsProvider
from zeiterfassung.domain.modelle import Arbeitszeit
from zeiterfassung.services import einstellungen
from zeiterfassung.services.bus import AppSignale
from zeiterfassung.services.datenbank import StartErgebnis


class Kontext(QObject):
    """Verbindung, Signale und Einstellungen an einer Stelle."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        start: StartErgebnis,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.conn = conn
        self.start = start
        self.bus = AppSignale()

        self._feiertage: FeiertagsProvider | None = None
        self._feiertage_bundesland: str | None = None
        #: Beim Beenden wird die Verbindung geschlossen. Ansichten, die danach noch
        #: auf Signale reagieren, würden dann auf eine geschlossene Datenbank
        #: zugreifen — deshalb fragen sie vorher danach.
        self.ist_offen = True

    @property
    def arbeitszeit(self) -> Arbeitszeit:
        """Die aktuellen Arbeitszeit-Einstellungen aus der Datenbank."""
        return einstellungen.lade_arbeitszeit(self.conn)

    @property
    def feiertage(self) -> FeiertagsProvider:
        """Der Feiertagskalender des eingestellten Bundeslandes.

        Wird nur neu aufgebaut, wenn sich das Bundesland tatsächlich ändert — der
        Kalender rechnet sonst bei jedem Zugriff die Feiertage eines Jahres neu.
        """
        bundesland = self.arbeitszeit.bundesland
        if self._feiertage is None or self._feiertage_bundesland != bundesland:
            self._feiertage = DeutschlandFeiertage(bundesland)
            self._feiertage_bundesland = bundesland
        return self._feiertage

    def arbeitszeit_geaendert(self, arbeitszeit: Arbeitszeit) -> None:
        """Speichert neue Einstellungen und meldet die Änderung."""
        einstellungen.speichere_arbeitszeit(self.conn, arbeitszeit)
        # Der Feiertagskalender hängt am Bundesland und wird neu aufgebaut.
        self._feiertage = None
        self.bus.einstellungen_geaendert.emit()

    def schliessen(self) -> None:
        """Gibt die Datenbankverbindung frei.

        Das Merkmal ``ist_offen`` wird **vor** dem Schließen zurückgesetzt: Die
        Ansichten erfahren vom Beenden über Qt-Signale und könnten sonst versuchen,
        noch schnell etwas nachzuladen — auf eine Verbindung, die es nicht mehr gibt.
        """
        self.ist_offen = False
        try:
            self.conn.close()
        except sqlite3.Error:
            # Beim Beenden ist ein bereits geschlossener Zugriff kein Grund zu klagen.
            pass
