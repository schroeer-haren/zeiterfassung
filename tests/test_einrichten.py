"""Tests für das Bauen und Einrichten der Anwendung.

Der Befehl ist der Weg für Nutzer — er baut das Programm und legt es an seinen
Platz. Ein echter Bau dauert Minuten und gehört nicht in eine Testsuite; geprüft
wird deshalb alles **um** den Bau herum, mit Attrappen für PyInstaller und
umgeleiteten Pfaden.

Der wichtigste Test dieser Datei ist
``test_beim_entfernen_bleiben_die_daten``. Er hält das Versprechen fest, das der
Befehl gibt: Wer die Anwendung entfernt, will sie loswerden — nicht seine
Arbeitszeit über Monate.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from zeiterfassung.konstanten import APP_NAME as APP_NAME_TEST
from zeiterfassung.werkzeuge import einrichten


class TestProjektordner:
    def test_der_ordner_wird_gefunden(self):
        """Vom Ort des Moduls aufwärts — unabhängig vom Arbeitsverzeichnis."""
        ordner = einrichten.finde_projektordner()
        assert ordner is not None
        assert (ordner / "pyproject.toml").is_file()
        assert (ordner / "verpackung" / "zeiterfassung.spec").is_file()

    def test_ein_ordner_ohne_rezept_zaehlt_nicht(self, tmp_path):
        """``pyproject.toml`` allein genügt nicht — ohne Rezept gibt es nichts zu bauen."""
        (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
        assert einrichten.finde_projektordner(tmp_path / "irgendwo") is None


class TestBauen:
    @pytest.fixture
    def projekt(self, tmp_path):
        """Ein Projektbaum mit Rezept."""
        (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
        (tmp_path / "verpackung").mkdir()
        (tmp_path / "verpackung" / "zeiterfassung.spec").write_text("", encoding="utf-8")
        return tmp_path

    def test_pyinstaller_wird_mit_dem_rezept_aufgerufen(self, projekt, monkeypatch):
        gerufen = {}

        class Ergebnis:
            returncode = 0
            stdout = ""
            stderr = ""

        def merke(befehl, **_kwargs):
            gerufen["befehl"] = befehl
            # PyInstaller legt das Ergebnis ab — das wird hier nachgestellt.
            ziel = Path(befehl[befehl.index("--distpath") + 1]) / "Zeiterfassung.app"
            ziel.mkdir(parents=True, exist_ok=True)
            return Ergebnis()

        monkeypatch.setattr(einrichten.subprocess, "run", merke)

        einrichten.baue(projekt)

        assert "PyInstaller" in gerufen["befehl"]
        assert str(projekt / "verpackung" / "zeiterfassung.spec") in gerufen["befehl"]

    def test_ein_fehlschlag_wird_mit_der_ausgabe_gemeldet(self, projekt, monkeypatch):
        class Ergebnis:
            returncode = 1
            stdout = ""
            stderr = "Kein Platz auf dem Datenträger"

        monkeypatch.setattr(einrichten.subprocess, "run", lambda *a, **k: Ergebnis())

        with pytest.raises(RuntimeError) as fehler:
            einrichten.baue(projekt)
        assert "Kein Platz" in str(fehler.value)

    def test_fehlendes_pyinstaller_wird_erklaert(self, projekt, monkeypatch):
        def ohne(*_a, **_k):
            raise FileNotFoundError("pyinstaller")

        monkeypatch.setattr(einrichten.subprocess, "run", ohne)

        with pytest.raises(RuntimeError) as fehler:
            einrichten.baue(projekt)
        assert "dev" in str(fehler.value)


class TestAblegen:
    def test_das_programm_wird_kopiert(self, tmp_path):
        gebaut = tmp_path / "dist" / "Zeiterfassung"
        gebaut.mkdir(parents=True)
        (gebaut / "Zeiterfassung").write_text("programm", encoding="utf-8")

        ziel = einrichten.lege_ab(gebaut, tmp_path / "Applications" / "Zeiterfassung")

        assert (ziel / "Zeiterfassung").is_file()
        assert (ziel / "Zeiterfassung").read_text(encoding="utf-8") == "programm"

    def test_eine_alte_fassung_wird_ersetzt(self, tmp_path):
        """Lägen zwei Fassungen da, könnte das System auf die alte stoßen."""
        ziel = tmp_path / "Applications" / "Zeiterfassung"
        (ziel / "alt").mkdir(parents=True)
        (ziel / "alt" / "rest").write_text("von gestern", encoding="utf-8")

        gebaut = tmp_path / "dist" / "Zeiterfassung"
        gebaut.mkdir(parents=True)
        (gebaut / "neu").write_text("heute", encoding="utf-8")

        einrichten.lege_ab(gebaut, ziel)

        assert not (ziel / "alt").exists(), "die alte Fassung liegt noch daneben"
        assert (ziel / "neu").is_file()

    def test_der_zielordner_entsteht(self, tmp_path):
        gebaut = tmp_path / "dist" / "Zeiterfassung"
        gebaut.mkdir(parents=True)
        (gebaut / "x").write_text("x", encoding="utf-8")

        ziel = einrichten.lege_ab(gebaut, tmp_path / "tief" / "verschachtelt" / "Ziel")
        assert ziel.is_dir()


class TestPruefen:
    def test_der_selbsttest_wird_aufgerufen(self, tmp_path, monkeypatch):
        programm = tmp_path / "Zeiterfassung"
        programm.write_text("#!/bin/sh\n", encoding="utf-8")
        gerufen = {}

        class Ergebnis:
            returncode = 0
            stdout = "Alles beisammen.\n"
            stderr = ""

        def merke(befehl, **_kwargs):
            gerufen["befehl"] = befehl
            return Ergebnis()

        monkeypatch.setattr(einrichten.subprocess, "run", merke)

        einrichten.pruefe(programm)

        assert gerufen["befehl"] == [str(programm), "--selbsttest"]

    def test_gemeldete_fehler_werden_weitergereicht(self, tmp_path, monkeypatch):
        programm = tmp_path / "Zeiterfassung"
        programm.write_text("#!/bin/sh\n", encoding="utf-8")

        class Ergebnis:
            returncode = 1
            stdout = "  FEHLT    Feiertage\n"
            stderr = ""

        monkeypatch.setattr(einrichten.subprocess, "run", lambda *a, **k: Ergebnis())

        with pytest.raises(RuntimeError) as fehler:
            einrichten.pruefe(programm)
        assert "FEHLT" in str(fehler.value)


class TestSignieren:
    """Das Bündel bekommt eine Signatur mit stabiler Anforderung.

    PyInstaller signiert von sich aus ad-hoc. Damit hängt die Anforderung von
    macOS am **Hash** des Bündels — und der ändert sich bei jedem Neubau. macOS
    hält die Anwendung dann für eine andere, und jede Entscheidung, die es je für
    sie getroffen hat, zeigt auf eine Fassung, die es nicht mehr gibt.

    Der Anlaß war der globale Hotkey: Er verlangte die Freigabe für die
    Bedienungshilfen, die Systemeinstellungen zeigten die Anwendung nach einem
    Neubau weiterhin als freigegeben an, und ausgelöst hat er trotzdem nicht.
    Seit ``system/hotkey_carbon.py`` braucht er die Freigabe nicht mehr; die
    stabile Kennung bleibt trotzdem richtig.
    """

    @pytest.fixture
    def buendel(self, tmp_path):
        """Ein Bündel mit einem Programm darin."""
        programm = tmp_path / "Zeiterfassung.app" / "Contents" / "MacOS" / "Zeiterfassung"
        programm.parent.mkdir(parents=True)
        programm.write_text("#!/bin/sh\n", encoding="utf-8")
        return tmp_path / "Zeiterfassung.app"

    @pytest.fixture
    def codesign(self, monkeypatch):
        """Fängt die Signaturaufrufe ab."""
        gerufen: list[list[str]] = []

        class Ergebnis:
            returncode = 0
            stdout = ""
            stderr = ""

        def merke(befehl, **_kwargs):
            gerufen.append(list(befehl))
            return Ergebnis()

        monkeypatch.setattr(einrichten.subprocess, "run", merke)
        monkeypatch.setattr(einrichten.shutil, "which", lambda _n: "/usr/bin/codesign")
        return gerufen

    def test_das_buendel_wird_signiert(self, buendel, codesign):
        einrichten.signiere(buendel, plattform="darwin")

        assert codesign, "es wurde nichts signiert"
        assert any(str(buendel) in befehl for befehl in codesign)

    def test_die_anforderung_haengt_an_der_kennung(self, buendel, codesign):
        """Nicht am Hash — sonst ist die Freigabe nach jedem Bau weg."""
        einrichten.signiere(buendel, plattform="darwin")

        letzter = codesign[-1]
        assert "--requirements" in letzter
        anforderung = letzter[letzter.index("--requirements") + 1]
        assert "designated" in anforderung
        assert "identifier" in anforderung
        assert "de.zeiterfassung.app" in anforderung

    def test_das_buendel_wird_zuletzt_signiert(self, buendel, codesign):
        """Von innen nach außen: Erst was drinliegt, dann die Hülle.

        Umgekehrt würde die äußere Signatur durch die innere ungültig.
        """
        einrichten.signiere(buendel, plattform="darwin")

        assert codesign[-1][-1] == str(buendel), (
            "zuletzt wurde nicht das Bündel selbst signiert"
        )

    def test_auf_anderen_systemen_passiert_nichts(self, buendel, codesign):
        assert einrichten.signiere(buendel, plattform="win32") is False
        assert einrichten.signiere(buendel, plattform="linux") is False
        assert codesign == []

    def test_ohne_codesign_passiert_nichts(self, buendel, monkeypatch):
        """Fehlt das Werkzeug, ist das kein Grund, den Bau scheitern zu lassen."""
        monkeypatch.setattr(einrichten.shutil, "which", lambda _n: None)

        assert einrichten.signiere(buendel, plattform="darwin") is False

    def test_ein_fehlschlag_wird_gemeldet(self, buendel, monkeypatch):
        class Ergebnis:
            returncode = 1
            stdout = ""
            stderr = "kein Zertifikat"

        monkeypatch.setattr(einrichten.subprocess, "run", lambda *a, **k: Ergebnis())
        monkeypatch.setattr(einrichten.shutil, "which", lambda _n: "/usr/bin/codesign")

        assert einrichten.signiere(buendel, plattform="darwin") is False


class TestEntfernen:
    """Das Entfernen — und was dabei ausdrücklich **nicht** passiert."""

    @pytest.fixture
    def umgebung(self, tmp_path, monkeypatch):
        """Ein eingerichtetes Programm, ein Autostart und erfasste Daten.

        Alles in einem Wegwerfordner: Der Test darf nichts am echten System tun.
        """
        from zeiterfassung import pfade
        from zeiterfassung.system import autostart as autostart_mod
        from zeiterfassung.system import verknuepfung as verknuepfung_mod

        daten = tmp_path / "Daten" / "Zeiterfassung"
        daten.mkdir(parents=True)
        (daten / "zeiterfassung.db").write_text("meine Zeiten", encoding="utf-8")
        (daten / "backups").mkdir()
        (daten / "backups" / "sicherung.db").write_text("Stand", encoding="utf-8")
        monkeypatch.setattr(pfade, "datenverzeichnis", lambda: daten)

        programm = tmp_path / "Applications" / "Zeiterfassung"
        programm.mkdir(parents=True)
        (programm / "Zeiterfassung").write_text("programm", encoding="utf-8")
        monkeypatch.setattr(
            einrichten.verknuepfung_inhalt, "programmpfad", lambda *a, **k: programm
        )

        gerufen: list[str] = []

        class ScheinAutostart:
            @property
            def beschreibung(self):
                return "Schein"

            def ist_aktiv(self):
                return True

            def deaktiviere(self):
                gerufen.append("autostart")

        class ScheinVerknuepfung:
            def entferne(self):
                gerufen.append("verknuepfung")

        monkeypatch.setattr(autostart_mod, "backend", lambda *a, **k: ScheinAutostart())
        monkeypatch.setattr(
            verknuepfung_mod, "backend", lambda *a, **k: ScheinVerknuepfung()
        )

        return daten, programm, gerufen

    def test_beim_entfernen_bleiben_die_daten(self, umgebung):
        """Das Versprechen des Befehls, nachgeprüft.

        Wer die Anwendung entfernt, will sie loswerden — nicht seine Arbeitszeit
        über Monate. Bricht dieses Versprechen, ist der Schaden nicht
        wiedergutzumachen.
        """
        daten, programm, _ = umgebung

        assert einrichten.entferne() == 0

        assert (daten / "zeiterfassung.db").is_file(), "die Datenbank wurde gelöscht"
        assert (daten / "zeiterfassung.db").read_text(encoding="utf-8") == "meine Zeiten"
        assert (daten / "backups" / "sicherung.db").is_file(), (
            "die Sicherungen wurden gelöscht — sie sind die letzte Rückversicherung"
        )

    def test_das_programm_wird_entfernt(self, umgebung):
        _, programm, _ = umgebung
        einrichten.entferne()
        assert not programm.exists()

    def test_autostart_und_sucheintrag_werden_entfernt(self, umgebung):
        _, _, gerufen = umgebung
        einrichten.entferne()
        assert gerufen == ["autostart", "verknuepfung"], (
            "erst den Autostart, dann den Sucheintrag — umgekehrt zeigt der "
            "Eintrag auf nichts mehr"
        )

    def test_ein_abbruch_tut_nichts(self, umgebung):
        daten, programm, gerufen = umgebung
        assert einrichten.entferne(frage=lambda: False) == 1
        assert programm.exists()
        assert gerufen == []

    def test_ein_fehlendes_programm_ist_kein_fehler(self, umgebung, monkeypatch):
        """Zweimal aufräumen zu wollen, darf nicht scheitern."""
        _, programm, _ = umgebung
        einrichten.entferne()
        assert einrichten.entferne() == 0
        assert not programm.exists()

    def test_der_ort_der_daten_wird_genannt(self, umgebung, capsys):
        """Wer sie wirklich loswerden will, muss erfahren, wo sie liegen."""
        daten, _, _ = umgebung
        einrichten.entferne()
        ausgabe = capsys.readouterr().out
        assert str(daten) in ausgabe

    @pytest.mark.parametrize("lage", ["gleich", "darueber"])
    def test_ein_programmordner_mit_den_daten_bleibt_stehen(
        self, umgebung, monkeypatch, lage
    ):
        """Die zweite Sicherung neben den getrennten Pfaden.

        Unter Linux fielen Programm- und Datenordner früher zusammen. Sollte das je
        wieder passieren — durch einen umgestellten Datenordner oder eine geänderte
        Vorgabe —, wird lieber gar nichts gelöscht als die Arbeitszeit von Monaten.
        """
        daten, _, _ = umgebung
        ziel = daten if lage == "gleich" else daten.parent
        monkeypatch.setattr(
            einrichten.verknuepfung_inhalt, "programmpfad", lambda *a, **k: ziel
        )

        assert einrichten.entferne() == 1

        assert (daten / "zeiterfassung.db").read_text(encoding="utf-8") == "meine Zeiten"
        assert (daten / "backups" / "sicherung.db").is_file()


class TestDatenSchutzBeimAblegen:
    """``lege_ab`` löscht die alte Fassung — aber nie einen Ordner mit den Daten."""

    @pytest.fixture
    def daten(self, tmp_path, monkeypatch):
        from zeiterfassung import pfade

        ordner = tmp_path / "share" / "Zeiterfassung"
        ordner.mkdir(parents=True)
        (ordner / "zeiterfassung.db").write_text("meine Zeiten", encoding="utf-8")
        monkeypatch.setattr(pfade, "datenverzeichnis", lambda: ordner)
        return ordner

    @pytest.fixture
    def gebaut(self, tmp_path):
        ordner = tmp_path / "dist" / "Zeiterfassung"
        ordner.mkdir(parents=True)
        (ordner / "Zeiterfassung").write_text("neu", encoding="utf-8")
        return ordner

    @pytest.mark.parametrize("lage", ["gleich", "darueber"])
    def test_ein_ziel_mit_den_daten_wird_abgelehnt(self, daten, gebaut, lage):
        ziel = daten if lage == "gleich" else daten.parent

        with pytest.raises(RuntimeError, match="Datenordner"):
            einrichten.lege_ab(gebaut, ziel)

        assert (daten / "zeiterfassung.db").read_text(encoding="utf-8") == "meine Zeiten"

    def test_ein_getrenntes_ziel_geht_weiter(self, daten, gebaut, tmp_path):
        ziel = einrichten.lege_ab(gebaut, tmp_path / "opt" / "Zeiterfassung")
        assert (ziel / "Zeiterfassung").read_text(encoding="utf-8") == "neu"


class TestLaufendeAnwendung:
    """Bauen, während die Anwendung läuft, macht sie kaputt.

    **Der Fall ist eingetreten.** Ein Neubau um 01:29 bei laufender Anwendung:
    Danach scheiterten in der laufenden Instanz die nachgeladenen Importe mit
    ``zlib.error: incorrect error while decompressing data`` — PyInstaller liest
    seine Module bei Bedarf aus der Datei nach, und die war plötzlich eine
    andere. Die Meldung läßt niemanden auf die Ursache schließen, und der Fehler
    trifft die laufende Anwendung, nicht die neue.

    Deshalb weigert sich der Befehl, solange die Anwendung läuft. Erkannt wird
    sie an ihrer eigenen Sperrdatei: Sie legt beim Start eine an und entfernt sie
    beim Beenden.
    """

    @pytest.fixture
    def sperrdatei(self, tmp_path, monkeypatch):
        import tempfile
        from pathlib import Path

        monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
        return Path(tmp_path) / f"{einrichten.APP_NAME}.lock"

    def test_ohne_sperrdatei_laeuft_nichts(self, sperrdatei):
        assert einrichten.laufende_anwendung() is None

    def test_ein_lebender_prozess_wird_erkannt(self, sperrdatei):
        import os

        # Der eigene Prozess läuft gewiß — und die Sperrdatei nennt ihn.
        sperrdatei.write_text(f"{os.getpid()}\n{APP_NAME_TEST}\nrechner\n", encoding="utf-8")

        assert einrichten.laufende_anwendung() == os.getpid()

    def test_ein_toter_prozess_zaehlt_nicht(self, sperrdatei):
        """Eine liegengebliebene Sperrdatei darf das Bauen nicht blockieren."""
        sperrdatei.write_text("999999999\nZeiterfassung\nrechner\n", encoding="utf-8")

        assert einrichten.laufende_anwendung() is None

    def test_eine_unlesbare_datei_stoert_nicht(self, sperrdatei):
        sperrdatei.write_text("keine Zahl weit und breit", encoding="utf-8")

        assert einrichten.laufende_anwendung() is None

    def test_der_befehl_weigert_sich_bei_laufender_anwendung(self, monkeypatch, capsys):
        monkeypatch.setattr(einrichten, "laufende_anwendung", lambda: 4711)
        monkeypatch.setattr(
            einrichten, "finde_projektordner", lambda *a, **k: Path("/gibt/es/nicht")
        )

        assert einrichten.richte_ein() == 1

        ausgabe = capsys.readouterr().err
        assert "4711" in ausgabe
        assert "beenden" in ausgabe.lower()
