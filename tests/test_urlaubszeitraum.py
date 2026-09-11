"""Tests für das Eintragen eines Urlaubszeitraums.

Zwei Wochen Urlaub einzeln Tag für Tag zu erfassen wäre eine Zumutung — und
fehleranfällig: Ein vergessener Tag fällt erst auf, wenn die Urlaubsrechnung
nicht stimmt.

Eingetragen wird deshalb nur an **Arbeitstagen**. Ein Urlaubstag an einem
Samstag wäre kein Urlaubstag: Das Soll ist dort ohnehin null, der Tag stünde
nur in der Liste und verbrauchte den Anspruch.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from zeiterfassung.domain.modelle import Arbeitszeit
from zeiterfassung.konstanten import AbwesenheitsArt

#: Eine Woche vom Montag, 7.9.2026, bis Sonntag, 13.9.2026.
MONTAG = date(2026, 9, 7)
SONNTAG = date(2026, 9, 13)


class Kalender:
    """Ein Feiertagskalender für die Tests — ohne echte Ländertabellen."""

    def __init__(self, feiertage: set[date] | None = None) -> None:
        self._feiertage = feiertage or set()

    def ist_feiertag(self, datum: date) -> bool:
        return datum in self._feiertage

    def name(self, datum: date) -> str | None:
        return "Feiertag" if datum in self._feiertage else None


@pytest.fixture
def arbeitszeit():
    """Montag bis Freitag, je acht Stunden."""
    return Arbeitszeit(
        wochenarbeitszeit_min=2400,
        wochentag_soll=(480, 480, 480, 480, 480, 0, 0),
    )


@pytest.fixture
def arbeitstage():
    from zeiterfassung.domain.urlaub import arbeitstage_im_zeitraum

    return arbeitstage_im_zeitraum


class TestArbeitstage:
    def test_eine_woche_hat_fuenf_arbeitstage(self, arbeitstage, arbeitszeit):
        tage = arbeitstage(
            MONTAG, SONNTAG, arbeitszeit=arbeitszeit, feiertage=Kalender()
        )
        assert len(tage) == 5
        assert tage[0] == MONTAG
        assert tage[-1] == date(2026, 9, 11)

    def test_samstag_und_sonntag_fallen_weg(self, arbeitstage, arbeitszeit):
        tage = arbeitstage(
            MONTAG, SONNTAG, arbeitszeit=arbeitszeit, feiertage=Kalender()
        )
        assert date(2026, 9, 12) not in tage, "der Samstag wurde eingetragen"
        assert date(2026, 9, 13) not in tage, "der Sonntag wurde eingetragen"

    def test_ein_feiertag_faellt_weg(self, arbeitstage, arbeitszeit):
        """An einem Feiertag ist das Soll ohnehin null — der Tag wäre verschenkt."""
        mittwoch = date(2026, 9, 9)
        tage = arbeitstage(
            MONTAG, SONNTAG, arbeitszeit=arbeitszeit, feiertage=Kalender({mittwoch})
        )
        assert mittwoch not in tage
        assert len(tage) == 4

    def test_ein_einzelner_tag_geht_auch(self, arbeitstage, arbeitszeit):
        tage = arbeitstage(
            MONTAG, MONTAG, arbeitszeit=arbeitszeit, feiertage=Kalender()
        )
        assert tage == [MONTAG]

    def test_ein_zeitraum_ganz_im_wochenende_bleibt_leer(self, arbeitstage, arbeitszeit):
        tage = arbeitstage(
            date(2026, 9, 12), SONNTAG, arbeitszeit=arbeitszeit, feiertage=Kalender()
        )
        assert tage == []

    def test_die_tage_stehen_in_reihenfolge(self, arbeitstage, arbeitszeit):
        tage = arbeitstage(
            MONTAG, SONNTAG, arbeitszeit=arbeitszeit, feiertage=Kalender()
        )
        assert tage == sorted(tage)

    def test_ein_umgekehrter_zeitraum_ist_leer(self, arbeitstage, arbeitszeit):
        """Von und Bis vertauscht — lieber nichts als etwas Unerwartetes."""
        tage = arbeitstage(
            SONNTAG, MONTAG, arbeitszeit=arbeitszeit, feiertage=Kalender()
        )
        assert tage == []

    def test_wer_am_wochenende_arbeitet_bekommt_ihn_auch(self, arbeitstage):
        """Ein Samstagsarbeiter soll seinen Urlaub am Samstag eintragen können.

        Maßgeblich ist das eingestellte Soll des Wochentags, nicht der
        Wochentagsname.
        """
        mit_samstag = Arbeitszeit(
            wochenarbeitszeit_min=2400,
            wochentag_soll=(480, 480, 480, 480, 480, 480, 0),
        )
        tage = arbeitstage(
            MONTAG, SONNTAG, arbeitszeit=mit_samstag, feiertage=Kalender()
        )
        assert date(2026, 9, 12) in tage, "der Samstag fehlt"
        assert date(2026, 9, 13) not in tage, "der Sonntag ist frei"

    def test_ein_langer_zeitraum_ueber_monatsgrenzen(self, arbeitstage, arbeitszeit):
        tage = arbeitstage(
            date(2026, 9, 28), date(2026, 10, 9), arbeitszeit=arbeitszeit,
            feiertage=Kalender(),
        )
        # Zwei volle Arbeitswochen.
        assert len(tage) == 10
        assert tage[0] == date(2026, 9, 28)
        assert tage[-1] == date(2026, 10, 9)


class TestEintragen:
    """Das Eintragen selbst — eine Abwesenheit je Arbeitstag."""

    @pytest.fixture
    def kontext(self, tmp_path):
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        QApplication.instance() or QApplication([])

        from zeiterfassung.services.datenbank import oeffne_datenbank
        from zeiterfassung.services.kontext import Kontext

        conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
        yield Kontext(conn, start)
        conn.close()

    def test_eine_woche_urlaub_ergibt_fuenf_tage(self, kontext):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.services.urlaubszeitraum import trage_zeitraum_ein

        anzahl = trage_zeitraum_ein(
            kontext, von=MONTAG, bis=SONNTAG, art=AbwesenheitsArt.URLAUB
        )

        assert anzahl == 5
        eintraege = repo_abwesenheiten.fuer_jahr(kontext.conn, 2026)
        assert len(eintraege) == 5
        assert all(eintrag.halbtage == 2 for eintrag in eintraege)

    def test_vorhandene_tage_werden_nicht_ueberschrieben(self, kontext):
        """Zweimal denselben Zeitraum einzutragen darf nichts doppeln."""
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.services.urlaubszeitraum import trage_zeitraum_ein

        trage_zeitraum_ein(kontext, von=MONTAG, bis=SONNTAG, art=AbwesenheitsArt.URLAUB)
        trage_zeitraum_ein(kontext, von=MONTAG, bis=SONNTAG, art=AbwesenheitsArt.URLAUB)

        assert len(repo_abwesenheiten.fuer_jahr(kontext.conn, 2026)) == 5

    def test_eine_andere_art_ueberschreibt_nicht(self, kontext):
        """Ein kranker Tag wird nicht dadurch zu Urlaub, dass man ihn erneut einträgt."""
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.services.urlaubszeitraum import trage_zeitraum_ein

        trage_zeitraum_ein(kontext, von=MONTAG, bis=MONTAG, art=AbwesenheitsArt.KRANK)
        trage_zeitraum_ein(kontext, von=MONTAG, bis=MONTAG, art=AbwesenheitsArt.URLAUB)

        eintraege = repo_abwesenheiten.fuer_tag(kontext.conn, MONTAG)
        assert len(eintraege) == 1, "der Tag hat jetzt zwei Abwesenheiten"
        assert eintraege[0].art == AbwesenheitsArt.KRANK

    def test_ein_zeitraum_ohne_arbeitstage_aendert_nichts(self, kontext):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.services.urlaubszeitraum import trage_zeitraum_ein

        anzahl = trage_zeitraum_ein(
            kontext, von=date(2026, 9, 12), bis=SONNTAG, art=AbwesenheitsArt.URLAUB
        )

        assert anzahl == 0
        assert repo_abwesenheiten.fuer_jahr(kontext.conn, 2026) == []

    def test_die_notiz_wird_uebernommen(self, kontext):
        from zeiterfassung.db import repo_abwesenheiten
        from zeiterfassung.services.urlaubszeitraum import trage_zeitraum_ein

        trage_zeitraum_ein(
            kontext,
            von=MONTAG,
            bis=MONTAG,
            art=AbwesenheitsArt.URLAUB,
            notiz="Sommerurlaub",
        )

        assert repo_abwesenheiten.fuer_tag(kontext.conn, MONTAG)[0].notiz == "Sommerurlaub"


class TestVorschau:
    """Was der Dialog vorher ansagt, muss auch geschehen."""

    @pytest.fixture
    def kontext(self, tmp_path):
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        QApplication.instance() or QApplication([])

        from zeiterfassung.services.datenbank import oeffne_datenbank
        from zeiterfassung.services.kontext import Kontext

        conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
        yield Kontext(conn, start)
        conn.close()

    def test_die_vorschau_nennt_die_zahl_der_tage(self, kontext):
        from zeiterfassung.services.urlaubszeitraum import beschreibe_zeitraum

        text = beschreibe_zeitraum(kontext, von=MONTAG, bis=SONNTAG)

        assert "5" in text
        assert "Arbeitstag" in text

    def test_die_vorschau_nennt_uebersprungene_tage(self, kontext):
        """Wer zwei Wochen einträgt, soll wissen, dass Wochenenden wegfallen."""
        from zeiterfassung.services.urlaubszeitraum import beschreibe_zeitraum

        text = beschreibe_zeitraum(kontext, von=MONTAG, bis=SONNTAG)
        assert "übersprungen" in text or "Wochenende" in text

    def test_ein_umgekehrter_zeitraum_wird_erklärt(self, kontext):
        from zeiterfassung.services.urlaubszeitraum import beschreibe_zeitraum

        text = beschreibe_zeitraum(kontext, von=SONNTAG, bis=MONTAG)
        assert "vor" in text.lower() or "leer" in text.lower()
