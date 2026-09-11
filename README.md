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
uv run zeiterfassung-einrichten
```

**Ein Befehl, auf allen drei Systemen derselbe.** Er baut die Anwendung und legt
sie dorthin, wo das jeweilige System Programme erwartet:

| System | Wo die Anwendung danach liegt |
|---|---|
| macOS | `~/Applications/Zeiterfassung.app` |
| Windows | `%LOCALAPPDATA%\Programs\Zeiterfassung\` |
| Linux | `~/.local/share/Zeiterfassung/` |

Danach ist die Anwendung über Spotlight, das Startmenü oder die
Anwendungsübersicht zu finden und zu starten — **ohne dass uv oder Python auf dem
Rechner bleiben müssen**. Beides steckt im Programm mit drin.

Der Bau dauert zwei bis drei Minuten und braucht einmalig die
Entwicklungsabhängigkeiten:

```bash
uv sync --group dev
```

> **Warum gebaut und kein Kommando?** Ein Kommando wie `zeiterfassung` in
> `~/.local/bin` braucht uv und Python auf dem Rechner, es liegt nicht dort, wo die
> Systemsuche nachsieht, und nach einem uv-Upgrade zeigt es ins Leere. Ein
> gebautes Programm hat diese Probleme nicht.

**Vor dem Ablegen wird geprüft.** Der Befehl startet das Ergebnis mit
`--selbsttest`; der prüft, ob die Symbole, die Feiertage samt Übersetzungen und
die Qt-Anbindung beisammen sind. Ein Bau, der nie gestartet wurde, ist nicht
geprüft: Fehlende Übersetzungen etwa fallen im Betrieb *still* aus.

### Entwicklung

Für die Arbeit am Quelltext gibt es einen zweiten Weg, der ohne Bau auskommt:

```bash
uv run zeiterfassung
```

Gestartet wird direkt aus dem Quellordner — schneller beim Ausprobieren, aber nur
für diese eine Sitzung. Die Einrichtung läuft dabei genauso durch.

### Wieder entfernen

```bash
uv run zeiterfassung-deinstallieren
```

Entfernt den Sucheintrag, den Autostart und das Programm. **Die erfassten Daten
bleiben liegen** — sie stehen im Datenordner, und der Befehl sagt am Ende, wo.
Wer auch sie loswerden will, löscht diesen Ordner von Hand.

### Erster Start

Die Einrichtung fragt in einem Dialog, was die Anwendung für die Auswertungen wissen
muss: Wochenarbeitszeit, Arbeitstage, Bundesland, der übliche Arbeitsrahmen sowie
Autostart und Tastenkürzel. Wer den Dialog einfach durchklickt, hat danach eine
stimmige Einrichtung — alle Vorgaben sind bereits richtig gewählt.

**Der Dialog lässt sich nicht überspringen.** Er erscheint beim ersten Start und
nach einem Zurücksetzen; in beiden Fällen ist nichts eingestellt, und die
Auswertungen hätten ohne Angaben keinen Bezug. Es gibt deshalb genau zwei Wege:
**Einrichten** oder **Beenden**. Wer beendet, hat nichts eingerichtet — beim
nächsten Start steht der Dialog wieder an.

Alles lässt sich später in den Einstellungen ändern; die Vorgaben sind bereits
richtig gewählt (Bundesland: Niedersachsen), ein Klick auf „Einrichten" genügt
also.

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

**Warum es das eingerichtete Programm braucht:** Der Eintrag verweist auf einen
festen Pfad. Beim Start aus dem Quellordner (`uv run zeiterfassung`) wäre nicht
klar, welcher das sein soll — die Anmeldung kennt dein Terminal nicht.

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

- **Das Programm wurde verschoben.** Der Eintrag zeigt auf den alten Pfad. Einmal
  den Schalter aus- und wieder einschalten.
- **macOS hat die Anwendung beim Start blockiert.** Unter
  *Systemeinstellungen → Datenschutz & Sicherheit* nachsehen.
- **Der Rechner wurde nur in den Ruhezustand versetzt**, nicht neu angemeldet. Der
  Eintrag greift beim Anmelden, nicht beim Aufwachen.

## Aktualisieren

Nach Änderungen am Quellcode:

```bash
cd <projektordner>
uv run zeiterfassung-einrichten
```

Der Befehl baut neu und ersetzt die abgelegte Fassung. Beim nächsten Start bringt
die Anwendung die Datenbank selbstständig auf den neuen Stand und legt vorher eine
Sicherung an — ein händisches Eingreifen ist nicht nötig.

> **Hinweis für macOS:** Nach einem Neubau kann die Freigabe für die
> Bedienungshilfen erneuert werden müssen. macOS merkt sie sich am Programm, und
> ein Neubau gilt dort als andere Fassung. Falls das globale Tastenkürzel danach
> nicht mehr auslöst: in den Systemeinstellungen einmal entfernen und neu
> hinzufügen.

## In der Systemsuche auffindbar

Damit die Anwendung über Spotlight, das Startmenü oder die Anwendungsübersicht zu
finden ist, muss sie dort stehen, wo das jeweilige System nachsieht. Das erledigt
`uv run zeiterfassung-einrichten` mit:

| System | Was entsteht | Wo |
|---|---|---|
| macOS | App-Bündel `Zeiterfassung.app` | `~/Applications` — das Bündel *ist* der Eintrag |
| Windows | Verknüpfung `Zeiterfassung.lnk` | Startmenü des Benutzers |
| Linux | `de.zeiterfassung.app.desktop` + Symbole | `~/.local/share/applications`, `~/.local/share/icons/hicolor` |

> **macOS:** Wird die Anwendung aus dem Bündel gestartet, gilt sie dem System als
> **andere** Anwendung als beim Start aus dem Quellordner. Das globale Tastenkürzel
> braucht die Freigabe für die Bedienungshilfen deshalb unter Umständen erneut.

## Deinstallieren

```bash
cd <projektordner>
uv run zeiterfassung-deinstallieren
```

Entfernt in dieser Reihenfolge: den automatischen Start, den Eintrag in der Suche
und das Programm selbst. Umgekehrt bliebe ein Sucheintrag stehen, der beim
Anklicken nichts tut.

**Die erfassten Daten bleiben liegen.** Das ist Absicht — niemand möchte beim
Ausprobieren seine Zeiten verlieren. Der Befehl sagt am Ende, wo der Ordner liegt.
Wer auch die Daten loswerden will, löscht ihn von Hand; mit ihm verschwinden dann
auch die Sicherungen im Unterordner `backups/`.

Dieselbe Wirkung hat der Knopf in den Einstellungen unter *Datensicherung →
Alle Daten zurücksetzen* — der löscht allerdings nur die **erfassten Daten** und
lässt das Programm stehen.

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
| Globale Tastenkürzel | Anmeldung beim System (Carbon) | pynput | pynput (nur unter X11) |
| Tray-Symbol | ja | ja | ja, unter GNOME mit AppIndicator-Erweiterung |

**Zum globalen Tastenkürzel auf macOS:** Es braucht **keine** Sonderfreigabe. Die
Anwendung meldet die Kombination beim System an, statt alle Tastendrücke mitzuhören —
und was sie nicht sieht, dafür muss sie auch nichts dürfen. Früher war das anders,
und das war eine Fehlerquelle: Die Freigabe unter *Bedienungshilfen* hängt an der
Signatur der Anwendung, zeigt nach einem Neubau also auf eine ältere Fassung. Die
Systemeinstellungen behaupteten weiter, alles sei freigegeben, und das Kürzel löste
trotzdem nicht mehr aus.

Ist die Kombination schon von einem anderen Programm belegt, sagt die
Einstellungsseite das — statt ein Kürzel als eingerichtet auszuweisen, das nie
auslöst.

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
