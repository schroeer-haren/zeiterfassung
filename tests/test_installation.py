"""Tests für das Einrichten der Anwendung als Kommando.

Die Tests dürfen **nichts** am System verändern: Kein ``uv tool install``, kein
gestarteter Prozess. Geprüft wird die Logik — die Erkennung, die Fehlerbehandlung
und dass der Aufruf an der richtigen Stelle landet.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from zeiterfassung.services import installation


class TestErkennung:
    def test_lauf_aus_dem_quellordner_wird_erkannt(self):
        # Die Tests laufen aus dem Quellordner — also aus den Quellen.
        assert installation.laeuft_aus_quellordner() is True

    def test_quellordner_wird_gefunden(self):
        ordner = installation.quellordner()
        assert ordner is not None
        assert (ordner / "pyproject.toml").is_file()

    def test_quellordner_enthaelt_das_paket(self):
        ordner = installation.quellordner()
        assert (ordner / "src" / "zeiterfassung").is_dir()

    def test_kommandopfade_liegen_im_benutzerverzeichnis(self):
        for pfad in installation.kommandopfade():
            assert pfad.is_absolute()
            assert ".local" in pfad.parts
            assert pfad.name.startswith(installation.KOMMANDONAME)

    def test_erkennung_ohne_kommando(self, tmp_path, monkeypatch):
        # Ein leerer Ordner steht für „nicht eingerichtet“.
        monkeypatch.setattr(installation, "kommandopfade", lambda: (tmp_path / "gibtsnicht",))
        assert installation.ist_eingerichtet() is False
        assert installation.finde_kommando() is None

    def test_erkennung_mit_kommando(self, tmp_path, monkeypatch):
        kommando = tmp_path / "zeiterfassung"
        kommando.write_text("#!/bin/sh\n", encoding="utf-8")
        monkeypatch.setattr(installation, "kommandopfade", lambda: (kommando,))
        assert installation.ist_eingerichtet() is True
        assert installation.finde_kommando() == kommando

    def test_ordner_zaehlt_nicht_als_kommando(self, tmp_path, monkeypatch):
        """Ein Verzeichnis gleichen Namens ist kein Kommando."""
        ordner = tmp_path / "zeiterfassung"
        ordner.mkdir()
        monkeypatch.setattr(installation, "kommandopfade", lambda: (ordner,))
        assert installation.ist_eingerichtet() is False


class TestEinrichten:
    def test_ohne_quellordner_gibt_es_eine_verstaendliche_meldung(self, monkeypatch):
        monkeypatch.setattr(installation, "quellordner", lambda: None)
        meldung = installation.installiere()
        assert meldung is not None
        assert "uv tool install" in meldung

    def test_fehlendes_uv_wird_erkannt(self, tmp_path, monkeypatch):
        def ohne_uv(*_args, **_kwargs):
            raise FileNotFoundError("uv")

        monkeypatch.setattr(installation, "quellordner", lambda: tmp_path)
        monkeypatch.setattr(subprocess, "run", ohne_uv)

        meldung = installation.installiere()
        assert meldung is not None
        assert "uv" in meldung

    def test_fehlschlag_wird_weitergereicht(self, tmp_path, monkeypatch):
        class Ergebnis:
            returncode = 1
            stdout = ""
            stderr = "Irgendetwas ging schief"

        monkeypatch.setattr(installation, "quellordner", lambda: tmp_path)
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: Ergebnis())

        meldung = installation.installiere()
        assert meldung == "Irgendetwas ging schief"

    def test_erfolg_gibt_keine_meldung(self, tmp_path, monkeypatch):
        class Ergebnis:
            returncode = 0
            stdout = "Installed 2 executables"
            stderr = ""

        kommando = tmp_path / "zeiterfassung"
        kommando.write_text("#!/bin/sh\n", encoding="utf-8")

        monkeypatch.setattr(installation, "quellordner", lambda: tmp_path)
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: Ergebnis())
        monkeypatch.setattr(installation, "kommandopfade", lambda: (kommando,))

        assert installation.installiere() is None

    def test_lauf_lief_aber_kommando_fehlt(self, tmp_path, monkeypatch):
        class Ergebnis:
            returncode = 0
            stdout = ""
            stderr = ""

        monkeypatch.setattr(installation, "quellordner", lambda: tmp_path)
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: Ergebnis())
        monkeypatch.setattr(installation, "kommandopfade", lambda: (tmp_path / "weg",))

        meldung = installation.installiere()
        assert meldung is not None
        assert "nicht gefunden" in meldung

    def test_uv_wird_mit_dem_quellordner_aufgerufen(self, tmp_path, monkeypatch):
        aufgerufen = {}

        class Ergebnis:
            returncode = 0
            stdout = ""
            stderr = ""

        def merke(befehl, **_kwargs):
            aufgerufen["befehl"] = befehl
            return Ergebnis()

        monkeypatch.setattr(installation, "quellordner", lambda: tmp_path)
        monkeypatch.setattr(subprocess, "run", merke)
        monkeypatch.setattr(installation, "kommandopfade", lambda: (tmp_path / "weg",))

        installation.installiere()

        assert aufgerufen["befehl"][:3] == ["uv", "tool", "install"]
        assert str(tmp_path) in aufgerufen["befehl"]


class TestStarten:
    def test_ohne_kommando_gibt_es_eine_meldung(self, tmp_path, monkeypatch):
        monkeypatch.setattr(installation, "kommandopfade", lambda: (tmp_path / "weg",))
        meldung = installation.starte_eingerichtete()
        assert meldung is not None
        assert "kein eingerichtetes Kommando" in meldung

    def test_kommando_wird_gestartet(self, tmp_path, monkeypatch):
        kommando = tmp_path / "zeiterfassung"
        kommando.write_text("#!/bin/sh\n", encoding="utf-8")
        gestartet = {}

        def merke(befehl, **kwargs):
            gestartet["befehl"] = befehl
            gestartet["kwargs"] = kwargs

        monkeypatch.setattr(installation, "kommandopfade", lambda: (kommando,))
        monkeypatch.setattr(subprocess, "Popen", merke)

        assert installation.starte_eingerichtete() is None
        assert gestartet["befehl"] == [str(kommando)]
        # Vom aufrufenden Prozess gelöst, sonst würde die neue Fassung mit ihm enden.
        assert gestartet["kwargs"]["start_new_session"] is True

    def test_fehler_beim_start_wird_gemeldet(self, tmp_path, monkeypatch):
        kommando = tmp_path / "zeiterfassung"
        kommando.write_text("#!/bin/sh\n", encoding="utf-8")

        def scheitert(*_args, **_kwargs):
            raise OSError("Keine Berechtigung")

        monkeypatch.setattr(installation, "kommandopfade", lambda: (kommando,))
        monkeypatch.setattr(subprocess, "Popen", scheitert)

        meldung = installation.starte_eingerichtete()
        assert meldung is not None
        assert "nicht starten" in meldung
