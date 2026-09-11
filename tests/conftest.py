"""Gemeinsame Fixtures für alle Tests.

Die Fabriken sind bewusst Fixtures und keine importierbaren Funktionen: So bleibt
jede Testdatei eigenständig und kann ohne Pfadakrobatik laufen.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import pytest

from zeiterfassung.domain.modelle import Abwesenheit, Projekt, Zeiteintrag
from zeiterfassung.konstanten import AbwesenheitsArt


def setze_einrichtungsmarke(datenordner: Path) -> None:
    """Trägt im Datenordner ein, dass die Einrichtung durchlaufen wurde.

    **Diese Marke entschärft eine Zeitbombe.** ``app.main()`` plant die Einrichtung
    mit 400 ms Verzögerung (``QTimer.singleShot``). Der Zeitgeber hängt an der
    Anwendung, nicht am Test — er überlebt ihn. Fehlt die Marke, öffnet er beim
    nächsten ``processEvents()`` den Einrichtungsdialog, und der startet eine
    **eigene Ereignisschleife**. Die Testsuite bleibt dann für immer stehen, und
    zwar an einer Stelle, die mit der Ursache nichts zu tun hat: Es trifft den
    nächsten Test, der Ereignisse verarbeitet.

    Genau das ist passiert. Zwei Testläufe standen über eine Stunde, und die
    Suche führte zunächst zur falschen Datei.
    """
    pfad = datenordner / "zeiterfassung.db"
    if not pfad.exists():
        return
    from zeiterfassung.services import einstellungen

    conn = sqlite3.connect(pfad)
    try:
        einstellungen.markiere_einrichtung_fertig(conn)
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def ohne_einzelinstanzsperre(monkeypatch):
    """Umgeht die Sperre für die Einzelinstanz.

    **Ohne diese Zeile hängt die Suite.** ``app.main()`` prüft, ob die Anwendung
    schon läuft, und zeigt sonst einen modalen Dialog — er wartet auf eine
    Antwort, die niemand geben kann. Beim Entwickeln läuft die Anwendung aber
    fast immer, und dann bleibt der Testlauf für immer stehen.

    Das Tückische daran: Der Hänger trifft die Testdatei, die ``main()``
    aufruft — die Ursache steht aber in der laufenden Anwendung. Gesucht wurde
    deshalb schon mehrfach an der falschen Stelle. Alle Dateien, die ``main()``
    wirklich ausführen, brauchen diese Fixture.

    Ein Wahrheitswert, kein ``None``: ``main()`` bricht ab, wenn die Sperre
    ``None`` ist — das bedeutet dort „es läuft schon eine Instanz".
    """
    from zeiterfassung import app as app_mod

    monkeypatch.setattr(app_mod, "_sichere_einzelinstanz", lambda: object())


@pytest.fixture
def einrichtung_abgeschlossen(tmp_path):
    """Entschärft den zurückgelassenen Zeitgeber nach dem Test.

    Für Testdateien, die ``app.main()`` wirklich ausführen. Sie hinterlassen ein
    offenes Fenster samt Zeitgeber; ohne diese Zeile stürzt das den **nächsten**
    Test in einen Hänger, der mit ihm nichts zu tun hat.
    """
    yield
    setze_einrichtungsmarke(tmp_path)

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
