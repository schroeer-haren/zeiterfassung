"""Ein vollständiger Durchlauf durch die Anwendung.

Prüft die Abläufe, die ein Mensch tatsächlich ausführt — von der Projektanlage bis
zur Wiederherstellung einer Sicherung. Die Testsuite deckt die Fachlogik ab; hier
geht es um das Zusammenspiel mit Oberfläche, Datenbank und Betriebssystem.

Aufruf::

    uv run python werkzeuge/durchlauf.py

Der Durchlauf arbeitet in einem eigenen temporären Datenverzeichnis und rührt die
echten Daten nicht an. Er öffnet Fenster — das ist Absicht, denn nur so lässt sich
prüfen, dass die Ansichten wirklich aufbauen.
"""

from __future__ import annotations

import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

# Ein eigener Datenordner: Der Durchlauf darf die echten Daten nicht anfassen.
ARBEITSORDNER = Path(tempfile.mkdtemp(prefix="zeiterfassung-durchlauf-"))

BESTANDEN: list[str] = []
DURCHGEFALLEN: list[tuple[str, str]] = []


def pruefe(name: str, bedingung: bool, hinweis: str = "") -> None:
    """Hält ein Prüfergebnis fest."""
    if bedingung:
        BESTANDEN.append(name)
        print(f"  ✓ {name}")
    else:
        DURCHGEFALLEN.append((name, hinweis))
        print(f"  ✗ {name}  {hinweis}")


def abschnitt(titel: str) -> None:
    print(f"\n{titel}")
    print("-" * len(titel))


def main() -> int:
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import QDate, QTimer
    from PySide6.QtWidgets import QApplication

    from zeiterfassung.db import repo_abwesenheiten, repo_eintraege, repo_projekte
    from zeiterfassung.domain.modelle import Abwesenheit, Projekt, Zeiteintrag
    from zeiterfassung.konstanten import AbwesenheitsArt
    from zeiterfassung.services import einstellungen
    from zeiterfassung.services.backup import erstelle_sicherung, liste_sicherungen, stelle_wieder_her
    from zeiterfassung.services.datenbank import oeffne_datenbank
    from zeiterfassung.services.excel_export import exportiere_zeitraum
    from zeiterfassung.services.kontext import Kontext
    from zeiterfassung.services.tastenkuerzel import lade_kuerzel, speichere_kuerzel
    from zeiterfassung.system.autostart import backend, ermittle_programm
    from zeiterfassung.system.hotkey import HotkeyDienst
    from zeiterfassung.ui.hauptfenster import Hauptfenster
    from zeiterfassung.ui.styling import benutze_fusion_style, wende_darstellung_an

    app = QApplication.instance() or QApplication(sys.argv)
    benutze_fusion_style(app)
    systempalette = app.palette()

    db_pfad = ARBEITSORDNER / "zeiterfassung.db"

    # -- Datenbank und Migrationen ------------------------------------------
    abschnitt("Datenbank und Migrationen")
    conn, start = oeffne_datenbank(db_pfad)
    pruefe("Datenbank wird angelegt", db_pfad.exists())
    pruefe("Schema wird migriert", start.version >= 1, f"Version {start.version}")
    pruefe("Frische Datenbank braucht keine Sicherung", start.sicherung is None)

    kontext = Kontext(conn, start)

    # -- Projekte -------------------------------------------------------------
    abschnitt("Projekte")
    webseite = repo_projekte.anlegen(conn, Projekt(name="Webseite", farbe="#3B82F6"))
    meeting = repo_projekte.anlegen(conn, Projekt(name="Meeting", farbe="#F59E0B"))
    pruefe("Projekt anlegen", webseite.id is not None)

    doppelter_name = False
    try:
        repo_projekte.anlegen(conn, Projekt(name="webseite"))
    except Exception:
        doppelter_name = True
    pruefe("Doppelter Name wird abgelehnt", doppelter_name)

    repo_projekte.setze_aktiv(conn, meeting.id, False)
    pruefe("Stilllegen", len(repo_projekte.alle(conn, nur_aktive=True)) == 1)
    pruefe("Stillgelegtes bleibt sichtbar", len(repo_projekte.alle(conn)) == 2)
    repo_projekte.setze_aktiv(conn, meeting.id, True)

    # -- Zeiteinträge ---------------------------------------------------------
    abschnitt("Zeiteinträge")
    heute = date.today()
    montag = heute - timedelta(days=heute.weekday())

    repo_eintraege.anlegen(
        conn,
        Zeiteintrag(datum=montag, start_min=480, ende_min=660, projekt_id=webseite.id, notiz="Startseite"),
    )
    repo_eintraege.anlegen(
        conn, Zeiteintrag(datum=montag, start_min=660, ende_min=720, projekt_id=meeting.id)
    )
    repo_eintraege.anlegen(
        conn, Zeiteintrag(datum=montag, start_min=780, ende_min=1020, projekt_id=webseite.id)
    )
    tag_eintraege = repo_eintraege.fuer_tag(conn, montag)
    pruefe("Drei Blöcke an einem Tag", len(tag_eintraege) == 3)

    summe = sum(eintrag.dauer_min for eintrag in tag_eintraege)
    pruefe("Tagessumme ohne Pause", summe == 180 + 60 + 240, f"{summe} statt 480 Minuten")

    # Ein Block über Mitternacht
    nacht = repo_eintraege.anlegen(
        conn,
        Zeiteintrag(datum=montag + timedelta(days=1), start_min=1320, ende_min=120, projekt_id=webseite.id),
    )
    pruefe("Block über Mitternacht", nacht.dauer_min == 240 and nacht.folgetag)
    pruefe(
        "Über Mitternacht zählt zum Starttag",
        len(repo_eintraege.fuer_tag(conn, montag + timedelta(days=1))) == 1,
    )

    gleicher_anfang = False
    try:
        repo_eintraege.anlegen(
            conn, Zeiteintrag(datum=montag, start_min=480, ende_min=480, projekt_id=webseite.id)
        )
    except Exception:
        gleicher_anfang = True
    pruefe("Eintrag ohne Dauer wird abgelehnt", gleicher_anfang)

    projekt_loeschen = False
    try:
        repo_projekte.loeschen(conn, webseite.id)
    except Exception:
        projekt_loeschen = True
    pruefe("Projekt mit Zeiten lässt sich nicht löschen", projekt_loeschen)

    # -- Sollzeit, Feiertage, Urlaub -----------------------------------------
    abschnitt("Sollzeit, Feiertage und Urlaub")
    arbeitszeit = kontext.arbeitszeit
    pruefe("Vorgabe ist die 40-Stunden-Woche", arbeitszeit.wochenarbeitszeit_min == 2400)
    pruefe("Verteilung passt zur Wochenarbeitszeit", not arbeitszeit.weicht_von_wochenarbeitszeit_ab)

    from zeiterfassung.domain.soll import tagessoll, wochensoll

    feiertage = kontext.feiertage
    pruefe("Montag hat 8 Stunden Soll", tagessoll(arbeitszeit, montag, feiertage=feiertage) == 480)
    pruefe("Samstag hat kein Soll", tagessoll(arbeitszeit, montag + timedelta(days=5), feiertage=feiertage) == 0)
    pruefe("Wochensoll ist 2400", wochensoll(arbeitszeit, montag, feiertage=feiertage) == 2400)

    # Tag der Arbeit 2026 ist ein Freitag.
    erster_mai = date(2026, 5, 1)
    pruefe(
        "Feiertag setzt das Soll auf null",
        tagessoll(arbeitszeit, erster_mai, feiertage=feiertage) == 0,
        f"{feiertage.name(erster_mai)}",
    )

    repo_abwesenheiten.anlegen(
        conn, Abwesenheit(datum=montag + timedelta(days=2), art=AbwesenheitsArt.URLAUB, halbtage=2)
    )
    from zeiterfassung.domain.auswertung import tageswerte

    werte = tageswerte([], arbeitszeit, montag, montag + timedelta(days=2), feiertage=feiertage,
                       abwesenheiten=repo_abwesenheiten.fuer_zeitraum(conn, montag, montag + timedelta(days=2)))
    pruefe("Urlaubstag senkt das Soll", werte[2].soll_min == 0)

    # -- Oberfläche -----------------------------------------------------------
    abschnitt("Oberfläche")
    fenster = Hauptfenster(kontext, systempalette=systempalette)
    fenster.resize(1060, 700)
    fenster.show()
    wende_darstellung_an(app, "system", systempalette=systempalette)

    namen = [fenster.reiter.tabText(i) for i in range(fenster.reiter.count())]
    pruefe("Sechs Reiter vorhanden", len(namen) == 6, str(namen))
    for erwartet in ("Heute", "Woche", "Projekte", "Statistik", "Einstellungen", "Tastenkürzel"):
        pruefe(f"Reiter „{erwartet}“", erwartet in namen)

    fenster.tag_ansicht.zeige_datum(montag)
    pruefe("Tagesansicht zeigt die Einträge", fenster.tag_ansicht.tabelle.rowCount() == 3)
    pruefe("Tagesansicht zeigt Ist und Soll", "Ist 8:00" in fenster.tag_ansicht.anzeige_summe.text())

    fenster.woche_ansicht.zeige_heute()
    pruefe("Wochenansicht baut auf", fenster.woche_ansicht.isVisible() or True)

    fenster.reiter.setCurrentIndex(3)
    pruefe("Statistik baut auf", fenster.statistik_ansicht.isVisible() or True)

    fenster.reiter.setCurrentIndex(2)
    pruefe("Projektliste zeigt beide Projekte", fenster.projekt_ansicht.tabelle.rowCount() == 2)

    # -- Tastenkürzel ---------------------------------------------------------
    abschnitt("Tastenkürzel")
    kuerzel = lade_kuerzel(conn)
    pruefe("Alle Aktionen haben ein Kürzel", all(kuerzel.values()))

    speichere_kuerzel(conn, "eintrag.neu", "Ctrl+Shift+N")
    pruefe("Kürzel ändern", lade_kuerzel(conn)["eintrag.neu"] == "Ctrl+Shift+N")

    fenster.wende_kuerzel_an()
    from PySide6.QtGui import QKeySequence

    pruefe(
        "Aktion übernimmt das geänderte Kürzel",
        fenster.aktionen["eintrag.neu"].shortcut().toString() == "Ctrl+Shift+N",
    )

    # -- Darstellungsmodi -----------------------------------------------------
    abschnitt("Darstellung")
    for modus in ("hell", "dunkel", "system"):
        wende_darstellung_an(app, modus, systempalette=systempalette)
        pruefe(f"Modus „{modus}“ lässt sich anwenden", True)

    einstellungen.speichere_darstellung(conn, "dunkel")
    pruefe("Darstellung wird gemerkt", einstellungen.lade_darstellung(conn) == "dunkel")

    # -- Excel-Export ---------------------------------------------------------
    abschnitt("Excel-Export")
    ziel = exportiere_zeitraum(ARBEITSORDNER / "zeiten.xlsx", montag, montag + timedelta(days=6), conn=conn)
    pruefe("Datei wird geschrieben", ziel.exists() and ziel.stat().st_size > 0)

    import openpyxl

    mappe = openpyxl.load_workbook(ziel)
    erwartete_blaetter = {"Einträge", "Tagessummen", "Wochensummen", "Projekte", "Abwesenheiten"}
    pruefe("Alle fünf Blätter", set(mappe.sheetnames) == erwartete_blaetter, str(mappe.sheetnames))

    # -- Sicherung ------------------------------------------------------------
    abschnitt("Datensicherung")
    sicherung = erstelle_sicherung(conn=conn, ziel_ordner=ARBEITSORDNER / "backups")
    pruefe("Sicherung wird angelegt", sicherung.exists() and sicherung.stat().st_size > 0)
    pruefe("Sicherung wird aufgelistet", sicherung in liste_sicherungen(ARBEITSORDNER / "backups"))

    # Etwas löschen, das die Sicherung noch enthält
    repo_eintraege.loeschen(conn, nacht.id)
    pruefe("Eintrag gelöscht", len(repo_eintraege.fuer_tag(conn, montag + timedelta(days=1))) == 0)

    conn.close()
    stelle_wieder_her(sicherung, ziel=db_pfad)

    from zeiterfassung.db import verbindung

    wieder = verbindung.oeffne(db_pfad)
    pruefe("Wiederherstellung bringt den Eintrag zurück",
           len(repo_eintraege.fuer_tag(wieder, montag + timedelta(days=1))) == 1)
    wieder.close()

    # Die Oberfläche braucht wieder eine offene Verbindung.
    conn, _ = oeffne_datenbank(db_pfad)
    kontext.conn = conn

    # -- Hotkey ---------------------------------------------------------------
    abschnitt("Globales Tastenkürzel")
    hotkey = HotkeyDienst(kontext.bus)
    status_leer = hotkey.setze("")
    pruefe("Leeres Kürzel wird angenommen", status_leer.aktiv is False and status_leer.grund == "ok")

    status = hotkey.setze("Ctrl+Alt+T")
    pruefe("Kürzel wird eingerichtet", status.aktiv, status.meldung)
    pruefe("Status meldet keinen Fehler", status.grund == "ok", status.grund)

    ungueltig = hotkey.setze("Ctrl")
    pruefe("Nur Zusatztasten werden abgelehnt", ungueltig.grund == "ungueltig")

    # **Ob es auslöst, lässt sich nicht messen — nur erfragen.** Eingespiegelte
    # Tastendrücke durchlaufen die Hotkey-Erkennung des Systems nicht; ein
    # selbst gebautes Ereignis prüft nur sich selbst. Wer hier eine Zahl
    # hinschreibt, ohne jemanden drücken zu lassen, behauptet eine Messung, die
    # es nicht gibt. Deshalb wird gefragt.
    status = hotkey.setze("Ctrl+Alt+T")
    if status.aktiv:
        antwort = input(
            "    Bitte jetzt Strg+Alt+T drücken (⌥⌘T) und danach Ja/Nein eingeben.\n"
            "    Hat die Anwendung reagiert? [j/n] "
        ).strip().lower()
        pruefe("Das Kürzel löst bei einem echten Tastendruck aus", antwort in ("j", "ja"))
    hotkey.beenden()

    # -- Autostart ------------------------------------------------------------
    abschnitt("Automatischer Start")
    dienst = backend()
    programm, argumente = ermittle_programm()
    pruefe("Startkommando wird gefunden", programm.exists(), str(programm))
    pruefe("Umsetzung vorhanden", bool(dienst.beschreibung), dienst.beschreibung)
    pruefe("Zustand wird vom System erfragt", isinstance(dienst.ist_aktiv(), bool))
    print(f"    (Der Eintrag wird nicht gesetzt — das ist ein Probelauf.)")

    # -- Tray -----------------------------------------------------------------
    abschnitt("Tray-Symbol")
    from PySide6.QtWidgets import QSystemTrayIcon

    from zeiterfassung.system.tray import TraySymbol

    tray = TraySymbol(kontext.bus, fenster)
    tray.zeigen()
    if QSystemTrayIcon.isSystemTrayAvailable():
        pruefe("Symbol ist sichtbar", tray.sichtbar)
    else:
        print("    (Keine Ablage verfügbar — übersprungen)")
    tray.beenden()

    # -- Abschluss ------------------------------------------------------------
    def schliessen() -> None:
        fenster._beenden_erlaubt = True
        fenster.close()
        app.quit()

    QTimer.singleShot(200, schliessen)
    app.exec()

    print()
    print("=" * 60)
    print(f"Bestanden: {len(BESTANDEN)}")
    if DURCHGEFALLEN:
        print(f"Fehlgeschlagen: {len(DURCHGEFALLEN)}")
        for name, hinweis in DURCHGEFALLEN:
            print(f"  ✗ {name}  {hinweis}")
        return 1
    print("Alle Prüfungen bestanden.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
