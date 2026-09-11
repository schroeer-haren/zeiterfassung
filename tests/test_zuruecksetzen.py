"""Tests für das Zurücksetzen aller Daten.

Das ist die gefährlichste Stelle der Anwendung — ein Fehler hier kostet die Arbeit
von Monaten. Entsprechend genau wird geprüft, was verschwindet und was bleibt.

**Die Sicherungen bleiben ausdrücklich erhalten.** Sie liegen als Dateien neben der
Datenbank und werden von dieser Stelle nicht angefasst; sie sind die einzige
Rückversicherung, wenn das Zurücksetzen versehentlich geschieht.
"""

from __future__ import annotations

from datetime import date

import pytest

from zeiterfassung.db import (
    repo_abwesenheiten,
    repo_eintraege,
    repo_einstellungen,
    repo_projekte,
    repo_urlaubskonto,
)
from zeiterfassung.db.migrationen import migriere
from zeiterfassung.db.verbindung import oeffne_im_speicher
from zeiterfassung.domain.modelle import Abwesenheit, Projekt, Urlaubskonto, Zeiteintrag
from zeiterfassung.konstanten import AbwesenheitsArt
from zeiterfassung.services.zuruecksetzen import datenbestand, loesche_alle_daten

MONTAG = date(2026, 9, 7)


@pytest.fixture
def conn():
    verbindung = oeffne_im_speicher()
    migriere(verbindung)
    yield verbindung
    verbindung.close()


@pytest.fixture
def gefuellt(conn):
    """Eine Datenbank mit allem, was es so gibt."""
    webseite = repo_projekte.anlegen(conn, Projekt(name="Webseite"))
    repo_eintraege.anlegen(
        conn,
        Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=webseite.id),
    )
    repo_eintraege.anlegen(
        conn,
        Zeiteintrag(datum=MONTAG, start_min=780, ende_min=1020, projekt_id=webseite.id),
    )
    repo_abwesenheiten.anlegen(
        conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=2)
    )
    repo_urlaubskonto.setzen(conn, Urlaubskonto(jahr=2026, anspruch_halbtage=60))
    repo_einstellungen.schreiben(conn, "arbeitszeit.wochenarbeitszeit_min", 2400)
    return conn


class TestBestand:
    def test_leere_datenbank(self, conn):
        bestand = datenbestand(conn)
        assert bestand.projekte == 0
        assert bestand.zeiteintraege == 0

    def test_gefuellte_datenbank(self, gefuellt):
        bestand = datenbestand(gefuellt)
        assert bestand.projekte == 1
        assert bestand.zeiteintraege == 2
        assert bestand.abwesenheiten == 1
        assert bestand.urlaubskonten == 1

    def test_bestand_ist_unveraendert_nach_dem_zaehlen(self, gefuellt):
        vorher = datenbestand(gefuellt)
        nachher = datenbestand(gefuellt)
        assert vorher == nachher


class TestZuruecksetzen:
    def test_alles_wird_geleert(self, gefuellt):
        loesche_alle_daten(gefuellt)

        assert repo_projekte.alle(gefuellt) == []
        assert repo_eintraege.fuer_zeitraum(gefuellt, date(2020, 1, 1), date(2030, 1, 1)) == []
        assert repo_abwesenheiten.fuer_jahr(gefuellt, 2026) == []
        assert repo_einstellungen.alle(gefuellt) == {}

    def test_gibt_zurueck_was_geloescht_wurde(self, gefuellt):
        anzahl = loesche_alle_daten(gefuellt)
        assert anzahl.projekte == 1
        assert anzahl.zeiteintraege == 2
        assert anzahl.abwesenheiten == 1
        assert anzahl.urlaubskonten == 1

    def test_die_datenbank_bleibt_benutzbar(self, gefuellt):
        """Nach dem Zurücksetzen muss die Anwendung normal weiterlaufen."""
        loesche_alle_daten(gefuellt)

        neues = repo_projekte.anlegen(gefuellt, Projekt(name="Neuanfang"))
        assert neues.id is not None
        assert len(repo_projekte.alle(gefuellt)) == 1

    def test_einstellungen_sind_danach_auf_vorgabe(self, gefuellt):
        """Die Arbeitszeit-Einstellungen gelten wieder wie am ersten Tag."""
        from zeiterfassung.services.einstellungen import lade_arbeitszeit

        loesche_alle_daten(gefuellt)
        arbeitszeit = lade_arbeitszeit(gefuellt)
        assert arbeitszeit.wochenarbeitszeit_min == 2400  # die Vorgabe
        assert sum(arbeitszeit.wochentag_soll) == 2400

    def test_auf_leerer_datenbank_ist_es_unschaedlich(self, conn):
        anzahl = loesche_alle_daten(conn)
        assert anzahl.projekte == 0
        # Und noch einmal — auch das darf nichts kaputtmachen.
        loesche_alle_daten(conn)
        assert repo_projekte.alle(conn) == []

    def test_das_schema_bleibt_erhalten(self, gefuellt):
        """Es wird geleert, nicht neu angelegt — die Migration darf nicht erneut laufen."""
        from zeiterfassung.db.migrationen import aktuelle_version

        vorher = aktuelle_version(gefuellt)
        loesche_alle_daten(gefuellt)
        assert aktuelle_version(gefuellt) == vorher


class TestSicherungenBleiben:
    def test_sicherungen_werden_nicht_geloescht(self, gefuellt, tmp_path):
        """Die Sicherungen liegen als Dateien daneben und bleiben unangetastet."""
        from zeiterfassung.services.backup import erstelle_sicherung, liste_sicherungen

        ordner = tmp_path / "backups"
        erstelle_sicherung(conn=gefuellt, ziel_ordner=ordner)
        vorher = liste_sicherungen(ordner)
        assert len(vorher) == 1

        loesche_alle_daten(gefuellt)

        assert liste_sicherungen(ordner) == vorher
        assert vorher[0].exists()
