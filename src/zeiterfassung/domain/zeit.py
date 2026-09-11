"""Zeitrechnung in Minuten seit Mitternacht.

Eine erfasste Arbeitszeit ist eine Aussage über die Wanduhr („von 8 bis 11"), kein
Zeitpunkt. Deshalb wird durchgehend in Minuten seit Mitternacht gerechnet und auf
absolute Zeitstempel verzichtet — das ist gegen Zeitzonen und Sommerzeit immun und
macht „08:00–11:00" immer zu genau 180 Minuten.

Ein Eintrag, dessen Endzeit **kleiner** ist als seine Startzeit, läuft über
Mitternacht und endet am Folgetag (22:00–02:00 sind vier Stunden).
"""

from __future__ import annotations

from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.konstanten import MINUTEN_PRO_STUNDE, MINUTEN_PRO_TAG

#: Ein Eintrag muss vor Mitternacht beginnen und kann spätestens um 24:00 enden.
LETZTE_STARTMINUTE = MINUTEN_PRO_TAG - 1

_TRENNZEICHEN = (":", ".", ",")


def _keine_zeitangabe(text: str) -> str:
    """Einheitliche Fehlermeldung für unlesbare Eingaben."""
    return f"„{text}“ ist keine gültige Zeitangabe."


def _roh(minuten: int) -> str:
    """Formatiert Minuten als HH:MM, auch bei negativen Werten."""
    vorzeichen = "-" if minuten < 0 else ""
    betrag = abs(minuten)
    return f"{vorzeichen}{betrag // MINUTEN_PRO_STUNDE:02d}:{betrag % MINUTEN_PRO_STUNDE:02d}"


def _validiere(start_min: int, ende_min: int) -> None:
    """Prüft, dass die beiden Grenzen einen sinnvollen Block beschreiben."""
    if not isinstance(start_min, int) or not isinstance(ende_min, int):
        raise ValidierungsFehler("Start- und Endzeit müssen als Minuten angegeben werden.")
    if not 0 <= start_min <= LETZTE_STARTMINUTE:
        raise ValidierungsFehler(
            f"Die Startzeit muss zwischen 00:00 und 23:59 liegen, war {_roh(start_min)}."
        )
    if not 0 <= ende_min <= MINUTEN_PRO_TAG:
        raise ValidierungsFehler(
            f"Die Endzeit muss zwischen 00:00 und 24:00 liegen, war {_roh(ende_min)}."
        )
    if start_min == ende_min:
        raise ValidierungsFehler(
            "Start- und Endzeit sind gleich — ein Eintrag braucht eine Dauer."
        )


def ist_gueltiger_eintrag(start_min: int, ende_min: int) -> bool:
    """Sagt, ob die beiden Zeiten einen gültigen Block ergeben, ohne zu werfen."""
    try:
        _validiere(start_min, ende_min)
    except ValidierungsFehler:
        return False
    return True


def folgetag(start_min: int, ende_min: int) -> bool:
    """Sagt, ob der Block über Mitternacht läuft und am Folgetag endet."""
    _validiere(start_min, ende_min)
    return ende_min < start_min


def dauer_minuten(start_min: int, ende_min: int) -> int:
    """Berechnet die Dauer eines Blocks in Minuten.

    Endet der Block vor seinem Start, läuft er über Mitternacht: 22:00–02:00
    ergibt 240 Minuten.
    """
    _validiere(start_min, ende_min)
    if ende_min > start_min:
        return ende_min - start_min
    return MINUTEN_PRO_TAG - start_min + ende_min


def formatiere_dauer(minuten: int) -> str:
    """Formatiert eine Dauer als ``H:MM`` (auch über 24 Stunden, auch negativ)."""
    vorzeichen = "-" if minuten < 0 else ""
    betrag = abs(minuten)
    return f"{vorzeichen}{betrag // MINUTEN_PRO_STUNDE}:{betrag % MINUTEN_PRO_STUNDE:02d}"


def formatiere_uhrzeit(minuten: int) -> str:
    """Formatiert Minuten seit Mitternacht als ``HH:MM``."""
    if minuten < 0:
        raise ValidierungsFehler("Eine Uhrzeit kann nicht negativ sein.")
    return f"{minuten // MINUTEN_PRO_STUNDE:02d}:{minuten % MINUTEN_PRO_STUNDE:02d}"


def formatiere_stunden_dezimal(minuten: int) -> float:
    """Gibt eine Dauer als Dezimalstunden zurück — für Tabellenkalkulationen."""
    return round(minuten / MINUTEN_PRO_STUNDE, 2)


def _zerlege(text: str) -> tuple[int, int]:
    """Zerlegt eine Eingabe in Stunden- und Minutenanteil.

    Versteht ``8:00``, ``8.00``, ``800``, ``8`` und ``08:15``.
    """
    roh = (text or "").strip()
    if not roh:
        raise ValidierungsFehler("Es wurde keine Zeit eingegeben.")

    for trenner in _TRENNZEICHEN:
        if trenner in roh:
            teile = roh.split(trenner)
            if len(teile) != 2:
                raise ValidierungsFehler(_keine_zeitangabe(text))
            stunden_text, minuten_text = teile
            break
    else:
        if not roh.isdigit():
            raise ValidierungsFehler(_keine_zeitangabe(text))
        if len(roh) <= 2:
            stunden_text, minuten_text = roh, "0"
        else:
            stunden_text, minuten_text = roh[:-2], roh[-2:]

    if not stunden_text.isdigit() or not minuten_text.isdigit():
        raise ValidierungsFehler(_keine_zeitangabe(text))

    stunden = int(stunden_text)
    minuten = int(minuten_text)
    if minuten > 59:
        raise ValidierungsFehler(f"„{text}“ hat mehr als 59 Minuten.")
    return stunden, minuten


def parse_uhrzeit(text: str) -> int:
    """Liest eine Uhrzeit und gibt Minuten seit Mitternacht zurück."""
    stunden, minuten = _zerlege(text)
    gesamt = stunden * MINUTEN_PRO_STUNDE + minuten
    if gesamt > MINUTEN_PRO_TAG:
        raise ValidierungsFehler(f"„{text}“ liegt hinter Mitternacht.")
    return gesamt


def parse_dauer(text: str) -> int:
    """Liest eine Dauer in Minuten.

    ``8:00`` und ``8`` bedeuten acht Stunden, ``8,5`` und ``8.5`` achteinhalb.
    Negative Dauern sind nicht zulässig.
    """
    roh = (text or "").strip()
    if not roh:
        raise ValidierungsFehler("Es wurde keine Dauer eingegeben.")
    if roh.startswith("-"):
        raise ValidierungsFehler("Eine Dauer kann nicht negativ sein.")

    if "," in roh or "." in roh:
        teile = roh.replace(",", ".").split(".")
        if len(teile) != 2:
            raise ValidierungsFehler(f"„{text}“ ist keine gültige Dauer.")
        stunden_text, bruch_text = teile
        if not stunden_text.isdigit() or not bruch_text.isdigit():
            raise ValidierungsFehler(f"„{text}“ ist keine gültige Dauer.")
        stunden = int(stunden_text)
        minuten = round(float(f"0.{bruch_text}") * MINUTEN_PRO_STUNDE)
        return stunden * MINUTEN_PRO_STUNDE + minuten

    # Anders als bei einer Uhrzeit gibt es hier keine Obergrenze von 24 Stunden:
    # eine Wochenarbeitszeit ist ohne Weiteres 40:00.
    stunden, minuten = _zerlege(roh)
    return stunden * MINUTEN_PRO_STUNDE + minuten
