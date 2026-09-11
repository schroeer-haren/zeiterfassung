"""SQLite-Persistenzschicht.

Diese Schicht kennt nur ``sqlite3``, die Domäne und die Standardbibliothek — kein
Qt und keine Oberfläche. Sie gibt ausschließlich Domänen-Objekte zurück, nie rohe
Zeilen; die Umrechnung zwischen Spalten und Modellen liegt allein hier.

Typischer Ablauf::

    from zeiterfassung.db import oeffne, migriere, repo_projekte

    verbindung = oeffne(pfad / "zeiterfassung.db")
    migriere(verbindung)
    projekte = repo_projekte.alle(verbindung, nur_aktive=True)
"""

from __future__ import annotations

from zeiterfassung.db import (
    repo_abwesenheiten,
    repo_einstellungen,
    repo_eintraege,
    repo_projekte,
    repo_urlaubskonto,
)
from zeiterfassung.db.migrationen import MIGRATIONEN, Migration, aktuelle_version, migriere
from zeiterfassung.db.verbindung import als_datum, jetzt_iso, oeffne, oeffne_im_speicher

__all__ = [
    "MIGRATIONEN",
    "Migration",
    "aktuelle_version",
    "als_datum",
    "jetzt_iso",
    "migriere",
    "oeffne",
    "oeffne_im_speicher",
    "repo_abwesenheiten",
    "repo_einstellungen",
    "repo_eintraege",
    "repo_projekte",
    "repo_urlaubskonto",
]
