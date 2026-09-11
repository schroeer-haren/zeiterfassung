"""Start der Anwendung: Datenbank öffnen, Fenster aufbauen, Tray einrichten."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QStandardPaths, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from zeiterfassung import __version__
from zeiterfassung.config import effektives_datenverzeichnis, laden
from zeiterfassung.konstanten import APP_NAME, ORG_NAME
from zeiterfassung.logging_setup import installiere_excepthooks, richte_logging_ein
from zeiterfassung.pfade import datenbank_pfad, stelle_sicher
from zeiterfassung.services import einstellungen
from zeiterfassung.services.datenbank import oeffne_datenbank
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.system.hotkey import HotkeyDienst
from zeiterfassung.system.tray import TraySymbol
from zeiterfassung.ui import symbole
from zeiterfassung.ui.hauptfenster import Hauptfenster
from zeiterfassung.ui.lokalisierung import installiere_deutsche_uebersetzung
from zeiterfassung.ui.styling import benutze_fusion_style, wende_darstellung_an
from zeiterfassung.ui.symbole import app_symbol

#: Kennung, unter der Windows die Anwendung in der Taskleiste führt.
#:
#: Windows fasst Fenster über die „AppUserModelID“ zusammen. Ohne eigene Kennung
#: gilt der Interpreter (``python.exe``) als Anwendung und die Taskleiste zeigt
#: dessen Symbol — auch dann, wenn für die Fenster ein Symbol gesetzt ist. Der
#: Aufbau folgt der Empfehlung von Microsoft: ``Firma.Produkt``.
APP_USER_MODEL_ID = f"{ORG_NAME}.{APP_NAME}"


def setze_plattform_symbol(plattform: str | None = None) -> None:
    """Setzt das Symbol, mit dem das System die Anwendung selbst führt.

    ``QApplication.setWindowIcon()`` gilt den Fenstern. Davon getrennt ist das
    Symbol des *Prozesses*: Die Ablage von macOS und die Taskleiste von Windows
    zeigen es, und beide lesen es nicht aus dem Qt-Symbol, sondern aus dem
    Programm. Ein Python-Programm hat dafür nichts vorzuweisen — deshalb wird es
    hier für die jeweilige Plattform nachgeholt.

    Ohne Angabe gilt :data:`sys.platform`. Der Parameter ist für die Tests da:
    Auf einem macOS-Rechner lässt sich sonst nicht prüfen, was unter Windows
    gewählt würde.
    """
    gewaehlt = sys.platform if plattform is None else plattform
    if gewaehlt == "darwin":
        setze_dock_symbol()
    elif gewaehlt.startswith("win"):
        setze_app_user_model_id()


def setze_dock_symbol() -> bool:
    """Gibt dem laufenden Prozess das eigene Symbol in der Ablage von macOS.

    Qt überträgt das Fenstersymbol von sich aus in die Ablage
    (``QCocoaIntegration::setApplicationIcon`` setzt ``NSApp.applicationIconImage``).
    Es tut das aber **nicht**, wenn der laufende Prozess von Haus aus ein eigenes
    Symbol mitbringt: Qt prüft einmalig, ob der Interpreter ein Bundle-Symbol hat,
    und lässt ein solches stehen. Läuft die Anwendung in einem Python mit eigenem
    Bundle — etwa dem Framework-Build von python.org —, zeigt die Ablage deshalb
    das Python-Symbol statt des eigenen.

    Der Aufruf hier geht an dieser Rücksichtnahme vorbei und setzt das Symbol
    unmittelbar. Ein ``.app``-Bundle ist dafür nicht nötig.

    Grenzen dieses Wegs: Nur das Symbol ändert sich. Der Name in der Menüleiste
    und im Fensterwechsel bleibt der des Interpreten („python3“); er kommt aus
    dem Programm, nicht aus dem Prozess. Wer auch den Namen ändern will, braucht
    ein Bundle.

    Gibt zurück, ob ein Symbol gesetzt wurde. Fehlt AppKit oder fehlt die
    Bilddatei, bleibt es beim Symbol von Qt — der Start läuft weiter.
    """
    if not _mit_fensterserver():
        return False

    try:
        from AppKit import NSApplication, NSImage
    except Exception:  # noqa: BLE001 — pyobjc gehört nicht überall dazu
        return False

    for datei in _dock_symbol_dateien():
        # Eine fehlende Datei ergibt hier ein ungültiges Bild statt eines
        # Fehlers — deshalb wird geprüft und nicht auf eine Ausnahme gewartet.
        bild = NSImage.alloc().initByReferencingFile_(str(datei))
        if bild is None or not bild.isValid():
            continue
        NSApplication.sharedApplication().setApplicationIconImage_(bild)
        return True
    return False


def _dock_symbol_dateien() -> tuple[Path, ...]:
    """Die Bilddateien für die Ablage, in der Reihenfolge ihrer Eignung.

    Die ``.icns`` führt alle Größen mit und ist deshalb die erste Wahl; fehlt
    sie, tut es das größte Einzelbild.
    """
    return (symbole.RESSOURCEN / "icon.icns", symbole.RESSOURCEN / "icon_512.png")


def _mit_fensterserver() -> bool:
    """Ob die Anwendung in einer Sitzung mit Fensterserver läuft.

    Ohne Bildschirm — in Tests mit ``QT_QPA_PLATFORM=offscreen`` oder in einer
    Sitzung über SSH — gibt es keine Ablage, die ein Symbol zeigen könnte. Der
    AppKit-Aufruf unterbliebe dort nicht folgenlos: Er meldete den Prozess bei
    einem Fensterserver an, den es nicht gibt.
    """
    app = QApplication.instance()
    return app is not None and app.platformName() == "cocoa"


def setze_app_user_model_id() -> bool:
    """Gibt dem Prozess unter Windows eine eigene Kennung für die Taskleiste.

    Die Kennung muss stehen, **bevor** das erste Fenster erscheint — danach
    ordnet Windows das Fenster bereits zu. Genau dafür steht der Aufruf in
    :func:`main` vor dem Aufbau der Oberfläche.

    Für das Startmenü reicht das nicht: Dort erscheint nur, was als Verknüpfung
    vorliegt, und deren Symbol steht in der Verknüpfung. Dafür gibt es
    ``werkzeuge/erzeuge_startmenue_eintrag.py``.

    Gibt zurück, ob die Kennung gesetzt wurde.
    """
    try:
        import ctypes

        setze = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        setze.argtypes = [ctypes.c_wchar_p]
        setze.restype = ctypes.c_long
        setze(APP_USER_MODEL_ID)
        return True
    except Exception:  # noqa: BLE001 — auf anderen Systemen gibt es windll nicht
        return False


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
    # Eine bereits vorhandene Instanz wird wiederverwendet: Qt lässt nur eine
    # zu, und ein zweiter Versuch endet mit einem Fehler statt mit einem Fenster.
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationVersion(__version__)
    benutze_fusion_style(app)
    app.setWindowIcon(app_symbol())
    # Das Fenstersymbol von Qt deckt die Ablage von macOS und die Taskleiste von
    # Windows nicht ab; beides wird hier nachgeholt. Der Aufruf gehört vor den
    # Aufbau der Oberfläche — Windows ordnet ein Fenster nur beim Erscheinen zu.
    setze_plattform_symbol()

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

    # Die Dienste werden am Leben gehalten: Ohne diese Verweise räumt Python sie
    # gleich wieder ab, und Tray-Symbol wie Hotkey verschwänden sofort.
    tray = TraySymbol(kontext.bus, fenster)
    tray.zeigen()

    hotkey = HotkeyDienst(kontext.bus)

    def setze_hotkey(sequenz: str) -> None:
        """Setzt das Kürzel und meldet das Ergebnis an die Einstellungsseite."""
        status = hotkey.setze(sequenz)
        kontext.bus.hotkey_status_geaendert.emit(status.grund, status.meldung)

    # Erst nach dem Aufbau der Oberfläche registrieren: Ein hängender
    # Tastatur-Listener darf den Start nicht verzögern.
    QTimer.singleShot(0, lambda: setze_hotkey(einstellungen.lade_globalen_hotkey(kontext.conn)))
    kontext.bus.globaler_hotkey_geaendert.connect(setze_hotkey)

    app.aboutToQuit.connect(hotkey.beenden)
    app.aboutToQuit.connect(tray.beenden)
    app.aboutToQuit.connect(kontext.schliessen)

    # Beim allerersten Start einmalig durch die Einrichtung führen — und ebenso nach
    # einem Zurücksetzen, denn dann fehlt die Marke wieder. Der Dialog kommt
    # verzögert, damit das Fenster zuerst steht und er sich darauf bezieht.
    QTimer.singleShot(400, fenster.zeige_einrichtung_wenn_noetig)

    # Ohne diese Zeile läuft main() durch, startet die Ereignisschleife nie und
    # gibt None zurück — das Fenster blitzt kurz auf und verschwindet wieder.
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
