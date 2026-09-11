"""Die Anwendung als Kommando einrichten.

Wird die Zeiterfassung mit ``uv run zeiterfassung`` aus dem Quellordner gestartet,
existiert sie nur für diese eine Sitzung: kein Eintrag im Suchpfad, und damit auch
kein automatischer Start — der Anmeldung fehlt der Pfad, aus dem sie kommen soll.

Diese Stelle schließt die Lücke: Sie erkennt, ob die Anwendung als Kommando
eingerichtet ist, kann das nachholen und anschließend die eingerichtete Fassung
starten. Danach kann sich der Aufrufer beenden; die neue Fassung übernimmt, und
die Einrichtung läuft dort weiter.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

#: Name des Kommandos, unter dem die Anwendung im Suchpfad steht.
KOMMANDONAME = "zeiterfassung"


def laeuft_aus_quellordner() -> bool:
    """Sagt, ob die Anwendung aus dem Quellordner läuft statt aus einer Installation.

    Unterschieden wird am Ort des Pakets: Liegt es in ``site-packages``, wurde es
    eingerichtet; liegt es in einem ``src``-Ordner, läuft es direkt aus den Quellen.
    """
    paket = Path(__file__).resolve()
    return "site-packages" not in paket.parts


def quellordner() -> Path | None:
    """Der Ordner mit der ``pyproject.toml`` — die Quelle für die Installation.

    Vom Paket aus wird aufwärts gesucht, bis eine ``pyproject.toml`` auftaucht.
    Damit findet die Stelle den Ordner unabhängig davon, wie tief das Paket liegt.
    """
    for ordner in Path(__file__).resolve().parents:
        if (ordner / "pyproject.toml").is_file():
            return ordner
    return None


def kommandopfade() -> tuple[Path, ...]:
    """Wo das eingerichtete Kommando liegen kann.

    ``uv tool`` legt seine Programme in ``~/.local/bin`` ab — unter Windows mit der
    Endung ``.exe``.
    """
    bin_ordner = Path.home() / ".local" / "bin"
    return (
        bin_ordner / f"{KOMMANDONAME}.exe",
        bin_ordner / KOMMANDONAME,
    )


def finde_kommando() -> Path | None:
    """Das eingerichtete Kommando, falls es eines gibt."""
    for pfad in kommandopfade():
        if pfad.is_file():
            return pfad
    return None


def ist_eingerichtet() -> bool:
    """Sagt, ob die Anwendung als Kommando eingerichtet ist."""
    return finde_kommando() is not None


def installiere() -> str | None:
    """Richtet die Anwendung als Kommando ein.

    Gibt ``None`` zurück, wenn es geklappt hat — sonst eine deutsche Meldung mit der
    Ursache. Der Aufruf kann einige Sekunden dauern: Abhängigkeiten werden geprüft
    und das Kommando angelegt.
    """
    quelle = quellordner()
    if quelle is None:
        return (
            "Der Quellordner ließ sich nicht finden. Die Anwendung lässt sich von "
            "Hand einrichten: uv tool install ."
        )

    try:
        ergebnis = subprocess.run(
            # ``--reinstall`` ist nicht überflüssig neben ``--force``: Gemessen
            # lieferte ``--force`` allein nach einer Änderung am Quelltext weiterhin
            # die alte Fassung aus dem Cache. Die Anwendung lief dann mit Code von
            # vor Stunden — und man sucht den Fehler in den falschen Dateien.
            ["uv", "tool", "install", "--force", "--reinstall", str(quelle)],
            capture_output=True,
            text=True,
            timeout=300,
        )
    except FileNotFoundError:
        return (
            "Das Werkzeug „uv“ wurde nicht gefunden. Ohne es lässt sich die "
            "Anwendung nicht einrichten."
        )
    except subprocess.TimeoutExpired:
        return "Die Einrichtung hat zu lange gedauert und wurde abgebrochen."

    if ergebnis.returncode != 0:
        meldung = (ergebnis.stderr or ergebnis.stdout or "").strip()
        return meldung or "Die Einrichtung ist fehlgeschlagen."

    if not ist_eingerichtet():
        return (
            "Die Einrichtung lief durch, aber das Kommando wurde nicht gefunden. "
            "Bitte nachsehen unter: " + str(kommandopfade()[0].parent)
        )
    return None


def deinstalliere() -> str | None:
    """Entfernt das eingerichtete Kommando wieder.

    Entfernt wird **nur das Kommando**. Die erfassten Daten bleiben, wo sie sind —
    sie liegen im Nutzerverzeichnis und haben mit der Installation nichts zu tun.
    Wer die Anwendung loswerden will, will damit nicht seine Zeiten verlieren.

    Ein etwaiger Autostart-Eintrag wird hier **nicht** angefasst: Er zeigt auf das
    Kommando, das gerade verschwindet, und muss deshalb mit verschwinden — aber das
    ist ein Eingriff ins System, den die Oberfläche vorher ansagt. Diese Stelle
    bleibt auf das beschränkt, was ihr Name sagt.

    Gibt ``None`` zurück, wenn es geklappt hat — sonst eine deutsche Meldung mit der
    Ursache.
    """
    if not ist_eingerichtet():
        return "Die Anwendung ist nicht eingerichtet — es gibt nichts zu entfernen."

    try:
        ergebnis = subprocess.run(
            ["uv", "tool", "uninstall", KOMMANDONAME],
            capture_output=True,
            text=True,
            timeout=300,
        )
    except FileNotFoundError:
        return (
            "Das Werkzeug „uv“ wurde nicht gefunden. Ohne es lässt sich die "
            "Anwendung nicht entfernen."
        )
    except subprocess.TimeoutExpired:
        return "Das Entfernen hat zu lange gedauert und wurde abgebrochen."

    if ergebnis.returncode != 0:
        meldung = (ergebnis.stderr or ergebnis.stdout or "").strip()
        return meldung or "Das Entfernen ist fehlgeschlagen."

    # Nachsehen statt glauben: Meldet uv Erfolg, ohne dass das Kommando verschwindet,
    # stünde die Einstellungsseite danach im falschen Zustand.
    if finde_kommando() is not None:
        return (
            "uv meldet Erfolg, aber das Kommando ist noch vorhanden. Bitte nachsehen "
            "unter: " + str(kommandopfade()[0].parent)
        )
    return None


def richte_verknuepfung_ein() -> str | None:
    """Trägt die Anwendung in die Suche des Systems ein.

    Ein Kommando im Suchpfad findet keine Systemsuche: Spotlight durchsucht seinen
    Index, Windows das Startmenü, GNOME die Anwendungsübersicht — ``~/.local/bin``
    kommt in keinem davon vor. Erst der Eintrag macht aus dem Kommando ein Programm,
    das man findet.

    Gibt ``None`` zurück, wenn es geklappt hat — sonst eine deutsche Meldung. Ein
    Fehlschlag ist kein Beinbruch: Die Anwendung bleibt über ihr Kommando startbar.
    """
    kommando = finde_kommando()
    if kommando is None:
        return "Es ist kein eingerichtetes Kommando vorhanden."

    try:
        from zeiterfassung.system.verknuepfung import backend

        backend().richte_ein(kommando)
    except Exception as fehler:  # noqa: BLE001 — jede Ursache soll sichtbar werden
        return f"Der Eintrag in der Suche ließ sich nicht anlegen: {fehler}"
    return None


def entferne_verknuepfung() -> str | None:
    """Nimmt die Anwendung wieder aus der Suche des Systems heraus."""
    try:
        from zeiterfassung.system.verknuepfung import backend

        backend().entferne()
    except Exception as fehler:  # noqa: BLE001
        return f"Der Eintrag in der Suche ließ sich nicht entfernen: {fehler}"
    return None


def ist_verknuepft() -> bool:
    """Sagt, ob die Anwendung in der Suche des Systems steht.

    Gefragt wird das System, nicht eine Einstellung — wer das Bündel von Hand
    gelöscht hat, soll das in den Einstellungen sehen.
    """
    try:
        from zeiterfassung.system.verknuepfung import backend

        return backend().ist_eingerichtet()
    except Exception:  # noqa: BLE001 — auf unbekannten Systemen still bleiben
        return False


def beschreibe_verknuepfung() -> str:
    """Wie der Eintrag heißt — in der Sprache des jeweiligen Systems."""
    try:
        from zeiterfassung.system.verknuepfung import backend

        return backend().beschreibung
    except Exception:  # noqa: BLE001
        return "Auf diesem System nicht verfügbar"


def starte_eingerichtete() -> str | None:
    """Startet die eingerichtete Fassung als eigenständigen Prozess.

    Der Aufrufer sollte sich danach beenden: Zwei Instanzen würden sich um dieselbe
    Datenbank streiten, und die Sperre ließe ohnehin nur eine zu.

    Gibt ``None`` zurück, wenn der Start gelungen ist — sonst eine Meldung.
    """
    kommando = finde_kommando()
    if kommando is None:
        return "Es ist kein eingerichtetes Kommando vorhanden."

    try:
        subprocess.Popen(
            [str(kommando)],
            # Vom aufrufenden Prozess lösen: Sonst bliebe die neue Fassung am alten
            # hängen und würde mit ihm beendet.
            start_new_session=True,
            # Kein Konsolenfenster unter Windows.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0,
        )
    except OSError as fehler:
        return f"Die eingerichtete Fassung ließ sich nicht starten: {fehler}"
    return None
