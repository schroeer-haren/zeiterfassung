"""Tests für das Einrichten der Anwendung als Kommando.

Die Tests dürfen **nichts** am System verändern: Kein ``uv tool install``, kein
gestarteter Prozess. Geprüft wird die Logik — die Erkennung, die Fehlerbehandlung
und dass der Aufruf an der richtigen Stelle landet.
"""

from __future__ import annotations

import subprocess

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

    def test_es_wird_wirklich_neu_gebaut(self, tmp_path, monkeypatch):
        """``--force`` allein genügt nicht.

        Gemessen: Nach einer Änderung am Quelltext lieferte
        ``uv tool install --force .`` weiterhin die alte Fassung aus dem Cache —
        das installierte Programm lief mit Code von vor Stunden. Erst ``--reinstall``
        erzwingt einen neuen Bau.
        """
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

        assert "--reinstall" in aufgerufen["befehl"], (
            "ohne --reinstall bleibt die installierte Fassung auf dem alten Stand"
        )


class TestEntfernen:
    """Das Entfernen der Installation.

    Wie beim Einrichten gilt: Diese Tests dürfen nichts am System verändern. Sie
    prüfen, dass der richtige Aufruf an der richtigen Stelle landet und dass dabei
    nichts angefasst wird, was nicht angefasst werden darf — die erfassten Daten.
    """

    @pytest.fixture
    def eingerichtet(self, tmp_path, monkeypatch):
        """Eine vorgetäuschte Installation samt passendem ``uv``-Aufruf.

        Das vorgetäuschte ``uv`` entfernt das Kommando wirklich — sonst schlüge die
        Nachprüfung am Ende an, und die Tests prüften einen Zustand, den es so nicht
        gibt.
        """
        kommando = tmp_path / "zeiterfassung"
        kommando.write_text("#!/bin/sh\n", encoding="utf-8")
        monkeypatch.setattr(installation, "kommandopfade", lambda: (kommando,))

        aufgerufen: list[list[str]] = []

        class Ergebnis:
            returncode = 0
            stdout = "Uninstalled 1 executable"
            stderr = ""

        def merke(befehl, **_kwargs):
            aufgerufen.append(list(befehl))
            if kommando.exists():
                kommando.unlink()
            return Ergebnis()

        monkeypatch.setattr(installation, "subprocess", _mit_run(merke))
        return kommando, aufgerufen

    def test_ohne_installation_gibt_es_eine_meldung(self, tmp_path, monkeypatch):
        monkeypatch.setattr(installation, "kommandopfade", lambda: (tmp_path / "weg",))
        meldung = installation.deinstalliere()
        assert meldung is not None
        assert "eingerichtet" in meldung

    def test_ohne_installation_wird_uv_nicht_gerufen(self, tmp_path, monkeypatch):
        gerufen = []
        monkeypatch.setattr(installation, "kommandopfade", lambda: (tmp_path / "weg",))
        monkeypatch.setattr(
            installation, "subprocess", _mit_run(lambda *a, **k: gerufen.append(a))
        )

        installation.deinstalliere()
        assert gerufen == [], "uv wurde ohne Anlass aufgerufen"

    def test_uv_wird_mit_dem_kommandonamen_aufgerufen(self, eingerichtet):
        _, aufgerufen = eingerichtet
        installation.deinstalliere()
        assert aufgerufen == [["uv", "tool", "uninstall", installation.KOMMANDONAME]]

    def test_erfolg_gibt_keine_meldung(self, eingerichtet):
        assert installation.deinstalliere() is None

    def test_fehlschlag_wird_weitergereicht(self, tmp_path, monkeypatch):
        kommando = tmp_path / "zeiterfassung"
        kommando.write_text("#!/bin/sh\n", encoding="utf-8")
        monkeypatch.setattr(installation, "kommandopfade", lambda: (kommando,))

        class Ergebnis:
            returncode = 1
            stdout = ""
            stderr = "Kein Werkzeug mit diesem Namen"

        monkeypatch.setattr(installation, "subprocess", _mit_run(lambda *a, **k: Ergebnis()))

        meldung = installation.deinstalliere()
        assert meldung == "Kein Werkzeug mit diesem Namen"

    def test_fehlendes_uv_wird_erkannt(self, tmp_path, monkeypatch):
        kommando = tmp_path / "zeiterfassung"
        kommando.write_text("#!/bin/sh\n", encoding="utf-8")
        monkeypatch.setattr(installation, "kommandopfade", lambda: (kommando,))

        def ohne_uv(*_args, **_kwargs):
            raise FileNotFoundError("uv")

        monkeypatch.setattr(installation, "subprocess", _mit_run(ohne_uv))

        meldung = installation.deinstalliere()
        assert meldung is not None
        assert "uv" in meldung

    def test_zeitueberschreitung_wird_gemeldet(self, tmp_path, monkeypatch):
        kommando = tmp_path / "zeiterfassung"
        kommando.write_text("#!/bin/sh\n", encoding="utf-8")
        monkeypatch.setattr(installation, "kommandopfade", lambda: (kommando,))

        def zu_langsam(*_args, **_kwargs):
            raise subprocess.TimeoutExpired("uv", 300)

        monkeypatch.setattr(installation, "subprocess", _mit_run(zu_langsam))

        meldung = installation.deinstalliere()
        assert meldung is not None
        assert "zu lange" in meldung

    def test_das_kommando_ist_danach_wirklich_weg(self, eingerichtet):
        kommando, _ = eingerichtet
        assert installation.deinstalliere() is None
        assert not kommando.exists()

    def test_uv_meldet_erfolg_aber_das_kommando_bleibt(self, tmp_path, monkeypatch):
        """Nachgesehen wird trotzdem.

        Entfernt ``uv`` nichts, obwohl es Erfolg meldet, wäre die Einstellungsseite
        danach im falschen Zustand: Der Knopf böte wieder „Installieren" an, obwohl
        das Kommando noch da ist.
        """
        kommando = tmp_path / "zeiterfassung"
        kommando.write_text("#!/bin/sh\n", encoding="utf-8")
        monkeypatch.setattr(installation, "kommandopfade", lambda: (kommando,))

        class Ergebnis:
            returncode = 0
            stdout = ""
            stderr = ""

        monkeypatch.setattr(installation, "subprocess", _mit_run(lambda *a, **k: Ergebnis()))

        meldung = installation.deinstalliere()
        assert meldung is not None
        assert "noch vorhanden" in meldung


class TestDatenBleibenErhalten:
    """Die Installation ist nur das Kommando — die Daten sind etwas anderes.

    Wer die Anwendung entfernt, will sie loswerden, nicht seine erfassten Zeiten.
    Ein Deinstallationslauf, der den Datenordner mitnimmt, wäre ein Datenverlust,
    der sich nicht rückgängig machen lässt.

    Wichtig für diese Tests: Das vorgetäuschte ``uv`` muss das Kommando **wirklich**
    entfernen. Sonst greift am Ende die Nachprüfung, die Funktion kehrt vorzeitig
    zurück, und der Test bestünde, ohne die zu prüfende Stelle je erreicht zu haben.
    """

    @pytest.fixture
    def lauf(self, tmp_path, monkeypatch):
        """Ein vollständiger Deinstallationslauf, der das Ende wirklich erreicht."""
        from zeiterfassung import pfade

        # Eigener Unterordner: „Zeiterfassung“ und „zeiterfassung“ wären auf macOS
        # dieselbe Datei, und der Test prüfte dann nichts.
        datenordner = tmp_path / "daten" / "Zeiterfassung"
        datenordner.mkdir(parents=True)
        (datenordner / "zeiterfassung.db").write_text("Inhalt", encoding="utf-8")
        (datenordner / "backups").mkdir()
        monkeypatch.setattr(pfade, "datenverzeichnis", lambda: datenordner)

        kommando = tmp_path / "zeiterfassung"
        kommando.write_text("#!/bin/sh\n", encoding="utf-8")
        monkeypatch.setattr(installation, "kommandopfade", lambda: (kommando,))

        erreicht: list[bool] = []

        class Ergebnis:
            returncode = 0
            stdout = ""
            stderr = ""

        def entferne(*_args, **_kwargs):
            kommando.unlink()
            erreicht.append(True)
            return Ergebnis()

        monkeypatch.setattr(installation, "subprocess", _mit_run(entferne))
        return datenordner, erreicht

    def test_der_lauf_kommt_am_ende_an(self, lauf):
        """Die Vorbedingung der beiden folgenden Tests."""
        _, erreicht = lauf
        assert installation.deinstalliere() is None
        assert erreicht == [True], "uv wurde nicht aufgerufen — der Test prüfte nichts"

    def test_der_datenordner_wird_nicht_angefasst(self, lauf):
        datenordner, _ = lauf
        assert installation.deinstalliere() is None

        assert (datenordner / "zeiterfassung.db").exists()
        assert (datenordner / "zeiterfassung.db").read_text(encoding="utf-8") == "Inhalt"
        assert (datenordner / "backups").is_dir()

    def test_der_quellordner_bleibt_stehen(self, lauf):
        """Entfernt wird das Kommando, nicht der Quelltext."""
        quelle = installation.quellordner()
        assert quelle is not None

        assert installation.deinstalliere() is None

        assert quelle.is_dir()
        assert (quelle / "pyproject.toml").is_file()


def _mit_run(run) -> object:
    """Ein Ersatz für das ``subprocess``-Modul mit ausgetauschtem ``run``.

    ``subprocess`` auch für ``TimeoutExpired`` zu brauchen: Ein einfaches
    ``monkeypatch.setattr(installation.subprocess, "run", ...)`` würde die echte
    Bibliothek verändern und alle anderen Tests mitnehmen.
    """
    import types

    ersatz = types.ModuleType("subprocess")
    ersatz.run = run
    ersatz.Popen = subprocess.Popen
    ersatz.TimeoutExpired = subprocess.TimeoutExpired
    ersatz.CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return ersatz


class TestVerknuepfung:
    """Der Eintrag in der Suche des Systems.

    Ein Kommando im Suchpfad findet keine Systemsuche — erst der Eintrag macht
    daraus ein Programm, das man findet. Diese Tests fassen nichts am System an.
    """

    @pytest.fixture
    def kommando(self, tmp_path, monkeypatch):
        pfad = tmp_path / "zeiterfassung"
        pfad.write_text("#!/bin/sh\n", encoding="utf-8")
        monkeypatch.setattr(installation, "kommandopfade", lambda: (pfad,))
        return pfad

    @pytest.fixture
    def scheinbackend(self, monkeypatch):
        """Ein Backend, das nur mitschreibt, was verlangt wurde."""
        from zeiterfassung.system import verknuepfung

        gerufen: list[tuple[str, object]] = []

        class Schein:
            beschreibung = "Eintrag in der Suche"

            def ist_eingerichtet(self):
                return any(name == "richte_ein" for name, _ in gerufen)

            def richte_ein(self, ausfuehrbar):
                gerufen.append(("richte_ein", ausfuehrbar))

            def entferne(self):
                gerufen.append(("entferne", None))

        monkeypatch.setattr(verknuepfung, "backend", lambda *_a, **_k: Schein())
        return gerufen

    def test_einrichten_uebergibt_das_kommando(self, kommando, scheinbackend):
        """Der Eintrag muss auf das Kommando zeigen — nicht auf den Quellordner."""
        assert installation.richte_verknuepfung_ein() is None
        assert scheinbackend == [("richte_ein", kommando)]

    def test_ohne_kommando_gibt_es_eine_meldung(self, tmp_path, monkeypatch, scheinbackend):
        monkeypatch.setattr(installation, "kommandopfade", lambda: (tmp_path / "weg",))
        meldung = installation.richte_verknuepfung_ein()
        assert meldung is not None
        assert "Kommando" in meldung
        assert scheinbackend == [], "ohne Kommando wurde trotzdem etwas angelegt"

    def test_ein_fehler_wird_gemeldet(self, kommando, monkeypatch):
        from zeiterfassung.system import verknuepfung

        class Scheitert:
            beschreibung = "kaputt"

            def ist_eingerichtet(self):
                return False

            def richte_ein(self, ausfuehrbar):
                raise RuntimeError("Keine Berechtigung")

            def entferne(self):
                pass

        monkeypatch.setattr(verknuepfung, "backend", lambda *_a, **_k: Scheitert())

        meldung = installation.richte_verknuepfung_ein()
        assert meldung is not None
        assert "Keine Berechtigung" in meldung

    def test_entfernen_wird_gerufen(self, scheinbackend):
        assert installation.entferne_verknuepfung() is None
        assert scheinbackend == [("entferne", None)]

    def test_der_zustand_wird_beim_system_erfragt(self, kommando, scheinbackend):
        """Nicht aus einer Einstellung abgeleitet, sondern nachgesehen.

        Wer das Bündel von Hand löscht, soll das in den Einstellungen sehen — eine
        gespeicherte Angabe würde dauerhaft etwas Falsches behaupten.
        """
        assert installation.ist_verknuepft() is False

        installation.richte_verknuepfung_ein()
        assert installation.ist_verknuepft() is True

    def test_die_beschreibung_kommt_vom_backend(self, scheinbackend):
        assert installation.beschreibe_verknuepfung() == "Eintrag in der Suche"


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
