"""Kommandozeile für Diagnose und Sicherung.

Bewusst getrennt von der grafischen Anwendung: Dieses Kommando hängt an einem
normalen Konsolen-Programm, gibt also auch unter Windows etwas aus. Damit lässt sich
nachsehen, wo die Daten liegen und ob die Datenbank in Ordnung ist, ohne die
Oberfläche zu starten.
"""

from __future__ import annotations

import argparse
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


def baue_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="zeiterfassung-cli",
        description=f"{APP_NAME} — Kommandozeile für Diagnose und Sicherung",
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    unterbefehle = parser.add_subparsers(dest="befehl", required=True)

    unterbefehle.add_parser("db-info", help="Datenbankpfad, Schemaversion und Anzahl Datensätze")
    unterbefehle.add_parser("backup-now", help="Sofort eine Sicherung anlegen")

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
    }
    return befehle[args.befehl](args)


if __name__ == "__main__":
    sys.exit(main())
