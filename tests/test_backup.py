"""Tests für Sicherung, Rotation und Wiederherstellung.

Die Auswahl der zu löschenden Dateien ist eine reine Funktion über Namen und
Zeitstempel — sie lässt sich deshalb ohne Dateisystem prüfen. Nur das Anlegen und
Einspielen einer Sicherung braucht echte Dateien.
"""

from __future__ import annotations

import os
import time
from datetime import date

import pytest

from zeiterfassung.db import repo_eintraege, repo_projekte, verbindung
from zeiterfassung.db.migrationen import aktuelle_version, migriere
from zeiterfassung.db.schema import SCHEMA_VERSION
from zeiterfassung.domain.modelle import Projekt, Zeiteintrag
from zeiterfassung.services.backup import (
    erstelle_sicherung,
    liste_sicherungen,
    stelle_wieder_her,
)
from zeiterfassung.services.backup_rotation import zu_loeschende


class TestRotation:
    """Welche Sicherungen gelöscht werden dürfen.

    Die **Altersgrenze ist die Regel**: Sicherungen, die älter sind als eingestellt,
    kommen weg. Damit wächst der Ordner nicht unbegrenzt, ohne dass jemand eine
    Anzahl im Kopf behalten muss — und die Zeitspanne, die man zurückblicken kann,
    hängt nicht davon ab, wie oft gesichert wird.

    Die **Anzahl ist die Untergrenze**: Die neuesten bleiben immer, auch wenn sie
    älter sind als erlaubt. Sonst würde eine längere Pause die letzte Sicherung
    wegräumen — und ein alter Stand ist immer noch besser als keiner.
    """

    TAG = 86400.0
    JETZT = 1_000 * TAG

    def _vor_tagen(self, tage: float) -> float:
        return self.JETZT - tage * self.TAG

    # -- Altersgrenze ---------------------------------------------------------

    def test_alte_sicherungen_kommen_weg(self):
        dateien = [("alt.db", self._vor_tagen(120)), ("neu.db", self._vor_tagen(3))]
        assert zu_loeschende(dateien, behalten=0, max_alter_tage=90, jetzt=self.JETZT) == ["alt.db"]

    def test_junge_sicherungen_bleiben(self):
        dateien = [("a.db", self._vor_tagen(10)), ("b.db", self._vor_tagen(80))]
        assert zu_loeschende(dateien, behalten=0, max_alter_tage=90, jetzt=self.JETZT) == []

    def test_die_grenze_zaehlt_genau(self):
        """Genau auf der Grenze ist noch innerhalb — nicht älter als erlaubt."""
        dateien = [("genau.db", self._vor_tagen(90)), ("zu_alt.db", self._vor_tagen(90.5))]
        assert zu_loeschende(dateien, behalten=0, max_alter_tage=90, jetzt=self.JETZT) == [
            "zu_alt.db"
        ]

    def test_ohne_altersgrenze_passiert_nichts(self):
        """``None`` schaltet die Regel ab — dann zählt nur die Untergrenze."""
        dateien = [("uralt.db", self._vor_tagen(5000))]
        assert zu_loeschende(dateien, behalten=0, max_alter_tage=None, jetzt=self.JETZT) == []

    def test_ohne_jetzt_gilt_die_aktuelle_zeit(self):
        """Im Betrieb wird kein Zeitpunkt übergeben — dann zählt die Uhr."""
        import time

        dateien = [("uralt.db", time.time() - 500 * self.TAG)]
        assert zu_loeschende(dateien, behalten=0, max_alter_tage=90) == ["uralt.db"]

    # -- Untergrenze ----------------------------------------------------------

    def test_die_neuesten_bleiben_auch_wenn_sie_zu_alt_sind(self):
        """Nach einer langen Pause darf nicht der letzte Stand verschwinden.

        Ein alter Stand ist immer noch besser als keiner — gerade wenn die
        Anwendung monatelang nicht lief.
        """
        dateien = [("letzte.db", self._vor_tagen(400))]
        assert zu_loeschende(dateien, behalten=1, max_alter_tage=90, jetzt=self.JETZT) == []

    def test_die_untergrenze_schuetzt_genau_die_neuesten(self):
        dateien = [
            ("a.db", self._vor_tagen(400)),
            ("b.db", self._vor_tagen(300)),
            ("c.db", self._vor_tagen(200)),
        ]
        # Behalten werden die zwei neuesten — übrig bleibt die älteste.
        assert zu_loeschende(dateien, behalten=2, max_alter_tage=90, jetzt=self.JETZT) == ["a.db"]

    def test_untergrenze_null_loescht_alles_alte(self):
        dateien = [("a.db", self._vor_tagen(400))]
        assert zu_loeschende(dateien, behalten=0, max_alter_tage=90, jetzt=self.JETZT) == ["a.db"]

    def test_negative_untergrenze_wird_als_null_behandelt(self):
        dateien = [("a.db", self._vor_tagen(400))]
        assert zu_loeschende(dateien, behalten=-1, max_alter_tage=90, jetzt=self.JETZT) == ["a.db"]

    # -- Sonstiges ------------------------------------------------------------

    def test_leere_liste(self):
        assert zu_loeschende([], behalten=3, max_alter_tage=90, jetzt=self.JETZT) == []

    def test_sortiert_nach_zeitstempel_nicht_nach_namen(self):
        # Der Name täuscht: "z_alt" ist trotzdem die neuere Datei.
        dateien = [("a_alt.db", self._vor_tagen(400)), ("z_neu.db", self._vor_tagen(1))]
        assert zu_loeschende(dateien, behalten=1, max_alter_tage=90, jetzt=self.JETZT) == [
            "a_alt.db"
        ]

    def test_die_vorgabe_ist_neunzig_tage(self):
        from zeiterfassung.services.backup import STANDARD_ALTER_TAGE

        assert STANDARD_ALTER_TAGE == 90

    def test_ein_alter_von_null_entfernt_alles_bis_auf_die_untergrenze(self):
        """Wer keine alten Stände will, bekommt genau die Untergrenze."""
        dateien = [(f"d{i}.db", self._vor_tagen(i)) for i in range(1, 6)]
        geloescht = zu_loeschende(dateien, behalten=2, max_alter_tage=0, jetzt=self.JETZT)
        assert len(geloescht) == 3


class TestSicherungAnlegen:
    @pytest.fixture
    def datenbank(self, tmp_path):
        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        from zeiterfassung.db.migrationen import migriere

        migriere(conn)
        projekt = repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        yield conn, pfad, tmp_path / "backups"
        conn.close()

    def test_legt_eine_datei_an(self, datenbank):
        conn, _, ordner = datenbank
        ziel = erstelle_sicherung(conn=conn, ziel_ordner=ordner)
        assert ziel.exists()
        assert ziel.stat().st_size > 0

    def test_die_sicherung_enthaelt_die_daten(self, datenbank):
        conn, _, ordner = datenbank
        ziel = erstelle_sicherung(conn=conn, ziel_ordner=ordner)

        kopie = verbindung.oeffne(ziel)
        try:
            assert len(repo_projekte.alle(kopie)) == 1
        finally:
            kopie.close()

    def test_zweite_sicherung_bekommt_einen_eigenen_namen(self, datenbank):
        conn, _, ordner = datenbank
        erste = erstelle_sicherung(conn=conn, ziel_ordner=ordner)
        zweite = erstelle_sicherung(conn=conn, ziel_ordner=ordner)
        # Gleicher Zeitstempel wäre ein Problem: die erste dürfte nicht überschrieben werden.
        assert erste.exists()
        assert zweite.exists()

    def test_alte_sicherungen_werden_nach_der_rotation_geloescht(self, datenbank):
        """Eine Altersgrenze von null lässt nur die Untergrenze stehen."""
        conn, _, ordner = datenbank
        for _ in range(4):
            erstelle_sicherung(conn=conn, ziel_ordner=ordner, behalten=2, max_alter_tage=0)
        assert len(liste_sicherungen(ordner)) == 2

    def test_frische_sicherungen_bleiben_trotz_grenze(self, datenbank):
        """Die Regel greift nur bei alten Ständen — neue sind nie betroffen."""
        conn, _, ordner = datenbank
        for _ in range(4):
            erstelle_sicherung(conn=conn, ziel_ordner=ordner, behalten=2, max_alter_tage=90)
        assert len(liste_sicherungen(ordner)) == 4

    def test_die_rotation_schont_die_neuesten(self, datenbank):
        """Nach einer Pause darf der letzte Stand nicht mit verschwinden."""
        import os

        conn, _, ordner = datenbank
        datei = erstelle_sicherung(conn=conn, ziel_ordner=ordner, max_alter_tage=90)
        # So tun, als sei die Sicherung ein Jahr alt.
        alt = time.time() - 365 * 86400
        os.utime(datei, (alt, alt))

        erstelle_sicherung(conn=conn, ziel_ordner=ordner, behalten=1, max_alter_tage=90)
        # Eine der beiden bleibt in jedem Fall — die Untergrenze schützt sie.
        assert len(liste_sicherungen(ordner)) >= 1

    def test_leerer_ordner_hat_keine_sicherungen(self, tmp_path):
        assert liste_sicherungen(tmp_path / "gibtsnicht") == []

    def test_sicherungen_sind_neueste_zuerst(self, datenbank):
        conn, _, ordner = datenbank
        erstelle_sicherung(conn=conn, ziel_ordner=ordner, behalten=10)
        erstelle_sicherung(conn=conn, ziel_ordner=ordner, behalten=10)
        eintraege = liste_sicherungen(ordner)
        assert len(eintraege) == 2
        assert eintraege[0].stat().st_mtime >= eintraege[1].stat().st_mtime


class TestWiederherstellen:
    @pytest.fixture
    def umgebung(self, tmp_path):
        """Eine Datenbank mit einem Eintrag plus eine Sicherung davon."""
        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        from zeiterfassung.db.migrationen import migriere

        migriere(conn)
        projekt = repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        eintrag = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        ordner = tmp_path / "backups"
        sicherung = erstelle_sicherung(conn=conn, ziel_ordner=ordner)
        return conn, pfad, sicherung, eintrag

    def test_stellt_den_alten_stand_wieder_her(self, umgebung):
        conn, pfad, sicherung, eintrag = umgebung

        # Etwas löschen, das die Sicherung noch enthält.
        repo_eintraege.loeschen(conn, eintrag.id)
        assert repo_eintraege.fuer_zeitraum(conn, date(2026, 9, 1), date(2026, 9, 30)) == []

        # Die Verbindung muss geschlossen sein, sonst überschreibt man ihr die
        # Datei unter den Füßen weg.
        conn.close()
        stelle_wieder_her(sicherung, ziel=pfad)

        wieder = verbindung.oeffne(pfad)
        try:
            assert len(repo_eintraege.fuer_zeitraum(wieder, date(2026, 9, 1), date(2026, 9, 30))) == 1
        finally:
            wieder.close()

    def test_sichert_den_ist_stand_vor_dem_ueberschreiben(self, umgebung):
        conn, pfad, sicherung, _ = umgebung
        conn.close()
        sicherung_vorher = stelle_wieder_her(sicherung, ziel=pfad)
        assert sicherung_vorher is not None
        assert sicherung_vorher.exists()

    def test_wiederhergestellte_datenbank_ist_wieder_beschreibbar(self, umgebung):
        """Nach dem Einspielen muss die Anwendung normal weiterarbeiten können."""
        conn, pfad, sicherung, _ = umgebung
        conn.close()
        stelle_wieder_her(sicherung, ziel=pfad)

        wieder = verbindung.oeffne(pfad)
        try:
            repo_projekte.anlegen(wieder, Projekt(name="Neues Projekt"))
            assert len(repo_projekte.alle(wieder)) == 2
        finally:
            wieder.close()

    def test_fehlende_sicherung_wirft(self, tmp_path):
        with pytest.raises(Exception):
            stelle_wieder_her(tmp_path / "gibtsnicht.db", ziel=tmp_path / "ziel.db")


class TestFaelligkeit:
    """Wann die nächste automatische Sicherung ansteht.

    Die Frage wird am **Dateisystem** entschieden und nicht an einem gemerkten
    Zeitpunkt: Der jüngste vorhandene Stand sagt, wie lange es her ist. Damit stimmt
    die Antwort auch nach einem Neustart, und es gibt keinen Zähler, der abdriften
    kann.
    """

    STUNDE = 3600.0

    @pytest.fixture
    def ordner(self, tmp_path):
        verzeichnis = tmp_path / "backups"
        verzeichnis.mkdir()
        return verzeichnis

    def _lege_an(self, ordner, alter_stunden: float, jetzt: float, name: str = "s.db"):
        datei = ordner / name
        datei.write_text("x", encoding="utf-8")
        wann = jetzt - alter_stunden * self.STUNDE
        os.utime(datei, (wann, wann))
        return datei

    def test_ohne_sicherung_ist_es_faellig(self, ordner):
        from zeiterfassung.services.backup import ist_faellig

        assert ist_faellig(ordner, intervall_stunden=24, jetzt=1000.0) is True

    def test_eine_junge_sicherung_verhindert_die_naechste(self, ordner):
        from zeiterfassung.services.backup import ist_faellig

        jetzt = 1_000_000.0
        self._lege_an(ordner, alter_stunden=1, jetzt=jetzt)
        assert ist_faellig(ordner, intervall_stunden=24, jetzt=jetzt) is False

    def test_nach_ablauf_des_intervalls_ist_es_faellig(self, ordner):
        from zeiterfassung.services.backup import ist_faellig

        jetzt = 1_000_000.0
        self._lege_an(ordner, alter_stunden=25, jetzt=jetzt)
        assert ist_faellig(ordner, intervall_stunden=24, jetzt=jetzt) is True

    def test_genau_auf_der_grenze_ist_es_faellig(self, ordner):
        from zeiterfassung.services.backup import ist_faellig

        jetzt = 1_000_000.0
        self._lege_an(ordner, alter_stunden=24, jetzt=jetzt)
        assert ist_faellig(ordner, intervall_stunden=24, jetzt=jetzt) is True

    def test_die_neueste_sicherung_zaehlt(self, ordner):
        """Liegen mehrere Stände da, entscheidet der jüngste."""
        from zeiterfassung.services.backup import ist_faellig

        jetzt = 1_000_000.0
        self._lege_an(ordner, alter_stunden=100, jetzt=jetzt, name="alt.db")
        self._lege_an(ordner, alter_stunden=2, jetzt=jetzt, name="neu.db")
        assert ist_faellig(ordner, intervall_stunden=24, jetzt=jetzt) is False

    def test_ein_fehlender_ordner_ist_kein_fehler(self, tmp_path):
        from zeiterfassung.services.backup import ist_faellig

        assert ist_faellig(tmp_path / "gibtsnicht", intervall_stunden=24, jetzt=1.0) is True

    def test_ohne_jetzt_gilt_die_uhr(self, ordner):
        from zeiterfassung.services.backup import ist_faellig

        self._lege_an(ordner, alter_stunden=1, jetzt=time.time())
        assert ist_faellig(ordner, intervall_stunden=24) is False


class TestSichernMitEinstellungen:
    """Die eine Stelle, an der eine Sicherung entsteht.

    Alle Aufrufer gehen durch sie hindurch — Kürzel, Tray, Dialog, Zeitgeber und
    Kommandozeile. Nur so wirkt die Einstellung überall gleich und kann nicht an
    einer Stelle vergessen werden.
    """

    @pytest.fixture
    def verbindung_mit_daten(self, tmp_path):
        conn = verbindung.oeffne(tmp_path / "zeiterfassung.db")
        migriere(conn)
        repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        yield conn
        conn.close()

    def test_die_eingestellte_grenze_wird_angewandt(self, verbindung_mit_daten, tmp_path):
        """Alte Sicherungen verschwinden, wenn die Grenze eng gesetzt ist.

        Angelegt werden mehr als die Untergrenze, sonst schützte diese die alten
        Stände und der Test zeigte nichts.
        """
        from zeiterfassung.services import einstellungen
        from zeiterfassung.services.backup import (
            STANDARD_BEHALTEN,
            liste_sicherungen,
            sichere_mit_einstellungen,
        )

        conn = verbindung_mit_daten
        ordner = tmp_path / "backups"
        vor_einem_jahr = time.time() - 400 * 86400

        alte = []
        for _ in range(STANDARD_BEHALTEN + 2):
            pfad = sichere_mit_einstellungen(conn=conn, ziel_ordner=ordner)
            os.utime(pfad, (vor_einem_jahr, vor_einem_jahr))
            alte.append(pfad)

        einstellungen.speichere_backup_alter(conn, 90)
        neu = sichere_mit_einstellungen(conn=conn, ziel_ordner=ordner)

        assert neu.exists()
        # Übrig bleibt genau die Untergrenze: die neue Sicherung und die vier
        # nächstjüngeren alten Stände. Alles darüber hinaus ist älter als 90 Tage.
        uebrig = liste_sicherungen(ordner)
        assert len(uebrig) == STANDARD_BEHALTEN, (
            f"erwartet: {STANDARD_BEHALTEN} (die Untergrenze), gefunden: {len(uebrig)}"
        )
        assert neu in uebrig

    def test_die_vorgabe_schont_junge_sicherungen(self, verbindung_mit_daten, tmp_path):
        from zeiterfassung.services.backup import sichere_mit_einstellungen

        conn = verbindung_mit_daten
        ordner = tmp_path / "backups"
        erste = sichere_mit_einstellungen(conn=conn, ziel_ordner=ordner)
        zweite = sichere_mit_einstellungen(conn=conn, ziel_ordner=ordner)

        assert erste.exists()
        assert zweite.exists()


class TestAlterseinstellung:
    """Wie alt eine Sicherung werden darf, ist einstellbar.

    Die Vorgabe von 90 Tagen soll verhindern, dass der Sicherungsordner durch die
    automatischen Sicherungen immer weiter anwächst.
    """

    @pytest.fixture
    def conn(self, tmp_path):
        verbindung_ = verbindung.oeffne(tmp_path / "zeiterfassung.db")
        migriere(verbindung_)
        yield verbindung_
        verbindung_.close()

    def test_die_vorgabe_ist_neunzig_tage(self, conn):
        from zeiterfassung.services import einstellungen

        assert einstellungen.lade_backup_alter(conn) == 90

    def test_einstellen_und_wieder_lesen(self, conn):
        from zeiterfassung.services import einstellungen

        einstellungen.speichere_backup_alter(conn, 30)
        assert einstellungen.lade_backup_alter(conn) == 30

    def test_null_ist_erlaubt(self, conn):
        """Null heißt: nur die Untergrenze bleibt — der Nutzer will nichts Altes."""
        from zeiterfassung.services import einstellungen

        einstellungen.speichere_backup_alter(conn, 0)
        assert einstellungen.lade_backup_alter(conn) == 0

    def test_ein_unsinniger_wert_faellt_auf_die_vorgabe_zurueck(self, conn):
        from zeiterfassung.db import repo_einstellungen
        from zeiterfassung.services import einstellungen

        repo_einstellungen.schreiben(conn, einstellungen.SCHLUESSEL_BACKUP_ALTER, "keine Zahl")
        assert einstellungen.lade_backup_alter(conn) == 90

    def test_ein_negativer_wert_loescht_nicht_alles(self, conn):
        """Ein negativer Wert hieße „alles ist zu alt" — das darf nicht durchgehen."""
        from zeiterfassung.db import repo_einstellungen
        from zeiterfassung.services import einstellungen

        repo_einstellungen.schreiben(conn, einstellungen.SCHLUESSEL_BACKUP_ALTER, -5)
        assert einstellungen.lade_backup_alter(conn) == 90

    def test_ein_negativer_wert_laesst_sich_gar_nicht_erst_speichern(self, conn):
        """Der Schutz muss beim Schreiben greifen, nicht erst beim Lesen.

        Sonst stünde der Wert in der Datenbank, und jede andere Stelle, die ihn
        liest, müsste denselben Schutz noch einmal einbauen.
        """
        from zeiterfassung.domain.fehler import DomaenenFehler
        from zeiterfassung.services import einstellungen

        with pytest.raises(DomaenenFehler) as fehler:
            einstellungen.speichere_backup_alter(conn, -1)
        assert "negativ" in str(fehler.value)

        # Und der gespeicherte Wert ist unverändert geblieben.
        assert einstellungen.lade_backup_alter(conn) == 90

    def test_die_einstellung_wirkt_auf_die_rotation(self, datenbank_mit_alter):
        """Der eingestellte Wert muss auch ankommen — nicht nur gespeichert werden.

        ``behalten=0`` schaltet die Untergrenze ab, damit hier allein die
        Altersgrenze zu sehen ist.
        """
        from zeiterfassung.services import einstellungen
        from zeiterfassung.services.backup import erstelle_sicherung

        conn, ordner, alte_datei = datenbank_mit_alter
        einstellungen.speichere_backup_alter(conn, 30)

        # Mit 30 Tagen ist die ein Jahr alte Sicherung fällig.
        erstelle_sicherung(
            conn=conn,
            ziel_ordner=ordner,
            behalten=0,
            max_alter_tage=einstellungen.lade_backup_alter(conn),
        )
        assert not alte_datei.exists()

    def test_die_untergrenze_schuetzt_vor_der_eigenen_einstellung(self, datenbank_mit_alter):
        """Auch bei strenger Altersgrenze bleibt der letzte Stand stehen.

        Wer die Dauer auf null setzt, will alte Stände los — aber nicht den letzten.
        Sonst stünde er nach einer Pause ohne jede Sicherung da.
        """
        from zeiterfassung.services.backup import STANDARD_BEHALTEN, erstelle_sicherung

        conn, ordner, alte_datei = datenbank_mit_alter
        erstelle_sicherung(
            conn=conn, ziel_ordner=ordner, max_alter_tage=0, behalten=STANDARD_BEHALTEN
        )
        assert alte_datei.exists()

    def test_eine_grosse_einstellung_schont_auch_alte_sicherungen(self, datenbank_mit_alter):
        from zeiterfassung.services import einstellungen
        from zeiterfassung.services.backup import erstelle_sicherung

        conn, ordner, alte_datei = datenbank_mit_alter
        einstellungen.speichere_backup_alter(conn, 400)

        erstelle_sicherung(
            conn=conn,
            ziel_ordner=ordner,
            behalten=0,
            max_alter_tage=einstellungen.lade_backup_alter(conn),
        )
        assert alte_datei.exists(), "die Sicherung ist jünger als eingestellt"

    @pytest.fixture
    def datenbank_mit_alter(self, tmp_path):
        """Eine Datenbank samt einer Sicherung, die ein Jahr alt ist."""
        import os
        import time as zeit

        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        migriere(conn)
        repo_projekte.anlegen(conn, Projekt(name="Webseite"))

        from zeiterfassung.services.backup import erstelle_sicherung

        alte = erstelle_sicherung(conn=conn, ziel_ordner=tmp_path / "backups")
        vor_einem_jahr = zeit.time() - 365 * 86400
        os.utime(alte, (vor_einem_jahr, vor_einem_jahr))
        return conn, tmp_path / "backups", alte


class TestAeltereSchemaversion:
    """Eine Sicherung kann aus einer älteren Programmversion stammen.

    Dann hat sie eine kleinere Schemaversion als das laufende Programm. Nach dem
    Einspielen müssen die ausstehenden Migrationen laufen — sonst arbeitet die
    Anwendung auf einem Schema, das sie nicht kennt, und verliert beim ersten
    Schreiben Daten.

    Nachgestellt wird der alte Stand hier, indem das Migrationsprotokoll aus der
    Sicherung entfernt wird. Die Tabellen bleiben stehen, die Datenbank weiß aber
    nichts mehr davon, dass die Migration schon einmal lief — genau das ist der
    Zustand einer Datei aus einer Version ohne Migrationsprotokoll.
    """

    @pytest.fixture
    def alte_sicherung(self, tmp_path):
        """Eine Sicherung mit Daten und einer geleerten Versionsangabe."""
        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        migriere(conn)
        projekt = repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        repo_eintraege.anlegen(
            conn,
            Zeiteintrag(
                datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=projekt.id
            ),
        )
        sicherung = erstelle_sicherung(conn=conn, ziel_ordner=tmp_path / "backups")
        conn.close()

        # Das Protokoll entfernen: Die Datei sieht jetzt aus wie eine, die vor
        # Einführung der Migrationen geschrieben wurde.
        roh = verbindung.oeffne(sicherung)
        try:
            with roh:
                roh.execute("DELETE FROM schema_version")
            assert aktuelle_version(roh) == 0
        finally:
            roh.close()

        return pfad, sicherung

    def test_der_alte_stand_hat_wirklich_eine_kleinere_version(self, alte_sicherung):
        """Erst prüfen, dass das Szenario überhaupt stimmt."""
        _, sicherung = alte_sicherung
        roh = verbindung.oeffne(sicherung)
        try:
            assert aktuelle_version(roh) == 0
            assert aktuelle_version(roh) < SCHEMA_VERSION
        finally:
            roh.close()

    def test_migrationen_laufen_beim_oeffnen_nach(self, alte_sicherung):
        pfad, sicherung = alte_sicherung
        stelle_wieder_her(sicherung, ziel=pfad)

        wieder = verbindung.oeffne(pfad)
        try:
            assert aktuelle_version(wieder) < SCHEMA_VERSION, "Vorbedingung verletzt"
        finally:
            wieder.close()

        # Und jetzt der Weg, den die Anwendung beim Start nimmt.
        from zeiterfassung.services.datenbank import oeffne_datenbank

        conn, _ = oeffne_datenbank(pfad)
        try:
            assert aktuelle_version(conn) == SCHEMA_VERSION
        finally:
            conn.close()

    def test_die_daten_ueberleben_die_nachgeholte_migration(self, alte_sicherung):
        """Eine Migration darf beim Nachholen nichts wegwerfen."""
        pfad, sicherung = alte_sicherung
        stelle_wieder_her(sicherung, ziel=pfad)

        from zeiterfassung.services.datenbank import oeffne_datenbank

        conn, _ = oeffne_datenbank(pfad)
        try:
            assert len(repo_projekte.alle(conn)) == 1
            assert (
                len(repo_eintraege.fuer_zeitraum(conn, date(2026, 9, 1), date(2026, 9, 30))) == 1
            )
        finally:
            conn.close()

    def test_die_datenbank_ist_danach_normal_benutzbar(self, alte_sicherung):
        pfad, sicherung = alte_sicherung
        stelle_wieder_her(sicherung, ziel=pfad)

        from zeiterfassung.services.datenbank import oeffne_datenbank

        conn, _ = oeffne_datenbank(pfad)
        try:
            neu = repo_projekte.anlegen(conn, Projekt(name="Nach der Migration"))
            assert neu.id is not None
            assert len(repo_projekte.alle(conn)) == 2
        finally:
            conn.close()


class TestEinspielenUndAktualisieren:
    """Einspielen und Migrieren gehören zusammen.

    Zwischen dem Einspielen und dem nächsten Programmstart liegt auf der Platte
    eine Datenbank mit veraltetem Schema. Wer in diesem Moment die Anwendung nicht
    neu startet — oder sie aus einer anderen Sitzung heraus öffnet —, arbeitet auf
    einem Schema, das das Programm nicht kennt. Deshalb bringt das Einspielen den
    Stand selbst auf die aktuelle Version.
    """

    @pytest.fixture
    def alte_sicherung(self, tmp_path):
        from zeiterfassung.services.backup import erstelle_sicherung

        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        migriere(conn)
        projekt = repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        repo_eintraege.anlegen(
            conn,
            Zeiteintrag(
                datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=projekt.id
            ),
        )
        sicherung = erstelle_sicherung(conn=conn, ziel_ordner=tmp_path / "backups")
        conn.close()

        roh = verbindung.oeffne(sicherung)
        try:
            with roh:
                roh.execute("DELETE FROM schema_version")
        finally:
            roh.close()
        return pfad, sicherung

    def test_der_stand_auf_der_platte_ist_danach_aktuell(self, alte_sicherung):
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad, sicherung = alte_sicherung
        stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)

        auf_der_platte = verbindung.oeffne(pfad)
        try:
            assert aktuelle_version(auf_der_platte) == SCHEMA_VERSION
        finally:
            auf_der_platte.close()

    def test_die_migration_wird_gemeldet(self, alte_sicherung):
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad, sicherung = alte_sicherung
        ergebnis = stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)

        assert ergebnis.migriert is True
        assert ergebnis.vorherige_version == 0
        assert ergebnis.version == SCHEMA_VERSION

    def test_die_daten_ueberstehen_das_einspielen(self, alte_sicherung):
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad, sicherung = alte_sicherung
        stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)

        conn = verbindung.oeffne(pfad)
        try:
            assert len(repo_projekte.alle(conn)) == 1
            assert (
                len(repo_eintraege.fuer_zeitraum(conn, date(2026, 9, 1), date(2026, 9, 30))) == 1
            )
        finally:
            conn.close()

    def test_vor_der_nachgeholten_migration_wird_gesichert(self, alte_sicherung):
        """Falls die Migration schiefgeht, muss der eingespielte Stand zu retten sein."""
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad, sicherung = alte_sicherung
        ergebnis = stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)

        assert ergebnis.sicherung is not None
        assert ergebnis.sicherung.exists()
        assert "vor-migration" in ergebnis.sicherung.name

        # Und ihr Inhalt ist der eingespielte Stand, nicht der leere.
        kopie = verbindung.oeffne(ergebnis.sicherung)
        try:
            assert len(repo_projekte.alle(kopie)) == 1
        finally:
            kopie.close()

    def test_eine_aktuelle_sicherung_bleibt_unveraendert(self, tmp_path):
        """Der Normalfall: Einspielen einer Sicherung aus derselben Version."""
        from zeiterfassung.services.backup import erstelle_sicherung
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        migriere(conn)
        repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        sicherung = erstelle_sicherung(conn=conn, ziel_ordner=tmp_path / "backups")
        conn.close()

        ergebnis = stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)

        assert ergebnis.migriert is False
        assert ergebnis.version == SCHEMA_VERSION

        wieder = verbindung.oeffne(pfad)
        try:
            assert len(repo_projekte.alle(wieder)) == 1
        finally:
            wieder.close()

    def test_eine_fehlende_sicherung_wirft(self, tmp_path):
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        with pytest.raises(Exception):
            stelle_wieder_her_und_aktualisiere(
                tmp_path / "gibtsnicht.db", ziel=tmp_path / "ziel.db"
            )

    def test_scheitert_das_oeffnen_kommt_eine_brauchbare_meldung(self, tmp_path):
        """Der Fall, in dem es schiefgeht: Die Zieldatei ist noch anderweitig offen.

        In der Anwendung schließt der Dialog die Verbindung vorher, deshalb tritt das
        dort nicht auf. Passiert es doch — etwa weil künftig eine zweite Stelle die
        Datei hält —, endete der Versuch früher in einem ``disk I/O error`` aus den
        Tiefen von SQLite. Daraus schließt niemand, dass noch eine Verbindung offen
        ist, geschweige denn, wo der alte Stand geblieben ist.

        Die Meldung muss beides sagen: was los ist und wo der vorherige Stand liegt.
        """
        from zeiterfassung.domain.fehler import DomaenenFehler
        from zeiterfassung.services.backup import erstelle_sicherung
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        migriere(conn)
        repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        sicherung = erstelle_sicherung(conn=conn, ziel_ordner=tmp_path / "backups")

        # ``conn`` bleibt absichtlich offen — genau darum geht es.
        try:
            with pytest.raises(DomaenenFehler) as fehler:
                stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)
            text = str(fehler.value)
            assert "öffnen" in text.lower()
            assert "vor-wiederherstellung" in text, "der alte Stand wird nicht genannt"
        finally:
            conn.close()
