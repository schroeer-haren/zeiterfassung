"""Tests für die Bootstrap-Konfiguration und die Logging-Einrichtung.

Die Logging-Tests liegen in dieser Datei, weil für die Aufgabe nur drei
Testdateien vorgesehen sind und ``config``/``logging_setup`` beide zur
Startphase der Anwendung gehören.
"""

from __future__ import annotations

import json
import logging
import logging.handlers
import re
import sys
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from zeiterfassung import config, logging_setup, pfade
from zeiterfassung.config import BootstrapConfig


# --------------------------------------------------------------------------
# config.py
# --------------------------------------------------------------------------


def test_vorgabe_hat_kein_datenverzeichnis() -> None:
    assert BootstrapConfig().datenverzeichnis is None


def test_laden_fehlende_datei_liefert_vorgabe(tmp_path: Path) -> None:
    ergebnis = config.laden(pfad=tmp_path / "fehlt.json")
    assert ergebnis == BootstrapConfig()
    assert ergebnis.datenverzeichnis is None


def test_speichern_und_laden_rundlauf(tmp_path: Path) -> None:
    ziel = tmp_path / "verschachtelt" / "tief" / "config.json"
    daten = tmp_path / "Meine Daten"
    geschrieben = config.speichern(BootstrapConfig(datenverzeichnis=daten), pfad=ziel)
    assert geschrieben == ziel
    assert ziel.is_file()
    assert config.laden(pfad=ziel) == BootstrapConfig(datenverzeichnis=daten)


def test_speichern_schreibt_lesbares_json(tmp_path: Path) -> None:
    ziel = tmp_path / "config.json"
    config.speichern(BootstrapConfig(datenverzeichnis=Path("/tmp/daten")), pfad=ziel)
    inhalt = json.loads(ziel.read_text(encoding="utf-8"))
    assert inhalt == {"datenverzeichnis": "/tmp/daten"}


def test_speichern_ohne_datenverzeichnis(tmp_path: Path) -> None:
    ziel = tmp_path / "config.json"
    config.speichern(BootstrapConfig(), pfad=ziel)
    assert json.loads(ziel.read_text(encoding="utf-8"))["datenverzeichnis"] is None
    assert config.laden(pfad=ziel).datenverzeichnis is None


@pytest.mark.parametrize(
    "inhalt",
    [
        "{das ist kein json",
        "",
        "   ",
        "[1, 2, 3]",
        "null",
        '{"datenverzeichnis": 42}',
        '{"datenverzeichnis": ""}',
        '{"datenverzeichnis": null}',
        '{"etwas_anders": "/tmp"}',
    ],
)
def test_laden_kaputte_datei_liefert_vorgabe(tmp_path: Path, inhalt: str) -> None:
    ziel = tmp_path / "config.json"
    ziel.write_text(inhalt, encoding="utf-8")
    assert config.laden(pfad=ziel) == BootstrapConfig()


def test_laden_verzeichnis_stuerzt_nicht_ab(tmp_path: Path) -> None:
    ordner = tmp_path / "config.json"
    ordner.mkdir()
    assert config.laden(pfad=ordner) == BootstrapConfig()


def test_laden_nutzt_standardpfad(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ziel = tmp_path / "config.json"
    config.speichern(BootstrapConfig(datenverzeichnis=tmp_path / "daten"), pfad=ziel)
    monkeypatch.setattr(pfade, "config_pfad", lambda: ziel)
    assert config.laden().datenverzeichnis == tmp_path / "daten"


def test_effektives_datenverzeichnis_ohne_eintrag() -> None:
    assert config.effektives_datenverzeichnis(BootstrapConfig()) == pfade.datenverzeichnis()


def test_effektives_datenverzeichnis_ohne_eintrag_mit_ersatz(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ersatz = tmp_path / "standard"
    monkeypatch.setattr(pfade, "datenverzeichnis", lambda: ersatz)
    assert config.effektives_datenverzeichnis(BootstrapConfig()) == ersatz


def test_effektives_datenverzeichnis_mit_eintrag(tmp_path: Path) -> None:
    gesetzt = tmp_path / "woanders"
    assert (
        config.effektives_datenverzeichnis(BootstrapConfig(datenverzeichnis=gesetzt))
        == gesetzt
    )


# --------------------------------------------------------------------------
# logging_setup.py
# --------------------------------------------------------------------------


@pytest.fixture
def wurzel_zuruecksetzen() -> Iterator[None]:
    """Räumt Handler und Level des Root-Loggers nach dem Test auf."""
    wurzel = logging.getLogger()
    vorher_handler = list(wurzel.handlers)
    vorher_level = wurzel.level
    yield
    for handler in list(wurzel.handlers):
        if handler not in vorher_handler:
            wurzel.removeHandler(handler)
            handler.close()
    wurzel.setLevel(vorher_level)


@pytest.fixture(autouse=True)
def hooks_zuruecksetzen(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stellt die globalen Excepthooks nach jedem Test wieder her.

    Die Hooks sind prozessweit — ohne Aufräumen würde ein Test den nächsten
    (und die Testdateien der anderen Module) beeinflussen.
    """
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)


def test_richte_logging_ein_legt_datei_an(tmp_path: Path, wurzel_zuruecksetzen: None) -> None:
    ziel = tmp_path / "protokoll" / "zeiterfassung.log"
    assert logging_setup.richte_logging_ein(pfad=ziel) == ziel
    assert ziel.is_file()


def test_richte_logging_ein_schreibt_zeile_in_die_datei(
    tmp_path: Path, wurzel_zuruecksetzen: None
) -> None:
    ziel = tmp_path / "zeiterfassung.log"
    logging_setup.richte_logging_ein(pfad=ziel)
    logging.getLogger("zeiterfassung.db").info("Datenbank geöffnet")
    _spuele()

    inhalt = ziel.read_text(encoding="utf-8")
    assert "Datenbank geöffnet" in inhalt
    assert "INFO" in inhalt
    assert "zeiterfassung.db" in inhalt
    assert re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", inhalt)


def test_richte_logging_ein_verdoppelt_keine_handler(
    tmp_path: Path, wurzel_zuruecksetzen: None
) -> None:
    ziel = tmp_path / "zeiterfassung.log"
    logging_setup.richte_logging_ein(pfad=ziel)
    anzahl = len(logging.getLogger().handlers)
    logging_setup.richte_logging_ein(pfad=ziel)
    assert len(logging.getLogger().handlers) == anzahl

    logging.getLogger("zeiterfassung").info("nur einmal")
    _spuele()
    assert ziel.read_text(encoding="utf-8").count("nur einmal") == 1


def test_richte_logging_ein_rotiert(tmp_path: Path, wurzel_zuruecksetzen: None) -> None:
    ziel = tmp_path / "zeiterfassung.log"
    logging_setup.richte_logging_ein(pfad=ziel)
    handler = _datei_handler(ziel)
    assert 900_000 <= handler.maxBytes <= 1_100_000
    assert handler.backupCount == 3


def test_richte_logging_ein_schreibt_utf8(tmp_path: Path, wurzel_zuruecksetzen: None) -> None:
    ziel = tmp_path / "zeiterfassung.log"
    logging_setup.richte_logging_ein(pfad=ziel)
    logging.getLogger("zeiterfassung").info("Büro, Straße, Größe")
    _spuele()
    assert "Büro, Straße, Größe" in ziel.read_text(encoding="utf-8")


def test_richte_logging_ein_nutzt_standardpfad(
    tmp_path: Path, wurzel_zuruecksetzen: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    ziel = tmp_path / "standard.log"
    monkeypatch.setattr(pfade, "log_pfad", lambda basis=None: ziel)
    assert logging_setup.richte_logging_ein() == ziel


def test_installiere_excepthooks_loggt_fehler(
    tmp_path: Path, wurzel_zuruecksetzen: None
) -> None:
    ziel = tmp_path / "zeiterfassung.log"
    logging_setup.richte_logging_ein(pfad=ziel)
    logging_setup.installiere_excepthooks()

    _ausloesen(ValueError("etwas ging schief"))

    inhalt = _lese(ziel)
    assert "etwas ging schief" in inhalt
    assert "ValueError" in inhalt


def test_installiere_excepthooks_leitet_weiter(
    tmp_path: Path, wurzel_zuruecksetzen: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Der vorherige Hook muss weiterhin aufgerufen werden."""
    aufrufe: list[tuple] = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: aufrufe.append(args))
    logging_setup.richte_logging_ein(pfad=tmp_path / "zeiterfassung.log")
    logging_setup.installiere_excepthooks()

    _ausloesen(RuntimeError("böse"))

    assert len(aufrufe) == 1
    assert aufrufe[0][0] is RuntimeError


def test_installiere_excepthooks_loggt_fehler_aus_threads(
    tmp_path: Path, wurzel_zuruecksetzen: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Der globale Hotkey läuft in einem eigenen Thread."""
    aufrufe: list[tuple] = []
    monkeypatch.setattr(threading, "excepthook", lambda *args: aufrufe.append(args))
    ziel = tmp_path / "zeiterfassung.log"
    logging_setup.richte_logging_ein(pfad=ziel)
    logging_setup.installiere_excepthooks()

    fehler = ValueError("Thread ist kaputt")
    threading.excepthook(
        threading.ExceptHookArgs((ValueError, fehler, None, threading.current_thread()))
    )

    inhalt = _lese(ziel)
    assert "Thread ist kaputt" in inhalt
    assert "ValueError" in inhalt
    assert len(aufrufe) == 1, "Der vorherige Thread-Hook muss weiterlaufen."


def test_excepthooks_funktionieren_ohne_stderr(
    tmp_path: Path, wurzel_zuruecksetzen: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Beim Start über pythonw gibt es unter Windows kein sys.stderr."""
    ziel = tmp_path / "zeiterfassung.log"
    logging_setup.richte_logging_ein(pfad=ziel)
    logging_setup.installiere_excepthooks()
    monkeypatch.setattr(sys, "stderr", None)

    _ausloesen(OSError("kein stderr vorhanden"))

    assert "kein stderr vorhanden" in _lese(ziel)


def test_installiere_excepthooks_ist_wiederholbar(
    tmp_path: Path, wurzel_zuruecksetzen: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Zweimaliges Aufrufen darf Fehler nicht doppelt loggen."""
    monkeypatch.setattr(sys, "excepthook", lambda *args: None)
    ziel = tmp_path / "zeiterfassung.log"
    logging_setup.richte_logging_ein(pfad=ziel)
    logging_setup.installiere_excepthooks()
    logging_setup.installiere_excepthooks()

    _ausloesen(ValueError("nur einmal loggen"))

    # Gezählt wird die Logzeile selbst — die Fehlermeldung steht zusätzlich
    # einmal am Ende der Spurkette.
    assert _lese(ziel).count("Unbehandelter Fehler") == 1


def _datei_handler(ziel: Path) -> logging.handlers.RotatingFileHandler:
    """Findet den Datei-Handler, der in *ziel* schreibt."""
    for handler in logging.getLogger().handlers:
        if getattr(handler, "baseFilename", None) == str(ziel):
            assert isinstance(handler, logging.handlers.RotatingFileHandler)
            return handler
    raise AssertionError(f"Kein Datei-Handler für {ziel}")


def _spuele() -> None:
    """Schreibt alle Puffer der Handler auf die Platte."""
    for handler in logging.getLogger().handlers:
        handler.flush()


def _lese(ziel: Path) -> str:
    """Spült die Handler und liest die Logdatei."""
    _spuele()
    return ziel.read_text(encoding="utf-8")


def _ausloesen(fehler: BaseException) -> None:
    """Wirft *fehler* und ruft damit den installierten Excepthook auf."""
    try:
        raise fehler
    except type(fehler):
        sys.excepthook(*sys.exc_info())
