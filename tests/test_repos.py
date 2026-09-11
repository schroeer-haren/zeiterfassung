"""Tests der Repositories.

Die Repositories geben Domänen-Objekte zurück, keine rohen Zeilen. Geprüft wird
deshalb immer gegen die Modelle — und bei berechneten Werten gegen die Formel aus
``domain.zeit``, damit Spalte und Formel nicht auseinanderlaufen können.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

from zeiterfassung.db import (
    repo_abwesenheiten,
    repo_einstellungen,
    repo_eintraege,
    repo_projekte,
    repo_urlaubskonto,
)
from zeiterfassung.db.migrationen import migriere
from zeiterfassung.db.verbindung import oeffne_im_speicher
from zeiterfassung.domain.fehler import KonfliktFehler, ValidierungsFehler
from zeiterfassung.domain.modelle import Abwesenheit, Projekt, Urlaubskonto, Zeiteintrag
from zeiterfassung.domain.zeit import dauer_minuten, folgetag
from zeiterfassung.konstanten import AbwesenheitsArt

MONTAG = date(2026, 9, 7)
DIENSTAG = date(2026, 9, 8)
MITTWOCH = date(2026, 9, 9)
NAECHSTER_MONTAG = date(2026, 9, 14)


@pytest.fixture
def conn():
    """Frisch migrierte Datenbank im Speicher."""
    verbindung = oeffne_im_speicher()
    migriere(verbindung)
    yield verbindung
    verbindung.close()


def _projekt(conn, name: str = "Webseite", **felder) -> Projekt:
    """Legt ein Projekt an und gibt es mit vergebener id zurück."""
    return repo_projekte.anlegen(conn, Projekt(name=name, **felder))


class TestProjekte:
    def test_anlegen_vergibt_eine_id(self, conn):
        angelegt = _projekt(conn)
        assert angelegt.id is not None
        assert angelegt.name == "Webseite"

    def test_anlegen_liest_alle_felder_zurueck(self, conn):
        angelegt = repo_projekte.anlegen(
            conn,
            Projekt(
                name="Intern",
                farbe="#FF0000",
                aktiv=False,
                sortierung=7,
                beschreibung="Nicht abrechenbar",
            ),
        )
        gelesen = repo_projekte.nach_id(conn, angelegt.id)
        assert gelesen == angelegt
        assert gelesen.aktiv is False
        assert gelesen.beschreibung == "Nicht abrechenbar"

    def test_alle_liefert_alles(self, conn):
        _projekt(conn, "Webseite")
        _projekt(conn, "Intern")
        assert {p.name for p in repo_projekte.alle(conn)} == {"Webseite", "Intern"}

    def test_alle_sortiert_nach_sortierung(self, conn):
        _projekt(conn, "Zuletzt", sortierung=30)
        _projekt(conn, "Zuerst", sortierung=10)
        _projekt(conn, "Dazwischen", sortierung=20)
        assert [p.name for p in repo_projekte.alle(conn)] == ["Zuerst", "Dazwischen", "Zuletzt"]

    def test_nur_aktive_filtert(self, conn):
        _projekt(conn, "Aktiv", aktiv=True)
        _projekt(conn, "Archiv", aktiv=False)
        assert [p.name for p in repo_projekte.alle(conn, nur_aktive=True)] == ["Aktiv"]
        assert len(repo_projekte.alle(conn)) == 2

    def test_nach_id_unbekannt_liefert_none(self, conn):
        assert repo_projekte.nach_id(conn, 4242) is None

    def test_doppelter_name_wirft(self, conn):
        _projekt(conn, "Webseite")
        with pytest.raises(KonfliktFehler):
            _projekt(conn, "Webseite")

    def test_doppelter_name_ignoriert_gross_und_kleinschreibung(self, conn):
        _projekt(conn, "Webseite")
        with pytest.raises(KonfliktFehler):
            _projekt(conn, "WEBSEITE")

    def test_naechster_freier_name_ist_erlaubt(self, conn):
        _projekt(conn, "Webseite")
        assert _projekt(conn, "Webseite 2").id is not None

    def test_aktualisieren_speichert_die_aenderung(self, conn):
        angelegt = _projekt(conn)
        geaendert = Projekt(
            name="Webseite neu",
            id=angelegt.id,
            farbe="#00FF00",
            aktiv=False,
            sortierung=3,
            beschreibung="Umbenannt",
        )
        repo_projekte.aktualisieren(conn, geaendert)
        assert repo_projekte.nach_id(conn, angelegt.id) == geaendert

    def test_aktualisieren_behaelt_den_eigenen_namen(self, conn):
        angelegt = _projekt(conn, "Webseite")
        repo_projekte.aktualisieren(conn, Projekt(name="Webseite", id=angelegt.id, sortierung=5))
        assert repo_projekte.nach_id(conn, angelegt.id).sortierung == 5

    def test_aktualisieren_auf_fremden_namen_wirft(self, conn):
        _projekt(conn, "Webseite")
        intern = _projekt(conn, "Intern")
        with pytest.raises(KonfliktFehler):
            repo_projekte.aktualisieren(conn, Projekt(name="webseite", id=intern.id))

    def test_loeschen_entfernt_das_projekt(self, conn):
        angelegt = _projekt(conn)
        repo_projekte.loeschen(conn, angelegt.id)
        assert repo_projekte.nach_id(conn, angelegt.id) is None
        assert repo_projekte.alle(conn) == []

    def test_loeschen_mit_zeiteintraegen_wirft(self, conn):
        angelegt = _projekt(conn)
        repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=angelegt.id),
        )
        with pytest.raises(KonfliktFehler) as fehler:
            repo_projekte.loeschen(conn, angelegt.id)

        assert "Zeiteintr" in str(fehler.value)
        # Das Projekt muss erhalten bleiben — der Fehler darf nichts halb löschen.
        assert repo_projekte.nach_id(conn, angelegt.id) is not None

    def test_nach_dem_loeschen_der_eintraege_ist_das_projekt_loeschbar(self, conn):
        angelegt = _projekt(conn)
        eintrag = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=angelegt.id),
        )
        repo_eintraege.loeschen(conn, eintrag.id)
        repo_projekte.loeschen(conn, angelegt.id)
        assert repo_projekte.nach_id(conn, angelegt.id) is None

    def test_setze_aktiv(self, conn):
        angelegt = _projekt(conn)
        repo_projekte.setze_aktiv(conn, angelegt.id, False)
        assert repo_projekte.nach_id(conn, angelegt.id).aktiv is False
        repo_projekte.setze_aktiv(conn, angelegt.id, True)
        assert repo_projekte.nach_id(conn, angelegt.id).aktiv is True

    def test_naechste_sortierung(self, conn):
        assert repo_projekte.naechste_sortierung(conn) == 1
        _projekt(conn, "Erstes", sortierung=repo_projekte.naechste_sortierung(conn))
        assert repo_projekte.naechste_sortierung(conn) == 2
        _projekt(conn, "Zweites", sortierung=repo_projekte.naechste_sortierung(conn))
        assert repo_projekte.naechste_sortierung(conn) == 3
        assert [p.name for p in repo_projekte.alle(conn)] == ["Erstes", "Zweites"]


class TestZeiteintraege:
    @pytest.fixture
    def projekt(self, conn):
        return _projekt(conn)

    def test_anlegen_vergibt_eine_id(self, conn, projekt):
        eintrag = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        assert eintrag.id is not None
        assert eintrag.datum == MONTAG

    @pytest.mark.parametrize(
        ("von", "bis"),
        [(480, 660), (1320, 120), (1320, 0), (0, 1440), (1439, 0), (0, 1)],
    )
    def test_dauer_und_folgetag_folgen_der_domaenenformel(self, conn, projekt, von, bis):
        gespeichert = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=von, ende_min=bis, projekt_id=projekt.id),
        )
        assert gespeichert.dauer_min == dauer_minuten(von, bis)
        assert gespeichert.folgetag is folgetag(von, bis)

        # Und genau so stehen die Werte in der Tabelle — sonst wären Auswertungen
        # mit SUM(dauer_min) falsch.
        zeile = conn.execute(
            "SELECT dauer_min, folgetag FROM zeiteintrag WHERE id = ?", (gespeichert.id,)
        ).fetchone()
        assert zeile["dauer_min"] == dauer_minuten(von, bis)
        assert zeile["folgetag"] == (1 if folgetag(von, bis) else 0)

    def test_eintrag_ueber_mitternacht(self, conn, projekt):
        # 22:00 bis 02:00 sind vier Stunden am Folgetag.
        gespeichert = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=1320, ende_min=120, projekt_id=projekt.id),
        )
        assert gespeichert.dauer_min == 240
        assert gespeichert.folgetag is True

    def test_start_gleich_ende_wird_abgelehnt(self, conn, projekt):
        with pytest.raises(ValidierungsFehler):
            repo_eintraege.anlegen(
                conn,
                Zeiteintrag(datum=MONTAG, start_min=480, ende_min=480, projekt_id=projekt.id),
            )
        assert repo_eintraege.fuer_tag(conn, MONTAG) == []

    def test_unbekanntes_projekt_wird_abgelehnt(self, conn):
        with pytest.raises(KonfliktFehler):
            repo_eintraege.anlegen(
                conn,
                Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=4711),
            )

    def test_notiz_wird_gespeichert(self, conn, projekt):
        gespeichert = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(
                datum=MONTAG,
                start_min=480,
                ende_min=660,
                projekt_id=projekt.id,
                notiz="Konzeption",
            ),
        )
        assert repo_eintraege.nach_id(conn, gespeichert.id).notiz == "Konzeption"

    def test_nach_id_unbekannt_liefert_none(self, conn):
        assert repo_eintraege.nach_id(conn, 4242) is None

    def test_fuer_tag_liefert_nur_diesen_tag_sortiert(self, conn, projekt):
        spaet = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=780, ende_min=900, projekt_id=projekt.id),
        )
        frueh = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=DIENSTAG, start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        assert repo_eintraege.fuer_tag(conn, MONTAG) == [frueh, spaet]
        assert repo_eintraege.fuer_tag(conn, MITTWOCH) == []

    def test_fuer_zeitraum_grenzt_beidseitig_ein_und_sortiert(self, conn, projekt):
        erster = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=600, ende_min=660, projekt_id=projekt.id),
        )
        zweiter = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=DIENSTAG, start_min=480, ende_min=540, projekt_id=projekt.id),
        )
        repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=NAECHSTER_MONTAG, start_min=480, ende_min=540, projekt_id=projekt.id),
        )
        assert repo_eintraege.fuer_zeitraum(conn, MONTAG, DIENSTAG) == [erster, zweiter]

    def test_fuer_zeitraum_sortiert_innerhalb_eines_tages(self, conn, projekt):
        spaet = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=DIENSTAG, start_min=780, ende_min=900, projekt_id=projekt.id),
        )
        frueh = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=DIENSTAG, start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        assert repo_eintraege.fuer_zeitraum(conn, MONTAG, MITTWOCH) == [frueh, spaet]

    def test_zwischen_liefert_dasselbe_wie_fuer_zeitraum(self, conn, projekt):
        eintrag = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=DIENSTAG, start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        assert repo_eintraege.zwischen(conn, MONTAG, MITTWOCH) == [eintrag]
        assert repo_eintraege.zwischen(conn, MONTAG, MITTWOCH) == repo_eintraege.fuer_zeitraum(
            conn, MONTAG, MITTWOCH
        )

    def test_zeitraum_laesst_sich_als_iso_text_uebergeben(self, conn, projekt):
        eintrag = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=DIENSTAG, start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        assert repo_eintraege.fuer_tag(conn, DIENSTAG.isoformat()) == [eintrag]
        assert repo_eintraege.fuer_zeitraum(conn, "2026-09-07", "2026-09-09") == [eintrag]

    def test_trennung_nach_projekt(self, conn):
        webseite = _projekt(conn, "Webseite")
        intern = _projekt(conn, "Intern")
        auf_webseite = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=webseite.id),
        )
        auf_intern = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=660, ende_min=720, projekt_id=intern.id),
        )
        gefunden = {
            zeile["projekt_id"]
            for zeile in conn.execute(
                "SELECT projekt_id FROM zeiteintrag WHERE datum = ?", (MONTAG.isoformat(),)
            )
        }
        assert gefunden == {webseite.id, intern.id}
        assert [e.projekt_id for e in repo_eintraege.fuer_tag(conn, MONTAG)] == [
            webseite.id,
            intern.id,
        ]
        assert auf_webseite.dauer_min == 180
        assert auf_intern.dauer_min == 60

    def test_aktualisieren_berechnet_dauer_neu(self, conn, projekt):
        angelegt = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        geaendert = repo_eintraege.aktualisieren(
            conn,
            Zeiteintrag(
                datum=MONTAG,
                start_min=1320,
                ende_min=120,
                projekt_id=projekt.id,
                id=angelegt.id,
                notiz="Nachtschicht",
            ),
        )
        assert geaendert.dauer_min == 240
        assert geaendert.folgetag is True
        assert repo_eintraege.nach_id(conn, angelegt.id) == geaendert

    def test_aktualisieren_ohne_id_wirft(self, conn, projekt):
        with pytest.raises(ValidierungsFehler):
            repo_eintraege.aktualisieren(
                conn,
                Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=projekt.id),
            )

    def test_loeschen(self, conn, projekt):
        angelegt = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        repo_eintraege.loeschen(conn, angelegt.id)
        assert repo_eintraege.nach_id(conn, angelegt.id) is None
        assert repo_eintraege.fuer_tag(conn, MONTAG) == []

    def test_summe_ist_ein_simples_sum_group_by(self, conn, projekt):
        """Die denormalisierte Spalte ist der Grund, warum Auswertungen trivial sind."""
        for von, bis in ((480, 660), (780, 900)):
            repo_eintraege.anlegen(
                conn,
                Zeiteintrag(datum=MONTAG, start_min=von, ende_min=bis, projekt_id=projekt.id),
            )
        summe = conn.execute(
            "SELECT SUM(dauer_min) FROM zeiteintrag WHERE datum = ?", (MONTAG.isoformat(),)
        ).fetchone()[0]
        assert summe == 300


class TestAbwesenheiten:
    def test_anlegen_vergibt_eine_id(self, conn):
        angelegt = repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB))
        assert angelegt.id is not None
        assert angelegt.art is AbwesenheitsArt.URLAUB
        assert angelegt.halbtage == 2

    def test_anlegen_liest_alle_felder_zurueck(self, conn):
        angelegt = repo_abwesenheiten.anlegen(
            conn,
            Abwesenheit(
                datum=MONTAG,
                art=AbwesenheitsArt.KRANK,
                halbtage=1,
                notiz="Grippe",
            ),
        )
        zeile = conn.execute(
            "SELECT datum, art, halbtage, notiz FROM abwesenheit WHERE id = ?", (angelegt.id,)
        ).fetchone()
        assert zeile["datum"] == MONTAG.isoformat()
        assert zeile["art"] == "krank"
        assert zeile["halbtage"] == 1
        assert zeile["notiz"] == "Grippe"

    def test_doppelte_art_am_selben_tag_wirft(self, conn):
        repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB))
        with pytest.raises(KonfliktFehler):
            repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB))
        assert len(repo_abwesenheiten.fuer_tag(conn, MONTAG)) == 1

    def test_andere_art_am_selben_tag_ist_erlaubt(self, conn):
        repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB))
        zweite = repo_abwesenheiten.anlegen(
            conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.KRANK)
        )
        assert zweite.id is not None
        assert len(repo_abwesenheiten.fuer_tag(conn, MONTAG)) == 2

    def test_gleiche_art_an_einem_anderen_tag_ist_erlaubt(self, conn):
        repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB))
        assert repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=DIENSTAG, art=AbwesenheitsArt.URLAUB)).id is not None

    def test_halbtage_muessen_eins_oder_zwei_sein(self, conn):
        with pytest.raises(ValidierungsFehler):
            repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=3))

    def test_fuer_tag_liefert_nur_diesen_tag(self, conn):
        repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB))
        repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=DIENSTAG, art=AbwesenheitsArt.URLAUB))
        gefunden = repo_abwesenheiten.fuer_tag(conn, MONTAG)
        assert [a.datum for a in gefunden] == [MONTAG]

    def test_fuer_zeitraum_grenzt_beidseitig_ein(self, conn):
        repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=DIENSTAG, art=AbwesenheitsArt.URLAUB))
        repo_abwesenheiten.anlegen(
            conn, Abwesenheit(datum=NAECHSTER_MONTAG, art=AbwesenheitsArt.URLAUB)
        )
        gefunden = repo_abwesenheiten.fuer_zeitraum(conn, MONTAG, MITTWOCH)
        assert [a.datum for a in gefunden] == [DIENSTAG]

    def test_fuer_jahr(self, conn):
        repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB))
        repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=date(2027, 1, 4), art=AbwesenheitsArt.URLAUB))
        assert [a.datum for a in repo_abwesenheiten.fuer_jahr(conn, 2026)] == [MONTAG]
        assert [a.datum for a in repo_abwesenheiten.fuer_jahr(conn, 2027)] == [date(2027, 1, 4)]
        assert repo_abwesenheiten.fuer_jahr(conn, 2030) == []

    def test_aktualisieren(self, conn):
        angelegt = repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB))
        geaendert = repo_abwesenheiten.aktualisieren(
            conn,
            Abwesenheit(
                datum=MONTAG,
                art=AbwesenheitsArt.URLAUB,
                halbtage=1,
                id=angelegt.id,
                notiz="Nachmittag frei",
            ),
        )
        assert geaendert.halbtage == 1
        assert repo_abwesenheiten.fuer_tag(conn, MONTAG)[0].notiz == "Nachmittag frei"

    def test_aktualisieren_auf_belegte_art_wirft(self, conn):
        urlaub = repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB))
        krank = repo_abwesenheiten.anlegen(
            conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.KRANK)
        )
        with pytest.raises(KonfliktFehler):
            repo_abwesenheiten.aktualisieren(
                conn,
                Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, id=krank.id),
            )
        # Beide Zeilen stehen unverändert da — der Fehler darf nichts halb ändern.
        assert repo_abwesenheiten.nach_id(conn, urlaub.id).art is AbwesenheitsArt.URLAUB
        assert repo_abwesenheiten.nach_id(conn, krank.id).art is AbwesenheitsArt.KRANK

    def test_loeschen(self, conn):
        angelegt = repo_abwesenheiten.anlegen(conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB))
        repo_abwesenheiten.loeschen(conn, angelegt.id)
        assert repo_abwesenheiten.fuer_tag(conn, MONTAG) == []


class TestUrlaubskonto:
    def test_unbekanntes_jahr_liefert_ein_leeres_konto(self, conn):
        konto = repo_urlaubskonto.fuer_jahr(conn, 2026)
        assert konto.jahr == 2026
        assert konto.anspruch_halbtage == 0
        assert konto.uebertrag_halbtage == 0
        assert konto.notiz == ""
        assert konto.verfuegbar_halbtage == 0

    def test_setzen_und_lesen(self, conn):
        repo_urlaubskonto.setzen(conn, Urlaubskonto(jahr=2026, anspruch_halbtage=60, uebertrag_halbtage=4, notiz="Übertrag aus 2025"))
        konto = repo_urlaubskonto.fuer_jahr(conn, 2026)
        assert konto == Urlaubskonto(
            jahr=2026, anspruch_halbtage=60, uebertrag_halbtage=4, notiz="Übertrag aus 2025"
        )
        assert konto.verfuegbar_halbtage == 64

    def test_erneutes_setzen_ueberschreibt(self, conn):
        repo_urlaubskonto.setzen(conn, Urlaubskonto(jahr=2026, anspruch_halbtage=60))
        repo_urlaubskonto.setzen(conn, Urlaubskonto(jahr=2026, anspruch_halbtage=50))
        assert repo_urlaubskonto.fuer_jahr(conn, 2026).anspruch_halbtage == 50
        assert len(repo_urlaubskonto.alle(conn)) == 1

    def test_alle_sortiert_nach_jahr(self, conn):
        repo_urlaubskonto.setzen(conn, Urlaubskonto(jahr=2027, anspruch_halbtage=50))
        repo_urlaubskonto.setzen(conn, Urlaubskonto(jahr=2026, anspruch_halbtage=60))
        assert [k.jahr for k in repo_urlaubskonto.alle(conn)] == [2026, 2027]

    def test_alle_ist_anfangs_leer(self, conn):
        assert repo_urlaubskonto.alle(conn) == []


class TestEinstellungen:
    @pytest.mark.parametrize(
        ("wert", "erwartet"),
        [
            ("dunkel", "dunkel"),
            (40, 40),
            (True, True),
            (False, False),
            (1.5, 1.5),
            (None, None),
            (["urlaub", "krank"], ["urlaub", "krank"]),
            ({"wochenarbeitszeit_min": 2400}, {"wochenarbeitszeit_min": 2400}),
            ([480, 480, 480, 480, 480, 0, 0], [480, 480, 480, 480, 480, 0, 0]),
        ],
    )
    def test_schreiben_und_lesen(self, conn, wert, erwartet):
        repo_einstellungen.schreiben(conn, "probe", wert)
        assert repo_einstellungen.lesen(conn, "probe", vorgabe="Vorgabe") == erwartet

    def test_werte_werden_als_json_gespeichert(self, conn):
        repo_einstellungen.schreiben(conn, "wochentag_soll", [480, 0])
        roh = conn.execute(
            "SELECT wert FROM einstellung WHERE schluessel = 'wochentag_soll'"
        ).fetchone()["wert"]
        assert json.loads(roh) == [480, 0]

    def test_erneutes_schreiben_ueberschreibt(self, conn):
        repo_einstellungen.schreiben(conn, "thema", "hell")
        repo_einstellungen.schreiben(conn, "thema", "dunkel")
        assert repo_einstellungen.lesen(conn, "thema", "hell") == "dunkel"
        assert len(repo_einstellungen.alle(conn)) == 1

    def test_unbekannter_schluessel_liefert_die_vorgabe(self, conn):
        assert repo_einstellungen.lesen(conn, "gibtsnicht", 42) == 42
        assert repo_einstellungen.lesen(conn, "gibtsnicht", "Vorgabe") == "Vorgabe"

    def test_kaputter_json_wert_liefert_die_vorgabe(self, conn):
        conn.execute(
            "INSERT INTO einstellung (schluessel, wert, geaendert_am)"
            " VALUES ('thema', '{kaputt', '2026-01-01')"
        )
        assert repo_einstellungen.lesen(conn, "thema", "hell") == "hell"

    def test_alle_liefert_ein_woerterbuch(self, conn):
        repo_einstellungen.schreiben(conn, "thema", "dunkel")
        repo_einstellungen.schreiben(conn, "wochenarbeitszeit_min", 2400)
        assert repo_einstellungen.alle(conn) == {"thema": "dunkel", "wochenarbeitszeit_min": 2400}

    def test_alle_ist_anfangs_leer(self, conn):
        assert repo_einstellungen.alle(conn) == {}

    def test_alle_ueberspringt_kaputte_werte(self, conn):
        repo_einstellungen.schreiben(conn, "thema", "dunkel")
        conn.execute(
            "INSERT INTO einstellung (schluessel, wert, geaendert_am)"
            " VALUES ('murks', 'kein json', '2026-01-01')"
        )
        assert repo_einstellungen.alle(conn) == {"thema": "dunkel"}


class TestEintraegeNachProjekt:
    """Ergänzung: Abfrage aller Einträge eines Projekts.

    Wird für die Gesamtsumme in der Projektliste gebraucht. Sie muss auch
    stillgelegte Projekte erfassen — deren Zeiten bleiben ja erhalten.
    """

    def test_liefert_nur_das_gesuchte_projekt(self, conn, projekt_fabrik, eintrag_fabrik):
        a = repo_projekte.anlegen(conn, projekt_fabrik(name="A", id=None))
        b = repo_projekte.anlegen(conn, projekt_fabrik(name="B", id=None))
        repo_eintraege.anlegen(conn, eintrag_fabrik(projekt_id=a.id))
        repo_eintraege.anlegen(conn, eintrag_fabrik(von=660, bis=720, projekt_id=b.id))

        gefunden = repo_eintraege.fuer_projekt(conn, a.id)
        assert len(gefunden) == 1
        assert gefunden[0].projekt_id == a.id

    def test_summiert_auch_ueber_mehrere_tage(self, conn, projekt_fabrik, eintrag_fabrik):
        projekt = repo_projekte.anlegen(conn, projekt_fabrik(id=None))
        repo_eintraege.anlegen(conn, eintrag_fabrik(projekt_id=projekt.id, von=480, bis=660))
        repo_eintraege.anlegen(
            conn, eintrag_fabrik(projekt_id=projekt.id, datum=date(2026, 9, 8), von=480, bis=720)
        )

        gefunden = repo_eintraege.fuer_projekt(conn, projekt.id)
        assert sum(eintrag.dauer_min for eintrag in gefunden) == 180 + 240

    def test_projekt_ohne_eintraege(self, conn, projekt_fabrik):
        projekt = repo_projekte.anlegen(conn, projekt_fabrik(id=None))
        assert repo_eintraege.fuer_projekt(conn, projekt.id) == []
