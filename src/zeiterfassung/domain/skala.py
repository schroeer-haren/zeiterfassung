"""Achsen- und Skalenrechnung für die Diagramme.

Bewusst getrennt von der Zeichenroutine: Die Mathematik lässt sich so prüfen, ohne
ein Fenster zu öffnen. Die Diagramme selbst sind dann nur noch Darstellung.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

#: Lesbare Schrittweiten — Menschen rechnen in Einerschritten, Zweierschritten
#: und Fünferschritten, nicht in 3,7er-Schritten.
_SCHRITTE = (1.0, 2.0, 5.0, 10.0)


def schoener_schritt(roh: float) -> float:
    """Rundet eine Schrittweite auf den nächsten lesbaren Wert auf.

    Aus 8,75 wird 10, aus 12 wird 20, aus 230 wird 500. Werte kleiner oder gleich
    null ergeben 1, damit nirgends durch null geteilt wird.
    """
    if not math.isfinite(roh) or roh <= 0:
        return 1.0

    exponent = math.floor(math.log10(roh))
    basis = roh / (10**exponent)

    for grenze in _SCHRITTE:
        if basis <= grenze:
            return grenze * (10**exponent)

    # basis liegt knapp über 10 (Rundungsreste) — dann eine Zehnerstufe höher.
    return 10.0 * (10**exponent)


def achsen_ticks(min_wert: float, max_wert: float, anzahl: int = 5) -> list[float]:
    """Berechnet lesbare Achsenmarken für einen Wertebereich.

    Die Marken beginnen beim ersten lesbaren Wert unterhalb von ``min_wert`` und
    enden beim ersten oberhalb von ``max_wert``. Vertauschte Grenzen werden
    getauscht, ein Bereich ohne Ausdehnung ergibt genau einen Wert.
    """
    if anzahl < 1:
        anzahl = 1
    if max_wert < min_wert:
        min_wert, max_wert = max_wert, min_wert
    if max_wert == min_wert:
        return [min_wert]

    schritt = schoener_schritt((max_wert - min_wert) / anzahl)
    start = math.floor(min_wert / schritt) * schritt

    ticks: list[float] = []
    toleranz = schritt * 1e-9
    wert = start
    while wert <= max_wert + toleranz:
        # Rundung entfernt Fließkommareste wie 0.30000000000000004.
        ticks.append(round(wert, 10))
        wert += schritt
        if len(ticks) > 1000:  # Notbremse gegen eine Endlosschleife
            break

    if not ticks:
        return [min_wert]

    # Die oberste Marke muss den Höchstwert abdecken, sonst fiele der größte Balken
    # aus dem Diagramm. Beispiel: Bereich 12 bis 47 bei Schrittweite 10 ergäbe sonst
    # Marken bis 40 und der Wert 47 läge darüber.
    if ticks[-1] < max_wert:
        ticks.append(round(ticks[-1] + schritt, 10))

    return ticks


def wertebereich(werte: Sequence[float], *, mit_null: bool = True) -> tuple[float, float]:
    """Ermittelt einen brauchbaren Wertebereich für eine Datenreihe.

    Mit ``mit_null`` wird die Nulllinie einbezogen — bei einem Überstundenkonto ist
    sie die wichtigste Bezugslinie. Enthält die Reihe gar keine Ausdehnung (leer oder
    lauter Nullen), wird ein Bereich von 0 bis 1 zurückgegeben, damit die
    Zeichenroutine nicht durch null teilt.
    """
    if not werte:
        return (0.0, 1.0)

    kleinster = min(werte)
    groesster = max(werte)

    if mit_null:
        kleinster = min(kleinster, 0.0)
        groesster = max(groesster, 0.0)

    if kleinster == groesster:
        return (kleinster, kleinster + 1.0)

    return (float(kleinster), float(groesster))


def position(wert: float, min_wert: float, max_wert: float, laenge: float) -> float:
    """Rechnet einen Wert in eine Pixelposition um.

    Der Größtwert liegt bei 0 (oben), der Kleinstwert bei ``laenge`` (unten) — so
    zeichnet Qt von oben nach unten.
    """
    ausdehnung = max_wert - min_wert
    if ausdehnung == 0:
        return laenge
    anteil = (wert - min_wert) / ausdehnung
    return laenge * (1.0 - anteil)


def passe_an(werte: Sequence[float], laenge: float, *, rand: float = 0.0) -> list[float]:
    """Rechnet eine ganze Reihe von Werten in Pixelpositionen um.

    ``rand`` hält oben und unten etwas Platz frei, damit Beschriftungen nicht am
    Rand kleben.
    """
    if not werte:
        return []
    min_wert, max_wert = wertebereich(werte)
    nutzbare_laenge = max(1.0, laenge - 2 * rand)
    return [
        rand + position(wert, min_wert, max_wert, nutzbare_laenge) for wert in werte
    ]
