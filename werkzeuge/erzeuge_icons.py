"""Erzeugt aus dem Originallogo alle benoetigten Symbolgroessen.

Ein einziges Bild in der richtigen Groesse reicht nicht: Betriebssystem und
Oberflaeche verlangen je nach Zusammenhang ganz verschiedene Aufloesungen — ein
16 Pixel kleines Fenstersymbol, ein 32 Pixel grosses fuer die Menueleiste, bis zu
1024 Pixel fuer die App-Ablage. Wird stattdessen ein grosses Bild verkleinert,
rechnet die Oberflaeche bei jedem Zeichnen herunter und das Ergebnis wirkt unscharf.

Aufruf::

    uv run python werkzeuge/erzeuge_icons.py quelldatei.png

Das Skript legt die Rasterungen unter ``src/zeiterfassung/ressourcen/`` ab und
erzeugt zusaetzlich ``icon.icns`` (macOS) und ``icon.ico`` (Windows).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

#: Alle Groessen, die gerastert werden. Klein beginnend, weil manche
#: Betriebssysteme genau diese erwarten.
GROESSEN = (16, 24, 32, 48, 64, 128, 256, 512, 1024)

#: Groessen, die in eine .ico-Datei fuer Windows wandern.
ICO_GROESSEN = (16, 24, 32, 48, 64, 128, 256)

RESSOURCEN = Path(__file__).resolve().parent.parent / "src" / "zeiterfassung" / "ressourcen"


def _lade_bild(quelle: Path):
    """Laedt das Quellbild ueber Qt — das kann PNG, JPG und SVG gleichermassen."""
    from PySide6.QtGui import QImage, QImageReader

    leser = QImageReader(str(quelle))
    leser.setAutoTransform(True)
    bild = leser.read()
    if bild.isNull():
        raise SystemExit(
            f"Das Bild {quelle} liess sich nicht lesen.\n"
            f"Grund: {leser.errorString()}"
        )
    return bild


def _rastere(bild, kante: int):
    """Skaliert das Bild auf eine quadratische Kantenlaenge."""
    from PySide6.QtCore import Qt

    return bild.scaled(
        kante,
        kante,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def erzeuge_pngs(bild, ziel: Path) -> list[Path]:
    """Schreibt je Groesse eine PNG-Datei."""
    geschrieben = []
    for kante in GROESSEN:
        gerastert = _rastere(bild, kante)
        datei = ziel / f"icon_{kante}.png"
        if not gerastert.save(str(datei), "PNG"):
            raise SystemExit(f"{datei} konnte nicht geschrieben werden.")
        geschrieben.append(datei)

    # Die groesste Fassung zusaetzlich unter einem festen Namen, damit die
    # Anwendung sie ohne Kenntnis der Groessen laden kann.
    _rastere(bild, 256).save(str(ziel / "icon.png"), "PNG")
    geschrieben.append(ziel / "icon.png")
    return geschrieben


def erzeuge_icns(quelldatei: Path, ziel: Path) -> bool:
    """Baut ein macOS-Symbilsatz-Archiv (.icns).

    Nutzt das Werkzeug ``iconutil``, das zu macOS gehoert. Auf anderen Systemen
    wird der Schritt uebersprungen — dort wird die Datei nicht gebraucht.
    """
    if sys.platform != "darwin" or shutil.which("iconutil") is None:
        return False

    bild = _lade_bild(quelldatei)
    with tempfile.TemporaryDirectory() as ordner:
        iconset = Path(ordner) / "icon.iconset"
        iconset.mkdir()

        # macOS erwartet ein bestimmtes Namensschema; die 2x-Fassungen sind die
        # doppelt aufgeloesten Varianten fuer Bildschirme mit hoher Pixeldichte.
        for kante in (16, 32, 128, 256, 512):
            _rastere(bild, kante).save(str(iconset / f"icon_{kante}x{kante}.png"), "PNG")
            _rastere(bild, kante * 2).save(
                str(iconset / f"icon_{kante}x{kante}@2x.png"), "PNG"
            )

        ergebnis = subprocess.run(
            ["iconutil", "--convert", "icns", str(iconset), "--output", str(ziel)],
            capture_output=True,
            text=True,
        )
        if ergebnis.returncode != 0:
            print(f"iconutil meldete: {ergebnis.stderr.strip()}", file=sys.stderr)
            return False
    return True


def erzeuge_ico(bild, ziel: Path) -> bool:
    """Schreibt eine Windows-Symboldatei mit mehreren Groessen darin."""
    from PySide6.QtGui import QImage

    # Qt kann nur ein Bild je Datei schreiben; fuer mehrere Groessen in einer .ico
    # wird daher von Hand geschrieben.
    bilder = [_rastere(bild, kante).convertToFormat(QImage.Format.Format_ARGB32) for kante in ICO_GROESSEN]

    eintraege = []
    daten = b""
    versatz = 6 + 16 * len(bilder)

    for gerastert in bilder:
        kante = gerastert.width()
        # PNG-kodierte Eintraege sind auch in .ico zulaessig und seit Vista ueblich.
        puffer = _als_png_bytes(gerastert)
        eintraege.append((kante, puffer))
        daten += puffer
        _ = versatz
        versatz += len(puffer)

    kopf = bytearray()
    kopf += (0).to_bytes(2, "little")  # reserviert
    kopf += (1).to_bytes(2, "little")  # Typ: Symbol
    kopf += len(bilder).to_bytes(2, "little")

    versatz = 6 + 16 * len(bilder)
    verzeichnis = bytearray()
    for (kante, puffer), gerastert in zip(eintraege, bilder):
        breite = 0 if kante >= 256 else kante
        hoehe = 0 if kante >= 256 else kante
        verzeichnis += bytes([breite, hoehe, 0, 0])
        verzeichnis += (1).to_bytes(2, "little")  # Ebenen
        verzeichnis += (32).to_bytes(2, "little")  # Bittiefe
        verzeichnis += len(puffer).to_bytes(4, "little")
        verzeichnis += versatz.to_bytes(4, "little")
        versatz += len(puffer)

    ziel.write_bytes(bytes(kopf + verzeichnis) + daten)
    return True


def _schneide_zu(bild):
    """Entfernt durchsichtige Ränder.

    Das Logo hat reichlich Rand um die Uhr — er gehört zum Bild, nicht zur Form. Ohne
    diesen Schnitt füllt die Uhr nur etwa zwei Drittel der Fläche, und in der
    Menüleiste wirkt das Symbol dadurch auffällig klein.
    """
    from PySide6.QtGui import QImage

    links, oben = bild.width(), bild.height()
    rechts = unten = -1

    for y in range(bild.height()):
        for x in range(bild.width()):
            if bild.pixelColor(x, y).alpha() > 0:
                links = min(links, x)
                oben = min(oben, y)
                rechts = max(rechts, x)
                unten = max(unten, y)

    if rechts < links or unten < oben:
        return bild

    # Quadratisch zuschneiden, damit die Form beim Rastern nicht verzerrt wird.
    breite = rechts - links + 1
    hoehe = unten - oben + 1
    kante = max(breite, hoehe)
    mitte_x = (links + rechts) // 2
    mitte_y = (oben + unten) // 2

    ausschnitt = QImage(kante, kante, QImage.Format.Format_ARGB32)
    ausschnitt.fill(0)
    for y in range(kante):
        quelle_y = mitte_y - kante // 2 + y
        if not 0 <= quelle_y < bild.height():
            continue
        for x in range(kante):
            quelle_x = mitte_x - kante // 2 + x
            if 0 <= quelle_x < bild.width():
                ausschnitt.setPixelColor(x, y, bild.pixelColor(quelle_x, quelle_y))
    return ausschnitt


def erzeuge_silhouette(bild, ziel: Path) -> Path:
    """Leitet aus dem farbigen Logo die einfarbige Fassung für die Menüleiste ab.

    Die Menüleiste von macOS zeigt Symbole einfarbig: Sie behandelt ein Bild als
    Schablone und färbt es passend zum hellen oder dunklen Erscheinungsbild ein. Ein
    farbiges Bild wirkt dort als Fremdkörper — und ein Logo mit blauem Hintergrund
    ist auf der blauen Leiste schlicht nicht zu erkennen.

    **Die Schwierigkeit:** Im Logo sind der Uhrring und das Zifferblatt beide weiß.
    Nimmt man einfach alles Helle, verschmilzt beides zu einem schwarzen Klumpen, in
    dem nichts mehr zu erkennen ist. Die beiden lassen sich aber unterscheiden: Der
    Ring hängt mit den Knöpfen zusammen und berührt den Hintergrund, das Zifferblatt
    ist durch den blauen Zwischenraum davon getrennt.

    Deshalb wird vom Rand aus geflutet: Was dabei über helle Bildpunkte erreichbar
    ist, gehört zum Gehäuse. Was übrig bleibt, ist das Zifferblatt und wird
    durchsichtig. Der grüne Haken kommt von Hand dazu — er liegt mitten im
    Zifferblatt und wäre sonst verloren.
    """
    from PySide6.QtGui import QColor, QImage

    breite, hoehe = bild.width(), bild.height()

    # Drei Merker je Bildpunkt: hell (Gehäuse oder Zifferblatt), Haken, sonst.
    hell = [[False] * breite for _ in range(hoehe)]
    haken = [[False] * breite for _ in range(hoehe)]

    for y in range(hoehe):
        for x in range(breite):
            farbe = bild.pixelColor(x, y)
            rot, gruen, blau = farbe.red(), farbe.green(), farbe.blue()
            if gruen > 110 and rot < 130 and blau < 150:
                haken[y][x] = True
            elif rot > 150 and gruen > 150 and blau > 150:
                hell[y][x] = True

    def flute(start, gehoert_dazu, erlaubt) -> None:
        """Markiert alle zusammenhängenden Bildpunkte ab ``start``."""
        stapel = list(start)
        while stapel:
            x, y = stapel.pop()
            if not (0 <= x < breite and 0 <= y < hoehe):
                continue
            if gehoert_dazu[y][x] or not erlaubt(x, y):
                continue
            gehoert_dazu[y][x] = True
            stapel.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))

    # Erst den Außenbereich bestimmen: alles, was vom Rand aus über nicht-helle
    # Bildpunkte erreichbar ist — der blaue Hintergrund und die schwarzen Ecken.
    aussen = [[False] * breite for _ in range(hoehe)]
    rand = (
        [(x, 0) for x in range(breite)]
        + [(x, hoehe - 1) for x in range(breite)]
        + [(0, y) for y in range(hoehe)]
        + [(breite - 1, y) for y in range(hoehe)]
    )
    flute(rand, aussen, lambda x, y: not hell[y][x] and not haken[y][x])

    # Von dort aus über helle Bildpunkte: Das erreicht den Ring und die Knöpfe —
    # aber nicht das Zifferblatt, weil dazwischen der blaue Zwischenraum liegt.
    #
    # Gestartet wird bei den **hellen Nachbarn** der Außenfläche, nicht bei den
    # Außenpunkten selbst: Diese sind ja gerade nicht hell und würden von der
    # Erlaubnisprüfung sofort abgewiesen.
    gehoert_zum_gehaeuse = [[False] * breite for _ in range(hoehe)]
    angrenzend: list[tuple[int, int]] = []
    for y in range(hoehe):
        for x in range(breite):
            if not aussen[y][x]:
                continue
            for nachbar_x, nachbar_y in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nachbar_x < breite and 0 <= nachbar_y < hoehe:
                    if hell[nachbar_y][nachbar_x]:
                        angrenzend.append((nachbar_x, nachbar_y))

    flute(angrenzend, gehoert_zum_gehaeuse, lambda x, y: hell[y][x])

    ergebnis = QImage(breite, hoehe, QImage.Format.Format_ARGB32)
    ergebnis.fill(QColor(0, 0, 0, 0))
    durchsichtig = QColor(0, 0, 0, 0)
    deckend = QColor(0, 0, 0, 255)

    for y in range(hoehe):
        for x in range(breite):
            sichtbar = haken[y][x] or gehoert_zum_gehaeuse[y][x]
            ergebnis.setPixelColor(x, y, deckend if sichtbar else durchsichtig)

    # Auf den Inhalt zuschneiden, damit die Form die volle Höhe ausnutzt.
    ergebnis = _schneide_zu(ergebnis)

    # -- macOS: Schablone ----------------------------------------------------
    #
    # Die Menüleiste färbt ein solches Bild selbst ein — schwarz im hellen, weiß im
    # dunklen Erscheinungsbild. Voraussetzung ist der Namenszusatz „Template";
    # macOS erkennt daran, dass es sich um eine Schablone handelt und nicht um ein
    # farbiges Bild. Ohne ihn bliebe das Symbol immer schwarz und wäre im dunklen
    # Erscheinungsbild nicht zu erkennen.
    _rastere(ergebnis, 18).save(str(ziel / "trayTemplate.png"), "PNG")
    _rastere(ergebnis, 36).save(str(ziel / "trayTemplate@2x.png"), "PNG")
    _rastere(ergebnis, 54).save(str(ziel / "trayTemplate@3x.png"), "PNG")

    # -- Windows und Linux: helle Fassung ------------------------------------
    #
    # Dort gibt es keine Schablonen. Taskleiste und Infobereich sind meist dunkel,
    # ein schwarzes Symbol ginge darin unter. Deshalb dieselbe Form in Weiß.
    hell = QImage(ergebnis.width(), ergebnis.height(), QImage.Format.Format_ARGB32)
    hell.fill(QColor(0, 0, 0, 0))
    for y in range(ergebnis.height()):
        for x in range(ergebnis.width()):
            if ergebnis.pixelColor(x, y).alpha() > 0:
                hell.setPixelColor(x, y, QColor(255, 255, 255, 255))

    for kante in (16, 22, 24, 32, 44, 48, 64):
        _rastere(hell, kante).save(str(ziel / f"tray_hell_{kante}.png"), "PNG")
    _rastere(hell, 24).save(str(ziel / "tray_hell.png"), "PNG")

    return ziel / "trayTemplate.png"


def _als_png_bytes(bild) -> bytes:
    """Kodiert ein QImage als PNG und gibt die Rohdaten zurueck."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    speicher = QByteArray()
    puffer = QBuffer(speicher)
    puffer.open(QIODevice.OpenModeFlag.WriteOnly)
    bild.save(puffer, "PNG")
    puffer.close()
    return bytes(speicher)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2

    quelle = Path(argv[1]).expanduser()
    if not quelle.exists():
        print(f"Die Datei {quelle} gibt es nicht.", file=sys.stderr)
        return 1

    # Qt ohne Fenster: Zum blossen Umrechnen von Bildern genuegt die Anwendung
    # ohne Oberflaeche, und auf einem Rechner ohne Bildschirm laeuft es trotzdem.
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance() or QGuiApplication([])

    RESSOURCEN.mkdir(parents=True, exist_ok=True)
    bild = _lade_bild(quelle)

    geschrieben = erzeuge_pngs(bild, RESSOURCEN)
    print(f"{len(geschrieben)} PNG-Dateien geschrieben nach {RESSOURCEN}")

    if erzeuge_icns(quelle, RESSOURCEN / "icon.icns"):
        print("icon.icns erzeugt")
    else:
        print("icon.icns uebersprungen (nur unter macOS mit iconutil)")

    if erzeuge_ico(bild, RESSOURCEN / "icon.ico"):
        print("icon.ico erzeugt")

    silhouette = erzeuge_silhouette(bild, RESSOURCEN)
    print(f"Menüleisten-Symbol erzeugt: {silhouette.name}")

    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
