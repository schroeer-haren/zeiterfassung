"""Logdatei und globale Fehler-Hooks.

Die Anwendung läuft unter Windows über ``pythonw`` — dort gibt es kein
Konsolenfenster und damit kein ``sys.stderr``. Alles, was schiefgeht, muss
deshalb in der Logdatei landen und nicht auf einem nicht vorhandenen Kanal.
Aus demselben Grund werden unbehandelte Fehler aus Hintergrund-Threads (der
globale Hotkey läuft in einem eigenen Thread) über einen eigenen Hook
mitgeschrieben, statt still zu verschwinden.
"""

from __future__ import annotations

import logging
import sys
import threading
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType
from typing import Any

from zeiterfassung import pfade

__all__ = ["installiere_excepthooks", "richte_logging_ein"]

#: Rund 1 MB je Datei und drei Sicherungen — genug für Monate im Alltag.
MAX_BYTES = 1_000_000
BACKUP_ANZAHL = 3

#: Ergibt Zeilen wie ``2026-09-11 18:30:00 INFO     zeiterfassung.db: Meldung``.
LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"
DATUMS_FORMAT = "%Y-%m-%d %H:%M:%S"

#: Merkmal am Handler, an dem ein erneuter Aufruf seinen Vorgänger erkennt.
_HANDLER_MERKMAL = "zeiterfassung_loghandler"

Excepthook = Callable[[type[BaseException], BaseException, TracebackType | None], Any]
ThreadExcepthook = Callable[[Any], Any]

#: Die zuletzt installierten Hooks. Ein erneuter Aufruf darf sie nicht erneut
#: verketten, sonst landet jeder Fehler mehrfach im Log.
_installierter_hook: Excepthook | None = None
_installierter_thread_hook: ThreadExcepthook | None = None

_log = logging.getLogger(__name__)


def richte_logging_ein(*, pfad: Path | None = None, level: int = logging.INFO) -> Path:
    """Richtet die Logdatei ein und gibt ihren Pfad zurück.

    Ein erneuter Aufruf ersetzt den zuvor von hier gesetzten Handler, statt
    einen zweiten danebenzustellen — sonst stünde jede Zeile doppelt im Log.
    """
    ziel = Path(pfad) if pfad is not None else pfade.log_pfad()
    pfade.stelle_sicher(ziel)

    wurzel = logging.getLogger()
    for handler in list(wurzel.handlers):
        if getattr(handler, _HANDLER_MERKMAL, False):
            wurzel.removeHandler(handler)
            handler.close()

    handler = RotatingFileHandler(
        ziel,
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_ANZAHL,
        encoding="utf-8",
    )
    setattr(handler, _HANDLER_MERKMAL, True)
    handler.setFormatter(logging.Formatter(LOG_FORMAT, DATUMS_FORMAT))
    handler.setLevel(level)

    wurzel.addHandler(handler)
    wurzel.setLevel(level)
    return ziel


def installiere_excepthooks() -> None:
    """Schreibt unbehandelte Fehler ins Log — auch aus Nebenläufen.

    Gesetzt werden zwei Hooks:

    * ``sys.excepthook`` für das Hauptprogramm
    * ``threading.excepthook`` für Hintergrund-Threads (globaler Hotkey)

    Beide leiten den Fehler anschließend an den vorherigen Hook weiter, damit
    sich am bisherigen Verhalten nichts ändert. Ein erneuter Aufruf ist
    wirkungslos, solange die Hooks noch installiert sind.
    """
    global _installierter_hook, _installierter_thread_hook

    if _installierter_hook is not None and (
        sys.excepthook is _installierter_hook
        and threading.excepthook is _installierter_thread_hook
    ):
        return

    vorheriger_hook = sys.excepthook
    vorheriger_thread_hook = threading.excepthook

    def hook(
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_tb: TracebackType | None,
    ) -> None:
        _protokolliere(exc_type, exc_value, exc_tb, "Hauptprogramm")
        _weiterleiten(vorheriger_hook, (exc_type, exc_value, exc_tb))

    def thread_hook(args: Any) -> None:
        thread = getattr(args, "thread", None)
        name = getattr(thread, "name", None) or "unbenannt"
        _protokolliere(
            args.exc_type,
            args.exc_value,
            args.exc_traceback,
            f"Thread {name}",
        )
        _weiterleiten(vorheriger_thread_hook, (args,))

    sys.excepthook = hook
    threading.excepthook = thread_hook
    _installierter_hook = hook
    _installierter_thread_hook = thread_hook


def _protokolliere(
    exc_type: type[BaseException],
    exc_value: BaseException,
    exc_tb: TracebackType | None,
    ort: str,
) -> None:
    """Schreibt den Fehler samt Spurkette ins Log.

    Schlägt selbst das fehl, wird es verschluckt: Ein Fehler beim Protokollieren
    darf den Prozess nicht ein zweites Mal aus der Bahn werfen.
    """
    try:
        _log.critical(
            "Unbehandelter Fehler in %s", ort, exc_info=(exc_type, exc_value, exc_tb)
        )
    except Exception:  # noqa: BLE001 — der Hook darf nie selbst werfen
        pass


def _weiterleiten(hook: Callable[..., Any], argumente: tuple[Any, ...]) -> None:
    """Reicht den Fehler an den vorherigen Hook weiter.

    Scheitert dieser, bleibt das folgenlos. Unter Windows läuft die Anwendung
    über ``pythonw``; dort ist ``sys.stderr`` ``None`` und das gewohnte
    Ausgeben auf der Konsole kann nicht funktionieren — das Log hat den Fehler
    zu diesem Zeitpunkt bereits.
    """
    try:
        hook(*argumente)
    except Exception:  # noqa: BLE001 — siehe Docstring
        pass
