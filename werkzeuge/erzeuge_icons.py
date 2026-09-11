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

    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
