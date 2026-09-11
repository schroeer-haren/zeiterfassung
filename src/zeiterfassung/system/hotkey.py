"""Globales Tastenkürzel: holt das Fenster nach vorn und zeigt den heutigen Tag.

Der Dienst ist eine Zugabe — ohne ihn bleibt alles über Menü und Fenster
erreichbar. Er kann deshalb jederzeit abgeschaltet werden (``setze("")``), ohne
dass etwas fehlt.

**Zwei Wege, je nach System.** Auf Windows und Linux wird ``pynput`` benutzt. Auf
macOS dagegen ein unmittelbarer Beobachter über ``Quartz`` (:class:`QuartzHotkey`)
— aus zwei Gründen, die beide gemessen wurden:

1. ``pynput`` verwirft **injizierte** Ereignisse (``GlobalHotKeys._on_press``
   beginnt mit ``if not injected``). Ein Kürzel lässt sich damit nicht einmal
   automatisch prüfen.
2. Auf macOS verändert die Wahltaste das Zeichen: ``Alt+T`` ergibt ``†``, und
   die Modifikatortasten kommen nicht als eigene Ereignisse an. Ein Beobachter,
   der die Merkmale des Ereignisses ausliest, kennt dieses Problem nicht.

Mit dem Quartz-Weg wurde ``Ctrl+Alt+T`` nachweislich ausgelöst — mit dem
pynput-Weg nicht, obwohl beide „ok" meldeten. Genau deshalb gibt es
:func:`backend_fuer`.

**Die Thread-Grenze ist der kritischste Punkt dieses Moduls.** Beide Beobachter
laufen in einem eigenen Thread. Aus diesem Thread heraus darf **niemals** direkt
eine Qt-Methode aufgerufen oder ein Signal eines GUI-Objekts ausgesendet werden —
Qt ist nicht threadsicher, und solche Aufrufe führen früher oder später zu
Abstürzen. Der Weg ist deshalb immer derselbe: Der Beobachter-Thread legt einen
parameterlosen Aufruf in die Warteschlange (:meth:`QMetaObject.invokeMethod` mit
``QueuedConnection``), und der GUI-Thread arbeitet ihn in seiner Ereignisschleife
ab. Die Brücke dazwischen ist :class:`_Bruecke`.

**Der Slot muss parameterlos sein.** Müssten Argumente durch die Warteschlange
wandern, ließen sich deren Typen registrieren — eine häufige und schwer zu
findende Fehlerquelle. Deshalb trägt das Signal „heute angefordert" bewusst
keine Daten: Es sagt nur *dass* etwas passiert ist.

**Der Start der Anwendung wird nie verzögert.** ``pynput`` und ``Quartz`` werden
erst geladen, wenn :meth:`HotkeyDienst.setze` aufgerufen wird — nicht beim Import
dieses Moduls. Wann das geschieht, entscheidet der Aufrufer: sinnvoll ist der
Moment, in dem die Oberfläche steht (nach ``QApplication`` und dem ersten
Fenster), nicht der Programmstart. Der Import dieses Moduls startet nichts.

**Einschränkungen, die man kennen sollte:**

* Unter Wayland gibt es keine globalen Kürzel — siehe :meth:`HotkeyDienst.setze`.
* Unter macOS verändert die Wahltaste (Option/Alt) das Zeichen, das aus einer
  Taste wird: ``Alt+T`` erzeugt „†". Der Quartz-Weg liest zwar die Merkmale des
  Ereignisses aus und ist davon nicht betroffen, empfehlenswert bleiben auf macOS
  aber Kürzel mit ``Ctrl`` (⌘) und ``Shift``.
"""

from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass

from PySide6.QtCore import QMetaObject, QObject, Qt, Slot

from zeiterfassung.domain.fehler import DomaenenFehler

__all__ = [
    "GRUND_FEHLER",
    "GRUND_KEINE_BERECHTIGUNG",
    "GRUND_OK",
    "GRUND_UNGUELTIG",
    "GRUND_WAYLAND",
    "HotkeyDienst",
    "HotkeyStatus",
    "PynputHotkey",
    "QuartzHotkey",
    "backend_fuer",
    "pruefe_sequenz",
    "zu_pynput",
    "zu_quartz",
]

_LOG = logging.getLogger(__name__)

#: Gründe, warum ein Kürzel nicht arbeitet — die Oberfläche entscheidet danach,
#: ob sie nur eine Zeile anzeigt oder eine Anleitung.
GRUND_OK = "ok"
GRUND_KEINE_BERECHTIGUNG = "keine_berechtigung"
GRUND_WAYLAND = "wayland"
GRUND_UNGUELTIG = "ungueltig"
GRUND_FEHLER = "fehler"

#: Die Zusatztasten in der Schreibweise von Qt und ihre Entsprechung bei pynput.
MODIFIKATOREN = {
    "ctrl": "<ctrl>",
    "control": "<ctrl>",
    "strg": "<ctrl>",
    "cmd": "<cmd>",
    "command": "<cmd>",
    "meta": "<cmd>",
    "super": "<cmd>",
    "win": "<cmd>",
    "alt": "<alt>",
    "option": "<alt>",
    "shift": "<shift>",
    "umschalt": "<shift>",
}

#: Tasten, die es bei pynput auf allen Systemen gibt.
_TASTEN_UEBERALL = {
    "esc": "esc",
    "escape": "esc",
    "return": "enter",
    "enter": "enter",
    "tab": "tab",
    "space": "space",
    "leertaste": "space",
    "backspace": "backspace",
    "delete": "delete",
    "del": "delete",
    "home": "home",
    "end": "end",
    "pageup": "page_up",
    "pagedown": "page_down",
    "pgup": "page_up",
    "pgdn": "page_down",
    "pgdown": "page_down",
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
}

#: Tasten, die pynput nur unter X11 und Windows kennt. Unter macOS würde
#: ``<insert>`` beim Anlegen des Listeners scheitern — deshalb werden sie dort
#: gar nicht erst angeboten, sondern als unbekannte Taste gemeldet.
_TASTEN_NUR_X11_UND_WINDOWS = {
    "insert": "insert",
    "ins": "insert",
    "einfg": "insert",
    "print": "print_screen",
    "printscreen": "print_screen",
    "druck": "print_screen",
    "pause": "pause",
    "menu": "menu",
    "numlock": "num_lock",
    "scrolllock": "scroll_lock",
}


def _tasten_tabelle() -> dict[str, str]:
    """Die Sondertasten der laufenden Plattform, dazu F1 bis F20."""
    tabelle = dict(_TASTEN_UEBERALL)
    if sys.platform != "darwin":
        tabelle.update(_TASTEN_NUR_X11_UND_WINDOWS)
    tabelle.update({f"f{nummer}": f"f{nummer}" for nummer in range(1, 21)})
    return tabelle


_TASTEN = _tasten_tabelle()


@dataclass(frozen=True, slots=True)
class HotkeyStatus:
    """Ergebnis des letzten Versuchs, ein globales Kürzel zu setzen."""

    #: Ob das Kürzel gerade tatsächlich arbeitet.
    aktiv: bool
    #: Deutscher Text für die Einstellungsseite.
    meldung: str
    #: ``"ok"``, ``"keine_berechtigung"``, ``"wayland"``, ``"ungueltig"`` oder
    #: ``"fehler"`` — danach richtet sich, was die Seite zusätzlich erklärt.
    grund: str


def zu_pynput(sequenz: str) -> str:
    """Übersetzt ein Qt-Tastenkürzel in die Schreibweise von pynput.

    ``"Ctrl+Alt+T"`` wird zu ``"<ctrl>+<alt>+t"``. Eine leere Angabe bedeutet
    „keine Belegung" und ergibt wieder eine leere Zeichenkette.

    Eine unbekannte Taste löst :class:`~zeiterfassung.domain.fehler.DomaenenFehler`
    aus. Das ist die bewusste Wahl gegenüber einer leeren Zeichenkette: ``""``
    heißt hier „nicht belegt", und ein unbrauchbares Kürzel darf nicht so
    aussehen wie gar keines.

    Die Funktion ist rein: kein Qt, kein pynput, kein Dateisystem — deshalb lässt
    sie sich ohne Bildschirm und ohne Tastatur prüfen.
    """
    if not sequenz or not sequenz.strip():
        return ""

    teile: list[str] = []
    for roh in sequenz.split("+"):
        taste = roh.strip().lower()
        if not taste:
            # Etwa bei „Ctrl++": Das Pluszeichen trennt selbst, ein leeres Glied
            # ist immer ein Tippfehler.
            raise DomaenenFehler(
                f"Die Tastenkombination „{sequenz}“ ist unvollständig. "
                "Bitte eine Taste und mindestens eine Zusatztaste angeben."
            )
        if taste in MODIFIKATOREN:
            teile.append(MODIFIKATOREN[taste])
        elif taste in _TASTEN:
            teile.append(f"<{_TASTEN[taste]}>")
        elif len(taste) == 1:
            # Einzelne Zeichen — Buchstaben, Ziffern, Satzzeichen — nimmt pynput
            # unverändert entgegen.
            teile.append(taste)
        else:
            raise DomaenenFehler(f"Unbekannte Taste „{roh.strip()}“.")

    return "+".join(teile)


def pruefe_sequenz(sequenz: str) -> str | None:
    """Prüft ein Kürzel und gibt bei Untauglichkeit einen Hinweis zurück.

    ``None`` heißt „in Ordnung". Die leere Angabe wird hier **abgelehnt**: Sie
    bedeutet beim Setzen „dieses Kürzel löschen" und wird dort behandelt, bevor
    geprüft wird — als Eingabe in ein Eingabefeld ist sie dagegen ein Fehler.

    Ein globales Kürzel ohne Zusatztaste wird abgelehnt: Ein einzelnes ``T``
    würde jedes Tippen in jedem Programm abfangen und die Tastatur unbenutzbar
    machen. Zwei normale Tasten zusammen sind ebenso wenig sinnvoll.
    """
    if not sequenz or not sequenz.strip():
        return "Bitte eine Tastenkombination angeben."

    teile = [roh.strip().lower() for roh in sequenz.split("+")]
    if any(not teil for teil in teile):
        return (
            f"Die Tastenkombination „{sequenz}“ ist unvollständig. "
            "Bitte eine Taste und mindestens eine Zusatztaste angeben."
        )

    try:
        zu_pynput(sequenz)
    except DomaenenFehler as fehler:
        return str(fehler)

    zusatztasten = [teil for teil in teile if teil in MODIFIKATOREN]
    normale = [teil for teil in teile if teil not in MODIFIKATOREN]

    if not normale:
        return (
            "Die Kombination braucht eine normale Taste — "
            "Zusatztasten allein lösen nichts aus."
        )
    if len(normale) > 1:
        return (
            "Bitte nur eine Taste zusammen mit den Zusatztasten angeben "
            f"(angegeben waren {len(normale)})."
        )
    if not zusatztasten:
        return (
            "Ein globales Kürzel braucht mindestens eine Zusatztaste "
            "(Ctrl, Alt, Shift oder Meta) — sonst würde jedes Tippen auslösen."
        )
    return None


class _Bruecke(QObject):
    """Lebt im GUI-Thread und wird aus dem Listener-Thread angesprochen.

    Der Listener-Thread darf nichts anfassen, was Qt gehört. Er darf aber einen
    Aufruf in die Warteschlange legen — genau das tut :meth:`ausgeloest`. Qt
    führt ihn danach im Thread dieses Objekts aus, also im GUI-Thread, wo das
    Signal gefahrlos ausgesendet werden darf.

    Der Slot ist parameterlos (siehe Modul-Docstring). Das ``@Slot()`` ist nicht
    Zierde: Ohne die Anmeldung bei Qt findet :meth:`QMetaObject.invokeMethod` den
    Namen nicht.
    """

    def __init__(self, bus, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._bus = bus

    @Slot()
    def ausgeloest(self) -> None:
        """Sendet „heute angefordert" — läuft im GUI-Thread."""
        self._bus.heute_angefordert.emit()


class HotkeyDienst(QObject):
    """Verwaltet das globale Tastenkürzel.

    Das Objekt gehört in den GUI-Thread (die Brücke darin ebenso). Ein Aufruf von
    :meth:`setze` aus einem anderen Thread wäre falsch.
    """

    def __init__(self, bus, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._bus = bus
        # Als Kind des Dienstes: Die Brücke lebt damit im selben Thread wie er,
        # nämlich im GUI-Thread, und überlebt keine Sekunde länger als nötig.
        self._bruecke = _Bruecke(bus, self)
        self._backend = None
        self._status = HotkeyStatus(
            aktiv=False,
            meldung="Noch kein globales Tastenkürzel gesetzt.",
            grund=GRUND_OK,
        )

    @property
    def status(self) -> HotkeyStatus:
        """Was zuletzt beim Setzen herauskam."""
        return self._status

    def setze(self, sequenz: str) -> HotkeyStatus:
        """Richtet ein Kürzel ein oder nimmt es zurück.

        ``""`` bedeutet „keine Belegung": Ein vorhandener Listener wird gestoppt,
        das Kürzel ist danach frei. Jeder andere Wert wird geprüft, bevor etwas
        gestartet wird — der Aufruf kehrt in jedem Fall sofort zurück, ohne auf
        eine Taste zu warten.
        """
        self._stoppe_listener()

        if not sequenz or not sequenz.strip():
            self._status = HotkeyStatus(
                aktiv=False,
                meldung="Kein globales Tastenkürzel belegt.",
                grund=GRUND_OK,
            )
            return self._status

        # Wayland zuerst: pynput spricht dort nur X11 und wird still ignoriert.
        # Ein Kürzel vorzutäuschen, das nie auslöst, wäre schlimmer als eine
        # ehrliche Absage.
        if _ist_wayland():
            self._status = HotkeyStatus(
                aktiv=False,
                meldung=(
                    "Unter Wayland lassen sich globale Tastenkürzel nicht abfangen — "
                    "die Sitzung gibt Tastendrücke nicht an die Anwendung weiter. "
                    "Das Kürzel arbeitet deshalb nicht; über das Menü ist „Heute“ "
                    "weiterhin erreichbar."
                ),
                grund=GRUND_WAYLAND,
            )
            return self._status

        meldung = pruefe_sequenz(sequenz)
        if meldung is not None:
            self._status = HotkeyStatus(aktiv=False, meldung=meldung, grund=GRUND_UNGUELTIG)
            return self._status

        if not _bedienungshilfen_erteilt():
            self._status = HotkeyStatus(
                aktiv=False,
                meldung=(
                    "macOS hat der Anwendung die Bedienungshilfen nicht erlaubt, "
                    "deshalb kommen Tastendrücke gar nicht erst an. Freigeben unter "
                    "„Systemeinstellungen → Datenschutz & Sicherheit → "
                    "Bedienungshilfen“ und die Anwendung dort einschalten."
                ),
                grund=GRUND_KEINE_BERECHTIGUNG,
            )
            return self._status

        self._backend = backend_fuer()
        try:
            meldung = self._backend.starte(sequenz, self._aus_dem_listener)
        except Exception as fehler:  # noqa: BLE001 — je System wirft etwas anderes
            _LOG.warning("Globales Tastenkürzel %s ließ sich nicht setzen: %s", sequenz, fehler)
            meldung = f"Das Tastenkürzel „{sequenz}“ ließ sich nicht einrichten: {fehler}"

        if meldung:
            self._backend = None
            self._status = HotkeyStatus(aktiv=False, meldung=meldung, grund=GRUND_FEHLER)
            return self._status

        self._status = HotkeyStatus(
            aktiv=True,
            meldung=f"Globales Tastenkürzel: {sequenz}",
            grund=GRUND_OK,
        )
        return self._status

    def beenden(self) -> None:
        """Stoppt den Listener.

        Muss beim Beenden der Anwendung aufgerufen werden: Der Thread von pynput
        läuft sonst weiter, greift danach auf Qt-Objekte zu, die es nicht mehr
        gibt, und reißt den Prozess beim Beenden mit.
        """
        hatte_beobachter = self._backend is not None
        self._stoppe_listener()
        if hatte_beobachter:
            self._status = HotkeyStatus(
                aktiv=False,
                meldung="Das globale Tastenkürzel ist beendet.",
                grund=GRUND_OK,
            )

    # -- Innereien ------------------------------------------------------------

    def _aus_dem_listener(self) -> None:
        """Läuft im Thread von pynput — hier darf **nur** die Warteschlange ran.

        Kein Signal, kein Widget, kein direkter Methodenaufruf auf einem
        Qt-Objekt: Alles davon wäre ein Zugriff aus dem falschen Thread. Der
        parameterlose Aufruf wird abgelegt und im GUI-Thread ausgeführt.
        """
        QMetaObject.invokeMethod(
            self._bruecke, "ausgeloest", Qt.ConnectionType.QueuedConnection
        )

    def _stoppe_listener(self) -> None:
        """Beendet den Beobachter, gleich welcher Art er ist."""
        backend, self._backend = self._backend, None
        if backend is None:
            return
        try:
            backend.stoppe()
        except Exception as fehler:  # noqa: BLE001 — beim Beenden nicht mehr wichtig
            _LOG.debug("Der Tastatur-Beobachter ließ sich nicht stoppen: %s", fehler)


def _kombinationen(kombination: str) -> tuple[str, ...]:
    """Die Varianten, die bei pynput angemeldet werden.

    Auf allen Systemen außer macOS ist das genau eine. Unter macOS kommt eine
    zweite dazu, weil Qt und pynput dieselben Wörter verschieden meinen: In Qt
    ist ``Ctrl`` die Befehlstaste ⌘ und ``Meta`` die Steuerungstaste ⌃, während
    pynput mit ``<ctrl>`` die Steuerungstaste und mit ``<cmd>`` die Befehlstaste
    meint. Welche der beiden der Nutzer im Aufnahmefeld gedrückt hat, ist an der
    gespeicherten Zeichenkette allein nicht mehr zu erkennen.

    Beide Schreibweisen zu belegen löst das ohne Rätselraten: Der Nutzer drückt
    die Kombination, die er eingestellt hat, und sie löst aus. Ein Fehlgriff
    kostet nichts weiter — hier hängt nur „Fenster nach vorn und heutigen Tag
    zeigen" daran.
    """
    if sys.platform != "darwin":
        return (kombination,)

    if "<ctrl>" in kombination:
        return (kombination, kombination.replace("<ctrl>", "<cmd>", 1))
    if "<cmd>" in kombination:
        return (kombination, kombination.replace("<cmd>", "<ctrl>", 1))
    return (kombination,)


def _ist_wayland() -> bool:
    """Ob die Sitzung Wayland ist.

    ``pynput`` spricht unter Linux ausschließlich X11. Unter Wayland nimmt es
    Tastendrücke deshalb gar nicht erst wahr — ohne Fehlermeldung. Das lässt sich
    nur an der Umgebungsvariablen erkennen.
    """
    return os.environ.get("XDG_SESSION_TYPE", "").strip().lower() == "wayland"


def _bedienungshilfen_erteilt() -> bool:
    """Ob macOS der Anwendung Bedienungshilfen erlaubt.

    Fehlt die Freigabe, wirft das Anlegen des Listeners **keinen** Fehler — er
    läuft einfach, ohne je etwas zu empfangen. Ohne diese Prüfung bekäme der
    Nutzer ein Kürzel gemeldet, das stumm nichts tut.

    Lässt sich die Frage nicht beantworten (anderes System, fehlende
    Abhängigkeit), gilt sie als erlaubt: Eine fehlende Prüfung darf die Funktion
    nicht blockieren.
    """
    if sys.platform != "darwin":
        return True
    try:
        from ApplicationServices import AXIsProcessTrusted
    except Exception as fehler:  # noqa: BLE001 — Import darf auf nichts stören
        _LOG.debug("Bedienungshilfen lassen sich nicht prüfen: %s", fehler)
        return True
    try:
        return bool(AXIsProcessTrusted())
    except Exception as fehler:  # noqa: BLE001
        _LOG.debug("AXIsProcessTrusted meldete einen Fehler: %s", fehler)
        return True


# -- macOS: eigener Ereignis-Beobachter ----------------------------------------
#
# Warum ein zweiter Weg neben pynput?
#
# 1. pynput verwirft **injizierte** Ereignisse: ``GlobalHotKeys._on_press`` beginnt
#    mit ``if not injected``. Ein Kürzel lässt sich damit grundsätzlich nicht
#    automatisch prüfen — und ob es mit einer echten Taste auslöst, bleibt bis zum
#    Handgriff am Gerät offen.
# 2. Auf macOS verändert die Wahltaste das Zeichen: ``Alt+T`` ergibt ``†``. Eine
#    Kombination mit Alt kann deshalb ausbleiben.
#
# Ein unmittelbarer Beobachter über ``Quartz`` liest die Modifikatortasten aus den
# Merkmalen des Ereignisses statt aus eigenen Tastendrücken und kennt beide Probleme
# nicht. ``pyobjc`` ist ohnehin schon als Abhängigkeit von pynput vorhanden.

#: Merkmale eines Tastaturereignisses. In Qt bedeutet „Ctrl" auf macOS die
#: Befehlstaste — deshalb steht hier CMD für Ctrl.
QUARTZ_SHIFT = 1 << 17
QUARTZ_CTRL = 1 << 18
QUARTZ_ALT = 1 << 19
QUARTZ_CMD = 1 << 20

#: Tastencodes eines Macs. Die Belegung ist hardwarenah und vom Tastaturlayout
#: unabhängig — hier stehen die Codes der US-Belegung, die auch deutsche Tastaturen
#: für diese Tasten verwenden.
_QUARTZ_TASTEN: dict[str, int] = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19,
    "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26, "8": 28, "0": 29, "o": 31,
    "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46,
    "return": 36, "enter": 36, "tab": 48, "space": 49, "backspace": 51,
    "escape": 53, "esc": 53, "delete": 117,
    "left": 123, "right": 124, "down": 125, "up": 126,
    "home": 115, "end": 119, "pageup": 116, "pagedown": 121,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97,
    "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
}

#: Qt-Schreibweise der Zusatztasten auf die Merkmale von macOS.
_QUARTZ_MODIFIKATOREN: dict[str, int] = {
    "ctrl": QUARTZ_CMD,
    "control": QUARTZ_CMD,
    "meta": QUARTZ_CTRL,
    "cmd": QUARTZ_CMD,
    "command": QUARTZ_CMD,
    "alt": QUARTZ_ALT,
    "option": QUARTZ_ALT,
    "shift": QUARTZ_SHIFT,
}


def zu_quartz(sequenz: str) -> tuple[int, int] | None:
    """Rechnet ein Qt-Tastenkürzel in Tastencode und Merkmale für macOS um.

    Gibt ``None`` zurück, wenn die Angabe unbrauchbar ist — dann wird gar kein
    Beobachter angelegt, statt einen, der nie auslöst.
    """
    if not sequenz or not sequenz.strip():
        return None

    teile = [teil.strip().lower() for teil in sequenz.split("+") if teil.strip()]
    if not teile:
        return None

    merkmale = 0
    taste: str | None = None
    for teil in teile:
        if teil in _QUARTZ_MODIFIKATOREN:
            merkmale |= _QUARTZ_MODIFIKATOREN[teil]
        elif taste is None and teil in _QUARTZ_TASTEN:
            taste = teil
        else:
            return None

    if taste is None:
        return None
    # Eine Zusatztaste allein löst nichts aus.
    if not merkmale:
        return None

    return (_QUARTZ_TASTEN[taste], merkmale)


class QuartzHotkey:
    """Beobachtet Tastatureingaben über den Ereignisdienst von macOS."""

    def __init__(self) -> None:
        self._tap = None
        self._loop = None
        self._thread = None
        self._ausgeloest = None
        self._merkmale = 0
        self._keycode = -1

    @property
    def laeuft(self) -> bool:
        return self._tap is not None

    def starte(self, sequenz: str, ausgeloest) -> str | None:
        """Legt den Beobachter an. Gibt eine Meldung zurück, wenn es nicht geht."""
        umgerechnet = zu_quartz(sequenz)
        if umgerechnet is None:
            return f"Das Tastenkürzel „{sequenz}“ lässt sich auf diesem System nicht einrichten."
        self._keycode, self._merkmale = umgerechnet
        self._ausgeloest = ausgeloest

        try:
            import Quartz
        except ImportError:
            return "Der Tastaturdienst von macOS ist nicht verfügbar (pyobjc fehlt)."

        tap = Quartz.CGEventTapCreate(
            Quartz.kCGSessionEventTap,
            Quartz.kCGHeadInsertEventTap,
            # Nur beobachten, nicht unterdrücken: Das Kürzel soll andere Programme
            # nicht daran hindern, dieselbe Taste zu empfangen.
            Quartz.kCGEventTapOptionListenOnly,
            Quartz.CGEventMaskBit(Quartz.kCGEventKeyDown),
            self._bei_ereignis,
            None,
        )
        if tap is None:
            return (
                "macOS hat den Zugriff auf Tastatureingaben nicht erlaubt. "
                "Freigeben unter „Systemeinstellungen → Datenschutz & Sicherheit → "
                "Bedienungshilfen“."
            )

        from threading import Thread

        def laufen() -> None:
            quelle = Quartz.CFMachPortCreateRunLoopSource(None, tap, 0)
            self._loop = Quartz.CFRunLoopGetCurrent()
            Quartz.CFRunLoopAddSource(self._loop, quelle, Quartz.kCFRunLoopCommonModes)
            Quartz.CGEventTapEnable(tap, True)
            Quartz.CFRunLoopRun()

        self._tap = tap
        self._thread = Thread(target=laufen, daemon=True, name="HotkeyBeobachter")
        self._thread.start()
        return None

    def stoppe(self) -> None:
        """Beendet den Beobachter und den zugehörigen Thread."""
        tap, self._tap = self._tap, None
        loop, self._loop = self._loop, None
        if loop is not None:
            try:
                import Quartz

                Quartz.CFRunLoopStop(loop)
            except Exception as fehler:  # noqa: BLE001 — beim Beenden nicht mehr wichtig
                _LOG.debug("Der Beobachter ließ sich nicht anhalten: %s", fehler)
        if tap is not None:
            try:
                import Quartz

                Quartz.CGEventTapEnable(tap, False)
            except Exception as fehler:  # noqa: BLE001
                _LOG.debug("Der Beobachter ließ sich nicht abschalten: %s", fehler)
        self._thread = None
        self._ausgeloest = None

    def _bei_ereignis(self, proxy, typ, ereignis, refcon):
        """Läuft im Thread des Beobachters — hier darf nichts mit Qt geschehen."""
        try:
            import Quartz

            if typ == Quartz.kCGEventKeyDown:
                merkmale = Quartz.CGEventGetFlags(ereignis)
                code = Quartz.CGEventGetIntegerValueField(
                    ereignis, Quartz.kCGKeyboardEventKeycode
                )
                # Die Merkmale enthalten mehr als die gedrückten Zusatztasten;
                # deshalb wird auf die gesuchten geprüft statt auf Gleichheit.
                if code == self._keycode and (merkmale & self._merkmale) == self._merkmale:
                    if self._ausgeloest is not None:
                        self._ausgeloest()
        except Exception as fehler:  # noqa: BLE001 — ein Fehler darf den Beobachter nicht beenden
            _LOG.debug("Fehler beim Auswerten des Tastenereignisses: %s", fehler)
        # Das Ereignis unverändert weiterreichen.
        return ereignis


class PynputHotkey:
    """Beobachtet Tastatureingaben über pynput — für Windows und Linux."""

    def __init__(self) -> None:
        self._listener = None

    @property
    def laeuft(self) -> bool:
        return self._listener is not None

    def starte(self, sequenz: str, ausgeloest) -> str | None:
        from pynput import keyboard

        kombination = zu_pynput(sequenz)
        if not kombination:
            return f"Das Tastenkürzel „{sequenz}“ lässt sich auf diesem System nicht einrichten."

        try:
            belegungen = {variante: ausgeloest for variante in _kombinationen(kombination)}
            listener = keyboard.GlobalHotKeys(belegungen)
            try:
                listener.daemon = True
            except (AttributeError, RuntimeError):  # pragma: no cover — andere Fassungen
                pass
            listener.start()
        except Exception as fehler:  # noqa: BLE001 — pynput wirft je System anderes
            return f"Das Tastenkürzel ließ sich nicht einrichten: {fehler}"

        self._listener = listener
        return None

    def stoppe(self) -> None:
        listener, self._listener = self._listener, None
        if listener is None:
            return
        try:
            listener.stop()
        except Exception as fehler:  # noqa: BLE001
            _LOG.debug("Der Tastatur-Listener ließ sich nicht stoppen: %s", fehler)


def backend_fuer(plattform: str | None = None):
    """Wählt die Umsetzung für das jeweilige System.

    Auf macOS kommt der eigene Beobachter zum Einsatz, auf allen anderen Systemen
    pynput.
    """
    gewaehlt = sys.platform if plattform is None else plattform
    if gewaehlt == "darwin":
        return QuartzHotkey()
    return PynputHotkey()
