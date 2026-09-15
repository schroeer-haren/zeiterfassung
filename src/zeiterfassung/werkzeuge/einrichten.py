"""Die Anwendung bauen und einrichten — ein Befehl für alle drei Systeme.

    uv run zeiterfassung-einrichten

Das ist der Weg für Nutzer. ``uv run zeiterfassung`` bleibt für die Entwicklung:
Dort läuft die Anwendung direkt aus dem Quelltext, ohne Bau.

Der Befehl tut vier Dinge, und die Reihenfolge ist Absicht:

1. **Bauen.** PyInstaller legt ein eigenständiges Programm an — mit Python, Qt
   und allen Abhängigkeiten darin. Danach braucht der Rechner weder uv noch
   Python.
2. **Ablegen.** Das Ergebnis kommt an einen festen Ort im Benutzerprofil, nicht
   in den Projektbaum: Verknüpfung und Autostart zeigen darauf, und beide müssen
   ein Programm finden, das liegen bleibt.
3. **Prüfen.** Das abgelegte Programm wird gestartet — mit dem Selbsttest, der
   seine Ausgabe auf der Konsole lässt. Ein Bau, der nie gestartet wurde, ist
   nicht geprüft: Fehlende Übersetzungen etwa fallen im Betrieb **still** aus,
   und fehlende Länderdaten erst, wenn jemand die Statistik öffnet.
4. **Eintragen.** Erst jetzt wird die Anwendung in die Suche des Systems
   eingetragen — der Eintrag zeigt auf das Programm, und das gibt es erst seit
   Schritt 2.

Bewusst **nicht** hier: das Aufräumen des Bauordners. Ein misslungener Bau lässt
sich damit nachsehen, und die paar hundert Megabyte sind es wert.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from zeiterfassung.konstanten import APP_NAME, BUNDLE_ID
from zeiterfassung.services import verknuepfung_inhalt

__all__ = [
    "BAUORDNER",
    "ZIELORDNER",
    "baue",
    "finde_projektordner",
    "main",
    "pruefe",
    "richte_ein",
]

#: Wo PyInstaller seine Zwischenstände ablegt. Im Projektbaum, damit ein
#: misslungener Bau nachgesehen werden kann.
BAUORDNER = "build"
ZIELORDNER = "dist"

#: Wie lange der Bau höchstens dauern darf. Der erste Bau einer PySide6-Anwendung
#: braucht auf einem langsamen Rechner einige Minuten; danach geht es schneller.
BAU_ZEITGRENZE_S = 900

#: Wie lange das gebaute Programm für den Selbsttest brauchen darf.
PRUEF_ZEITGRENZE_S = 120


def laufende_anwendung() -> int | None:
    """Die Nummer des Prozesses, der die Anwendung gerade ausführt — sonst ``None``.

    Erkannt wird sie an ihrer eigenen Sperrdatei: Sie legt beim Start eine an und
    entfernt sie beim Beenden. Ein Blick hinein verrät die Prozessnummer.

    **Warum das geprüft wird.** Ein Neubau bei laufender Anwendung macht die
    *laufende* kaputt, nicht die neue: PyInstaller liest seine Module bei Bedarf
    aus der Programmdatei nach, und die ist nach dem Ablegen eine andere. Danach
    scheitern nachgeladene Importe mit ``zlib.error`` — einer Meldung, die
    niemanden auf die Ursache schließen lässt. Genau das ist eingetreten.
    """
    sperre = Path(tempfile.gettempdir()) / f"{APP_NAME}.lock"
    try:
        inhalt = sperre.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    for zeile in inhalt.splitlines():
        zeile = zeile.strip()
        if not zeile.isdigit():
            continue
        nummer = int(zeile)
        if _prozess_laeuft(nummer):
            return nummer
    return None


def _prozess_laeuft(nummer: int) -> bool:
    """Sagt, ob es diesen Prozess noch gibt.

    Unter Windows gibt es kein Signal 0; dort bleibt die Frage unbeantwortet und
    die Antwort lautet „nein". Ein liegengebliebener Eintrag darf den Bau nicht
    blockieren — im schlimmsten Fall baut jemand bei laufender Anwendung, und das
    war auch vorher schon so.
    """
    if sys.platform == "win32":
        return False
    try:
        os.kill(nummer, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # läuft, gehört aber einem anderen Benutzer
    except OSError:
        return False
    return True


def finde_projektordner(start: Path | None = None) -> Path | None:
    """Der Ordner mit ``pyproject.toml`` und dem Bau-Rezept.

    Gesucht wird vom Ort dieser Datei aufwärts. Damit findet der Befehl das
    Projekt unabhängig davon, aus welchem Arbeitsverzeichnis er aufgerufen wird.
    """
    basis = start if start is not None else Path(__file__).resolve()
    for ordner in [basis, *basis.parents] if basis.is_dir() else basis.parents:
        if (ordner / "pyproject.toml").is_file() and (
            ordner / "verpackung" / "zeiterfassung.spec"
        ).is_file():
            return ordner
    return None


def baue(projekt: Path, *, still: bool = False) -> Path:
    """Baut das Programm und gibt den Pfad des Ergebnisses zurück.

    Wirft :class:`RuntimeError` mit der Ausgabe von PyInstaller, wenn der Bau
    scheitert — die Meldung ist das Einzige, was bei einem Fehlschlag weiterhilft.
    """
    rezept = projekt / "verpackung" / "zeiterfassung.spec"
    ziel = projekt / ZIELORDNER

    befehl = [
        sys.executable,
        "-m",
        "PyInstaller",
        str(rezept),
        "--noconfirm",
        "--distpath",
        str(ziel),
        "--workpath",
        str(projekt / BAUORDNER),
    ]

    print(f"Baue {APP_NAME} … (das dauert ein paar Minuten)")
    try:
        ergebnis = subprocess.run(
            befehl,
            cwd=projekt,
            capture_output=still,
            text=True,
            timeout=BAU_ZEITGRENZE_S,
        )
    except FileNotFoundError as fehler:
        raise RuntimeError(
            "PyInstaller ist nicht eingerichtet. Es gehört zu den "
            "Entwicklungsabhängigkeiten: uv sync --group dev"
        ) from fehler
    except subprocess.TimeoutExpired as fehler:
        raise RuntimeError(f"Der Bau hat zu lange gedauert ({BAU_ZEITGRENZE_S} s).") from fehler

    if ergebnis.returncode != 0:
        meldung = (ergebnis.stderr or ergebnis.stdout or "").strip()
        raise RuntimeError(f"Der Bau ist fehlgeschlagen:\n\n{meldung[-4000:]}")

    gebaut = ziel / (
        f"{APP_NAME}.app" if sys.platform == "darwin" else APP_NAME
    )
    if not gebaut.exists():
        raise RuntimeError(f"Der Bau lief durch, aber {gebaut} gibt es nicht.")
    return gebaut


def _enthaelt_daten(ziel: Path) -> Path | None:
    """Gibt den Datenordner zurück, wenn ``ziel`` er ist oder ihn enthält.

    Einrichten und Entfernen löschen den Programmordner vollständig. Unter Linux
    fiel er früher mit dem Datenordner zusammen; ein Neubau hätte Datenbank und
    Sicherungen mitgenommen. Die Pfade sind inzwischen getrennt — diese Prüfung
    ist die zweite Sicherung, falls sie je wieder zusammenfallen, etwa durch einen
    umgestellten Datenordner. Geprüft wird deshalb auch der aus ``config.json``.
    """
    from zeiterfassung import config, pfade

    standard = pfade.datenverzeichnis()
    kandidaten = [standard]
    try:
        kandidaten.append(config.effektives_datenverzeichnis(config.laden(), standard))
    except Exception:  # noqa: BLE001 — eine kaputte Konfiguration hebt den Schutz nicht auf
        pass

    ziel = ziel.resolve()
    for daten in kandidaten:
        daten = daten.resolve()
        if ziel == daten or ziel in daten.parents:
            return daten
    return None


def lege_ab(gebaut: Path, ziel: Path) -> Path:
    """Legt das gebaute Programm an seinen Platz und gibt den Pfad zurück.

    Eine vorhandene Fassung wird vorher entfernt: Lägen zwei daneben, könnte das
    System auf die alte stoßen — bei macOS an der gleichen Kennung.
    """
    daten = _enthaelt_daten(ziel)
    if daten is not None:
        raise RuntimeError(
            f"Das Programm soll nach {ziel} — dort liegt aber der Datenordner "
            f"({daten}). Beim Ablegen würde er gelöscht. Abgebrochen, nichts wurde "
            "verändert."
        )
    ziel.parent.mkdir(parents=True, exist_ok=True)
    if ziel.exists():
        shutil.rmtree(ziel)
    shutil.copytree(gebaut, ziel, symlinks=True)
    return ziel


def signiere(buendel: Path, *, plattform: str | None = None) -> bool:
    """Gibt dem Bündel eine Signatur mit **stabiler** Anforderung. (macOS)

    PyInstaller signiert von sich aus — ad-hoc. Damit hängt die Anforderung, die
    macOS an die Anwendung stellt, am **Hash** des Bündels. Der ändert sich bei
    jedem Neubau, und macOS hält die Anwendung danach für eine andere. Jede
    Entscheidung, die das System je für diese Anwendung getroffen hat, zeigt dann
    auf eine Fassung, die es nicht mehr gibt.

    Mit einer Anforderung, die an der **Kennung** statt am Hash hängt, bleibt die
    Anwendung über Neubauten hinweg dieselbe.

    Anlaß war der globale Hotkey: Er verlangte früher die Freigabe für die
    Bedienungshilfen, und die ging bei jedem Neubau verloren — ohne neue
    Nachfrage, während die Systemeinstellungen die Anwendung weiterhin als
    freigegeben anzeigten. Diese Freigabe braucht er inzwischen nicht mehr (siehe
    ``system/hotkey_carbon.py``); die stabile Kennung bleibt trotzdem richtig.

    Signiert wird von innen nach außen: erst die Programme im Bündel, zuletzt die
    Hülle. Umgekehrt würde die äußere Signatur durch die innere ungültig.

    Gibt zurück, ob signiert wurde. Auf anderen Systemen und ohne ``codesign``
    geschieht nichts — der Bau läuft trotzdem durch.
    """
    import sys as _sys

    gewaehlt = _sys.platform if plattform is None else plattform
    if gewaehlt != "darwin":
        return False

    codesign = shutil.which("codesign")
    if codesign is None:
        return False

    erfolg = True
    for teil in _mach_o_dateien(buendel):
        if not _rufe_codesign(codesign, teil):
            erfolg = False

    # Zuletzt die Hülle — mit der Anforderung, die den Neubau übersteht.
    if not _rufe_codesign(
        codesign,
        buendel,
        "--requirements",
        f'=designated => identifier "{BUNDLE_ID}"',
    ):
        erfolg = False
    return erfolg


def _mach_o_dateien(buendel: Path) -> list[Path]:
    """Alle ausführbaren Dateien im Bündel, innen zuerst.

    **Nicht** nach Endung gesucht: Die entscheidenden Dateien heißen
    ``QtCore`` oder ``Python`` — ohne Endung. Ein Filter auf ``*.dylib`` würde
    sie überspringen, und die Signatur wäre unvollständig.
    """
    gefunden: list[Path] = []
    for pfad in sorted(buendel.rglob("*")):
        if not pfad.is_file() or pfad.is_symlink():
            continue
        if _ist_mach_o(pfad):
            gefunden.append(pfad)

    # Tiefe zuerst: Was weiter unten liegt, wird vorher signiert.
    gefunden.sort(key=lambda p: len(p.parts), reverse=True)
    return gefunden


def _ist_mach_o(pfad: Path) -> bool:
    """Sagt, ob eine Datei ein ausführbares Programm für macOS ist."""
    try:
        ergebnis = subprocess.run(
            ["file", "-b", str(pfad)], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "Mach-O" in (ergebnis.stdout or "")


def _rufe_codesign(codesign: str, ziel: Path, *zusatz: str) -> bool:
    """Signiert ein Ziel und meldet, ob es geklappt hat."""
    try:
        ergebnis = subprocess.run(
            [codesign, "--force", "--sign", "-", *zusatz, str(ziel)],
            capture_output=True,
            text=True,
            timeout=300,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False

    if ergebnis.returncode != 0:
        return False
    return True


def pruefe(programm: Path, *, still: bool = False) -> str:
    """Führt den Selbsttest des abgelegten Programms aus.

    Der Selbsttest prüft genau die Dinge, die im Bündel fehlen können und im
    Betrieb **still** ausfallen: die Paketdaten, die Feiertage samt Übersetzungen
    und die Qt-Anbindung. Gibt die Ausgabe zurück; wirft bei einem Fehlschlag.
    """
    try:
        ergebnis = subprocess.run(
            [str(programm), "--selbsttest"],
            capture_output=True,
            text=True,
            timeout=PRUEF_ZEITGRENZE_S,
        )
    except OSError as fehler:
        raise RuntimeError(f"Das Programm ließ sich nicht starten: {fehler}") from fehler
    except subprocess.TimeoutExpired as fehler:
        raise RuntimeError("Der Selbsttest hat nicht geantwortet.") from fehler

    ausgabe = (ergebnis.stdout or "") + (ergebnis.stderr or "")
    if ergebnis.returncode != 0:
        raise RuntimeError(f"Der Selbsttest hat Fehler gemeldet:\n\n{ausgabe.strip()}")
    return ausgabe


def richte_ein(*, projekt: Path | None = None) -> int:
    """Der vollständige Weg: bauen, ablegen, prüfen, eintragen."""
    projekt = projekt or finde_projektordner()
    if projekt is None:
        print(
            "Der Projektordner ließ sich nicht finden. Der Befehl gehört in den "
            "Ordner mit der pyproject.toml.",
            file=sys.stderr,
        )
        return 1

    laufend = laufende_anwendung()
    if laufend is not None:
        print(
            f"Die Anwendung läuft gerade (Prozess {laufend}). Bitte zuerst beenden —\n"
            "ein Neubau bei laufender Anwendung macht sie kaputt: Sie liest ihre\n"
            "Module aus der Programmdatei nach, und die wird dabei ausgetauscht.\n"
            "Danach scheitern nachgeladene Importe mit einer unverständlichen\n"
            "Meldung. Die neue Fassung ist davon nicht betroffen, die laufende schon.",
            file=sys.stderr,
        )
        return 1

    try:
        gebaut = baue(projekt)
        ziel = verknuepfung_inhalt.programmpfad()
        print(f"Lege ab unter {ziel} …")
        lege_ab(gebaut, ziel)

        # Signieren **vor** dem Prüfen: Der Selbsttest startet das Programm, und
        # macOS hätte an einem unsignierten Bündel auf Apple Silicon ohnehin
        # etwas auszusetzen.
        if signiere(ziel):
            print("Signiert — das Bündel behält damit über Neubauten dieselbe Kennung.")

        programm = verknuepfung_inhalt.ausfuehrbar(ziel)
        print("Prüfe das Ergebnis …")
        pruefe(programm)
    except RuntimeError as fehler:
        print(f"\n{fehler}", file=sys.stderr)
        return 1

    print("\nEintragen in die Suche des Systems …")
    try:
        from zeiterfassung.system.verknuepfung import backend

        backend().richte_ein(programm)
    except Exception as fehler:  # noqa: BLE001 — der Rest ist trotzdem fertig
        print(
            f"Der Eintrag in der Suche hat nicht geklappt: {fehler}\n"
            f"Die Anwendung ist trotzdem eingerichtet und liegt unter:\n  {ziel}",
            file=sys.stderr,
        )
        return 1

    print(f"\nFertig. {APP_NAME} liegt unter:\n  {ziel}")
    print("Sie lässt sich jetzt über die Suche des Systems starten.")
    return 0


def entferne(*, frage=None) -> int:
    """Nimmt die Anwendung wieder weg — **die erfassten Daten bleiben**.

    Das ist der wichtigste Satz dieser Funktion. Wer die Anwendung entfernt, will
    sie loswerden, nicht seine Arbeitszeit über Monate. Der Datenordner wird
    deshalb nicht angefasst; am Ende steht, wo er liegt.

    Entfernt wird in dieser Reihenfolge:

    1. **Der Autostart** — er zeigt auf das Programm und liefe sonst bei jeder
       Anmeldung ins Leere.
    2. **Der Sucheintrag** — sonst bliebe in Spotlight, im Startmenü oder in der
       Anwendungsübersicht ein Eintrag stehen, der beim Anklicken nichts tut.
    3. **Das Programm selbst.**

    ``frage`` ist für die Oberfläche da: Sie kann vorher eine Rückfrage stellen
    und mit ``False`` abbrechen.
    """
    if frage is not None and not frage():
        return 1

    from zeiterfassung.pfade import datenverzeichnis

    schritte: list[str] = []
    fehler: list[str] = []

    # 1. Autostart
    try:
        from zeiterfassung.system.autostart import backend as autostart_backend

        dienst = autostart_backend()
        if dienst.ist_aktiv():
            dienst.deaktiviere()
            schritte.append("Automatischer Start abgeschaltet")
    except Exception as grund:  # noqa: BLE001 — jeder Schritt für sich
        fehler.append(f"Autostart: {grund}")

    # 2. Sucheintrag
    try:
        from zeiterfassung.system.verknuepfung import backend as verknuepfung_backend

        verknuepfung_backend().entferne()
        schritte.append("Eintrag aus der Suche entfernt")
    except Exception as grund:  # noqa: BLE001
        fehler.append(f"Sucheintrag: {grund}")

    # 3. Das Programm
    ziel = verknuepfung_inhalt.programmpfad()
    geschuetzt = _enthaelt_daten(ziel)
    try:
        if geschuetzt is not None:
            fehler.append(
                f"Programm: {ziel} enthält den Datenordner ({geschuetzt}) und wurde "
                "deshalb nicht gelöscht."
            )
        elif ziel.exists():
            shutil.rmtree(ziel)
            schritte.append(f"Programm entfernt: {ziel}")
    except OSError as grund:
        fehler.append(f"Programm: {grund}")

    for schritt in schritte:
        print(f"  {schritt}")

    daten = datenverzeichnis()
    print()
    print("Die erfassten Daten sind unberührt geblieben und liegen unter:")
    print(f"  {daten}")
    print()
    print("Sollen auch sie weg, diesen Ordner von Hand löschen. Mit ihm")
    print("verschwinden auch die Sicherungen im Unterordner „backups“.")

    if fehler:
        print()
        for eintrag in fehler:
            print(f"Nicht geklappt — {eintrag}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    """``zeiterfassung-einrichten`` — bauen und einrichten."""
    parser = argparse.ArgumentParser(
        prog="zeiterfassung-einrichten",
        description=f"{APP_NAME} bauen und als Programm einrichten",
    )
    parser.parse_args(argv)
    return richte_ein()


def main_deinstallieren(argv: list[str] | None = None) -> int:
    """``zeiterfassung-deinstallieren`` — wieder entfernen.

    Getrennt vom Einrichten, obwohl beide dasselbe Modul bewohnen: Wer
    deinstallieren will, soll nicht versehentlich einen Bau anstoßen.
    """
    parser = argparse.ArgumentParser(
        prog="zeiterfassung-deinstallieren",
        description=f"{APP_NAME} wieder entfernen (die Daten bleiben erhalten)",
    )
    parser.parse_args(argv)
    return entferne()


if __name__ == "__main__":
    raise SystemExit(main())
