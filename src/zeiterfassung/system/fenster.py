"""Wie sich die Anwendung gegenüber dem Fensterserver verhält.

Ein eigenes Modul, obwohl es hier nur um zwei kleine Funktionen geht: Sie werden
sowohl beim Start (:mod:`zeiterfassung.app`) als auch vom Fenster
(:mod:`zeiterfassung.ui.hauptfenster`) gebraucht. Lägen sie in ``app``, entstünde
ein Ringschluss — ``app`` baut das Hauptfenster auf, und das Hauptfenster griffe
auf ``app`` zurück.

Alles hier ist plattformabhängig und tut auf den anderen Systemen nichts. Der
Aufrufer muss sich darum nicht kümmern: Jede Funktion meldet über ihren
Rückgabewert, ob sie etwas bewirkt hat, und wirft nie.
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

__all__ = ["mit_fensterserver", "setze_dock_sichtbar"]


def mit_fensterserver() -> bool:
    """Ob die Anwendung in einer Sitzung mit Fensterserver läuft.

    Ohne Bildschirm — in Tests mit ``QT_QPA_PLATFORM=offscreen`` oder in einer
    Sitzung über SSH — gibt es keine Ablage, die ein Symbol zeigen könnte. Der
    AppKit-Aufruf unterbliebe dort nicht folgenlos: Er meldete den Prozess bei
    einem Fensterserver an, den es nicht gibt.
    """
    app = QApplication.instance()
    return app is not None and app.platformName() == "cocoa"


def setze_dock_sichtbar(sichtbar: bool, plattform: str | None = None) -> bool:
    """Blendet das Symbol der Anwendung in der Ablage ein oder aus — macOS.

    Die Zeiterfassung läuft den ganzen Tag im Hintergrund. Dauerhaft in der Ablage
    und im Fensterwechsel zu stehen, wäre dort nur im Weg: Man sucht dort Fenster,
    und es gibt keines, solange die Anwendung im Hintergrund wartet.

    **Windows und Linux brauchen dafür nichts.** Dort gibt es ohne sichtbares
    Fenster auch keinen Eintrag in der Taskleiste — der Zusammenhang ergibt sich
    aus dem Fenster. macOS kennt ihn nicht: Ein laufendes Programm steht dort
    immer in der Ablage. Deshalb wird hier die Rolle des Programms umgestellt —
    ``Regular`` mit Symbol, ``Accessory`` ohne.

    Gibt zurück, ob etwas umgestellt wurde. Ohne AppKit oder ohne Bildschirm
    bleibt es beim bisherigen Verhalten; der Start läuft weiter.
    """
    gewaehlt = sys.platform if plattform is None else plattform
    if gewaehlt != "darwin" or not mit_fensterserver():
        return False

    try:
        from AppKit import (
            NSApplication,
            NSApplicationActivationPolicyAccessory,
            NSApplicationActivationPolicyRegular,
        )
    except Exception:  # noqa: BLE001 — pyobjc gehört nicht überall dazu
        return False

    richtlinie = (
        NSApplicationActivationPolicyRegular
        if sichtbar
        else NSApplicationActivationPolicyAccessory
    )
    NSApplication.sharedApplication().setActivationPolicy_(richtlinie)
    return True
