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


def _mit_kontur(form, fuellung: str, kontur: str, breite: int = 2):
    """Gibt einer Form eine einfarbige Füllung mit andersfarbiger Kontur.

    **Warum das der robusteste Weg ist:** Die Menüleiste von macOS folgt seit
    Big Sur dem Hintergrundbild, nicht dem hellen oder dunklen Erscheinungsbild der
    Anwendung. Ein Symbol, das nur schwarz oder nur weiß ist, liegt deshalb je nach
    Schreibtischhintergrund falsch. Eine Form mit eigener Kontur trägt ihren
    Kontrast selbst mit sich und ist auf jedem Grund zu erkennen.

    Die Schablone von macOS (``setIsMask``) wäre der systemgerechte Weg, erwies sich
    hier aber als unbrauchbar: Sie stellte die Form als deckende Fläche dar.
    """
    from PySide6.QtGui import QColor, QImage

    breite_px, hoehe = form.width(), form.height()
    ergebnis = QImage(breite_px, hoehe, QImage.Format.Format_ARGB32)
    ergebnis.fill(QColor(0, 0, 0, 0))

    def ist_form(x: int, y: int) -> bool:
        if not (0 <= x < breite_px and 0 <= y < hoehe):
            return False
        return form.pixelColor(x, y).alpha() > 128

    # Erst die Kontur: alles im Umkreis der Form.
    konturfarbe = QColor(kontur)
    for y in range(hoehe):
        for x in range(breite_px):
            if ist_form(x, y):
                continue
            if any(
                ist_form(nx, ny)
                for nx in range(x - breite, x + breite + 1)
                for ny in range(y - breite, y + breite + 1)
            ):
                ergebnis.setPixelColor(x, y, konturfarbe)

    # Dann die Füllung darüber.
    fuellungsfarbe = QColor(fuellung)
    for y in range(hoehe):
        for x in range(breite_px):
            if ist_form(x, y):
                ergebnis.setPixelColor(x, y, fuellungsfarbe)

    return ergebnis


def _auf_leinwand(bild, kante: int):
    """Setzt ein Bild mittig auf eine quadratische Fläche der gewünschten Größe."""
    from PySide6.QtGui import QColor, QImage

    leinwand = QImage(kante, kante, QImage.Format.Format_ARGB32)
    leinwand.fill(QColor(0, 0, 0, 0))
    versatz = (kante - bild.width()) // 2
    for y in range(bild.height()):
        for x in range(bild.width()):
            ziel_x, ziel_y = x + versatz, y + versatz
            if 0 <= ziel_x < kante and 0 <= ziel_y < kante:
                leinwand.setPixelColor(ziel_x, ziel_y, bild.pixelColor(x, y))
    return leinwand


def _faerbe(bild, farbe: str):
    """Gibt allen deckenden Bildpunkten eine einheitliche Farbe."""
    from PySide6.QtGui import QColor, QImage

    ziel = QColor(farbe)
    ergebnis = QImage(bild.width(), bild.height(), QImage.Format.Format_ARGB32)
    ergebnis.fill(QColor(0, 0, 0, 0))
    for y in range(bild.height()):
        for x in range(bild.width()):
            if bild.pixelColor(x, y).alpha() > 128:
                ergebnis.setPixelColor(x, y, QColor(ziel.red(), ziel.green(), ziel.blue(), 255))
    return ergebnis


def _binaer(bild, schwelle: int = 110):
    """Setzt den Alphakanal auf ganz durchsichtig oder ganz deckend.

    Weiche Ränder entstehen beim Verkleinern und lassen die Form verschwimmen — in
    Menüleistengröße ist davon nichts mehr zu erkennen. **Die Farbe bleibt dabei
    erhalten**; nur die Deckkraft wird zweistufig.
    """
    from PySide6.QtGui import QColor, QImage

    ergebnis = QImage(bild.width(), bild.height(), QImage.Format.Format_ARGB32)
    ergebnis.fill(QColor(0, 0, 0, 0))

    for y in range(bild.height()):
        for x in range(bild.width()):
            farbe = bild.pixelColor(x, y)
            if farbe.alpha() >= schwelle:
                ergebnis.setPixelColor(
                    x, y, QColor(farbe.red(), farbe.green(), farbe.blue(), 255)
                )
    return ergebnis


def _verstaerke(bild, runden: int = 1, schwelle: int = 110):
    """Macht eine dünne Form kräftiger und entfernt weiche Ränder.

    Beim Verkleinern auf Menüleistengröße wird ein dünner Ring weichgezeichnet: Bei
    18 Punkten bleibt von der Kontur kaum noch etwas voll Deckendes übrig, und das
    Symbol wirkt wie ein verschwommener Fleck statt wie eine Stoppuhr.

    Zwei Schritte helfen: Die Form wird um ``runden`` Bildpunkte verbreitert, und
    anschließend wird der Alphakanal auf einen Schwellwert gelegt — halbdurchsichtige
    Ränder verschwinden, die Kontur steht wieder klar.
    """
    from PySide6.QtGui import QColor, QImage

    breite, hoehe = bild.width(), bild.height()

    def ist_form(x: int, y: int) -> bool:
        if not (0 <= x < breite and 0 <= y < hoehe):
            return False
        return bild.pixelColor(x, y).alpha() >= schwelle

    # Verdicken: Ein Bildpunkt gehört zur Form, wenn ein Nachbar dazugehört.
    verdickt = [[ist_form(x, y) for x in range(breite)] for y in range(hoehe)]
    for _ in range(runden):
        neu = [zeile[:] for zeile in verdickt]
        for y in range(hoehe):
            for x in range(breite):
                if verdickt[y][x]:
                    continue
                if any(
                    verdickt[ny][nx]
                    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
                    if 0 <= nx < breite and 0 <= ny < hoehe
                ):
                    neu[y][x] = True
        verdickt = neu

    ergebnis = QImage(breite, hoehe, QImage.Format.Format_ARGB32)
    ergebnis.fill(QColor(0, 0, 0, 0))
    for y in range(hoehe):
        for x in range(breite):
            if verdickt[y][x]:
                ergebnis.setPixelColor(x, y, QColor(0, 0, 0, 255))
    return ergebnis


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

    # Genau auf die Form zuschneiden, nicht auf ein Quadrat: Ein quadratischer
    # Zuschnitt ließe rechts und links Leerraum stehen, und das Symbol rückte in
    # der Menüleiste auffällig weit von seinen Nachbarn ab.
    breite = rechts - links + 1
    hoehe = unten - oben + 1

    ausschnitt = QImage(breite, hoehe, QImage.Format.Format_ARGB32)
    ausschnitt.fill(0)
    for y in range(hoehe):
        for x in range(breite):
            ausschnitt.setPixelColor(x, y, bild.pixelColor(links + x, oben + y))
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
    #
    # Jede Größe wird einzeln aufgebaut: erst hart rastern, dann die Kontur setzen.
    #
    # Die Kontur macht die Form auf hellem wie dunklem Grund sichtbar — nötig, weil
    # die Menüleiste von macOS dem Hintergrundbild folgt und nicht dem
    # Erscheinungsbild der Anwendung. Sie wird **nach** dem Verkleinern gesetzt und
    # wächst mit der Größe mit; vorher gerastert wäre sie in der kleinsten Fassung
    # ein Pixel breit und in der größten kaum noch zu sehen.
    #
    # Das harte Rastern wiederum verhindert weiche Ränder: In 18 Punkten würde der
    # dünne Ring sonst zu einem Fleck zerfließen.
    from PySide6.QtCore import Qt

    for kante in (18, 22, 36, 44, 66):
        # Auf ein Quadrat skalieren, auch wenn die Form dafür etwas breiter wird.
        # Eine Stoppuhr ist schmaler als hoch; bliebe das Seitenverhältnis erhalten,
        # stünde zwischen ihr und den Nachbarn sichtbar mehr Luft als zwischen den
        # übrigen Symbolen.
        gerastert = _binaer(
            ergebnis.scaled(
                kante,
                kante,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        # Bewusst **kein** zweiter Zuschnitt: Er würde die Form wieder auf ihr
        # Seitenverhältnis zurückstutzen, und genau das erzeugt den Abstand zu den
        # Nachbarn. Der schmale durchsichtige Saum, der beim Verkleinern entsteht,
        # entspricht dem Rand, den die übrigen Symbole der Leiste ebenfalls haben.
        # Zwei Fassungen derselben Form: schwarz für helle Menüleisten, weiß für
        # dunkle. Die Form nutzt die volle Höhe — eine Kontur gibt es nicht, also
        # braucht sie auch keinen Rand.
        #
        # Welche gilt, entscheidet der Modus des **Systems** und nicht der der
        # Anwendung: Die Menüleiste richtet sich nach dem Betriebssystem, und
        # deshalb müssen die Symbole dort mit den übrigen der Leiste
        # übereinstimmen. Siehe ui/symbole.tray_symbol.
        _faerbe(gerastert, "#000000").save(str(ziel / f"tray_hell_{kante}.png"), "PNG")
        _faerbe(gerastert, "#FFFFFF").save(str(ziel / f"tray_dunkel_{kante}.png"), "PNG")

    return ziel / "tray.png"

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
