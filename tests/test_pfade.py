"""Tests für die plattformübergreifende Pfadauflösung."""

from __future__ import annotations

import sys
from pathlib import Path

import platformdirs
import pytest

from zeiterfassung import pfade
from zeiterfassung.konstanten import (
    APP_NAME,
    BACKUP_ORDNER,
    CONFIG_DATEINAME,
    DB_DATEINAME,
    LOG_DATEINAME,
)


def test_datenverzeichnis_entspricht_platformdirs() -> None:
    # appauthor und roaming sind für Windows entscheidend: Sonst landen die Daten
    # unter %LOCALAPPDATA%\Zeiterfassung\Zeiterfassung statt unter %APPDATA%.
    erwartet = Path(platformdirs.user_data_dir(APP_NAME, appauthor=False, roaming=True))
    assert pfade.datenverzeichnis() == erwartet


def test_datenverzeichnis_ist_absolut() -> None:
    assert pfade.datenverzeichnis().is_absolute()


def test_datenverzeichnis_endet_auf_appnamen() -> None:
    assert pfade.datenverzeichnis().name == APP_NAME


def test_datenbank_pfad_im_standardverzeichnis() -> None:
    erwartet = pfade.datenverzeichnis() / DB_DATEINAME
    assert pfade.datenbank_pfad() == erwartet
    assert pfade.datenbank_pfad().name.endswith("zeiterfassung.db")


def test_datenbank_pfad_mit_basis(tmp_path: Path) -> None:
    assert pfade.datenbank_pfad(tmp_path) == tmp_path / DB_DATEINAME


def test_backup_verzeichnis_im_standardverzeichnis() -> None:
    erwartet = pfade.datenverzeichnis() / BACKUP_ORDNER
    assert pfade.backup_verzeichnis() == erwartet
    assert pfade.backup_verzeichnis().name.endswith("backups")


def test_backup_verzeichnis_mit_basis(tmp_path: Path) -> None:
    assert pfade.backup_verzeichnis(tmp_path) == tmp_path / BACKUP_ORDNER


def test_log_pfad_im_standardverzeichnis() -> None:
    assert pfade.log_pfad() == pfade.datenverzeichnis() / LOG_DATEINAME


def test_log_pfad_mit_basis(tmp_path: Path) -> None:
    assert pfade.log_pfad(tmp_path) == tmp_path / LOG_DATEINAME


def test_config_pfad_liegt_immer_im_standardverzeichnis() -> None:
    """Der Anker: In der config.json steht, wo die Daten wirklich liegen."""
    assert pfade.config_pfad() == pfade.datenverzeichnis() / CONFIG_DATEINAME
    assert pfade.config_pfad().name == CONFIG_DATEINAME


def test_stelle_sicher_legt_verschachtelte_ordner_an(tmp_path: Path) -> None:
    ziel = tmp_path / "eins" / "zwei" / "drei"
    assert pfade.stelle_sicher(ziel) == ziel
    assert ziel.is_dir()


def test_stelle_sicher_legt_elternordner_einer_datei_an(tmp_path: Path) -> None:
    ziel = tmp_path / "daten" / "tief" / DB_DATEINAME
    assert pfade.stelle_sicher(ziel) == ziel
    assert ziel.parent.is_dir()
    assert not ziel.exists()


def test_stelle_sicher_ist_wiederholbar(tmp_path: Path) -> None:
    ziel = tmp_path / "backups"
    pfade.stelle_sicher(ziel)
    assert pfade.stelle_sicher(ziel) == ziel
    assert ziel.is_dir()


@pytest.mark.parametrize(
    ("plattform", "erwartet"),
    [("darwin", "macOS"), ("win32", "Windows"), ("linux", "Linux")],
)
def test_beschreibe_plattform(
    monkeypatch: pytest.MonkeyPatch, plattform: str, erwartet: str
) -> None:
    monkeypatch.setattr(sys, "platform", plattform)
    assert pfade.beschreibe_plattform() == erwartet


def test_beschreibe_plattform_ist_nie_leer() -> None:
    assert pfade.beschreibe_plattform().strip()
