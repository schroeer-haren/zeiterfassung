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
- **Darstellung** nach Wahl des Systems, hell oder dunkel
- **Vollständig mit der Tastatur bedienbar**, mit umstellbaren Kürzeln

## Bedienung mit der Tastatur

Alle Aktionen liegen im Menü und haben ein Kürzel. Die Kürzel lassen sich auf der
Seite *Tastenkürzel* ändern; angezeigt werden sie in der Schreibweise des Systems —
`⌘` unter macOS, `Strg` sonst. Ein leeres Feld nimmt der Aktion ihr Kürzel, sie
bleibt aber im Menü erreichbar.

| Kürzel | Wirkung |
|---|---|
| `⌘N` | Neuen Eintrag erfassen |
| `⌘E` | Ausgewählten Eintrag bearbeiten |
| `⌘⌫` | Ausgewählten Eintrag löschen |
| `⌘T` | Zum heutigen Tag springen |
| `⌘←` / `⌘→` | Einen Tag zurück oder vor |
| `⌘↑` / `⌘↓` | Eine Woche zurück oder vor |
| `⌘1` … `⌘5` | Direkt zum jeweiligen Reiter |
| `⌘⇧N` | Neues Projekt anlegen |
| `⌘S` | Sicherung anlegen |
| `⌘⇧K` | Diese Übersicht öffnen |
| `⌘Q` | Beenden |

In den Tabellen bewegen die Pfeiltasten die Auswahl, die Tabulatortaste springt
weiter, `Umschalt`+Pfeil markiert einen Bereich, und die Eingabetaste öffnet den
markierten Eintrag — wie man es aus einer Tabellenkalkulation kennt.

Der Fokus ist überall deutlich hervorgehoben, damit beim Arbeiten mit der Tastatur
erkennbar bleibt, wo man gerade steht.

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
