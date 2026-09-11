"""Die eingerichtete Anwendung neu starten.

Gebraucht wird das an einer Stelle: Nach dem Einspielen einer Sicherung muss die
laufende Anwendung ihre Datenbank schließen und durch eine neue ersetzt bekommen.
Sie kann danach nicht weiterlaufen — die geöffnete Verbindung zeigt auf die alte
Datei — und beendet sich deshalb. Damit der Nutzer nicht vor einem leeren
Bildschirm sitzt, wird die eingerichtete Fassung neu gestartet.

**Im gebündelten Programm ist das der eigene Weg.** Dort zeigt ``sys.executable``
auf die laufende Anwendung; sie wird als eigenständiger Prozess neu gestartet.
Läuft der Code dagegen aus dem Quelltext — beim Entwickeln —, gibt es kein
eingerichtetes Programm, und die Meldung sagt, was zu tun ist.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from zeiterfassung.services import verknuepfung_inhalt
from zeiterfassung.system.autostart import ist_gebuendelt

__all__ = ["starte_installierte"]


def starte_installierte() -> str | None:
    """Startet die eingerichtete Fassung als eigenständigen Prozess.

    Der Aufrufer sollte sich danach beenden: Zwei Instanzen würden sich um
    dieselbe Datenbank streiten, und die Sperre ließe ohnehin nur eine zu.

    Gibt ``None`` zurück, wenn der Start gelungen ist — sonst eine deutsche
    Meldung.
    """
    programm = _programm()
    if programm is None:
        return (
            "Es ist keine eingerichtete Fassung vorhanden. Die Anwendung lässt sich "
            "über „uv run zeiterfassung-einrichten“ einrichten."
        )

    try:
        subprocess.Popen(
            [str(programm)],
            # Vom aufrufenden Prozess lösen: Sonst bliebe die neue Fassung am alten
            # hängen und würde mit ihm beendet.
            start_new_session=True,
            # Kein Konsolenfenster unter Windows.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if sys.platform == "win32"
            else 0,
        )
    except OSError as fehler:
        return f"Die Anwendung ließ sich nicht neu starten: {fehler}"
    return None


def _programm() -> Path | None:
    """Das Programm, das neu gestartet werden soll.

    Im Bündel ist das die laufende Anwendung selbst. Sonst wird nachgesehen, ob
    eine eingerichtete Fassung im Benutzerprofil liegt.
    """
    if ist_gebuendelt():
        laufend = Path(sys.executable).resolve()
        return laufend if laufend.exists() else None

    eingerichtet = verknuepfung_inhalt.ausfuehrbar(verknuepfung_inhalt.programmpfad())
    return eingerichtet if eingerichtet.exists() else None
