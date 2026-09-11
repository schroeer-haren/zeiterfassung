"""Kommandozeile für Diagnose und Sicherung.

Bewusst getrennt von der grafischen Anwendung: Dieses Kommando hängt an einem
normalen Konsolen-Programm, gibt also auch unter Windows etwas aus. Damit lässt sich
nachsehen, wo die Daten liegen und ob die Datenbank in Ordnung ist, ohne die
Oberfläche zu starten.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from zeiterfassung import __version__
from zeiterfassung.konstanten import APP_NAME
from zeiterfassung.pfade import backup_verzeichnis, datenbank_pfad, datenverzeichnis


def _befehl_db_info(_args: argparse.Namespace) -> int:
    """Zeigt, wo die Daten liegen und welche Schemaversion sie haben."""
    from zeiterfassung.db.migrationen import aktuelle_version
    from zeiterfassung.db.verbindung import oeffne

    pfad = datenbank_pfad()
    print(f"{APP_NAME} {__version__}")
    print(f"Datenverzeichnis: {datenverzeichnis()}")
    print(f"Datenbank:        {pfad}")
    print(f"Sicherungen:      {backup_verzeichnis()}")

    if not pfad.exists():
        print("\nDie Datenbank existiert noch nicht — sie wird beim ersten Start angelegt.")
        return 0

    with oeffne(pfad) as conn:
        print(f"Schemaversion:    {aktuelle_version(conn)}")
        for tabelle in ("projekt", "zeiteintrag", "abwesenheit", "urlaubskonto"):
            anzahl = conn.execute(f"SELECT COUNT(*) FROM {tabelle}").fetchone()[0]
            print(f"{tabelle:<16} {anzahl:>6}")
    return 0


def _befehl_backup(_args: argparse.Namespace) -> int:
    """Legt sofort eine Sicherung an."""
    from zeiterfassung.services.backup import sichere_mit_einstellungen

    ziel = sichere_mit_einstellungen()
    print(f"Sicherung angelegt: {ziel}")
    return 0


def _befehl_export(args: argparse.Namespace) -> int:
    """Exportiert einen Zeitraum als Excel-Datei."""
    from datetime import date

    from zeiterfassung.services.excel_export import exportiere_zeitraum

    von = date.fromisoformat(args.von)
    bis = date.fromisoformat(args.bis)
    ziel = exportiere_zeitraum(Path(args.ziel), von, bis)
    print(f"Export geschrieben: {ziel}")
    return 0


def _befehl_selbsttest(_args: argparse.Namespace) -> int:
    """Prüft, ob alles beisammen ist, was die Anwendung braucht.

    Der Grund für diesen Befehl: Ein gebündeltes Programm lässt sich nicht
    betreten. Fehlt eine Datei, die zur Laufzeit geladen wird, merkt man das
    erst, wenn die Stelle im Betrieb erreicht wird — und bei einer fehlenden
    Übersetzung sogar dann nicht, weil der Aufruf still auf die Vorgabe
    zurückfällt.

    Geprüft wird, was im Bündel erfahrungsgemäß fehlt: die Paketdaten, die
    Feiertage samt ihrer Übersetzungen, die Qt-Bindung und der Datenordner.
    """
    from zeiterfassung import pfade

    fehler: list[str] = []

    def pruefe(name: str, bedingung, hinweis: str = "") -> None:
        if bedingung:
            print(f"  ok       {name}")
        else:
            print(f"  FEHLT    {name}{' — ' + hinweis if hinweis else ''}")
            fehler.append(name)

    print(f"{APP_NAME} {__version__} — Selbsttest")
    print(f"Aus einem Bündel: {'ja' if _aus_buendel() else 'nein'}")
    print()

    print("Paketdaten:")
    for datei in ("icon.icns", "icon.ico", "icon_256.png", "tray_dunkel_22.png"):
        pruefe(datei, (pfade.RESSOURCEN / datei).is_file())

    print("\nFeiertage:")
    try:
        from zeiterfassung.domain.feiertage import DeutschlandFeiertage

        kalender = DeutschlandFeiertage("NI")
        from datetime import date

        pruefe("Neujahr 2026", kalender.ist_feiertag(date(2026, 1, 1)))
        # Die Übersetzungen sind der stille Fehler: Fehlen sie, wirft nichts —
        # die Namen bleiben englisch, und niemand merkt es.
        namen = [kalender.name(date(2026, 1, 1))]
        pruefe(
            "deutsche Namen",
            any("Neujahr" in name for name in namen),
            "die Übersetzungen fehlen, die Namen kommen englisch an",
        )
    except Exception as fehler_:
        pruefe("Feiertage", False, str(fehler_))

    print("\nQt:")
    try:
        from PySide6.QtCore import qVersion  # noqa: F401

        pruefe("PySide6", True)
    except Exception as fehler_:
        pruefe("PySide6", False, str(fehler_))

    print("\nAblage:")
    pruefe("Datenordner vorhanden", pfade.datenverzeichnis().is_dir())
    pruefe(
        "Datenordner beschreibbar",
        os.access(pfade.datenverzeichnis(), os.W_OK) if pfade.datenverzeichnis().exists() else True,
    )

    print()
    if fehler:
        print(f"{len(fehler)} Punkt(e) fehlen.")
        return 1
    print("Alles beisammen.")
    return 0


def _aus_buendel() -> bool:
    """Ob dieser Lauf aus einem PyInstaller-Bündel kommt."""
    from zeiterfassung.system.autostart import ist_gebuendelt

    return ist_gebuendelt()


def baue_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="zeiterfassung-cli",
        description=f"{APP_NAME} — Kommandozeile für Diagnose und Sicherung",
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    unterbefehle = parser.add_subparsers(dest="befehl", required=True)

    unterbefehle.add_parser("db-info", help="Datenbankpfad, Schemaversion und Anzahl Datensätze")
    unterbefehle.add_parser("backup-now", help="Sofort eine Sicherung anlegen")
    unterbefehle.add_parser(
        "selbsttest", help="Prüfen, ob alle Bestandteile vorhanden sind"
    )

    export = unterbefehle.add_parser("export", help="Zeitraum als Excel-Datei ausgeben")
    export.add_argument("von", help="Startdatum als JJJJ-MM-TT")
    export.add_argument("bis", help="Enddatum als JJJJ-MM-TT")
    export.add_argument("ziel", help="Zieldatei, z. B. ~/zeiten.xlsx")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = baue_parser()
    args = parser.parse_args(argv)

    befehle = {
        "db-info": _befehl_db_info,
        "backup-now": _befehl_backup,
        "export": _befehl_export,
        "selbsttest": _befehl_selbsttest,
    }
    return befehle[args.befehl](args)


if __name__ == "__main__":
    sys.exit(main())
