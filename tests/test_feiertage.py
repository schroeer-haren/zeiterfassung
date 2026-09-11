"""Tests für die Feiertagsberechnung je Bundesland.

Die erwarteten Namen sind die deutschen Bezeichnungen der Bibliothek ``holidays``
(Version 0.104) — sie weichen von der Umgangssprache ab: Der 1. Mai heißt dort
„Erster Mai“, der 25./26. Dezember „Erster/Zweiter Weihnachtstag“.

Mariä Himmelfahrt ist in Bayern kein landesweit gesetzlicher Feiertag, sondern gilt
nur in überwiegend katholischen Gemeinden; die Bibliothek führt ihn deshalb in einer
eigenen Kategorie. Für die Zeiterfassung zählt er in Bayern trotzdem als Feiertag.
"""

from __future__ import annotations

from datetime import date

import pytest

from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.domain.feiertage import (
    DeutschlandFeiertage,
    FeiertagsProvider,
    ist_wochenende,
)
from zeiterfassung.konstanten import BUNDESLAENDER, STANDARD_BUNDESLAND

#: Bundesweite Feiertage 2026 mit dem Namen, den die Bibliothek liefert.
BUNDESWEIT_2026 = [
    (date(2026, 1, 1), "Neujahr"),
    (date(2026, 4, 3), "Karfreitag"),
    (date(2026, 4, 6), "Ostermontag"),
    (date(2026, 5, 1), "Erster Mai"),
    (date(2026, 5, 14), "Christi Himmelfahrt"),
    (date(2026, 5, 25), "Pfingstmontag"),
    (date(2026, 10, 3), "Tag der Deutschen Einheit"),
    (date(2026, 12, 25), "Erster Weihnachtstag"),
    (date(2026, 12, 26), "Zweiter Weihnachtstag"),
]

#: Regionale Feiertage 2026: Datum, Name und die Länder, in denen er gilt.
REGIONALE_2026 = [
    (date(2026, 1, 6), "Heilige Drei Könige", {"BW", "BY", "ST"}),
    (date(2026, 6, 4), "Fronleichnam", {"BW", "BY", "HE", "NW", "RP", "SL"}),
    (date(2026, 8, 15), "Mariä Himmelfahrt", {"BY", "SL"}),
    (
        date(2026, 10, 31),
        "Reformationstag",
        {"BB", "HB", "HH", "MV", "NI", "SN", "ST", "SH", "TH"},
    ),
    # Hessen gehört hier nicht dazu — dort ist Fronleichnam der regionale Feiertag.
    (date(2026, 11, 1), "Allerheiligen", {"BW", "BY", "NW", "RP", "SL"}),
]

#: Montag, Samstag und Sonntag einer normalen Woche im September 2026.
MONTAG = date(2026, 9, 7)
SAMSTAG = date(2026, 9, 12)
SONNTAG = date(2026, 9, 13)


def zaehle_feiertage(anbieter: FeiertagsProvider, tage: list[date]) -> int:
    """Zählt Feiertage — geschrieben nur gegen die schmale Schnittstelle."""
    return sum(1 for tag in tage if anbieter.ist_feiertag(tag))


class _StubFeiertage:
    """Ersatz ohne echte Kalenderdaten, wie ihn Tests benutzen können."""

    def __init__(self, feiertage: set[date], namen: dict[date, str] | None = None):
        self._feiertage = feiertage
        self._namen = namen or {}

    def ist_feiertag(self, datum: date) -> bool:
        return datum in self._feiertage

    def name(self, datum: date) -> str | None:
        return self._namen.get(datum)


class TestBundesweiteFeiertage:
    @pytest.mark.parametrize(("datum", "name"), BUNDESWEIT_2026)
    def test_gilt_in_allen_bundeslaendern(self, datum, name):
        for kuerzel in BUNDESLAENDER:
            anbieter = DeutschlandFeiertage(kuerzel)
            assert anbieter.ist_feiertag(datum) is True, f"{name} fehlt in {kuerzel}"

    @pytest.mark.parametrize(("datum", "name"), BUNDESWEIT_2026)
    def test_deutscher_name(self, datum, name):
        assert DeutschlandFeiertage().name(datum) == name


class TestRegionaleFeiertage:
    @pytest.mark.parametrize(("datum", "name", "laender"), REGIONALE_2026)
    def test_gilt_genau_in_diesen_laendern(self, datum, name, laender):
        for kuerzel in BUNDESLAENDER:
            anbieter = DeutschlandFeiertage(kuerzel)
            assert anbieter.ist_feiertag(datum) == (kuerzel in laender), (
                f"{name} am {datum} in {kuerzel}"
            )
            if kuerzel in laender:
                assert anbieter.name(datum) == name

    def test_heilige_drei_koenige_in_bayern_aber_nicht_in_berlin(self):
        assert DeutschlandFeiertage("BY").ist_feiertag(date(2026, 1, 6)) is True
        assert DeutschlandFeiertage("BE").ist_feiertag(date(2026, 1, 6)) is False

    def test_fronleichnam_in_nordrhein_westfalen_aber_nicht_in_sachsen(self):
        assert DeutschlandFeiertage("NW").name(date(2026, 6, 4)) == "Fronleichnam"
        assert DeutschlandFeiertage("SN").name(date(2026, 6, 4)) is None

    def test_mariae_himmelfahrt_in_bayern(self):
        assert DeutschlandFeiertage("BY").name(date(2026, 8, 15)) == "Mariä Himmelfahrt"

    def test_mariae_himmelfahrt_im_saarland(self):
        assert DeutschlandFeiertage("SL").name(date(2026, 8, 15)) == "Mariä Himmelfahrt"

    def test_mariae_himmelfahrt_nicht_in_nordrhein_westfalen(self):
        anbieter = DeutschlandFeiertage("NW")
        assert anbieter.ist_feiertag(date(2026, 8, 15)) is False
        assert anbieter.name(date(2026, 8, 15)) is None

    def test_reformationstag_in_thueringen_aber_nicht_in_nordrhein_westfalen(self):
        assert DeutschlandFeiertage("TH").name(date(2026, 10, 31)) == "Reformationstag"
        assert DeutschlandFeiertage("NW").ist_feiertag(date(2026, 10, 31)) is False

    def test_allerheiligen_in_rheinland_pfalz_aber_nicht_in_hamburg(self):
        assert DeutschlandFeiertage("RP").name(date(2026, 11, 1)) == "Allerheiligen"
        assert DeutschlandFeiertage("HH").name(date(2026, 11, 1)) is None


class TestWerktag:
    def test_montag_ist_kein_feiertag(self):
        anbieter = DeutschlandFeiertage()
        assert anbieter.ist_feiertag(MONTAG) is False
        assert anbieter.name(MONTAG) is None

    @pytest.mark.parametrize(
        "datum",
        [
            date(2026, 4, 2),  # Gründonnerstag
            date(2026, 12, 24),  # Heiligabend
            date(2026, 12, 31),  # Silvester
        ],
    )
    def test_tage_rund_um_die_feiertage_sind_keine(self, datum):
        assert DeutschlandFeiertage("NW").name(datum) is None


class TestBundesland:
    def test_vorgabe_ist_nordrhein_westfalen(self):
        assert DeutschlandFeiertage().bundesland_name == BUNDESLAENDER[
            STANDARD_BUNDESLAND
        ]

    @pytest.mark.parametrize(("kuerzel", "name"), list(BUNDESLAENDER.items()))
    def test_bundesland_name(self, kuerzel, name):
        assert DeutschlandFeiertage(kuerzel).bundesland_name == name

    @pytest.mark.parametrize("unbekannt", ["XX", "NRW", "bayern", "", "BW "])
    def test_unbekanntes_bundesland(self, unbekannt):
        with pytest.raises(ValidierungsFehler):
            DeutschlandFeiertage(unbekannt)

    def test_meldung_nennt_die_gueltigen_kuerzel(self):
        with pytest.raises(ValidierungsFehler) as fehler:
            DeutschlandFeiertage("XX")
        meldung = str(fehler.value)
        for kuerzel in BUNDESLAENDER:
            assert kuerzel in meldung


class TestJahreswechsel:
    def test_zweites_jahr_wird_erkannt(self):
        anbieter = DeutschlandFeiertage("NW")
        assert anbieter.ist_feiertag(date(2026, 1, 1)) is True
        # Der Wechsel ins nächste Jahr muss aus dem Zwischenspeicher herausfinden.
        assert anbieter.ist_feiertag(date(2027, 1, 1)) is True
        assert anbieter.name(date(2027, 3, 26)) == "Karfreitag"
        assert anbieter.name(date(2027, 5, 1)) == "Erster Mai"

    def test_rueckkehr_ins_vorherige_jahr(self):
        anbieter = DeutschlandFeiertage("NW")
        anbieter.alle_im_jahr(2027)
        assert anbieter.name(date(2026, 12, 25)) == "Erster Weihnachtstag"

    def test_feiertage_folgen_dem_abgefragten_jahr(self):
        anbieter = DeutschlandFeiertage("NW")
        dies_jahr = anbieter.alle_im_jahr(2026)
        naechstes_jahr = anbieter.alle_im_jahr(2027)
        assert all(tag.year == 2026 for tag in dies_jahr)
        assert all(tag.year == 2027 for tag in naechstes_jahr)
        assert date(2027, 5, 27) in naechstes_jahr  # Fronleichnam 2027

    def test_ergebnis_ist_eine_kopie(self):
        anbieter = DeutschlandFeiertage("NW")
        ergebnis = anbieter.alle_im_jahr(2026)
        ergebnis.clear()
        assert anbieter.ist_feiertag(date(2026, 12, 25)) is True


class TestAlleImJahr:
    def test_nordrhein_westfalen_hat_elf_feiertage(self):
        # Die neun bundesweiten plus Fronleichnam und Allerheiligen.
        assert len(DeutschlandFeiertage("NW").alle_im_jahr(2026)) == 11

    def test_bayern_hat_dreizehn_feiertage(self):
        # Bundesweit plus Heilige Drei Könige, Fronleichnam, Mariä Himmelfahrt, Allerheiligen.
        assert len(DeutschlandFeiertage("BY").alle_im_jahr(2026)) == 13

    def test_anzahl_unterscheidet_sich_zwischen_den_laendern(self):
        westfalen = DeutschlandFeiertage("NW").alle_im_jahr(2026)
        bayern = DeutschlandFeiertage("BY").alle_im_jahr(2026)
        assert len(westfalen) != len(bayern)

    def test_namen_gehoeren_zu_den_tagen(self):
        feiertage = DeutschlandFeiertage("NW").alle_im_jahr(2026)
        assert feiertage[date(2026, 12, 25)] == "Erster Weihnachtstag"
        assert feiertage[date(2026, 5, 1)] == "Erster Mai"
        assert len(feiertage) == len(set(feiertage))

    def test_jedes_bundesland_kennt_seine_feiertage(self):
        for kuerzel in BUNDESLAENDER:
            feiertage = DeutschlandFeiertage(kuerzel).alle_im_jahr(2026)
            assert len(feiertage) >= len(BUNDESWEIT_2026)
            assert all(name for name in feiertage.values())


class TestWochenende:
    @pytest.mark.parametrize(
        ("datum", "erwartet"),
        [
            (MONTAG, False),
            (date(2026, 9, 11), False),  # Freitag
            (SAMSTAG, True),
            (SONNTAG, True),
        ],
    )
    def test_wochenende(self, datum, erwartet):
        assert ist_wochenende(datum) is erwartet

    def test_feiertag_am_samstag_bleibt_ein_samstag(self):
        # Der 3. Oktober 2026 fällt auf einen Samstag; beides wird getrennt geprüft.
        assert ist_wochenende(date(2026, 10, 3)) is True
        assert DeutschlandFeiertage("NW").ist_feiertag(date(2026, 10, 3)) is True


class TestSchnittstelle:
    def test_echte_implementierung_erfuellt_das_protokoll(self):
        assert isinstance(DeutschlandFeiertage("NW"), FeiertagsProvider)

    def test_ersatz_ohne_kalenderdaten_erfuellt_das_protokoll(self):
        stub = _StubFeiertage({date(2026, 5, 1)}, {date(2026, 5, 1): "Erster Mai"})
        assert isinstance(stub, FeiertagsProvider)
        assert stub.ist_feiertag(date(2026, 5, 1)) is True
        assert stub.name(date(2026, 5, 1)) == "Erster Mai"
        assert stub.name(date(2026, 5, 2)) is None

    def test_funktion_arbeitet_mit_jedem_anbieter(self):
        tage = [date(2026, 4, 3), MONTAG, date(2026, 5, 1)]
        assert zaehle_feiertage(DeutschlandFeiertage("NW"), tage) == 2
        assert zaehle_feiertage(_StubFeiertage({date(2026, 4, 3)}), tage) == 1
