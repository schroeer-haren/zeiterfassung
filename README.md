# Zeiterfassung

Lokale Desktop-Zeiterfassung mit Projekten, Sollzeit, Urlaub und Excel-Export.
Alle Daten bleiben auf dem eigenen Rechner.

## Starten

```bash
uv run zeiterfassung          # App starten
uv run pytest                 # Tests
uv tool install .             # als Kommando "zeiterfassung" installieren
```

## Funktionen

- **Projekte** mit Aktiv-Flag — inaktive Projekte verschwinden aus der Auswahl neuer
  Einträge, bleiben aber in der Historie erhalten
- **Zeiterfassung** als Von–Bis-Blöcke pro Tag; Lücken dazwischen sind Pausen
- **Tages- und Wochenansicht**
- **Sollzeit** aus einer Wochenarbeitszeit (Standard 40 h), verteilt auf Wochentage
- **Überstundenkonto** mit Anfangsbestand
- **Urlaub, Krankheit, Feiertage** je Bundesland
- **Statistiken** und **Excel-Export**
- **Datensicherung** automatisch und von Hand
- **Tray-Icon**, **globaler Hotkey** und **Autostart**

## Wo liegen die Daten

| Plattform | Ordner |
|---|---|
| macOS | `~/Library/Application Support/Zeiterfassung/` |
| Windows | `%APPDATA%\Zeiterfassung\` |
| Linux | `~/.local/share/zeiterfassung/` |

Darin liegen `zeiterfassung.db` und der Unterordner `backups/`. Der Ordner lässt sich in den
Einstellungen ändern.

## Hinweise zu Betriebssystemen

- **macOS**: Der globale Hotkey braucht die Freigabe unter *Systemeinstellungen →
  Datenschutz & Sicherheit → Bedienungshilfen*. Ohne sie läuft die App normal weiter, nur der
  Hotkey löst nicht aus. Die Einstellungsseite zeigt den Zustand an.
- **Linux mit Wayland**: Ein globaler Hotkey ist dort technisch nicht möglich. Die App zeigt
  einen Hinweis; über das Tray-Menü und `Strg+Alt+T` im Fenster geht es weiterhin.
- **Windows**: Der Start erfolgt über `pythonw`, es öffnet sich also kein Konsolenfenster.
  Meldungen stehen im Log im Datenordner.
