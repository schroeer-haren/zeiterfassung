# Zeiterfassung

Lokale Desktop-Zeiterfassung: Projekte mit Aktiv-Kennzeichen, Zeiten als Von–Bis-Blöcke,
Sollarbeitszeit mit Überstundenkonto, Urlaub und Feiertage, Statistiken, Excel-Export,
Datensicherung, Tray-Symbol, globaler Hotkey und Autostart.

Alles bleibt auf dem eigenen Rechner. Kein Server, keine Anmeldung, kein Abo.

## Befehle

```bash
uv run zeiterfassung              # Anwendung starten
uv run pytest                     # alle Tests (läuft in unter einer Sekunde)
uv run pytest tests/test_soll.py -v
uv run zeiterfassung-einrichten    # bauen und als Programm einrichten
uv run zeiterfassung-deinstallieren  # wieder entfernen (Daten bleiben)
uv run python werkzeuge/erzeuge_icons.py <bild>   # Symbole neu rastern
```

Es gibt zusätzlich `zeiterfassung-cli` mit `db-info`, `backup-now` und `export` —
für den Fall, dass die Oberfläche nicht startet.

## Aufbau

```
src/zeiterfassung/
  domain/      Fachlogik — REINES Python
  db/          SQLite: Schema, Migrationen, Repositories
  services/    Orchestrierung, Sicherung, Export, Tastenkürzel, Signal-Bus
  ui/          PySide6-Oberfläche
  system/      Tray, Hotkey, Autostart (plattformabhängig)
tests/         pytest, fast ausschließlich gegen domain/
```

### Die eine Regel, die alles trägt

**`domain/` importiert weder Qt noch `sqlite3` noch `platformdirs`.**

Die Domäne bekommt Listen von Datenklassen und einfache Konfigurationsobjekte
übergeben — nie eine Datenbankverbindung. Dadurch läuft die gesamte Fachlogik
(Sollzeit, Überstunden, Urlaub, Feiertage, Auswertungen, Exportzeilen) in
Sekundenbruchteilen ohne Fenster und ohne Datenbank.

Wer diese Grenze aufweicht, verliert die schnelle Testbarkeit. Wenn ein Test nach
einer `QApplication` oder einer Datenbank verlangt, ist meistens die Schnittstelle
falsch gezogen.

Daraus folgt: **Erst die Domänenfunktion mit Test, dann die Oberfläche.** Die
Oberfläche enthält möglichst keine Rechenlogik — nur Darstellung und Weiterreichen.

## Konventionen

- **Conventional Commits**, Typ-Präfix englisch, Text deutsch:
  `feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`
- **Deutsche Bezeichner** für alles Fachliche (`Zeiteintrag`, `wochenarbeitszeit_min`),
  englische nur, wo Qt sie vorgibt (`paintEvent`, `sizeHint`).
- **Korrekte Umlaute** in allen Texten — ä, ö, ü, ß. Keine Umschreibungen.
- Oberfläche und Fehlermeldungen auf Deutsch, im Tone sachlich und ohne Ausrufezeichen.
- Kommentare erklären das **Warum**, nicht das Was. Besonders an den Stellen, die
  unten unter „Fallstricke" stehen.
- Neue Fachlogik braucht einen Test in `tests/`. Oberfläche wird nicht automatisch
  getestet, sondern von Hand geprüft.

## Fachliche Festlegungen

Diese Entscheidungen sind bewusst getroffen und sollten nicht ohne Grund geändert werden:

- **Zeiten sind Wanduhr-Minuten**, kein Zeitstempel. Eine Buchung „08:00–11:00" ist
  eine Aussage über die Uhr, kein Zeitpunkt. Dadurch sind Zeitzonen und Sommerzeit
  kein Thema, und ein Block über Mitternacht ergibt sich aus „Ende kleiner Start"
  von selbst. Nur Protokollzeitstempel laufen in UTC.
- **Urlaub rechnet in halben Tagen als Ganzzahl.** 0,5 ist binär nicht exakt; über
  Jahre summiert driftet das sonst.
- **Dauer ist denormalisiert** in `zeiterfassung.dauer_min` gespeichert, mit einem
  SQL-CHECK gegen die Formel aus `domain/zeit.py`. Das macht Auswertungen zu einem
  einfachen `SUM`, ohne dass beide Seiten auseinanderlaufen können.
- **Über Mitternacht zählt zum Starttag.** Hält `GROUP BY datum` trivial korrekt.
- **Die Wochenarbeitszeit führt, die Wochentage justieren.** Eine Abweichung wird
  angezeigt, aber nicht blockiert.
- **Krankheit und Freizeitausgleich verbrauchen keinen Urlaub**, senken aber das Soll.
- **Das Überstundenkonto wird nicht gespeichert**, sondern aus Einträgen und
  Anfangsbestand gerechnet — so kann es nicht in Widerspruch zu den Daten geraten.

## Daten und Pfade

Über `platformdirs`, mit `appauthor=False, roaming=True` (ohne diese beiden Angaben
landen die Daten unter Windows in `%LOCALAPPDATA%\Zeiterfassung\Zeiterfassung`):

| Plattform | Ordner |
|---|---|
| macOS | `~/Library/Application Support/Zeiterfassung/` |
| Windows | `%APPDATA%\Zeiterfassung\` |
| Linux | `~/.local/share/Zeiterfassung/` |

Darin `zeiterfassung.db` und `backups/`. Der Datenordner ist umstellbar; der Pfad
dazu steht in `config.json`, die **immer** im Standardordner bleibt — läge sie im
umgestellten Ordner, wäre der Pfad nicht mehr auffindbar. Das ist der Anker.

## Fallstricke

**Migrationen laufen beim Start** (`services/datenbank.oeffne_datenbank`), und davor
wird eine Sicherung angelegt. Eine neue Schemaänderung braucht einen Eintrag in
`db/migrationen.MIGRATIONEN` mit neuer Nummer — niemals eine bestehende ändern.

**Eine Datenbank aus einer neueren Programmversion wird abgelehnt.** Das ist Absicht:
Weiterarbeiten würde Spalten überschreiben, die dieses Programm nicht kennt.

**Sicherung immer über `Connection.backup()`**, niemals per Dateikopie — im WAL-Modus
liegen Teile der Daten in der `-wal`-Datei. Beim Einspielen müssen `-wal` und `-shm`
gelöscht werden, sonst mischt SQLite alte Transaktionen ein.

**Einspielen und Migrieren gehören zusammen.** Eine Sicherung kann aus einer älteren
Programmversion stammen; würde nur die Datei zurückkopiert, läge danach ein veraltetes
Schema auf der Platte. Deshalb läuft das Einspielen über
`services/datenbank.stelle_wieder_her_und_aktualisiere` und nicht über
`backup.stelle_wieder_her` allein. Vor der Nachmigration wird der eingespielte Stand
erneut gesichert.

**Bei einer `QDialogButtonBox` löst ein Knopf mit `DestructiveRole` kein
`accepted`-Signal aus.** Die Box meldet nur `AcceptRole` und `YesRole` als „accepted".
Ein destruktiver Knopf, der an `accepted` hängt, tut beim Drücken nichts — er muss an
sein eigenes `clicked` angeschlossen werden.

**„Erster Start" ist eine Marke in den Einstellungen**
(`einrichtung.abgeschlossen`), **nicht „die Datenbankdatei war neu"**. Genau daran
scheiterte es: Nach dem Zurücksetzen gibt es die Datei weiterhin, und die Einrichtung
lief nicht erneut, obwohl nichts mehr eingestellt war. Die Marke wird in
`EinrichtungsDialog.done()` gesetzt — auch beim Wegklicken, sonst käme der Dialog bei
jedem Start wieder. Nach dem Zurücksetzen fehlt sie, weil dabei alle Einstellungen
geleert werden. Der Auslöser steht an **einer** Stelle
(`Hauptfenster.zeige_einrichtung_wenn_noetig`) und hängt sowohl am Start als auch am
Signal `daten_neu_geladen`.

**Zurücksetzen leert die Tabellen, nicht das Schema** (`services/zuruecksetzen.py`).
Ein Neuanlegen würde die Migrationen erneut laufen lassen. Die **Sicherungen bleiben
erhalten** — sie sind die einzige Rückversicherung, wenn jemand den Schritt bereut.
Jede Änderung dort muss diesen Punkt erhalten; `tests/test_einstellungen_dialoge.py`
hält ihn fest.

**Installiert wird gebaut, nicht als Kommando.** `uv run zeiterfassung-einrichten`
ruft PyInstaller mit `verpackung/zeiterfassung.spec` auf, legt das Ergebnis in den
Benutzerordner, prüft es mit `--selbsttest` und trägt es erst dann in die Suche ein.
`uv run zeiterfassung` startet dagegen direkt aus dem Quelltext — der Entwicklerweg.
Die frühere Selbstinstallation über `uv tool install` gibt es nicht mehr.

Drei Stellen, die im Bündel anders sind als im Quellbetrieb und die man deshalb
nicht im Quellbetrieb prüfen kann (`system/autostart.ist_gebuendelt()`):

- `ermittle_programm` darf dem eingefrorenen Programm **keine** Argumente anhängen.
  `-m zeiterfassung` würde dort als Dateiname gedeutet, und der Fehler träte beim
  Anmelden auf, wo ihn niemand sieht.
- Der Autostart-Eintrag zeigt auf das Programm **im** Bündel
  (`Contents/MacOS/…`), nicht auf den Bündelordner.
- `holidays` braucht `collect_data_files` und `collect_submodules`. Die Länder
  werden zur Laufzeit über `importlib` geladen, die Übersetzungen über `gettext` —
  beides sieht die Importanalyse nicht. Fehlende Übersetzungen fallen **still**
  aus: Der Aufruf fängt den Fehler und bleibt bei den englischen Namen.

**Ein Kommando im Suchpfad findet keine Systemsuche.** Spotlight, das Startmenü und
die Anwendungsübersicht schauen an ganz anderen Stellen nach. Deshalb legt
`system/verknuepfung.py` beim Einrichten an, was das jeweilige System dort erwartet
— ein App-Bündel, eine `.lnk`, eine `.desktop`-Datei. Die Inhalte baut
`services/verknuepfung_inhalt.py`; sie sind dadurch auf jedem System prüfbar.

Drei Fallstricke, die dort stehen und nicht ohne Grund:

- **Der macOS-Starter braucht `exec` und einen absoluten Pfad.** Ohne `exec` wäre
  `/bin/sh` der App-Prozess und die Anwendung nur ihr Kind — Dock, Fensterzuordnung
  und die Bedienungshilfen-Freigabe hängen aber am App-Prozess. Von Finder gestartete
  Programme erben den Suchpfad von `launchd`, und der enthält `~/.local/bin` nicht.
- **`LSEnvironment` gehört nicht in die `Info.plist`.** Gemessen: Ein Bündel mit
  diesem Eintrag startet nicht mehr, sobald das Ausführbare ein Skript ist (−54).
- **Symbole gehören nicht ins Werkzeugverzeichnis.** Das räumt ein
  `uv tool uninstall` weg; die Verknüpfung stünde danach ohne Symbol da.

**Die Rotation richtet sich nach dem Alter, nicht nach einer Anzahl**
(`services/backup_rotation.py`). Eine Anzahl im Kopf zu behalten wäre das Gegenteil
davon: Bei stündlicher Sicherung wären dreißig Stände gut einen Tag tief. Die
Anzahl ist die **Untergrenze** — die neuesten bleiben in jedem Fall, sonst räumte
eine längere Pause die letzte Sicherung weg.

**Automatische Sicherungen laufen über einen Zeitgeber im Hauptfenster**
(`_sichere_wenn_faellig`). Ob eine ansteht, entscheidet `backup.ist_faellig` am
Dateisystem — nicht an einem gemerkten Zeitpunkt: Der jüngste vorhandene Stand sagt,
wie lange es her ist, und das stimmt auch nach einem Neustart.

**Deinstallieren entfernt nur das Kommando, niemals Daten**
(`services/installation.deinstalliere`). Der Autostart-Eintrag zeigt auf das Kommando
und muss deshalb mit verschwinden — aber das macht die **Oberfläche**, nicht der
Dienst: Ein Eingriff ins System gehört hinter eine Ansage. Ein Test hält fest, dass
der Datenordner unangetastet bleibt; er taugt nur, wenn das vorgetäuschte `uv` das
Kommando auch wirklich entfernt, sonst kehrt die Funktion vorher zurück und der Test
besteht, ohne etwas geprüft zu haben.

**Der Hotkey-Listener läuft in einem eigenen Thread.** Von dort niemals direkt eine
Qt-Methode aufrufen — immer `QMetaObject.invokeMethod(..., Qt.ConnectionType.QueuedConnection)`
mit einem parameterlosen Slot.

**Auf macOS läuft der Hotkey über Quartz, nicht über pynput.** Das war ein
gemeldeter Fehler: pynput meldete „ok", löste aber nie aus. Die Ursache war, dass
die Modifikatortasten dort nicht als eigene Ereignisse ankommen — ein Beobachter,
der jede Taste protokolliert, sieht bei `⌘⌥T` nur das Zeichen `†` und zweimal einen
leeren Tastencode. Der Quartz-Beobachter liest die Modifikatortasten stattdessen aus
den Merkmalen des Ereignisses. Wer hier etwas ändert, sollte nachmessen:
`werkzeuge/durchlauf.py` und ein Test mit `osascript` zeigen sofort, ob es noch
auslöst. Windows und Linux behalten pynput.

**`QApplication.setQuitOnLastWindowClosed(False)`** ist gesetzt: Das Schließen des
Fensters legt es in den Tray. Beendet wird über `Hauptfenster.beenden()`.

**Der Zeichenstil ist Fusion, nicht die native macOS-Darstellung.** macOS zeichnet
die Reiterleiste im Erscheinungsbild des Systems und ignoriert dabei das Stylesheet;
im erzwungenen hellen Modus blieb ein dunkler Balken mit dunkler Schrift stehen.

**Keine festen Farben, wo Text betroffen ist.** Alles, was gelesen werden muss, kommt
aus der Palette oder aus `ui/styling.py` (`rasterfarbe`, `gedaempfte_farbe`), damit
heller und dunkler Modus beide funktionieren.

**Unter Linux mit Wayland ist kein globaler Hotkey möglich** (pynput ist X11-only und
wird dort still ignoriert). Das wird erkannt und ehrlich gemeldet, statt einen Hotkey
vorzugaukeln, der nicht auslöst.

**Auf macOS braucht der Hotkey die Bedienungshilfen-Freigabe.** Ohne sie wirft macOS
keinen Fehler — der Listener empfängt einfach nichts. Deshalb wird
`AXIsProcessTrusted()` abgefragt.
