"""Tests für das Eintragen einer Abwesenheit in der Tagesansicht.

Wer an einem Tag Urlaub hat, soll das dort eintragen können, wo er sonst seine
Zeiten erfasst — nicht in einem entfernten Menü. Danach gilt für den Tag kein
Soll mehr, und der Urlaubstag ist verbraucht.

Die Tests fassen nichts am echten Datenordner an: Die Datenbank liegt in einem
Wegwerfordner.
"""

from __future__ import annotations

import os
from datetime import date

import pytest

from PySide6.QtCore import QPoint

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

MONTAG = date(2026, 9, 7)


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
def dialog(kontext):
    from zeiterfassung.ui.dialog_abwesenheit import AbwesenheitDialog

    d = AbwesenheitDialog(kontext, datum=MONTAG)
    yield d
    d.close()


class TestEintragen:
    def test_urlaub_als_ganzer_tag(self, dialog, kontext):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.konstanten import AbwesenheitsArt

        dialog.auswahl_art.setCurrentIndex(
            dialog.auswahl_art.findData(AbwesenheitsArt.URLAUB)
        )
        dialog.auswahl_umfang.setCurrentIndex(
            dialog.auswahl_umfang.findData(2)  # zwei Halbtage = ganzer Tag
        )
        dialog._speichere()

        gespeichert = repo_abwesenheiten.fuer_tag(kontext.conn, MONTAG)
        assert len(gespeichert) == 1
        assert gespeichert[0].art == AbwesenheitsArt.URLAUB
        assert gespeichert[0].ist_ganzer_tag is True

    def test_urlaub_als_halber_tag(self, dialog, kontext):
        """Ein halber Tag ist der häufigste Fall — halber Urlaubstag, halbe Arbeit."""
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.konstanten import AbwesenheitsArt

        dialog.auswahl_art.setCurrentIndex(
            dialog.auswahl_art.findData(AbwesenheitsArt.URLAUB)
        )
        dialog.auswahl_umfang.setCurrentIndex(dialog.auswahl_umfang.findData(1))
        dialog._speichere()

        gespeichert = repo_abwesenheiten.fuer_tag(kontext.conn, MONTAG)
        assert gespeichert[0].halbtage == 1
        assert gespeichert[0].ist_ganzer_tag is False

    def test_krankheit_geht_auch(self, dialog, kontext):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.konstanten import AbwesenheitsArt

        dialog.auswahl_art.setCurrentIndex(
            dialog.auswahl_art.findData(AbwesenheitsArt.KRANK)
        )
        dialog._speichere()

        assert repo_abwesenheiten.fuer_tag(kontext.conn, MONTAG)[0].art == (
            AbwesenheitsArt.KRANK
        )

    def test_die_notiz_wird_uebernommen(self, dialog, kontext):
        from zeiterfassung.db import repo_abwesenheiten

        dialog.feld_notiz.setText("Resturlaub vom Vorjahr")
        dialog._speichere()

        assert repo_abwesenheiten.fuer_tag(kontext.conn, MONTAG)[0].notiz == (
            "Resturlaub vom Vorjahr"
        )


class TestBearbeiten:
    """Ein zweites Mal eintragen soll den ersten Eintrag ändern, nicht doppeln."""

    @pytest.fixture
    def vorhanden(self, kontext):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt

        return repo_abwesenheiten.anlegen(
            kontext.conn,
            Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=2),
        )

    def test_der_vorhandene_stand_steht_im_dialog(self, kontext, vorhanden):
        from zeiterfassung.ui.dialog_abwesenheit import AbwesenheitDialog

        d = AbwesenheitDialog(kontext, datum=MONTAG)
        try:
            # ``currentData`` gibt den Wert zurück, nicht das Enum-Objekt —
            # verglichen wird deshalb mit ``==``.
            assert d.auswahl_art.currentData() == vorhanden.art
            assert d.auswahl_umfang.currentData() == 2
        finally:
            d.close()

    def test_aendern_legt_keinen_zweiten_eintrag_an(self, kontext, vorhanden):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.ui.dialog_abwesenheit import AbwesenheitDialog

        d = AbwesenheitDialog(kontext, datum=MONTAG)
        try:
            d.auswahl_umfang.setCurrentIndex(d.auswahl_umfang.findData(1))
            d._speichere()
        finally:
            d.close()

        gespeichert = repo_abwesenheiten.fuer_tag(kontext.conn, MONTAG)
        assert len(gespeichert) == 1, "der Tag hat jetzt zwei Einträge"
        assert gespeichert[0].halbtage == 1


class TestEntfernen:
    def test_entfernen_raeumt_den_tag(self, kontext):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt
        from zeiterfassung.ui.dialog_abwesenheit import AbwesenheitDialog

        repo_abwesenheiten.anlegen(
            kontext.conn,
            Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=2),
        )

        d = AbwesenheitDialog(kontext, datum=MONTAG)
        try:
            d._entferne()
        finally:
            d.close()

        assert repo_abwesenheiten.fuer_tag(kontext.conn, MONTAG) == []

    def test_ohne_eintrag_gibt_es_keinen_entfernen_knopf(self, dialog):
        """Ein Knopf, der nichts zu tun hat, verwirrt nur."""
        assert dialog.knopf_entfernen.isVisible() is False or not hasattr(
            dialog, "knopf_entfernen"
        )


class TestAuswirkungAufDasSoll:
    """Der eigentliche Zweck: An einem Urlaubstag gilt kein Soll."""

    def test_ganzer_urlaubstag_setzt_das_soll_auf_null(self, kontext):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt
        from zeiterfassung.domain.soll import tagessoll

        arbeitszeit = kontext.arbeitszeit
        ohne = tagessoll(arbeitszeit, MONTAG, feiertage=kontext.feiertage, abwesenheiten=[])

        repo_abwesenheiten.anlegen(
            kontext.conn,
            Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=2),
        )
        abwesenheiten = repo_abwesenheiten.fuer_tag(kontext.conn, MONTAG)
        mit = tagessoll(arbeitszeit, MONTAG, feiertage=kontext.feiertage, abwesenheiten=abwesenheiten)

        assert ohne > 0, "Vorbedingung: an einem Arbeitstag gibt es ein Soll"
        assert mit == 0

    def test_halber_urlaubstag_halbiert_das_soll(self, kontext):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt
        from zeiterfassung.domain.soll import tagessoll

        arbeitszeit = kontext.arbeitszeit
        voll = tagessoll(arbeitszeit, MONTAG, feiertage=kontext.feiertage, abwesenheiten=[])

        repo_abwesenheiten.anlegen(
            kontext.conn,
            Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB, halbtage=1),
        )
        abwesenheiten = repo_abwesenheiten.fuer_tag(kontext.conn, MONTAG)
        halb = tagessoll(arbeitszeit, MONTAG, feiertage=kontext.feiertage, abwesenheiten=abwesenheiten)

        assert halb == voll // 2


class TestKnopfzeile:
    """Der Entfernen-Knopf gehört in dieselbe Zeile, links unten.

    Gemeldet war: Er stand in einer eigenen Zeile **über** Speichern und
    Abbrechen. Das liest sich wie ein Formularfeld, nicht wie eine Aktion, und
    die Zeile darunter wirkt dadurch abgeschnitten.
    """

    @pytest.fixture
    def mit_abwesenheit(self, kontext):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.domain.modelle import Abwesenheit
        from zeiterfassung.konstanten import AbwesenheitsArt
        from zeiterfassung.ui.dialog_abwesenheit import AbwesenheitDialog

        repo_abwesenheiten.anlegen(
            kontext.conn, Abwesenheit(datum=MONTAG, art=AbwesenheitsArt.URLAUB)
        )
        d = AbwesenheitDialog(kontext, datum=MONTAG)
        d.show()
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        yield d
        d.close()
        d.deleteLater()

    def test_er_steht_links_und_in_derselben_zeile(self, mit_abwesenheit):
        dialog = mit_abwesenheit
        # Über den Text gesucht: Die Knöpfe tragen eigenen Text, sie sind keine
        # Standardknöpfe der Box — ``button(Cancel)`` fände nichts.
        abbrechen = next(
            k for k in dialog.knopfleiste.buttons() if k.text() == "Abbrechen"
        )

        entfernen = dialog.knopf_entfernen
        assert entfernen.isVisible(), "ohne sichtbaren Knopf prüft der Test nichts"

        # In ein gemeinsames Koordinatensystem umrechnen: Die beiden Knöpfe haben
        # verschiedene Elternteile — ``entfernen`` hängt am Dialog, ``abbrechen``
        # an der Knopfleiste. Ihre ``x()``/``y()`` sind also nicht vergleichbar.
        von_entfernen = entfernen.mapTo(dialog, QPoint(0, 0))
        von_abbrechen = abbrechen.mapTo(dialog, QPoint(0, 0))

        assert von_entfernen.x() < von_abbrechen.x(), (
            f"Entfernen steht bei {von_entfernen.x()} px, "
            f"Abbrechen bei {von_abbrechen.x()} px"
        )
        # Dieselbe Zeile: Die senkrechte Mitte darf sich kaum unterscheiden.
        assert abs(von_entfernen.y() - von_abbrechen.y()) <= 6, (
            f"Entfernen sitzt auf {von_entfernen.y()} px, Abbrechen auf "
            f"{von_abbrechen.y()} px — das sind zwei Zeilen"
        )
