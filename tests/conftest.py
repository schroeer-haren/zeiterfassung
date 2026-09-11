"""Gemeinsame Fixtures für alle Tests.

Die Fabriken sind bewusst Fixtures und keine importierbaren Funktionen: So bleibt
jede Testdatei eigenständig und kann ohne Pfadakrobatik laufen.
"""

from __future__ import annotations

from datetime import date

import pytest

from zeiterfassung.domain.modelle import Abwesenheit, Projekt, Zeiteintrag
from zeiterfassung.konstanten import AbwesenheitsArt

#: Ein Montag mitten im Jahr 2026 — Bezugstag für die meisten Tests.
MONTAG = date(2026, 9, 7)
DIENSTAG = date(2026, 9, 8)
MITTWOCH = date(2026, 9, 9)
SAMSTAG = date(2026, 9, 12)
SONNTAG = date(2026, 9, 13)


@pytest.fixture
def montag() -> date:
    return MONTAG


@pytest.fixture
def projekt_fabrik():
    """Erzeugt Projekte mit sinnvollen Vorgabewerten."""

    def _machen(**felder) -> Projekt:
        vorgabe = {"id": 1, "name": "Webseite", "farbe": "#3B82F6"}
        return Projekt(**{**vorgabe, **felder})

    return _machen


@pytest.fixture
def eintrag_fabrik():
    """Erzeugt Zeiteinträge. ``von`` und ``bis`` sind Minuten seit Mitternacht."""

    def _machen(
        datum: date = MONTAG,
        von: int = 480,
        bis: int = 660,
        projekt_id: int = 1,
        **felder,
    ) -> Zeiteintrag:
        return Zeiteintrag(
            datum=datum,
            start_min=von,
            ende_min=bis,
            projekt_id=projekt_id,
            **felder,
        )

    return _machen


@pytest.fixture
def abwesenheit_fabrik():
    """Erzeugt Abwesenheiten."""

    def _machen(
        datum: date = MONTAG,
        art: AbwesenheitsArt = AbwesenheitsArt.URLAUB,
        halbtage: int = 2,
        **felder,
    ) -> Abwesenheit:
        return Abwesenheit(datum=datum, art=art, halbtage=halbtage, **felder)

    return _machen
