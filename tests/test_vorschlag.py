"""Tests für die Vorschläge beim Anlegen eines Zeiteintrags.

Ein Vorschlag ist keine Regel — er füllt nur vor, was meistens passt. Wer
tagsüber Block für Block erfasst, soll den Anfang nicht jedes Mal neu eintippen:
Der nächste Block beginnt dort, wo der letzte endete. Und der erste Block eines
Tages beginnt zu der Zeit, die man beim Einrichten als üblich angegeben hat.

Bewusst reine Rechnung über Datenklassen: So lässt sich das prüfen, ohne Fenster
und ohne Datenbank.
"""

from __future__ import annotations

from datetime import date

import pytest

from zeiterfassung.domain.modelle import Zeiteintrag

MONTAG = date(2026, 9, 7)

#: Der übliche Arbeitsrahmen aus den Einstellungen.
UEBLICH_VON = 7 * 60
UEBLICH_BIS = 18 * 60


@pytest.fixture
def vorschlag():
    from zeiterfassung.domain.vorschlag import vorschlag_fuer_neuen_eintrag

    return vorschlag_fuer_neuen_eintrag


def _eintrag(von: int, bis: int, datum: date = MONTAG) -> Zeiteintrag:
    return Zeiteintrag(datum=datum, start_min=von, ende_min=bis, projekt_id=1)


class TestErsterEintrag:
    """Ohne vorherigen Eintrag gilt, was als üblich eingestellt ist."""

    def test_beginnt_zur_ueblichen_startzeit(self, vorschlag):
        von, _ = vorschlag([], ueblicher_start=UEBLICH_VON, uebliches_ende=UEBLICH_BIS)
        assert von == UEBLICH_VON

    def test_dauert_keine_elf_stunden(self, vorschlag):
        """Bis zum üblichen Ende vorzufüllen wäre kein Vorschlag, sondern Arbeit.

        Wer den ganzen Tag in einem Block erfasst, tippt das Ende ohnehin um —
        aber niemand fängt mit einem elfstündigen Eintrag an und kürzt ihn dann.
        """
        von, bis = vorschlag([], ueblicher_start=UEBLICH_VON, uebliches_ende=UEBLICH_BIS)
        assert bis - von <= 120, "der Vorschlag ist länger als zwei Stunden"

    def test_die_ueblichen_zeiten_werden_beachtet(self, vorschlag):
        """Wer erst um 10 anfängt, bekommt auch 10 vorgeschlagen."""
        von, _ = vorschlag([], ueblicher_start=600, uebliches_ende=1140)
        assert von == 600

    def test_das_ende_bleibt_im_rahmen(self, vorschlag):
        """Kurz vor Feierabend soll der Vorschlag nicht über den Tag hinauslaufen."""
        _, bis = vorschlag([], ueblicher_start=UEBLICH_BIS - 30, uebliches_ende=UEBLICH_BIS)
        assert bis <= UEBLICH_BIS


class TestFolgeeintrag:
    """Mit vorherigem Eintrag beginnt der neue dort, wo der letzte endete."""

    def test_beginnt_am_ende_des_letzten(self, vorschlag):
        vorhandene = [_eintrag(480, 660)]
        von, _ = vorschlag(vorhandene, ueblicher_start=UEBLICH_VON, uebliches_ende=UEBLICH_BIS)
        assert von == 660

    def test_nimmt_den_letzten_nicht_den_ersten(self, vorschlag):
        vorhandene = [_eintrag(480, 660), _eintrag(780, 900)]
        von, _ = vorschlag(vorhandene, ueblicher_start=UEBLICH_VON, uebliches_ende=UEBLICH_BIS)
        assert von == 900, "der Vorschlag knüpft an den falschen Eintrag an"

    def test_ist_die_liste_unsortiert_zaehlt_das_spaeteste_ende(self, vorschlag):
        """Aus der Datenbank kommt die Reihenfolge nicht garantiert."""
        vorhandene = [_eintrag(780, 900), _eintrag(480, 660)]
        von, _ = vorschlag(vorhandene, ueblicher_start=UEBLICH_VON, uebliches_ende=UEBLICH_BIS)
        assert von == 900

    def test_der_vorschlag_endet_nach_einer_stunde(self, vorschlag):
        vorhandene = [_eintrag(480, 660)]
        von, bis = vorschlag(vorhandene, ueblicher_start=UEBLICH_VON, uebliches_ende=UEBLICH_BIS)
        assert bis - von == 60

    def test_luecken_werden_nicht_geschlossen(self, vorschlag):
        """Eine Lücke ist eine Pause — der Vorschlag springt sie nicht.

        Wer von 8 bis 11 gearbeitet hat und um 13 wieder anfängt, soll 11 als
        Vorschlag bekommen und nicht 11:30 oder 13. Die Pause korrigiert man
        einmal, das ist weniger Arbeit als jedes Mal.
        """
        vorhandene = [_eintrag(480, 660)]
        von, _ = vorschlag(vorhandene, ueblicher_start=UEBLICH_VON, uebliches_ende=UEBLICH_BIS)
        assert von == 660


class TestMitternacht:
    def test_ein_eintrag_ueber_mitternacht_zaehlt_zu_seinem_starttag(self, vorschlag):
        """Das Ende darf über 1440 liegen — der Vorschlag auch."""
        vorhandene = [_eintrag(22 * 60, 26 * 60)]
        von, _ = vorschlag(vorhandene, ueblicher_start=UEBLICH_VON, uebliches_ende=UEBLICH_BIS)
        assert von == 26 * 60


class TestUeblicheZeitenFehlen:
    """Sind keine üblichen Zeiten eingestellt, muss trotzdem etwas Sinnvolles kommen."""

    def test_ohne_uebliche_zeiten_gibt_es_einen_brauchbaren_vorschlag(self, vorschlag):
        von, bis = vorschlag([], ueblicher_start=None, uebliches_ende=None)
        assert 0 <= von < 1440
        assert bis > von

    def test_die_dauer_stimmt_auch_dann(self, vorschlag):
        von, bis = vorschlag([], ueblicher_start=None, uebliches_ende=None)
        assert bis - von == 60


class TestUeblicherRahmen:
    """Ein Rahmen, dessen Ende nicht nach dem Beginn liegt, ist keiner.

    Beim Laden würde er still auf die Vorgabe zurückgesetzt — wer ihn eingibt,
    sähe also nie, dass seine Eingabe verworfen wurde. Deshalb wird er schon
    beim Speichern abgewiesen.
    """

    @pytest.fixture
    def pruefe(self):
        from zeiterfassung.domain.vorschlag import pruefe_ueblichen_rahmen

        return pruefe_ueblichen_rahmen

    def test_ein_gewoehnlicher_rahmen_ist_in_ordnung(self, pruefe):
        pruefe(8 * 60, 17 * 60)

    def test_bis_mitternacht_ist_in_ordnung(self, pruefe):
        pruefe(14 * 60, 24 * 60)

    @pytest.mark.parametrize(("von", "bis"), [(9 * 60, 9 * 60), (18 * 60, 8 * 60)])
    def test_ende_nicht_nach_beginn_wird_abgewiesen(self, pruefe, von, bis):
        from zeiterfassung.domain.fehler import ValidierungsFehler

        with pytest.raises(ValidierungsFehler, match="nach dem Beginn"):
            pruefe(von, bis)
