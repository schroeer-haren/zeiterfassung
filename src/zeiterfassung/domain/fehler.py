"""Ausnahmen der Domäne."""

from __future__ import annotations


class DomaenenFehler(Exception):
    """Oberklasse aller fachlichen Fehler."""


class ValidierungsFehler(DomaenenFehler):
    """Eine Eingabe ist fachlich ungültig."""


class KonfliktFehler(DomaenenFehler):
    """Eine Änderung widerspricht dem bestehenden Datenbestand."""
