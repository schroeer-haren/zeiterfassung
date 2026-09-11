"""Betriebssystem-Anbindung: Tray-Symbol, globaler Hotkey und Autostart.

Alle drei sind Zugaben, nicht Bedingungen: Die Anwendung ist auch ohne sie
vollständig benutzbar. Deshalb liegt hier nichts, worauf die Fachlogik oder die
Oberfläche angewiesen wäre — die Module kennen nur den Signal-Bus und rufen ihn
an, wenn der Nutzer von außen etwas auslöst.

Die Trennung ist bewusst: Was echte Betriebssystem-Schnittstellen anfasst
(Menüleisten-Symbol, globaler Tastatur-Listener), lässt sich nicht sinnvoll
automatisch prüfen. Deshalb steckt die prüfbare Rechenarbeit daneben in eigenen
Funktionen — die Umrechnung der Tastenkombinationen in
:mod:`zeiterfassung.system.hotkey`, die Auswahl und die Pfade in
:mod:`zeiterfassung.system.autostart`.
"""
