"""Tests für das Symbol, mit dem macOS und Windows die Anwendung führen.

``QApplication.setWindowIcon`` gilt den Fenstern. Die Ablage von macOS und die
Taskleiste von Windows zeigen dagegen das Symbol des *Prozesses*; es wird in
:mod:`zeiterfassung.app` eigens gesetzt. Geprüft wird das ohne echtes AppKit und
ohne echtes Windows — die Attrappen schreiben nur mit, was aufgerufen wurde.

Wichtig ist vor allem, dass **nichts davon den Start gefährdet**: Fehlt eine
Bilddatei, fehlt pyobjc oder gibt es kein ``windll``, muss die Anwendung
trotzdem hochkommen.
"""

from __future__ import annotations

import ctypes
import os
import sys
import types
from pathlib import Path

import pytest

# Ohne Bildschirm — es geht um die Aufrufe, nicht um die Darstellung.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Diese Datei führt ``app.main()`` wirklich aus. Das hinterlässt ein offenes
# Fenster samt Zeitgeber, der 400 ms später die Einrichtung öffnen will — siehe
# ``conftest.setze_einrichtungsmarke``. Ohne die Entschärfung stürzt das den
# nächsten Test in einen Hänger, der mit dieser Datei nichts zu tun hat.
pytestmark = pytest.mark.usefixtures("einrichtung_abgeschlossen")


# -- Attrappen ---------------------------------------------------------------


class _FakeBild:
    """Steht für ein ``NSImage``."""

    def __init__(self, pfad: str) -> None:
        self.pfad = str(pfad)

    def isValid(self) -> bool:
        """Wie das Original: eine fehlende Datei ergibt ein ungültiges Bild.

        Das ist der Grund, warum der Quelltext prüft statt auf eine Ausnahme zu
        warten — hier wird genau dieses Verhalten nachgebildet.
        """
        return Path(self.pfad).is_file()


class _FakeNSImage:
    @classmethod
    def alloc(cls) -> _FakeNSImage:
        return cls()

    def initByReferencingFile_(self, pfad: str) -> _FakeBild:
        return _FakeBild(pfad)


class _FakeNSApplication:
    """Steht für ``NSApplication`` und merkt sich, was gesetzt wurde."""

    def __init__(self) -> None:
        self.gesetzt: list[_FakeBild] = []
        self.richtlinien: list[int] = []

    def sharedApplication(self) -> _FakeNSApplication:
        return self

    def setApplicationIconImage_(self, bild: _FakeBild) -> None:
        self.gesetzt.append(bild)

    def setActivationPolicy_(self, richtlinie: int) -> bool:
        self.richtlinien.append(richtlinie)
        return True


class _FakeFunktion:
    """Steht für einen ctypes-Funktionszeiger.

    Der echte Zeiger ist aufrufbar **und** nimmt ``argtypes``/``restype`` an;
    eine gewöhnliche Methode könnte das nicht.
    """

    def __init__(self, sammlung: list[tuple]) -> None:
        self._sammlung = sammlung
        self.argtypes = None
        self.restype = None

    def __call__(self, *argumente):
        self._sammlung.append(argumente)
        return 0


@pytest.fixture
def appkit(monkeypatch) -> _FakeNSApplication:
    """Ersetzt das Modul ``AppKit`` durch eine Attrappe."""
    anwendung = _FakeNSApplication()
    monkeypatch.setitem(
        sys.modules,
        "AppKit",
        types.SimpleNamespace(
            NSApplication=anwendung,
            NSImage=_FakeNSImage,
            # Die beiden Rollen, die macOS für ein Programm kennt: mit Symbol in
            # der Ablage und ohne.
            NSApplicationActivationPolicyRegular=0,
            NSApplicationActivationPolicyAccessory=1,
        ),
    )
    return anwendung


@pytest.fixture
def windll(monkeypatch) -> list[tuple]:
    """Ersetzt ``ctypes.windll`` — auch dort, wo es das gar nicht gibt."""
    gerufen: list[tuple] = []
    shell32 = types.SimpleNamespace(
        SetCurrentProcessExplicitAppUserModelID=_FakeFunktion(gerufen)
    )
    monkeypatch.setattr(
        ctypes, "windll", types.SimpleNamespace(shell32=shell32), raising=False
    )
    return gerufen


@pytest.fixture
def ressourcen(tmp_path, monkeypatch) -> Path:
    """Lenkt den Ressourcenordner des Pakets auf ein leeres Verzeichnis."""
    from zeiterfassung.ui import symbole

    monkeypatch.setattr(symbole, "RESSOURCEN", tmp_path)
    return tmp_path


@pytest.fixture
def mit_bildschirm(monkeypatch):
    """Tut so, als liefe die Anwendung in einer Sitzung mit Fensterserver.

    Ersetzt werden **beide** Bindungen: die im Modul ``system.fenster`` und die in
    ``app``. Dort steht sie durch ``from … import`` als eigener Name, und ein
    Pfad-String erreichte sie nicht. Genau daran scheiterten zwei Tests, sobald die
    ganze Sammlung lief — allein liefen sie durch.
    """
    from zeiterfassung import app as app_mod
    from zeiterfassung.system import fenster as fenster_mod

    monkeypatch.setattr(fenster_mod, "mit_fensterserver", lambda: True)
    monkeypatch.setattr(app_mod, "mit_fensterserver", lambda: True, raising=False)


# -- macOS -------------------------------------------------------------------


class TestDockSymbol:
    """Das Symbol in der Ablage von macOS."""

    @pytest.fixture(autouse=True)
    def _bildschirm(self, mit_bildschirm):
        """Für diese Tests gibt es einen Fensterserver."""

    def test_setzt_die_icns_datei(self, appkit, ressourcen):
        from zeiterfassung import app as app_mod

        (ressourcen / "icon.icns").write_bytes(b"icns")

        assert app_mod.setze_dock_symbol() is True
        assert [Path(bild.pfad).name for bild in appkit.gesetzt] == ["icon.icns"]

    def test_nimmt_das_grosse_png_wenn_die_icns_fehlt(self, appkit, ressourcen):
        from zeiterfassung import app as app_mod

        (ressourcen / "icon_512.png").write_bytes(b"png")

        assert app_mod.setze_dock_symbol() is True
        assert [Path(bild.pfad).name for bild in appkit.gesetzt] == ["icon_512.png"]

    def test_ohne_bilddateien_bleibt_es_bei_qt(self, appkit, ressourcen):
        """Fehlende Symboldateien sind kein Grund, den Start abzubrechen."""
        from zeiterfassung import app as app_mod

        assert app_mod.setze_dock_symbol() is False
        assert appkit.gesetzt == []

    def test_ohne_appkit_bleibt_es_bei_qt(self, ressourcen, monkeypatch):
        """Ohne pyobjc — etwa in einer Umgebung ohne dessen Abhängigkeiten."""
        from zeiterfassung import app as app_mod

        (ressourcen / "icon.icns").write_bytes(b"icns")
        # Ein None-Eintrag lässt den Import scheitern, wie ein fehlendes Modul.
        monkeypatch.setitem(sys.modules, "AppKit", None)

        assert app_mod.setze_dock_symbol() is False

    def test_ohne_fensterserver_wird_appkit_nicht_angerufen(
        self, appkit, ressourcen, monkeypatch
    ):
        """Ohne Bildschirm gibt es keine Ablage — und keinen AppKit-Aufruf."""
        from zeiterfassung import app as app_mod

        (ressourcen / "icon.icns").write_bytes(b"icns")
        # Im Namensraum von ``app`` ersetzen: Dort wurde die Funktion mit
        # ``from … import`` gebunden, ein Pfad-String erreichte sie nicht.
        monkeypatch.setattr(app_mod, "mit_fensterserver", lambda: False)

        assert app_mod.setze_dock_symbol() is False
        assert appkit.gesetzt == []


# -- Windows -----------------------------------------------------------------


class TestTaskleistenKennung:
    """Die Kennung, unter der Windows die Anwendung in der Taskleiste führt."""

    def test_kennung_wird_gesetzt(self, windll):
        from zeiterfassung import app as app_mod

        assert app_mod.setze_app_user_model_id() is True
        assert windll == [(app_mod.APP_USER_MODEL_ID,)]

    def test_kennung_ist_fuer_windows_zulaessig(self):
        """Microsoft verlangt: höchstens 128 Zeichen, keine Leerzeichen."""
        from zeiterfassung import app as app_mod

        kennung = app_mod.APP_USER_MODEL_ID
        assert " " not in kennung
        assert len(kennung) <= 128
        assert "." in kennung

    def test_ohne_windll_kein_fehler(self, monkeypatch):
        """Auf macOS und Linux gibt es kein ``windll`` — trotzdem kein Absturz."""
        from zeiterfassung import app as app_mod

        monkeypatch.delattr(ctypes, "windll", raising=False)

        assert app_mod.setze_app_user_model_id() is False


# -- Weiche ------------------------------------------------------------------


class TestPlattformweiche:
    """Welche Umsetzung gewählt wird."""

    @pytest.fixture(autouse=True)
    def _aufzeichnung(self, monkeypatch):
        from zeiterfassung import app as app_mod

        self.gerufen: list[str] = []
        monkeypatch.setattr(
            app_mod, "setze_dock_symbol", lambda: self.gerufen.append("macos")
        )
        monkeypatch.setattr(
            app_mod, "setze_app_user_model_id", lambda: self.gerufen.append("windows")
        )

    def test_macos_setzt_das_symbol_der_ablage(self):
        from zeiterfassung import app as app_mod

        app_mod.setze_plattform_symbol("darwin")
        assert self.gerufen == ["macos"]

    def test_windows_setzt_die_kennung_der_taskleiste(self):
        from zeiterfassung import app as app_mod

        app_mod.setze_plattform_symbol("win32")
        assert self.gerufen == ["windows"]

    def test_linux_tut_nichts(self):
        """Linux zieht sein Symbol aus der .desktop-Datei, nicht aus dem Prozess."""
        from zeiterfassung import app as app_mod

        app_mod.setze_plattform_symbol("linux")
        assert self.gerufen == []

    def test_ohne_angabe_gilt_die_plattform_des_rechners(self, monkeypatch):
        from zeiterfassung import app as app_mod

        monkeypatch.setattr(app_mod.sys, "platform", "win32")
        app_mod.setze_plattform_symbol()
        assert self.gerufen == ["windows"]


# -- Start -------------------------------------------------------------------


class TestDockSichtbarkeit:
    """Das Symbol in der Ablage erscheint nur bei offenem Fenster.

    Eine Zeiterfassung läuft den ganzen Tag im Hintergrund. Dauerhaft in der Ablage
    und im Fensterwechsel zu stehen, wäre dort nur im Weg — man sucht dort Fenster,
    und es gibt keines. Andere Menüleisten-Anwendungen machen es genauso.

    Windows und Linux brauchen dafür nichts: Ohne sichtbares Fenster gibt es dort
    auch keinen Eintrag in der Taskleiste. macOS kennt diesen Zusammenhang nicht,
    deshalb wird hier die Rolle des Programms umgestellt.
    """

    def test_beim_zeigen_kommt_das_symbol_zurueck(self, appkit, mit_bildschirm):
        from zeiterfassung.system.fenster import setze_dock_sichtbar

        assert setze_dock_sichtbar(True) is True
        assert appkit.richtlinien == [0], "das Symbol bliebe aus der Ablage verschwunden"

    def test_beim_verstecken_verschwindet_es(self, appkit, mit_bildschirm):
        from zeiterfassung.system.fenster import setze_dock_sichtbar

        assert setze_dock_sichtbar(False) is True
        assert appkit.richtlinien == [1]

    def test_auf_anderen_systemen_passiert_nichts(self, appkit):
        """Dort gibt es nichts umzustellen — der Zusammenhang ergibt sich aus dem
        Fenster, und ohne Fenster gibt es auch keinen Taskleisten-Eintrag."""
        from zeiterfassung.system import fenster as fenster_mod

        assert fenster_mod.setze_dock_sichtbar(False, plattform="win32") is False
        assert fenster_mod.setze_dock_sichtbar(False, plattform="linux") is False
        assert appkit.richtlinien == []

    def test_ohne_fensterserver_passiert_nichts(self, appkit, monkeypatch):
        """In einer Sitzung ohne Bildschirm gibt es keine Ablage."""
        from zeiterfassung.system import fenster as fenster_mod

        monkeypatch.setattr(fenster_mod, "mit_fensterserver", lambda: False)
        assert fenster_mod.setze_dock_sichtbar(False) is False
        assert appkit.richtlinien == []

    def test_ohne_appkit_passiert_nichts(self, monkeypatch):
        """pyobjc gehört nicht überall dazu; der Start darf daran nicht scheitern."""
        from zeiterfassung.system import fenster as fenster_mod

        monkeypatch.setitem(sys.modules, "AppKit", None)
        assert fenster_mod.setze_dock_sichtbar(False) is False


class TestFensterUndAblage:
    """Das Fenster meldet von selbst, wann es erscheint und verschwindet."""

    @pytest.fixture
    def fenster(self, tmp_path, monkeypatch):
        from PySide6.QtWidgets import QApplication

        QApplication.instance() or QApplication([])

        from zeiterfassung.services.datenbank import oeffne_datenbank
        from zeiterfassung.services.kontext import Kontext
        from zeiterfassung.ui.hauptfenster import Hauptfenster

        monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
        conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
        haupt = Hauptfenster(Kontext(conn, start))

        gerufen: list[bool] = []
        monkeypatch.setattr(
            "zeiterfassung.ui.hauptfenster.setze_dock_sichtbar",
            lambda sichtbar: gerufen.append(sichtbar),
            raising=False,
        )
        yield haupt, gerufen
        haupt.close()
        conn.close()

    def test_beim_zeigen_wird_es_eingeblendet(self, fenster):
        haupt, gerufen = fenster
        haupt.show()
        assert gerufen == [True], "das Symbol erschiene nicht in der Ablage"

    def test_beim_verstecken_wird_es_ausgeblendet(self, fenster):
        haupt, gerufen = fenster
        haupt.show()
        haupt.hide()
        assert gerufen[-1] is False, "das Symbol bliebe in der Ablage stehen"


class TestStart:
    """Das Symbol gehört in den Start, nicht in eine Randnotiz."""

    @pytest.fixture(autouse=True)
    def umgebung(self, tmp_path, monkeypatch):
        """Lenkt den Datenordner um und lässt die Ereignisschleife sofort enden."""
        from PySide6.QtWidgets import QApplication

        from zeiterfassung import app as app_mod

        monkeypatch.setattr(app_mod, "effektives_datenverzeichnis", lambda _cfg: tmp_path)
        monkeypatch.setattr(QApplication, "exec", lambda self: 0)

    def test_main_ruft_die_plattformweiche(self, monkeypatch):
        from zeiterfassung import app as app_mod

        gerufen: list[bool] = []
        monkeypatch.setattr(
            app_mod, "setze_plattform_symbol", lambda *a, **k: gerufen.append(True)
        )

        app_mod.main()

        assert gerufen == [True], (
            "main() setzt das Symbol der Ablage bzw. der Taskleiste nicht — "
            "unter macOS und Windows bliebe es beim Symbol des Interpreters."
        )

    def test_main_fasst_appkit_nur_mit_fensterserver_an(self, appkit):
        """In der Testumgebung läuft Qt als „offscreen“ — also ohne Ablage."""
        from PySide6.QtWidgets import QApplication

        from zeiterfassung import app as app_mod

        if QApplication.instance() is not None and (
            QApplication.instance().platformName() == "cocoa"
        ):
            pytest.skip("Hier läuft Qt mit Fensterserver — der Fall ist nicht prüfbar.")

        app_mod.main()

        assert appkit.gesetzt == []
