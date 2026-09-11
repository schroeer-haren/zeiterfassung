"""Tests für den Excel-Export.

Der gesamte Inhalt eines Exports entsteht in ``domain/export_zeilen`` als Listen von
Listen und ist damit ohne Dateisystem prüfbar. Nur der dünne Schreiber
(``services/excel_export``) braucht eine echte Datei — er wird am Ende geprüft.

Alle Beispieldaten liegen in der Woche ab Montag, dem 07.09.2026 (ISO-KW 37).
"""

from __future__ import annotations

import ast
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

from zeiterfassung.domain import export_zeilen
from zeiterfassung.domain.export_zeilen import blaetter
from zeiterfassung.domain.modelle import TagesWert
from zeiterfassung.konstanten import AbwesenheitsArt
from zeiterfassung.services.excel_export import schreibe_excel

MONTAG = date(2026, 9, 7)
DIENSTAG = date(2026, 9, 8)
MITTWOCH = date(2026, 9, 9)
NAECHSTER_MONTAG = date(2026, 9, 14)

ERWARTETE_KOPFZEILEN = {
    "Einträge": ["Datum", "Wochentag", "Von", "Bis", "Dauer", "Projekt", "Notiz"],
    "Tagessummen": ["Datum", "Wochentag", "Ist", "Soll", "Saldo"],
    "Wochensummen": ["KW", "Jahr", "Von", "Bis", "Ist", "Soll", "Saldo", "Saldo kumuliert"],
    "Projekte": ["Projekt", "Aktiv", "Stunden", "Anteil %"],
    "Abwesenheiten": ["Datum", "Wochentag", "Art", "Umfang", "Notiz"],
}


def _blaetter(**abweichend):
    """Baut die Blätter mit leeren Vorgaben; ``abweichend`` überschreibt Einzelnes."""
    vorgabe = {
        "eintraege": [],
        "projekte": [],
        "abwesenheiten": [],
        "tageswerte": [],
        "von": MONTAG,
        "bis": MITTWOCH,
    }
    return blaetter(**{**vorgabe, **abweichend})


def _importe(pfad: Path) -> set[str]:
    """Alle in einer Datei importierten Modulnamen."""
    baum = ast.parse(pfad.read_text(encoding="utf-8"))
    namen: set[str] = set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            namen.update(alias.name for alias in knoten.names)
        elif isinstance(knoten, ast.ImportFrom) and knoten.module:
            namen.add(knoten.module)
    return namen


class TestBlaetter:
    def test_reihenfolge_der_blaetter(self):
        assert list(_blaetter()) == list(ERWARTETE_KOPFZEILEN)

    @pytest.mark.parametrize(("blatt", "kopfzeile"), ERWARTETE_KOPFZEILEN.items())
    def test_kopfzeile(self, blatt, kopfzeile):
        assert _blaetter()[blatt][0] == kopfzeile

    def test_ohne_openpyxl_und_ohne_qt(self):
        # Die Zeilen entstehen in der Domäne — Schreiben und Oberfläche bleiben außen vor.
        module = _importe(Path(export_zeilen.__file__))
        assert not [name for name in module if name.startswith(("openpyxl", "PySide6"))]


class TestEintraege:
    def test_zeile_mit_allen_spalten(self, eintrag_fabrik, projekt_fabrik):
        eintraege = [eintrag_fabrik(von=480, bis=660, notiz="Abstimmung")]
        zeilen = _blaetter(eintraege=eintraege, projekte=[projekt_fabrik()])["Einträge"]
        assert zeilen[1] == [
            "07.09.2026",
            "Montag",
            "08:00",
            "11:00",
            "3:00",
            "Webseite",
            "Abstimmung",
        ]

    def test_drei_bloecke_und_summenzeile(self, eintrag_fabrik, projekt_fabrik):
        eintraege = [
            eintrag_fabrik(von=480, bis=660),  # 3:00
            eintrag_fabrik(von=660, bis=720),  # 1:00
            eintrag_fabrik(von=780, bis=900),  # 2:00
        ]
        zeilen = _blaetter(eintraege=eintraege, projekte=[projekt_fabrik()])["Einträge"]
        assert len(zeilen) == 5
        assert [zeile[4] for zeile in zeilen[1:4]] == ["3:00", "1:00", "2:00"]
        assert zeilen[-1] == ["Summe", "", "", "", "6:00", "", ""]

    def test_eintrag_ueber_mitternacht(self, eintrag_fabrik, projekt_fabrik):
        eintraege = [eintrag_fabrik(von=1320, bis=120)]  # 22:00 bis 02:00
        zeilen = _blaetter(eintraege=eintraege, projekte=[projekt_fabrik()])["Einträge"]
        assert zeilen[1][2] == "22:00"
        assert zeilen[1][3] == "02:00 (Folgetag)"
        assert zeilen[1][4] == "4:00"

    def test_sortierung_nach_datum_und_startzeit(self, eintrag_fabrik, projekt_fabrik):
        eintraege = [
            eintrag_fabrik(datum=MITTWOCH, von=600, bis=660),
            eintrag_fabrik(datum=MONTAG, von=780, bis=840),
            eintrag_fabrik(datum=MONTAG, von=480, bis=540),
        ]
        zeilen = _blaetter(eintraege=eintraege, projekte=[projekt_fabrik()])["Einträge"]
        assert [(zeile[0], zeile[2]) for zeile in zeilen[1:4]] == [
            ("07.09.2026", "08:00"),
            ("07.09.2026", "13:00"),
            ("09.09.2026", "10:00"),
        ]

    def test_eintraege_ausserhalb_des_zeitraums_fallen_weg(self, eintrag_fabrik, projekt_fabrik):
        eintraege = [eintrag_fabrik(datum=MONTAG), eintrag_fabrik(datum=date(2026, 10, 1))]
        zeilen = _blaetter(eintraege=eintraege, projekte=[projekt_fabrik()])["Einträge"]
        assert len(zeilen) == 3  # Kopfzeile, ein Eintrag, Summenzeile

    def test_unbekanntes_projekt_wird_benannt(self, eintrag_fabrik):
        zeilen = _blaetter(eintraege=[eintrag_fabrik(projekt_id=7)], projekte=[])["Einträge"]
        assert zeilen[1][5] == "Unbekanntes Projekt #7"


class TestTagessummen:
    def test_lueckenlos_mit_nullen(self):
        tageswerte = [
            TagesWert(datum=MONTAG, ist_min=480, soll_min=480),
            TagesWert(datum=MITTWOCH, ist_min=240, soll_min=480),
        ]
        zeilen = _blaetter(tageswerte=tageswerte)["Tagessummen"]
        assert len(zeilen) == 5  # Kopfzeile, drei Tage, Summenzeile
        assert zeilen[1] == ["07.09.2026", "Montag", 8.0, 8.0, 0.0]
        assert zeilen[2] == ["08.09.2026", "Dienstag", 0.0, 0.0, 0.0]
        assert zeilen[3] == ["09.09.2026", "Mittwoch", 4.0, 8.0, -4.0]
        assert zeilen[4] == ["Summe", "", 12.0, 16.0, -4.0]

    def test_tageswerte_ausserhalb_werden_ignoriert(self):
        tageswerte = [TagesWert(datum=date(2026, 10, 1), ist_min=60, soll_min=0)]
        zeilen = _blaetter(tageswerte=tageswerte)["Tagessummen"]
        assert len(zeilen) == 5
        assert zeilen[-1] == ["Summe", "", 0.0, 0.0, 0.0]

    def test_einzelner_tag(self):
        zeilen = _blaetter(von=MONTAG, bis=MONTAG)["Tagessummen"]
        assert len(zeilen) == 3
        assert zeilen[1][1] == "Montag"


class TestWochensummen:
    def test_zwei_iso_wochen_mit_kumuliertem_saldo(self):
        tageswerte = [
            TagesWert(datum=MONTAG, ist_min=480, soll_min=480),
            TagesWert(datum=NAECHSTER_MONTAG, ist_min=600, soll_min=480),
        ]
        zeilen = _blaetter(
            tageswerte=tageswerte, von=MONTAG, bis=NAECHSTER_MONTAG
        )["Wochensummen"]
        assert len(zeilen) == 3  # Kopfzeile und zwei Wochen
        assert zeilen[1] == [37, 2026, "07.09.2026", "13.09.2026", 8.0, 8.0, 0.0, 0.0]
        assert zeilen[2] == [38, 2026, "14.09.2026", "14.09.2026", 10.0, 8.0, 2.0, 2.0]

    def test_kumuliertes_saldo_traegt_vorzeichen_weiter(self):
        tageswerte = [
            TagesWert(datum=MONTAG, ist_min=0, soll_min=480),
            TagesWert(datum=NAECHSTER_MONTAG, ist_min=720, soll_min=480),
        ]
        zeilen = _blaetter(
            tageswerte=tageswerte, von=MONTAG, bis=NAECHSTER_MONTAG
        )["Wochensummen"]
        assert zeilen[1][6:] == [-8.0, -8.0]
        assert zeilen[2][6:] == [4.0, -4.0]


class TestProjekte:
    def test_sortierung_nach_stunden_und_anteil(self, eintrag_fabrik, projekt_fabrik):
        projekte = [projekt_fabrik(id=1, name="Webseite"), projekt_fabrik(id=2, name="App")]
        eintraege = [
            eintrag_fabrik(projekt_id=1, von=480, bis=780),  # 300 Minuten
            eintrag_fabrik(projekt_id=2, von=480, bis=600),  # 120 Minuten
        ]
        zeilen = _blaetter(eintraege=eintraege, projekte=projekte)["Projekte"]
        assert zeilen[1] == ["Webseite", "Ja", 5.0, 71.4]
        assert zeilen[2] == ["App", "Ja", 2.0, 28.6]
        assert zeilen[3] == ["Summe", "", 7.0, 100.0]

    def test_projekt_ohne_zeit_erscheint_mit_null(self, projekt_fabrik):
        projekte = [projekt_fabrik(id=3, name="Intern", aktiv=False)]
        zeilen = _blaetter(projekte=projekte)["Projekte"]
        assert zeilen[1] == ["Intern", "Nein", 0.0, 0.0]
        assert zeilen[2] == ["Summe", "", 0.0, 0.0]  # keine Division durch null

    def test_projekte_ohne_zeit_stehen_hinten(self, eintrag_fabrik, projekt_fabrik):
        projekte = [projekt_fabrik(id=1, name="Intern"), projekt_fabrik(id=2, name="Webseite")]
        eintraege = [eintrag_fabrik(projekt_id=2, von=480, bis=600)]
        zeilen = _blaetter(eintraege=eintraege, projekte=projekte)["Projekte"]
        assert [zeile[0] for zeile in zeilen[1:3]] == ["Webseite", "Intern"]

    def test_zeit_ausserhalb_des_zeitraums_zaehlt_nicht(self, eintrag_fabrik, projekt_fabrik):
        eintraege = [eintrag_fabrik(datum=date(2026, 10, 1), projekt_id=1)]
        zeilen = _blaetter(eintraege=eintraege, projekte=[projekt_fabrik(id=1)])["Projekte"]
        assert zeilen[1][2:] == [0.0, 0.0]


class TestAbwesenheiten:
    def test_ganz_und_halbtags(self, abwesenheit_fabrik):
        abwesenheiten = [
            abwesenheit_fabrik(datum=MONTAG, art=AbwesenheitsArt.URLAUB, notiz="Sommer"),
            abwesenheit_fabrik(datum=DIENSTAG, art=AbwesenheitsArt.KRANK, halbtage=1),
        ]
        zeilen = _blaetter(abwesenheiten=abwesenheiten)["Abwesenheiten"]
        assert zeilen[1] == ["07.09.2026", "Montag", "Urlaub", "ganz", "Sommer"]
        assert zeilen[2] == ["08.09.2026", "Dienstag", "Krankheit", "halbtags", ""]
        assert zeilen[3] == ["Summe", "", "", 1.5, ""]

    def test_ein_halber_tag_zaehlt_als_null_komma_fuenf(self, abwesenheit_fabrik):
        zeilen = _blaetter(abwesenheiten=[abwesenheit_fabrik(halbtage=1)])["Abwesenheiten"]
        assert zeilen[-1][3] == 0.5

    def test_abwesenheiten_ausserhalb_fallen_weg(self, abwesenheit_fabrik):
        abwesenheiten = [abwesenheit_fabrik(datum=date(2026, 10, 1))]
        zeilen = _blaetter(abwesenheiten=abwesenheiten)["Abwesenheiten"]
        assert len(zeilen) == 2  # Kopfzeile und Summenzeile
        assert zeilen[1][3] == 0


class TestSchreibeExcel:
    def test_schreibt_echte_datei(self, tmp_path, eintrag_fabrik, projekt_fabrik):
        daten = _blaetter(eintraege=[eintrag_fabrik(von=480, bis=660)], projekte=[projekt_fabrik()])
        ziel = tmp_path / "unterordner" / "zeiten.xlsx"

        ergebnis = schreibe_excel(ziel, daten)

        assert ergebnis == ziel
        assert ziel.exists()

        mappe = load_workbook(ziel)
        assert mappe.sheetnames == list(ERWARTETE_KOPFZEILEN)

    def test_kopfzeile_fett_und_eingefroren(self, tmp_path, projekt_fabrik):
        daten = _blaetter(projekte=[projekt_fabrik()])
        mappe = load_workbook(schreibe_excel(tmp_path / "zeiten.xlsx", daten))

        blatt = mappe["Einträge"]
        assert blatt["A1"].value == "Datum"
        assert blatt["A1"].font.bold is True
        assert blatt.freeze_panes == "A2"

    def test_zellwerte_und_echte_zahlen(self, tmp_path, eintrag_fabrik, projekt_fabrik):
        daten = _blaetter(eintraege=[eintrag_fabrik(von=480, bis=660)], projekte=[projekt_fabrik()])
        mappe = load_workbook(schreibe_excel(tmp_path / "zeiten.xlsx", daten))

        eintraege = mappe["Einträge"]
        assert eintraege["C2"].value == "08:00"
        assert eintraege["D2"].value == "11:00"
        assert eintraege["E2"].value == "3:00"
        assert eintraege["F2"].value == "Webseite"

        projekte = mappe["Projekte"]
        assert projekte["C2"].value == 3.0
        assert isinstance(projekte["C2"].value, (int, float))  # echte Zahl, kein Text
        assert projekte["D2"].value == 100.0

        tagessummen = mappe["Tagessummen"]
        assert tagessummen["C2"].value == 0

    def test_spaltenbreite_mindestens_zehn_zeichen(self, tmp_path):
        daten = {"Proben": [["A", "B"], ["kurz", 12]]}
        mappe = load_workbook(schreibe_excel(tmp_path / "proben.xlsx", daten))

        breite = mappe["Proben"].column_dimensions["A"].width
        assert breite >= 10

    def test_leere_blattliste_ergibt_mindestens_ein_blatt(self, tmp_path):
        ziel = schreibe_excel(tmp_path / "leer.xlsx", {})
        mappe = load_workbook(ziel)
        assert len(mappe.sheetnames) == 1

    def test_pfad_als_zeichenkette(self, tmp_path):
        ziel = schreibe_excel(str(tmp_path / "text.xlsx"), {"Proben": [["A", "B"], [1, 2]]})

        assert isinstance(ziel, Path)
        mappe = load_workbook(ziel)
        assert mappe.sheetnames == ["Proben"]
        assert mappe["Proben"]["A2"].value == 1
        assert isinstance(mappe["Proben"]["A2"].value, int)
