"""Start der Anwendung: Datenbank öffnen, Fenster aufbauen, Tray einrichten."""

from __future__ import annotations

import sys

from PySide6.QtCore import QLockFile, QStandardPaths
from PySide6.QtWidgets import QApplication, QMessageBox

from zeiterfassung import __version__
from zeiterfassung.config import effektives_datenverzeichnis, laden
from zeiterfassung.konstanten import APP_NAME, ORG_NAME
from zeiterfassung.logging_setup import installiere_excepthooks, richte_logging_ein
from zeiterfassung.pfade import datenbank_pfad, stelle_sicher
from zeiterfassung.services import einstellungen
from zeiterfassung.services.datenbank import oeffne_datenbank
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.hauptfenster import Hauptfenster
from zeiterfassung.ui.lokalisierung import installiere_deutsche_uebersetzung
from zeiterfassung.ui.styling import benutze_fusion_style, wende_darstellung_an
from zeiterfassung.ui.symbole import app_symbol


def _sichere_einzelinstanz() -> QLockFile | None:
    """Stellt sicher, dass die Anwendung nur einmal läuft.

    Ohne diese Sperre führen Autostart und ein zusätzlicher manueller Start zu zwei
    Tray-Symbolen, zwei Sicherungsläufen und zwei Programmen, die gleichzeitig in
    dieselbe Datenbank schreiben.
    """
    verzeichnis = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.TempLocation
    )
    sperre = QLockFile(f"{verzeichnis}/{APP_NAME}.lock")
    sperre.setStaleLockTime(30_000)
    if sperre.tryLock(100):
        return sperre

    QMessageBox.information(
        None,
        APP_NAME,
        f"{APP_NAME} läuft bereits.\n\n"
        "Das Fenster lässt sich über das Symbol in der Menüleiste öffnen.",
    )
    return None


def _oeffne_kontext(app: QApplication):
    """Öffnet die Datenbank und bringt sie auf den aktuellen Schemastand.

    Gibt ``None`` zurück, wenn das nicht gelingt — dann wurde bereits eine Meldung
    angezeigt und der Start wird abgebrochen.
    """
    daten_verzeichnis = effektives_datenverzeichnis(laden())
    pfad = datenbank_pfad(daten_verzeichnis)

    try:
        conn, start = oeffne_datenbank(pfad)
    except Exception as fehler:  # noqa: BLE001 — jede Ursache soll sichtbar werden
        QMessageBox.critical(
            None,
            APP_NAME,
            "Die Datenbank konnte nicht geöffnet werden.\n\n"
            f"{fehler}\n\n"
            f"Ort: {pfad}",
        )
        return None

    kontext = Kontext(conn, start)
    wende_darstellung_an(app, einstellungen.lade_darstellung(conn))
    return kontext


def main() -> int:
    """Einstiegspunkt der Anwendung."""
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationVersion(__version__)
    benutze_fusion_style(app)
    app.setWindowIcon(app_symbol())

    log_pfad = stelle_sicher(richte_logging_ein())
    installiere_excepthooks()
    installiere_deutsche_uebersetzung(app)

    # Die Systempalette wird gemerkt, **bevor** ein Modus sie überschreibt. Ohne
    # diese Kopie ließe sich „Wie das System" später nicht wiederherstellen.
    systempalette = app.palette()

    # Das Schließen des Fensters beendet die Anwendung nicht — sie bleibt im Tray.
    # Ohne diese Zeile verschwindet sie beim Schließen, obwohl ein Tray-Symbol
    # eingerichtet ist.
    app.setQuitOnLastWindowClosed(False)

    sperre = _sichere_einzelinstanz()
    if sperre is None:
        return 0

    kontext = _oeffne_kontext(app)
    if kontext is None:
        return 1

    fenster = Hauptfenster(kontext, log_pfad=log_pfad, systempalette=systempalette)
    fenster.show()

    app.aboutToQuit.connect(kontext.schliessen)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
