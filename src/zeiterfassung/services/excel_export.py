"""Dünne Hülle über openpyxl.

Der Inhalt kommt fertig aus ``zeiterfassung.domain.export_zeilen``; hier wird er nur
noch in eine Arbeitsmappe geschrieben: Kopfzeile fett, Fenster eingefroren,
Spaltenbreiten aus dem längsten Zellinhalt. Zellwerte werden unverändert übergeben,
damit echte Zahlen auch in der Datei Zahlen bleiben und nicht als Text enden.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

#: Schmaler wird keine Spalte — sonst verschwindet die Kopfzeile.
MINDEST_SPALTENBREITE = 10

#: Zuschlag auf den längsten Zellinhalt, damit die Schrift Luft hat.
SPALTEN_POLSTER = 2

#: Excel erlaubt höchstens 31 Zeichen und keine dieser Zeichen im Blattnamen.
MAX_BLATTNAME = 31
VERBOTENE_ZEICHEN = "[]:*?/\\"

#: Blattname, wenn keine Blätter übergeben wurden — Excel braucht mindestens eines.
STANDARD_BLATTNAME = "Tabelle"


def _blattname(name: str) -> str:
    """Macht aus einem Titel einen von Excel erlaubten Blattnamen."""
    gesaeubert = "".join(
        "_" if zeichen in VERBOTENE_ZEICHEN else zeichen for zeichen in str(name)
    )
    return gesaeubert[:MAX_BLATTNAME].strip() or STANDARD_BLATTNAME


def _spaltenbreiten(zeilen: Sequence[Sequence]) -> list[int]:
    """Breite je Spalte aus dem längsten Zellinhalt, mindestens zehn Zeichen."""
    breiten: list[int] = []
    for zeile in zeilen:
        for spalte, wert in enumerate(zeile):
            if spalte >= len(breiten):
                breiten.append(MINDEST_SPALTENBREITE)
            breiten[spalte] = max(breiten[spalte], len(str(wert)) + SPALTEN_POLSTER)
    return [max(MINDEST_SPALTENBREITE, breite) for breite in breiten]


def _formatiere(blatt: Worksheet, zeilen: Iterable[Sequence]) -> None:
    """Setzt die Spaltenbreiten und hebt die Kopfzeile hervor."""
    zeilen = list(zeilen)
    for spalte, breite in enumerate(_spaltenbreiten(zeilen), start=1):
        blatt.column_dimensions[get_column_letter(spalte)].width = breite

    if not zeilen:
        return
    for zelle in blatt[1]:
        zelle.font = Font(bold=True)
    blatt.freeze_panes = "A2"


def schreibe_excel(pfad: str | Path, blaetter: dict[str, list[list]]) -> Path:
    """Schreibt die Blätter als Excel-Datei und gibt den Pfad zurück.

    Fehlende Elternordner werden angelegt. Eine leere Blattliste ist erlaubt und
    ergibt eine Arbeitsmappe mit einem leeren Blatt, weil openpyxl mindestens eines
    braucht.
    """
    ziel = Path(pfad)
    ziel.parent.mkdir(parents=True, exist_ok=True)

    mappe = Workbook()
    mappe.remove(mappe.active)
    if not blaetter:
        mappe.create_sheet(STANDARD_BLATTNAME)

    for name, zeilen in blaetter.items():
        blatt = mappe.create_sheet(_blattname(name))
        for zeile in zeilen:
            blatt.append(list(zeile))
        _formatiere(blatt, zeilen)

    mappe.save(ziel)
    return ziel
