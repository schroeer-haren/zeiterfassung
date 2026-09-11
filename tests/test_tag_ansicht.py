"""Tests für den Reiter „Heute".

Ein Urlaubstag sieht in der Tabelle aus wie ein Tag, an dem nur noch nichts
eingetragen wurde: leere Zeilen, Ist 0:00. Dass an ihm **kein Soll** anfällt,
stand bisher nur als kleiner Hinweis neben den Knöpfen unten rechts — leicht zu
übersehen. Wer ihn übersieht, sucht den Fehler bei der Sollarbeitszeit.

Deshalb steht die Abwesenheit jetzt als Streifen zwischen Datumskopf und
Tabelle: an der Stelle, an der man beim Lesen des Tages ohnehin vorbeikommt.

Der zweite Teil gilt der Auswahl in der Tabelle. Gemeldet war: Nach dem
Bearbeiten und Speichern springt sie in die erste Zeile — und beim Doppelklick
ging danach sogar der Dialog des ersten Eintrags auf. Beides hängt daran, dass
die Tabelle bei jeder Änderung vollständig neu aufgebaut wird.

Die Tests fassen nichts am echten Datenordner an.
"""

from __future__ import annotations

import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def kontext(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.services.datenbank import oeffne_datenbank
    from zeiterfassung.services.kontext import Kontext

    conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
    yield Kontext(conn, start)
    conn.close()


@pytest.fixture
def ansicht(kontext):
    from zeiterfassung.ui.tag_ansicht import TagAnsicht

    a = TagAnsicht(kontext)
    # Gezeigt, nicht nur gebaut: ``isVisible()`` ist bei einem Widget ohne
    # sichtbaren Vorfahren immer falsch, und der Test liefe ins Leere.
    a.show()
    yield a
    a.deleteLater()


def _abwesenheit(kontext, tag: date, art=None, halbtage: int = 2, notiz: str = ""):
    from zeiterfassung.db import repo_abwesenheiten
    from zeiterfassung.domain.modelle import Abwesenheit
    from zeiterfassung.konstanten import AbwesenheitsArt

    return repo_abwesenheiten.anlegen(
        kontext.conn,
        Abwesenheit(
            datum=tag,
            art=art or AbwesenheitsArt.URLAUB,
            halbtage=halbtage,
            notiz=notiz,
        ),
    )


def _eintraege(kontext, tag: date) -> list[int]:
    """Drei Zeiteinträge an einem Tag: 08:00, 10:00 und 12:00.

    Zurück kommen die Schlüssel in Anzeigereihenfolge. Nur mit ihnen lässt sich
    prüfen, ob nach einem Neuaufbau **derselbe Eintrag** markiert ist — die
    Zeilennummer allein sagte nichts, denn die Tabelle wird bei jeder Änderung
    neu aufgebaut und nach Startzeit sortiert.
    """
    from zeiterfassung.db import repo_eintraege, repo_projekte
    from zeiterfassung.domain.modelle import Projekt, Zeiteintrag

    projekt = repo_projekte.anlegen(
        kontext.conn,
        Projekt(
            name="Testprojekt",
            beschreibung="",
            farbe="#3B82F6",
            aktiv=True,
            sortierung=0,
        ),
    )

    schluessel = []
    for beginn in (8 * 60, 10 * 60, 12 * 60):
        eintrag = repo_eintraege.anlegen(
            kontext.conn,
            Zeiteintrag(
                datum=tag,
                start_min=beginn,
                ende_min=beginn + 60,
                projekt_id=projekt.id,
                notiz="",
            ),
        )
        schluessel.append(eintrag.id)
    return schluessel


def _doppelklick(tabelle, zeile: int) -> None:
    """Stellt einen echten Doppelklick auf dieser Zeile nach.

    ``QTest.mouseDClick`` allein genügt nicht: Es schickt nur das
    Doppelklick-Ereignis, und Qt verwirft das, wenn nicht vorher auf dieselbe
    Stelle gedrückt wurde. Bei einem echten Doppelklick kommt der zweite Druck
    als Doppelklick-Ereignis an, ohne dass die Taste vorher losgelassen wird.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    mitte = tabelle.visualRect(tabelle.model().index(zeile, 0)).center()
    QTest.mousePress(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)
    QTest.mouseRelease(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)
    QTest.mousePress(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)
    QTest.mouseDClick(tabelle.viewport(), Qt.MouseButton.LeftButton, pos=mitte)


@pytest.fixture
def dialoge(monkeypatch):
    """Ersetzt den Eingabedialog durch einen, der nur mitschreibt.

    Der echte Dialog läuft mit ``exec()`` in einer eigenen Ereignisschleife; ein
    Test bliebe dort stehen, bis jemand klickt. Gezählt wird ohnehin etwas
    anderes: wie oft ein Doppelklick ihn öffnet — und für welchen Eintrag.

    Sein ``exec()`` tut, was das Speichern tut: Es meldet die Änderung, worauf
    die Ansicht den Tag neu einliest.
    """
    from zeiterfassung.ui import tag_ansicht

    geoeffnet: list = []

    class Stellvertreter:
        def __init__(self, kontext, **werte):
            self.kontext = kontext
            self.eintrag = werte.get("eintrag")
            self.fokus = werte.get("fokus")
            geoeffnet.append(self)

        def exec(self):
            self.kontext.bus.eintraege_geaendert.emit()
            return 0

    monkeypatch.setattr(tag_ansicht, "EintragDialog", Stellvertreter)
    return geoeffnet


class TestBeschreibung:
    """Die Texte des Streifens — reine Rechnung, ohne Fenster prüfbar."""

    def _beschreibe(self, abwesenheiten, soll_min, feiertag=""):
        from zeiterfassung.ui.tag_ansicht import beschreibe_tag

        return beschreibe_tag(abwesenheiten, feiertag, soll_min)

    def _urlaub(self, halbtage: int = 2, notiz: str = ""):
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt

        return Abwesenheit(
            datum=date(2026, 9, 11),
            art=AbwesenheitsArt.URLAUB,
            halbtage=halbtage,
            notiz=notiz,
        )

    def test_ohne_abwesenheit_gibt_es_keinen_text(self):
        assert self._beschreibe([], 480) is None

    def test_der_titel_nennt_die_art(self):
        titel, _, _ = self._beschreibe([self._urlaub()], 0)
        assert "Urlaub" in titel

    def test_der_titel_nennt_den_umfang(self):
        titel, _, _ = self._beschreibe([self._urlaub()], 0)
        assert "ganzer Tag" in titel

        titel, _, _ = self._beschreibe([self._urlaub(halbtage=1)], 240)
        assert "halber Tag" in titel

    def test_ohne_soll_wird_das_ausdruecklich_gesagt(self):
        """Das ist der Punkt: Der Tag zählt nicht als Arbeitszeit."""
        _, erklaerung, _ = self._beschreibe([self._urlaub()], 0)
        assert "Soll" in erklaerung
        assert "keine" in erklaerung.lower()

    def test_mit_halbem_soll_steht_die_zahl_da(self):
        _, erklaerung, _ = self._beschreibe([self._urlaub(halbtage=1)], 240)
        assert "4:00" in erklaerung

    def test_eine_notiz_wird_mitgenommen(self):
        _, erklaerung, _ = self._beschreibe([self._urlaub(notiz="Sommerurlaub")], 0)
        assert "Sommerurlaub" in erklaerung

    def test_mehrere_abwesenheiten_stehen_nebeneinander(self):
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt

        beide = [
            self._urlaub(halbtage=1),
            Abwesenheit(
                datum=date(2026, 9, 11), art=AbwesenheitsArt.KRANK, halbtage=1
            ),
        ]
        titel, _, _ = self._beschreibe(beide, 0)

        assert "Urlaub" in titel
        assert "Krankheit" in titel


class TestStreifen:
    @pytest.fixture
    def heute(self, ansicht):
        return ansicht.aktueller_tag()

    def test_ohne_abwesenheit_ist_er_unsichtbar(self, ansicht, heute):
        ansicht.aktualisieren()
        assert not ansicht.streifen_abwesenheit.isVisible()

    def test_mit_urlaub_ist_er_sichtbar(self, kontext, ansicht, heute):
        _abwesenheit(kontext, heute)
        ansicht.aktualisieren()

        assert ansicht.streifen_abwesenheit.isVisible()
        assert "Urlaub" in ansicht.streifen_titel.text()

    def test_er_verschwindet_wieder(self, kontext, ansicht, heute):
        """Nach dem Löschen darf nichts stehenbleiben, was nicht mehr stimmt."""
        from zeiterfassung.db import repo_abwesenheiten

        eintrag = _abwesenheit(kontext, heute)
        ansicht.aktualisieren()
        assert ansicht.streifen_abwesenheit.isVisible()

        repo_abwesenheiten.loeschen(kontext.conn, eintrag.id)
        ansicht.aktualisieren()

        assert not ansicht.streifen_abwesenheit.isVisible()

    def test_er_steht_zwischen_kopfzeile_und_tabelle(self, ansicht):
        """Genau darum ging es: an der Stelle, an der man vorbeikommt."""
        layout = ansicht.layout()
        streifen = layout.indexOf(ansicht.streifen_abwesenheit)
        tabelle = layout.indexOf(ansicht.tabelle)

        assert streifen > 0, "der Streifen steht noch vor dem Datumskopf"
        assert streifen < tabelle, "der Streifen steht unterhalb der Tabelle"

    def test_der_streifen_traegt_die_farbe_der_art(self, kontext, ansicht, heute):
        """Die Farbe unterscheidet Urlaub von Krankheit auf einen Blick."""
        from zeiterfassung.konstanten import AbwesenheitsArt

        _abwesenheit(kontext, heute, art=AbwesenheitsArt.URLAUB)
        ansicht.aktualisieren()
        urlaub = ansicht.streifen_abwesenheit.styleSheet()

        assert urlaub, "der Streifen hat keine eigene Darstellung"
        assert "border-left" in urlaub, "ohne farbige Kante hebt er sich kaum ab"


class TestFarben:
    def test_jede_art_hat_eine_eigene_farbe(self):
        from zeiterfassung.konstanten import AbwesenheitsArt
        from zeiterfassung.ui.styling import farbe_fuer_abwesenheit

        farben = {art: farbe_fuer_abwesenheit(art) for art in AbwesenheitsArt}
        assert len(set(farben.values())) == len(farben), (
            f"zwei Arten teilen sich eine Farbe: {farben}"
        )

    def test_freizeitausgleich_verwechselt_sich_nicht_mit_dem_saldo(self):
        """Grün und Rot sind im Programm für Ist und Saldo belegt."""
        from zeiterfassung.konstanten import AbwesenheitsArt
        from zeiterfassung.ui.styling import (
            FARBE_NEGATIV,
            FARBE_POSITIV,
            farbe_fuer_abwesenheit,
        )

        for art in AbwesenheitsArt:
            assert farbe_fuer_abwesenheit(art) not in (FARBE_POSITIV, FARBE_NEGATIV)


class TestAuswahl:
    """Was nach dem Speichern markiert ist — und was sich dabei öffnet.

    Gemeldet war zweierlei: Nach dem Bearbeiten springt die Auswahl in die erste
    Zeile, und beim Doppelklick öffnet sich danach sogar der Dialog des ersten
    Eintrags. Beides hat dieselbe Wurzel: Die Ansicht baut die Tabelle bei jeder
    Änderung neu auf, und die Zeilennummer überlebt diesen Aufbau nicht.
    """

    def test_nach_dem_neuaufbau_bleibt_dieselbe_zeile_markiert(self, kontext, ansicht):
        schluessel = _eintraege(kontext, ansicht.aktueller_tag())
        ansicht.aktualisieren()
        ansicht.tabelle.setCurrentCell(2, 0)

        ansicht.aktualisieren()

        assert ansicht.tabelle.currentRow() == 2
        assert ansicht._gewaehlter_eintrag().id == schluessel[2]

    def test_die_auswahl_folgt_dem_eintrag_an_seinen_neuen_platz(
        self, kontext, ansicht
    ):
        """Markiert bleibt der Eintrag, nicht die Zeile.

        Wer die Startzeit ändert, steht danach an einer anderen Stelle: Die
        Tabelle ist nach Startzeit sortiert. Die Auswahl muss mitwandern — sonst
        steht am Ende ein fremder Eintrag markiert, obwohl nie jemand dorthin
        geklickt hat.
        """
        from dataclasses import replace

        from zeiterfassung.db import repo_eintraege

        schluessel = _eintraege(kontext, ansicht.aktueller_tag())
        ansicht.aktualisieren()
        ansicht.tabelle.setCurrentCell(0, 0)  # der Eintrag um 08:00

        frueh = repo_eintraege.nach_id(kontext.conn, schluessel[0])
        repo_eintraege.aktualisieren(
            kontext.conn, replace(frueh, start_min=13 * 60, ende_min=14 * 60)
        )
        ansicht.aktualisieren()

        assert ansicht.tabelle.currentRow() == 2
        assert ansicht._gewaehlter_eintrag().id == schluessel[0]

    def test_ein_doppelklick_oeffnet_genau_einen_dialog(
        self, kontext, ansicht, dialoge
    ):
        """Der Doppelklick meldet zwei Signale — nur eines darf öffnen.

        Qt meldet auf macOS für einen Doppelklick erst ``doubleClicked`` und
        danach noch ``activated``. Hing beides am selben Platz, lief der zweite
        Aufruf erst nach dem Speichern — und traf die Auswahl, die der
        Neuaufbau inzwischen gesetzt hatte: den ersten Eintrag des Tages.
        """
        schluessel = _eintraege(kontext, ansicht.aktueller_tag())
        ansicht.aktualisieren()

        _doppelklick(ansicht.tabelle, 2)

        assert len(dialoge) == 1, "der Doppelklick hat mehrfach geöffnet"
        assert dialoge[0].eintrag.id == schluessel[2]
        assert ansicht.tabelle.currentRow() == 2

    def test_verschwindet_der_eintrag_bleibt_die_zeile_stehen(self, kontext, ansicht):
        """Gelöscht oder auf einen anderen Tag verschoben: nicht nach oben.

        Ohne Ersatz spränge die Auswahl an den Anfang, sobald der markierte
        Eintrag weg ist — beim Löschen mehrerer Einträge nacheinander ein
        Umweg bei jedem einzelnen.
        """
        from zeiterfassung.db import repo_eintraege

        schluessel = _eintraege(kontext, ansicht.aktueller_tag())
        ansicht.aktualisieren()
        ansicht.tabelle.setCurrentCell(1, 0)

        repo_eintraege.loeschen(kontext.conn, schluessel[1])
        ansicht.aktualisieren()

        assert ansicht.tabelle.currentRow() == 1
        assert ansicht._gewaehlter_eintrag().id == schluessel[2]

    def test_ohne_eintraege_ist_nichts_markiert(self, kontext, ansicht):
        """Ein leerer Tag hat nichts zu markieren — und nichts zu bearbeiten."""
        ansicht.aktualisieren()

        assert ansicht.tabelle.rowCount() == 0
        assert ansicht._gewaehlter_eintrag() is None
        assert not ansicht.knopf_bearbeiten.isEnabled()


class TestFeiertag:
    """Ein Feiertag gehört an dieselbe Stelle wie ein Urlaubstag.

    Gemeldet war: Der Feiertag stand nur als kleiner Zusatz am Ende der
    Summenzeile („· Tag der Deutschen Einheit") — leicht zu übersehen, obwohl er
    das Tagessoll genauso auf null setzt wie ein Urlaubstag.
    """

    def _beschreibe(self, feiertag, abwesenheiten=(), soll_min=0):
        from zeiterfassung.ui.tag_ansicht import beschreibe_tag

        return beschreibe_tag(list(abwesenheiten), feiertag, soll_min)

    def test_ohne_feiertag_und_ohne_abwesenheit_gibt_es_keinen_streifen(self):
        assert self._beschreibe("") is None

    def test_der_feiertag_steht_im_titel(self):
        titel, _, _ = self._beschreibe("Tag der Deutschen Einheit")
        assert "Feiertag" in titel
        assert "Tag der Deutschen Einheit" in titel

    def test_ein_feiertag_erklaert_das_soll(self):
        _, erklaerung, _ = self._beschreibe("Tag der Deutschen Einheit")
        assert "keine" in erklaerung.lower()

    def test_ein_feiertag_hat_eine_eigene_farbe(self):
        """Sonst sähe er aus wie Urlaub — und das ist etwas anderes."""
        from zeiterfassung.ui.styling import FARBEN_ABWESENHEIT

        _, _, farbe = self._beschreibe("Tag der Deutschen Einheit")
        assert farbe not in set(FARBEN_ABWESENHEIT.values())

    def test_feiertag_und_urlaub_stehen_beide_da(self):
        """Ein Feiertag, an dem zusätzlich Urlaub steht, verschweigt keins von beidem."""
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt

        urlaub = Abwesenheit(
            datum=date(2026, 10, 3), art=AbwesenheitsArt.URLAUB, halbtage=2
        )
        titel, _, _ = self._beschreibe("Tag der Deutschen Einheit", [urlaub])

        assert "Feiertag" in titel
        assert "Urlaub" in titel

    def test_der_feiertag_bestimmt_die_farbe(self):
        """Steht beides an, wiegt der Feiertag schwerer — er gilt für alle."""
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt
        from zeiterfassung.ui.styling import farbe_fuer_abwesenheit

        urlaub = Abwesenheit(
            datum=date(2026, 10, 3), art=AbwesenheitsArt.URLAUB, halbtage=2
        )
        _, _, farbe = self._beschreibe("Tag der Deutschen Einheit", [urlaub])

        assert farbe != farbe_fuer_abwesenheit(AbwesenheitsArt.URLAUB)


class TestFeiertagsstreifen:
    """Der Feiertag steht im Streifen, nicht mehr in der Summenzeile."""

    def _feiertag(self, kontext, tag: date) -> str:
        """Ein Tag, der in Niedersachsen sicher ein Feiertag ist."""
        return kontext.feiertage.name(tag) or ""

    def test_an_einem_feiertag_ist_der_streifen_sichtbar(self, kontext, ansicht):
        tag = date(2026, 10, 3)  # Tag der Deutschen Einheit
        ansicht.zeige_datum(tag)
        kontext.bus.einstellungen_geaendert.emit()

        name = self._feiertag(kontext, tag)
        assert name, "der 3. Oktober gilt hier nicht als Feiertag — Test prüft nichts"
        assert ansicht.streifen_abwesenheit.isVisible()
        assert "Feiertag" in ansicht.streifen_titel.text()
        assert name in ansicht.streifen_titel.text()

    def test_er_verschwindet_am_naechsten_tag(self, kontext, ansicht):
        ansicht.zeige_datum(date(2026, 10, 3))
        kontext.bus.einstellungen_geaendert.emit()
        assert ansicht.streifen_abwesenheit.isVisible()

        ansicht.zeige_datum(date(2026, 10, 5))
        kontext.bus.einstellungen_geaendert.emit()

        assert not ansicht.streifen_abwesenheit.isVisible()

    def test_der_feiertag_steht_nicht_mehr_in_der_summenzeile(self, kontext, ansicht):
        """Doppelt muss er nicht stehen — der Streifen ist die klare Stelle."""
        tag = date(2026, 10, 3)
        ansicht.zeige_datum(tag)
        kontext.bus.einstellungen_geaendert.emit()

        name = self._feiertag(kontext, tag)
        assert name
        assert name not in ansicht.anzeige_summe.text()


class TestFokusAusDerSpalte:
    """Ein Doppelklick in eine Spalte öffnet den Dialog im passenden Feld.

    Gemeldet war: „Wenn ich einen Doppelklick in der Notizspalte mache und ein
    Eintrag sich öffnet, soll der Fokus in das entsprechende Feld gesetzt
    werden." Vorher begann jeder Dialog beim Datum.
    """

    @pytest.fixture
    def gefuellt(self, kontext, ansicht, dialoge):
        """Drei Einträge am angezeigten Tag — und die Tabelle zeigt sie auch.

        Ohne ``aktualisieren()`` bliebe sie leer: Die Einträge entstehen nach
        dem Aufbau der Ansicht.
        """
        schluessel = _eintraege(kontext, ansicht.aktueller_tag())
        ansicht.aktualisieren()
        return schluessel, dialoge

    @pytest.mark.parametrize(
        ("spalte", "erwartet"),
        [
            (0, "feld_von"),
            (1, "feld_bis"),
            (3, "feld_projekt"),
            (4, "feld_notiz"),
        ],
    )
    def test_die_spalte_bestimmt_das_feld(
        self, kontext, ansicht, gefuellt, spalte, erwartet
    ):
        _, dialoge = gefuellt
        ansicht.tabelle.setCurrentCell(1, spalte)

        ansicht.bearbeite_eintrag(ansicht.tabelle.item(1, spalte))

        assert dialoge[-1].fokus == erwartet

    def test_eine_spalte_ohne_feld_bestimmt_nichts(self, kontext, ansicht, gefuellt):
        """Die Dauer-Spalte hat kein Eingabefeld — dann entscheidet Qt."""
        _, dialoge = gefuellt
        ansicht.tabelle.setCurrentCell(1, 2)

        ansicht.bearbeite_eintrag(ansicht.tabelle.item(1, 2))

        assert dialoge[-1].fokus is None

    def test_ohne_spalte_bleibt_es_beim_bisherigen(self, kontext, ansicht, gefuellt):
        """Der Knopf „Bearbeiten" hat keine Spalte — er übergibt nichts.

        Auch die Aktion im Menü ruft diese Stelle auf, und ``triggered`` schickt
        dort ein ``False`` mit. Das ist kein Tabelleneintrag und darf nicht als
        Spaltenangabe gelesen werden.
        """
        _, dialoge = gefuellt

        ansicht.bearbeite_eintrag()

        assert dialoge[-1].fokus is None
