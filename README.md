# Zeiterfassung

Lokale Desktop-Zeiterfassung mit Projekten, Sollzeit, Urlaub und Excel-Export.
Alle Daten bleiben auf dem eigenen Rechner — kein Server, keine Anmeldung, kein Abo.

![Zeiterfassung](src/zeiterfassung/ressourcen/icon_256.png)

## Installation

### Voraussetzungen

[`uv`](https://docs.astral.sh/uv/) — ein einzelnes Werkzeug, das Python und alle
Abhängigkeiten selbst mitbringt. Es muss kein Python vorinstalliert sein.

```bash
# macOS und Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### Einrichten

```bash
cd <projektordner>
uv run zeiterfassung
```

**Ein Befehl, auf allen drei Systemen derselbe.** Die Anwendung startet aus dem
Quellordner und führt beim ersten Start durch die Einrichtung.

Der **erste Schritt dort richtet die Anwendung als Kommando ein**: Sie erkennt
selbst, dass sie noch direkt aus den Quellen läuft, richtet sich ein, startet einmal
neu und führt die Einrichtung in der eingerichteten Fassung zu Ende. Danach steht
`zeiterfassung` überall im Suchpfad, und der automatische Start ist möglich.

Der Schritt lässt sich überspringen — dann läuft die Anwendung nur, solange sie aus
dem Quellordner gestartet wird. Nachholen lässt er sich jederzeit über
*Hilfe → Einrichtung*.

> Es gibt bewusst **keine** Installationsskripte wie `installieren.sh` oder
> `installieren.ps1`: Eine Shell-Datei läuft nicht unter Windows, eine
> PowerShell-Datei nicht unter macOS und Linux. Die Anwendung selbst ist der
> Installer — das ist der einzige Weg, der überall gleich funktioniert.

### Was dabei entsteht

| Kommando | Zweck |
|---|---|
| `zeiterfassung` | die Anwendung selbst |
| `zeiterfassung-cli` | Diagnose und Sicherung auf der Konsole |

Beide liegen unter `~/.local/bin` (unter Windows `%USERPROFILE%\.local\bin`).

`uv tool install .` liest den Quellcode **einmal** ein. Änderst du später etwas am
Code, wird das mit `uv tool upgrade zeiterfassung --reinstall` übernommen — siehe
[Aktualisieren](#aktualisieren).

**Unter Windows** ist das Hauptkommando bewusst als `gui-script` eingetragen. Dadurch
startet es ohne Konsolenfenster; ein gewöhnliches Kommando würde dort ein schwarzes
Fenster mitlaufen lassen, das sich nicht schließen lässt.

### Erster Start

Die Einrichtung fragt in einem Dialog, was die Anwendung für die Auswertungen wissen
muss: Wochenarbeitszeit, Arbeitstage, Bundesland, der übliche Arbeitsrahmen sowie
Autostart, Tastenkürzel und Datenordner. Wer den Dialog einfach durchklickt, hat
danach eine stimmige Einrichtung.

## Automatischer Start

Die Anwendung soll beim Anmelden im Hintergrund starten und im Tray warten. So
richtest du das ein:

1. `zeiterfassung` starten
2. **Einstellungen → Betrieb**
3. **„Beim Anmelden automatisch starten"** ankreuzen

Das war es. Die Einstellung wirkt sofort — ein Neustart ist nicht nötig. Beim
nächsten Anmelden erscheint das Symbol in der Menüleiste bzw. im Infobereich.

Was dabei im Einzelnen passiert:

| System | Wo der Eintrag landet |
|---|---|
| macOS | `~/Library/LaunchAgents/de.zeiterfassung.app.plist` |
| Windows | `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run` |
| Linux | `~/.config/autostart/zeiterfassung.desktop` |

Die Anwendung zeigt den Zustand **immer so an, wie das System ihn tatsächlich
sieht** — nicht, was zuletzt eingestellt wurde. Löschst du den Eintrag von Hand, ist
das Häkchen beim nächsten Öffnen wieder weg. Das ist Absicht: Eine Anzeige, die
etwas anderes behauptet als die Wirklichkeit, wäre schlimmer als keine.

**Wieder abschalten:** Häkchen entfernen. Der Eintrag wird dann aus dem System
entfernt, die Daten bleiben unangetastet.

**Warum es das installierte Kommando braucht:** Der Eintrag verweist auf einen
festen Pfad. Beim Start aus dem Quellordner (`uv run`) wäre nicht klar, welcher das
sein soll — die Anmeldung kennt dein Terminal nicht.

### Nachprüfen, ob es geklappt hat

```bash
# macOS: ist der Dienst eingetragen?
launchctl list | grep zeiterfassung

# Linux: liegt die Datei da?
cat ~/.config/autostart/zeiterfassung.desktop

# Windows (Eingabeaufforderung): steht der Wert in der Registry?
reg query HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v Zeiterfassung
```

### Wenn der Start nicht klappt

Die Anwendung schreibt beim Start ins Protokoll. Wo das liegt, steht unter
[Wo die Daten liegen](#wo-die-daten-liegen); der Weg dorthin führt am schnellsten
über **Hilfe → Protokolldatei anzeigen**. Ein Blick hinein beantwortet fast immer,
woran es lag.

Häufige Ursachen:

- **Das Kommando wurde nach der Installation verschoben.** Der Eintrag zeigt auf den
  alten Pfad. Einmal den Schalter aus- und wieder einschalten.
- **macOS hat die Anwendung beim Start blockiert.** Unter
  *Systemeinstellungen → Datenschutz & Sicherheit* nachsehen.
- **Der Rechner wurde nur in den Ruhezustand versetzt**, nicht neu angemeldet. Der
  Eintrag greift beim Anmelden, nicht beim Aufwachen.

## Aktualisieren

Nach Änderungen am Quellcode:

```bash
cd <projektordner>
uv tool upgrade zeiterfassung --reinstall
```

Beim nächsten Start bringt die Anwendung die Datenbank selbstständig auf den neuen
Stand und legt vorher eine Sicherung an. Ein händisches Eingreifen ist nicht nötig.

> **Hinweis für macOS:** Nach einem Update kann die Freigabe für die
> Bedienungshilfen erneuert werden müssen. macOS merkt sich die Freigabe am
> Programm, und das ändert sich bei einer Neuinstallation. Falls das globale
> Tastenkürzel danach nicht mehr auslöst: in den Systemeinstellungen einmal
> entfernen und neu hinzufügen.

## In der Systemsuche auffindbar

Ein Kommando in `~/.local/bin` findet **keine** Systemsuche — Spotlight durchsucht
seinen Index, Windows das Startmenü, GNOME die Anwendungsübersicht, und dieser Ordner
kommt in keinem davon vor. Beim Einrichten legt die Anwendung deshalb an, was das
jeweilige System dort erwartet:

| System | Was entsteht | Wo |
|---|---|---|
| macOS | App-Bündel `Zeiterfassung.app` | `~/Applications` |
| Windows | Verknüpfung `Zeiterfassung.lnk` | Startmenü des Benutzers |
| Linux | `de.zeiterfassung.app.desktop` + Symbole | `~/.local/share/applications`, `~/.local/share/icons/hicolor` |

Danach lässt sich die Anwendung über Spotlight (⌘+Leertaste), das Startmenü oder die
Anwendungsübersicht finden und starten. In den Einstellungen unter *Installation*
steht, ob beides eingerichtet ist — Kommando **und** Sucheintrag.

> **macOS:** Wird die Anwendung aus dem Bündel gestartet, gilt sie dem System als
> **andere** Anwendung als beim Start aus dem Terminal. Das globale Tastenkürzel
> braucht die Freigabe für die Bedienungshilfen deshalb unter Umständen erneut.

## Deinstallieren

Am einfachsten über die Oberfläche: *Einstellungen → Installation*. Der Knopf trägt
immer die Handlung, die ansteht — ist die Anwendung eingerichtet, steht dort
**Deinstallieren**, sonst **Installieren**. Nachgefragt wird vorher, und die
Rückfrage sagt, was mit den Daten geschieht.

Auf der Konsole geht es genauso:

```bash
uv tool uninstall zeiterfassung
```

Damit sind die Kommandos entfernt. Die **Daten bleiben liegen** — das ist Absicht,
denn niemand möchte beim Ausprobieren seine erfassten Zeiten verlieren. Wer auch die
Daten loswerden will, löscht den Datenordner (siehe unten) samt dem Unterordner
`backups/`.

Ist ein automatischer Start eingerichtet, wird er beim Deinstallieren aus der
Oberfläche mit abgeschaltet — der Eintrag zeigt auf genau dieses Kommando und liefe
sonst bei jeder Anmeldung ins Leere. Auf der Konsole muss man sich selbst darum
kümmern (Häkchen in den Einstellungen entfernen), **bevor** man `uv tool uninstall`
aufruft.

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

Alles rund um Sicherungen liegt in *Einstellungen → Datensicherung → Sicherungen
anzeigen …*. Der Dialog zeigt jede Sicherung mit Zeitpunkt, Größe und Dateinamen und
bietet drei Handlungen: **Jetzt sichern**, **Einspielen …** und **Ordner öffnen**.
Der Ordner lässt sich auch direkt aus den Einstellungen öffnen.

- **Automatisch** im eingestellten Abstand, dazu von Hand über `⌘S`.
- **Vor jeder Schemaänderung** legt die Anwendung von selbst eine Sicherung an,
  bevor sie die Datenbank fortschreibt.
- Gesichert wird über die Sicherungsfunktion von SQLite, nicht durch Kopieren der
  Datei — nur so ist der Stand auch bei laufender Anwendung in sich stimmig.
- **Aufbewahrt wird, was jünger ist als die eingestellte Dauer** (Vorgabe: 90 Tage,
  einstellbar). Maßgeblich ist das Alter und nicht eine Anzahl: Bei stündlicher
  Sicherung wären dreißig Stände gut einen Tag tief, bei wöchentlicher ein halbes
  Jahr — eine Zeitspanne ist das, was man im Kopf hat.
- Die fünf neuesten bleiben **in jedem Fall**. Sonst würde eine längere Pause die
  letzte Sicherung wegräumen, und ein alter Stand ist immer noch besser als keiner.
- Beim Einspielen wird der bisherige Stand beiseitegelegt, damit sich ein
  versehentliches Wiederherstellen rückgängig machen lässt.

### Eine Sicherung aus einer älteren Version einspielen

Eine Sicherung kann aus einer Programmversion stammen, deren Schema einen Schritt
zurückliegt. Nach dem Einspielen bringt die Anwendung den Stand deshalb **sofort
selbst** auf die aktuelle Schemaversion — noch bevor sie neu startet. Vor dieser
Nachmigration wird der eingespielte Stand erneut gesichert; geht die Migration
schief, liegt er als `vor-migration-…db` daneben.

Die Meldung nach dem Einspielen sagt, ob und von welcher Version migriert wurde.
Danach startet die Anwendung neu.

## Alle Daten zurücksetzen

*Einstellungen → Alle Daten zurücksetzen* — die gefährlichste Stelle der Anwendung,
abgesetzt durch roten Rahmen. Der Dialog zeigt zuerst, **was** verloren geht
(Projekte, Zeiteinträge, Abwesenheiten, Urlaubskonten, Einstellungen), und verlangt
dann ein Häkchen. Erst dann wird der Löschknopf bedienbar.

Die Absicherung liegt damit im Lesen, nicht im Tippen: Ein Wort abzuschreiben hält
niemanden auf, der es ernst meint — nur den, der es eilig hat. Was schützt, ist der
Satz über den Zahlen und der Hinweis auf die Sicherungen.

**Die Sicherungen bleiben dabei erhalten.** Sie liegen als Dateien neben der Datenbank
und werden nicht angefasst — falls der Schritt bereut wird, lässt sich der letzte
Stand über *Datensicherung* wieder einspielen. Geleert werden die Tabellen, nicht das
Schema: Ein Neuanlegen würde die Migrationen erneut laufen lassen.

**Danach ist es wie beim allerersten Öffnen.** Die Einrichtung erscheint wieder und
fragt Bundesland, Arbeitszeit und typische Stunden ab. Woran das hängt, ist eine
Marke in den Einstellungen (`einrichtung.abgeschlossen`): Sie fehlt beim ersten Start
und nach dem Zurücksetzen gleichermaßen, weil dabei alle Einstellungen geleert
werden. Die Marke wird auch gesetzt, wenn die Einrichtung weggeklickt wird — sonst
käme sie bei jedem Start wieder.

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
