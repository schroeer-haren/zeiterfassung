"""Tests für die Symboldateien.

Der wichtigste Punkt: Die Bilder müssen **im Paket** liegen. Werden sie beim Bauen
vergessen, startet die Anwendung zwar, hat aber kein Symbol — und das fällt erst
bei der ausgelieferten Fassung auf.
"""

from __future__ import annotations

import pytest

from zeiterfassung.ui.symbole import GROESSEN, RESSOURCEN


class TestPaketdaten:
    def test_ressourcen_ordner_existiert(self):
        assert RESSOURCEN.is_dir()

    @pytest.mark.parametrize("kante", GROESSEN)
    def test_jede_groesse_liegt_vor(self, kante):
        assert (RESSOURCEN / f"icon_{kante}.png").is_file()

    def test_allgemeines_symbol_liegt_vor(self):
        # Wird geladen, wenn die Anwendung kein bestimmtes Maß anfordert.
        assert (RESSOURCEN / "icon.png").is_file()

    def test_macOS_symboldatei_liegt_vor(self):
        assert (RESSOURCEN / "icon.icns").is_file()

    def test_windows_symboldatei_liegt_vor(self):
        assert (RESSOURCEN / "icon.ico").is_file()

    def test_bilder_sind_nicht_leer(self):
        for kante in GROESSEN:
            datei = RESSOURCEN / f"icon_{kante}.png"
            assert datei.stat().st_size > 100, f"{datei.name} ist verdächtig klein"


class TestLaden:
    """Prüft, dass die Bilder auch tatsächlich gelesen werden können.

    Dafür wird eine Qt-Anwendung ohne Bildschirm gebraucht — das Laden von Bildern
    funktioniert auch ohne Fenster.
    """

    @pytest.fixture(scope="class")
    @staticmethod
    def qt_app():
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication.instance() or QGuiApplication([])
        yield app

    def test_app_symbol_laedt_alle_groessen(self, qt_app):
        from zeiterfassung.ui.symbole import app_symbol

        symbol = app_symbol()
        assert not symbol.isNull()
        breiten = {groesse.width() for groesse in symbol.availableSizes()}
        for kante in GROESSEN:
            assert kante in breiten, f"Größe {kante} fehlt im Symbol"

    def test_tray_symbol_ist_vorhanden(self, qt_app):
        from zeiterfassung.ui.symbole import tray_symbol

        assert not tray_symbol().isNull()

    def test_fehlende_dateien_ergeben_ersatzsymbol(self, qt_app, tmp_path, monkeypatch):
        # Fehlen die Bilder, darf die Anwendung nicht abstürzen — sie bekommt
        # dann ein schlichtes Ersatzsymbol.
        import zeiterfassung.ui.symbole as symbole

        monkeypatch.setattr(symbole, "RESSOURCEN", tmp_path / "gibtsnicht")
        assert not symbole.app_symbol().isNull()
