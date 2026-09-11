# Zeiterfassung

Lokale Desktop-Zeiterfassung mit Projekten, Sollzeit, Urlaub und Excel-Export.
Alle Daten bleiben auf dem eigenen Rechner — kein Server, keine Anmeldung, kein Abo.

![Zeiterfassung](src/zeiterfassung/ressourcen/icon_256.png)

## Starten

```bash
uv run zeiterfassung          # Anwendung starten
uv run pytest                 # Tests (laufen in unter zwei Sekunden)
uv tool install .             # als Kommando "zeiterfassung" installieren
```

Wer das Kommando dauerhaft im Suchpfad haben möchte, installiert es einmal mit
`uv tool install .` und kann danach `zeiterfassung` von überall aufrufen — das ist
auch die Voraussetzung dafür, dass der automatische Start funktioniert.

## Funktionen

- **Projekte** mit Aktiv-Kennzeichen — stillgelegte Projekte verschwinden aus der
  Auswahl neuer Einträge, ihre Zeiten bleiben erhalten
- **Zeiterfassung** als Von–Bis-Blöcke; Lücken dazwischen sind Pausen
- **Tages- und Wochenansicht**
- **Sollzeit** aus einer Wochenarbeitszeit (Vorgabe 40 h), verteilt auf Wochentage
- **Überstundenkonto** mit Anfangsbestand
- **Urlaub, Krankheit, Feiertage** je Bundesland
- **Statistiken** und **Excel-Export**
- **Datensicherung** automatisch und von Hand
- **Tray-Symbol**, **globales Tastenkürzel** und **automatischer Start**
- **Darstellung** nach Wahl des Systems, hell oder dunkel
- **Vollständig mit der Tastatur bedienbar**

## Bedienung mit der Tastatur

Alle Aktionen liegen im Menü und haben ein Kürzel. Die Kürzel lassen sich auf der
Seite *Tastenkürzel* ändern; angezeigt werden sie in der Schreibweise des Systems —
`⌘` unter macOS, `Strg` unter Windows und Linux. Ein geleertes Feld nimmt der
Aktion ihr Kürzel, sie bleibt aber im Menü erreichbar.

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
| `⌘⇧K` | Übersicht der Tastenkürzel |
| `⌘Q` | Beenden |

In den Tabellen bewegen die Pfeiltasten die Auswahl von Zelle zu Zelle, die
Tabulatortaste springt weiter und am Ende der Tabelle zum nächsten Bedienelement,
`Umschalt`+Pfeil markiert einen Bereich, und die Eingabetaste öffnet den markierten
Eintrag — wie in einer Tabellenkalkulation. Der Fokus ist überall deutlich
hervorgehoben.

## Darstellung

Unter *Einstellungen → Darstellung* lässt sich wählen zwischen **Wie das System**,
**Immer hell** und **Immer dunkel**. Die Vorgabe ist das System; die Anwendung folgt
dann auch einem Wechsel im Betrieb.

## Plattformen

Die Anwendung läuft auf macOS, Windows und Linux. An einigen Stellen geht es nicht
überall gleich, und dort wird das ehrlich angezeigt statt still zu scheitern:

| | macOS | Windows | Linux |
|---|---|---|---|
| Datenordner | `~/Library/Application Support/Zeiterfassung` | `%APPDATA%\Zeiterfassung` | `~/.local/share/Zeiterfassung` |
| Automatischer Start | Anmeldeobjekt (LaunchAgent) | Registry-Eintrag | `.desktop`-Datei in `~/.config/autostart` |
| Globale Tastenkürzel | eigener Beobachter über Quartz | pynput | pynput (nur unter X11) |
| Tray-Symbol | ja | ja | ja, unter GNOME mit AppIndicator-Erweiterung |

**Zum globalen Tastenkürzel auf macOS:** Es braucht die Freigabe unter
*Systemeinstellungen → Datenschutz & Sicherheit → Bedienungshilfen*. Ohne sie kommen
Tastendrücke gar nicht erst an — macOS meldet dabei keinen Fehler. Die
Einstellungsseite erkennt das und bietet einen Knopf an, der direkt an die richtige
Stelle führt.

**Unter Linux mit Wayland** sind globale Tastenkürzel technisch nicht möglich: Die
Sitzung gibt Tastendrücke nicht an einzelne Anwendungen weiter. Die
Einstellungsseite sagt das und schlägt die Wege über Menü und Tray vor.

## Wo die Daten liegen

Im Datenordner (siehe Tabelle oben) liegen `zeiterfassung.db` und der Unterordner
`backups/`. Der Ordner lässt sich in den Einstellungen auf einen beliebigen anderen
Pfad umstellen — etwa in einen synchronisierten Ordner. Gemerkt wird das in einer
kleinen `config.json`, die **immer** im Standardordner bleibt; läge sie im
umgestellten Ordner, wäre der Pfad nicht mehr auffindbar.

## Datensicherung

- **Beim Start und automatisch** im eingestellten Abstand, dazu von Hand über `⌘S`
  oder *Einstellungen → Datensicherung → Jetzt sichern*.
- **Vor jeder Schemaänderung** legt die Anwendung von selbst eine Sicherung an,
  bevor sie die Datenbank fortschreibt.
- Gesichert wird über die Sicherungsfunktion von SQLite, nicht durch Kopieren der
  Datei — nur so ist der Stand auch bei laufender Anwendung in sich stimmig.
- Aufbewahrt werden die letzten 30 Sicherungen; ältere werden entfernt.
- Beim Einspielen wird der bisherige Stand beiseitegelegt, damit sich ein
  versehentliches Wiederherstellen rückgängig machen lässt.

## Wenn die Oberfläche nicht startet

`zeiterfassung-cli` kommt ohne Fenster aus:

```bash
uv run zeiterfassung-cli db-info                      # Pfade und Schemaversion
uv run zeiterfassung-cli backup-now                   # sofort sichern
uv run zeiterfassung-cli export 2026-01-01 2026-12-31 ~/zeiten.xlsx
```

## Entwicklung

```bash
uv run pytest -v                          # alle Tests
uv run pytest tests/test_soll.py -v       # eine Datei
uv run python werkzeuge/erzeuge_icons.py <bild>   # Symbole aus einem Logo rastern
```

Die Fachlogik liegt in `src/zeiterfassung/domain/` und ist **frei von Qt, SQLite und
Dateisystemzugriff** — sie bekommt Listen von Datenklassen übergeben und rechnet
darauf. Dadurch laufen die knapp 800 Tests in unter zwei Sekunden, ohne Fenster und
ohne Datenbank. Wer dort etwas ändert, ändert nichts an der Oberfläche.

```
src/zeiterfassung/
  domain/      Fachlogik: Zeiten, Soll, Urlaub, Feiertage, Auswertungen
  db/          SQLite: Schema, Migrationen, Repositories
  services/    Sicherung, Export, Tastenkürzel, Signal-Bus
  ui/          Oberfläche
  system/      Tray, Tastenkürzel, automatischer Start
```

Einzelheiten zu Aufbau, Konventionen und Fallstricken stehen in [CLAUDE.md](CLAUDE.md).

## Lizenz

Nicht festgelegt — die Anwendung ist für den eigenen Gebrauch entstanden.
