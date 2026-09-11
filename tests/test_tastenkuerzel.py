"""Tests für die umstellbaren Tastenkürzel.

Die Kürzel liegen in der Datenbank, damit sie sich anpassen lassen. Fehlt ein Wert
oder ist er unbrauchbar, gilt die Vorgabe — ein kaputter Eintrag darf die Bedienung
nicht lahmlegen.
"""

from __future__ import annotations

import pytest

from zeiterfassung.db.migrationen import migriere
from zeiterfassung.db.verbindung import oeffne_im_speicher
from zeiterfassung.services.tastenkuerzel import (
    STANDARD_KUERZEL,
    finde_kuerzel,
    kuerzel_je_kennung,
    lade_kuerzel,
    pruefe_kuerzel,
    setze_zurueck,
    speichere_kuerzel,
)


@pytest.fixture
def conn():
    verbindung = oeffne_im_speicher()
    migriere(verbindung)
    yield verbindung
    verbindung.close()


class TestDefinitionen:
    def test_hat_einen_sinnvollen_umfang(self):
        assert len(STANDARD_KUERZEL) >= 8

    def test_kennungen_sind_eindeutig(self):
        kennungen = [kuerzel.kennung for kuerzel in STANDARD_KUERZEL]
        assert len(kennungen) == len(set(kennungen))

    def test_standardkuerzel_sind_eindeutig(self):
        # Zwei Aktionen mit demselben Kürzel wären nicht bedienbar.
        sequenzen = [kuerzel.standard for kuerzel in STANDARD_KUERZEL]
        assert len(sequenzen) == len(set(sequenzen))

    def test_jede_definition_hat_beschreibung_und_bereich(self):
        for kuerzel in STANDARD_KUERZEL:
            assert kuerzel.beschreibung.strip()
            assert kuerzel.bereich.strip()

    def test_finde_kuerzel(self):
        erstes = STANDARD_KUERZEL[0]
        assert finde_kuerzel(erstes.kennung) is erstes

    def test_finde_kuerzel_bei_unbekannter_kennung(self):
        assert finde_kuerzel("gibtsnicht") is None


class TestLadenUndSpeichern:
    def test_ohne_eigene_werte_gelten_die_vorgaben(self, conn):
        geladen = lade_kuerzel(conn)
        for kuerzel in STANDARD_KUERZEL:
            assert geladen[kuerzel.kennung] == kuerzel.standard

    def test_geaendertes_kuerzel_wird_gemerkt(self, conn):
        speichere_kuerzel(conn, "eintrag.neu", "Ctrl+Shift+N")
        assert lade_kuerzel(conn)["eintrag.neu"] == "Ctrl+Shift+N"

    def test_andere_kuerzel_bleiben_unberuehrt(self, conn):
        vorher = lade_kuerzel(conn)
        speichere_kuerzel(conn, "eintrag.neu", "Ctrl+Shift+N")
        nachher = lade_kuerzel(conn)
        for kennung, sequenz in vorher.items():
            if kennung != "eintrag.neu":
                assert nachher[kennung] == sequenz

    def test_leeres_kuerzel_deaktiviert_die_aktion(self, conn):
        speichere_kuerzel(conn, "eintrag.neu", "")
        assert lade_kuerzel(conn)["eintrag.neu"] == ""

    def test_unbekannte_kennung_wird_abgelehnt(self, conn):
        with pytest.raises(Exception):
            speichere_kuerzel(conn, "gibtsnicht", "Ctrl+N")

    def test_zuruecksetzen_stellt_alle_vorgaben_wieder_her(self, conn):
        speichere_kuerzel(conn, "eintrag.neu", "Ctrl+Shift+N")
        speichere_kuerzel(conn, "tag.heute", "Ctrl+Shift+T")
        setze_zurueck(conn)

        geladen = lade_kuerzel(conn)
        for kuerzel in STANDARD_KUERZEL:
            assert geladen[kuerzel.kennung] == kuerzel.standard

    def test_kuerzel_je_kennung_liefert_ein_woerterbuch(self, conn):
        assert set(kuerzel_je_kennung(conn)) == {
            kuerzel.kennung for kuerzel in STANDARD_KUERZEL
        }


class TestPruefung:
    def test_gueltiges_kuerzel(self):
        assert pruefe_kuerzel("eintrag.neu", "Ctrl+Alt+P", {}) is None

    def test_leeres_kuerzel_ist_erlaubt(self):
        # Eine Aktion ohne Kürzel ist zulässig — sie bleibt über das Menü erreichbar.
        assert pruefe_kuerzel("eintrag.neu", "", {}) is None

    def test_doppelte_belegung_wird_erkannt(self):
        belegt = {"tag.heute": "Ctrl+Alt+P"}
        fehler = pruefe_kuerzel("eintrag.neu", "Ctrl+Alt+P", belegt)
        assert fehler is not None
        assert "bereits" in fehler.lower()

    def test_dieselbe_kennung_darf_sich_selbst_ueberschreiben(self):
        assert pruefe_kuerzel("eintrag.neu", "Ctrl+Alt+P", {"eintrag.neu": "Ctrl+N"}) is None

    def test_nur_modifikatoren_ist_kein_kuerzel(self):
        assert pruefe_kuerzel("eintrag.neu", "Ctrl", {}) is not None
        assert pruefe_kuerzel("eintrag.neu", "Ctrl+Shift", {}) is not None

    def test_unlesbare_sequenz_wird_erkannt(self):
        assert pruefe_kuerzel("eintrag.neu", "Ctrl+Nonsense", {}) is not None

