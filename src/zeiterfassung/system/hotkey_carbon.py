"""Globales Tastenkürzel unter macOS — über Carbon, ohne Sonderfreigabe.

**Warum nicht mehr der Ereignis-Beobachter.** Der bisherige Weg
(:class:`~zeiterfassung.system.hotkey.QuartzHotkey`) hört mit einem *Event Tap*
**alle** Tastendrücke des Systems mit und sucht die eine Kombination heraus. Das
ist mächtig — und genau deshalb verlangt macOS dafür die Freigabe unter
„Datenschutz & Sicherheit → Bedienungshilfen".

Diese Freigabe hängt an der Signatur der Anwendung. Sie übersteht einen Neubau
nur, wenn die Signatur stabil ist; sonst zeigt sie auf eine ältere Fassung, und
die neue bekommt **keine** Tastendrücke mehr — ohne Fehlermeldung und ohne neue
Nachfrage. Gemessen: Aus dem Terminal gestartet meldet ``AXIsProcessTrusted``
``True`` (die Freigabe des Terminals wird mitbenutzt), aus dem Bündel heraus
``False``. Genau das war der gemeldete Fehler: Das Kürzel arbeitet bei
``uv run zeiterfassung``, nicht aber in der installierten Anwendung.

**Der andere Weg.** ``RegisterEventHotKey`` meldet nicht „alle Tastendrücke",
sondern **eine bestimmte Kombination** an. Das System ruft dann von sich aus
zurück. Was man nicht sieht, darf man nicht sehen — dafür braucht es keine
Freigabe. Gemessen: Die Anmeldung liefert Status 0 und ein gültiges Handle, auch
wenn ``AXIsProcessTrusted`` ``False`` ist.

**Die Namensfalle.** Qt und macOS benutzen dieselben Wörter für verschiedene
Tasten. In Qt ist ``Ctrl`` die Befehlstaste ⌘ und ``Meta`` die Steuerungstaste ⌃;
in Carbon heißt die Befehlstaste ``cmdKey`` und die Steuerungstaste
``controlKey``. Wörtlich übersetzt würde ``Ctrl+Alt+T`` zu ⌃⌥T statt zu ⌘⌥T —
und löste nicht aus, obwohl das Kürzel als eingerichtet gemeldet wurde. Die
Umrechnung folgt deshalb **Qt**, nicht dem Wörterbuch.

**Warum ctypes und nicht pyobjc.** ``RegisterEventHotKey`` steckt in *HIToolbox*,
und ``import Carbon`` gibt es im installierten pyobjc nicht (gemessen). Die
Bibliothek wird deshalb unmittelbar geladen — sie gehört zum System und ist auf
jedem Mac vorhanden.

Der Rückruf läuft über die Ereignisschleife des Haupt-Threads, also dort, wo auch
Qt läuft. Die Übergabe an Qt geschieht trotzdem über die Warteschlange
(:class:`~zeiterfassung.system.hotkey._Bruecke`) — dieselbe Regel wie beim
pynput-Weg, damit die Thread-Grenze an einer einzigen Stelle dokumentiert ist.
"""

from __future__ import annotations

import ctypes
import logging

__all__ = [
    "BIBLIOTHEK",
    "CarbonHotkey",
    "TASTE_BEFEHL",
    "TASTE_STEUERUNG",
    "TASTE_UMSCHALT",
    "TASTE_WAHL",
    "lade_bibliothek",
    "modifikatoren",
    "tastencode",
    "zu_carbon",
]

_LOG = logging.getLogger(__name__)

#: Die Carbon-Anbindung des Systems. Nicht über pyobjc erreichbar — dort gibt es
#: kein ``Carbon``-Modul —, deshalb unmittelbar geladen.
BIBLIOTHEK = (
    "/System/Library/Frameworks/Carbon.framework/Versions/A/Frameworks/"
    "HIToolbox.framework/HIToolbox"
)

#: Die Zusatztasten in der Schreibweise von Carbon.
TASTE_BEFEHL = 0x0100  # cmdKey — in Qt heißt diese Taste „Ctrl"
TASTE_UMSCHALT = 0x0200  # shiftKey — „Shift"
TASTE_WAHL = 0x0800  # optionKey — „Alt"
TASTE_STEUERUNG = 0x1000  # controlKey — in Qt heißt diese Taste „Meta"

#: Vier-Zeichen-Kennung, unter der sich die Anwendung anmeldet. Der Wert ist
#: beliebig, aber er sollte nicht der einer anderen Anwendung sein.
KENNUNG = 0x5A457266  # „ZErf"

#: ``kEventClassKeyboard`` aus CarbonEvents.h.
KLASSE_TASTATUR = 0x6B657962  # „keyb"

#: ``kEventHotKeyPressed`` — **nicht** 1. Die Werte des Aufzählungstyps lauten
#: der Reihe nach: ``kEventRawKeyDown`` 1, ``kEventRawKeyRepeat`` 2,
#: ``kEventRawKeyUp`` 3, ``kEventRawKeyModifiersChanged`` 4,
#: ``kEventHotKeyPressed`` **5**, ``kEventHotKeyReleased`` 6.
#:
#: Mit der 1 wurde der Rückruf für **rohe** Tastendrücke angemeldet — eine
#: Ereignisart aus der Zeit vor Cocoa, die eine Qt-Anwendung nie erhält. Die
#: Anmeldung des Kürzels gelang dabei trotzdem und meldete „eingerichtet",
#: während der Rückruf nie kam. Eine selbst gebaute Prüfung, die ein Ereignis
#: der Art 1 in die Warteschlange legt, fand den Rückruf dann auch — sie prüfte
#: damit sich selbst und nicht den Weg.
ART_HOTKEY_GEDRUECKT = 5

#: Tastencodes eines Macs. Die Belegung ist hardwarenah und damit vom
#: Tastaturlayout unabhängig — hier stehen die Codes der US-Belegung, die auch
#: deutsche Tastaturen für diese Tasten verwenden.
_TASTEN: dict[str, int] = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8,
    "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
    "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26,
    "8": 28, "0": 29, "o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38,
    "k": 40, "n": 45, "m": 46,
    # Satzzeichen. Sie stehen hier, weil das Aufnahmefeld sie zulässt: Ohne
    # Eintrag ließe sich `Ctrl+Alt+.` zwar einstellen, aber nicht anmelden — und
    # die Meldung spräche dann von einem anderen Programm, was in die Irre führt.
    "-": 27, "=": 24, "[": 33, "]": 30, "\\": 42, ";": 41, "'": 39,
    ",": 43, ".": 47, "/": 44, "`": 50,
    "return": 36, "enter": 36, "eingabe": 36,
    "tab": 48, "tabulator": 48,
    "space": 49, "leertaste": 49,
    "backspace": 51, "rücktaste": 51,
    "escape": 53, "esc": 53,
    "delete": 117, "del": 117, "entf": 117,
    "home": 115, "pos1": 115, "end": 119, "ende": 119,
    "pageup": 116, "pgup": 116, "pagedown": 121, "pgdn": 121, "pgdown": 121,
    "left": 123, "links": 123, "right": 124, "rechts": 124,
    "down": 125, "unten": 125, "up": 126, "oben": 126,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97,
    "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
    "f13": 105, "f14": 107, "f15": 113, "f16": 106, "f17": 64,
    "f18": 79, "f19": 80, "f20": 90,
}

#: Qt-Schreibweise auf die Merkmale von Carbon — **nach Qt gemeint**, nicht nach
#: dem Wörterbuch. Siehe die Namensfalle im Modul-Docstring.
#:
#: ``strg`` steht bewusst bei ``ctrl``: Die Namen kommen aus derselben Tabelle
#: wie beim pynput-Weg (:data:`zeiterfassung.system.hotkey.MODIFIKATOREN`), und
#: dort sind sie schon immer dasselbe Wort. Ein Auseinanderlaufen der beiden
#: Tabellen wäre die schlimmere Falle als eine ungenaue Übersetzung — in der
#: Oberfläche entstehen die Kürzel ohnehin im Aufnahmefeld, das Qts Schreibweise
#: liefert.
_MODIFIKATOREN: dict[str, int] = {
    "ctrl": TASTE_BEFEHL,
    "control": TASTE_BEFEHL,
    "cmd": TASTE_BEFEHL,
    "command": TASTE_BEFEHL,
    "befehl": TASTE_BEFEHL,
    "strg": TASTE_BEFEHL,
    "meta": TASTE_STEUERUNG,
    "steuerung": TASTE_STEUERUNG,
    "alt": TASTE_WAHL,
    "option": TASTE_WAHL,
    "wahl": TASTE_WAHL,
    "shift": TASTE_UMSCHALT,
    "umschalt": TASTE_UMSCHALT,
}


def tastencode(taste: str) -> int | None:
    """Der Tastencode einer Taste, oder ``None`` bei unbekannter Taste.

    ``None`` und nicht irgendein Wert: Ein Kürzel, das auf eine andere Taste
    gelegt wurde als die eingestellte, wäre schwer zu finden — es löst ja aus,
    nur die falsche.
    """
    return _TASTEN.get(taste.strip().lower())


def modifikatoren(namen) -> int:
    """Verodert die Zusatztasten zu einem Merkmalswert für Carbon."""
    merkmale = 0
    for name in namen:
        merkmale |= _MODIFIKATOREN.get(name.strip().lower(), 0)
    return merkmale


def _zerlege(sequenz: str) -> list[str]:
    """Zerlegt ein Kürzel in seine Glieder, in beiden Schreibweisen.

    Qt liefert zwei Formen: ``"Ctrl+Alt+T"`` aus dem Aufnahmefeld und
    ``"<Control><Alt>T"``, wie ``QKeySequence.toString()`` sie schreibt. Beide
    müssen hier ankommen — sonst ließe sich ein gespeichertes Kürzel nach dem
    Neustart nicht mehr einrichten.
    """
    text = sequenz.strip()
    while "<" in text and ">" in text:
        anfang = text.index("<")
        ende = text.index(">", anfang)
        text = f"{text[:anfang]}{text[anfang + 1:ende]}+{text[ende + 1:]}"
    return [teil.strip().lower() for teil in text.split("+") if teil.strip()]


def zu_carbon(sequenz: str) -> tuple[int, int] | None:
    """Rechnet ein Qt-Tastenkürzel in Tastencode und Merkmale um.

    Gibt ``None`` zurück, wenn nichts Brauchbares dabei herauskommt. Eine
    Prüfung auf „mindestens eine Zusatztaste" findet hier **nicht** statt: Das
    tut :func:`~zeiterfassung.system.hotkey.pruefe_sequenz` an der Oberfläche,
    samt Begründung für den Nutzer. Diese Funktion rechnet nur um.
    """
    teile = _zerlege(sequenz)
    if not teile:
        return None

    merkmale = 0
    taste: str | None = None
    for teil in teile:
        if teil in _MODIFIKATOREN:
            merkmale |= _MODIFIKATOREN[teil]
        elif taste is None and tastencode(teil) is not None:
            taste = teil
        else:
            return None

    if taste is None:
        return None

    code = tastencode(taste)
    if code is None:  # pragma: no cover — oben bereits ausgeschlossen
        return None
    return (code, merkmale)


# -- Die Anbindung an Carbon ---------------------------------------------------


class _HotkeyKennung(ctypes.Structure):
    """``EventHotKeyID`` — Signatur und Nummer der Anmeldung."""

    _fields_ = [("signatur", ctypes.c_uint32), ("nummer", ctypes.c_uint32)]


class _Ereignisart(ctypes.Structure):
    """``EventTypeSpec`` — auf welche Ereignisse der Rückruf hört."""

    _fields_ = [("klasse", ctypes.c_uint32), ("art", ctypes.c_uint32)]


#: ``OSStatus (*)(EventHandlerCallRef, EventRef, void*)``
_RUECKRUF = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)

_geladen: ctypes.CDLL | None = None
_versucht = False


def lade_bibliothek() -> ctypes.CDLL | None:
    """Lädt HIToolbox und richtet die Aufrufsignaturen ein.

    Das Ergebnis wird gemerkt: Ein zweiter Aufruf soll nicht erneut laden. Gibt
    ``None`` zurück, wenn die Bibliothek fehlt — dann bleibt die Anwendung ohne
    globales Kürzel benutzbar.
    """
    global _geladen, _versucht
    if _versucht:
        return _geladen
    _versucht = True

    try:
        bibliothek = ctypes.cdll.LoadLibrary(BIBLIOTHEK)
    except OSError as fehler:
        _LOG.warning("Der Tastaturdienst von macOS ließ sich nicht laden: %s", fehler)
        return None

    _richte_ein(bibliothek)
    _geladen = bibliothek
    return bibliothek


def ziel_ermitteln(bibliothek):
    """Das Ereignisziel, an dem das Kürzel angemeldet wird.

    ``GetEventDispatcherTarget()`` — dasselbe Ziel, das die verbreitete
    macOS-Bibliothek für denselben Zweck benutzt (sindresorhus/KeyboardShortcuts).

    **Der Zielwechsel war nicht die Fehlerursache.** Ich hatte ihn eine Zeit lang
    dafür gehalten, weil mit ``GetApplicationEventTarget()`` dieselben Symptome
    auftraten — Anmeldung gelingt, Rückruf kommt nie. Die trat aber nur deshalb
    auf, weil der Rückruf für die falsche **Ereignisart** angemeldet war (siehe
    :data:`ART_HOTKEY_GEDRUECKT`). Mit eingespiegelten Tastendrücken ist der
    Unterschied zwischen den beiden Zielen nachweislich belanglos; für einen
    physischen Tastendruck ist er nicht geprüft. Es bleibt bei diesem Ziel, weil
    es das der Referenz ist — nicht wegen einer belegten Überlegenheit.
    """
    bibliothek.GetEventDispatcherTarget.restype = ctypes.c_void_p
    bibliothek.GetEventDispatcherTarget.argtypes = []
    return bibliothek.GetEventDispatcherTarget()


def _richte_ein(bibliothek) -> None:
    """Setzt Rückgabe- und Argumenttypen.

    Ohne das hält ctypes Zeiger für ganze Zahlen und schneidet sie auf 32 Bit
    ab — auf Apple Silicon zeigt der Zeiger danach ins Leere.
    """
    bibliothek.GetApplicationEventTarget.restype = ctypes.c_void_p
    bibliothek.GetApplicationEventTarget.argtypes = []

    bibliothek.InstallEventHandler.restype = ctypes.c_int32
    bibliothek.InstallEventHandler.argtypes = [
        ctypes.c_void_p,
        _RUECKRUF,
        ctypes.c_uint32,
        ctypes.POINTER(_Ereignisart),
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]

    bibliothek.RemoveEventHandler.restype = ctypes.c_int32
    bibliothek.RemoveEventHandler.argtypes = [ctypes.c_void_p]

    bibliothek.RegisterEventHotKey.restype = ctypes.c_int32
    bibliothek.RegisterEventHotKey.argtypes = [
        ctypes.c_uint32,
        ctypes.c_uint32,
        _HotkeyKennung,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_void_p),
    ]

    bibliothek.UnregisterEventHotKey.restype = ctypes.c_int32
    bibliothek.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]


class CarbonHotkey:
    """Meldet eine Tastenkombination beim System an.

    Kein Beobachter, kein Thread: Das System ruft den Rückruf selbst auf, und
    zwar im Haupt-Thread. ``stoppe`` meldet die Kombination wieder ab — tut es
    das nicht, bliebe sie bis zum Ende des Programms belegt und ließe sich auch
    nach dem Ändern des Kürzels nicht neu vergeben.
    """

    #: Läuft die Nummerierung mehrerer Anmeldungen auseinander, verwechselt das
    #: System sie. Deshalb wird je Anmeldung hochgezählt.
    _naechste_nummer = 1

    def __init__(self) -> None:
        self._bibliothek = None
        self._ref = None
        self._handler_ref = None
        self._rueckruf = None
        self._ausgeloest = None
        self._nummer = 0

    @property
    def laeuft(self) -> bool:
        return bool(self._ref)

    def starte(self, sequenz: str, ausgeloest) -> str | None:
        """Meldet die Kombination an. Gibt eine Meldung zurück, wenn es nicht geht."""
        umgerechnet = zu_carbon(sequenz)
        if umgerechnet is None:
            return f"Das Tastenkürzel „{sequenz}“ lässt sich auf diesem System nicht einrichten."

        bibliothek = lade_bibliothek()
        if bibliothek is None:
            return "Der Tastaturdienst von macOS ist nicht verfügbar."

        code, merkmale = umgerechnet
        self._bibliothek = bibliothek
        self._ausgeloest = ausgeloest

        # Die Art des Rückrufs muss am Leben bleiben, solange Carbon ihn kennt:
        # Wird das Objekt eingesammelt, zeigt die Anmeldung auf freigegebenen
        # Speicher, und der nächste Tastendruck beendet das Programm.
        self._rueckruf = _RUECKRUF(self._bei_hotkey)

        ziel = ziel_ermitteln(bibliothek)
        if not ziel:
            return "Der Tastaturdienst von macOS ist nicht verfügbar."

        # Erst der Rückruf, dann die Anmeldung: Umgekehrt bliebe eine Anmeldung
        # zurück, wenn der Rückruf abgelehnt wird.
        art = _Ereignisart(KLASSE_TASTATUR, ART_HOTKEY_GEDRUECKT)
        handler_ref = ctypes.c_void_p()
        status = bibliothek.InstallEventHandler(
            ziel, self._rueckruf, 1, ctypes.byref(art), None, ctypes.byref(handler_ref)
        )
        if status != 0:
            self._zuruecksetzen()
            return (
                f"Der Tastaturdienst hat den Rückruf nicht angenommen "
                f"(Fehler {status})."
            )
        self._handler_ref = handler_ref

        self._nummer = CarbonHotkey._naechste_nummer
        CarbonHotkey._naechste_nummer += 1
        kennung = _HotkeyKennung(KENNUNG, self._nummer)

        ref = ctypes.c_void_p()
        status = bibliothek.RegisterEventHotKey(
            code, merkmale, kennung, ziel, 0, ctypes.byref(ref)
        )
        if status != 0:
            self._zuruecksetzen()
            return (
                f"Das Tastenkürzel „{sequenz}“ ließ sich nicht anmelden "
                f"(Fehler {status}). Meist ist es schon von einem anderen "
                "Programm belegt — bitte eine andere Kombination wählen."
            )
        self._ref = ref
        _LOG.info(
            "Tastenkürzel bei macOS angemeldet: Code %d, Merkmale 0x%04X", code, merkmale
        )
        return None

    def stoppe(self) -> None:
        """Meldet die Kombination wieder ab.

        **Die Reihenfolge ist wichtig.** Carbon hält einen Zeiger auf den
        Rückruf, bis ``RemoveEventHandler`` ihn entfernt. Wird das Objekt vorher
        fallengelassen, zeigt der Zeiger auf freigegebenen Speicher — und der
        nächste Tastendruck beendet das Programm. Deshalb erst abmelden, dann
        verwerfen.
        """
        bibliothek, self._bibliothek = self._bibliothek, None
        ref, self._ref = self._ref, None
        handler_ref, self._handler_ref = self._handler_ref, None
        self._ausgeloest = None

        if bibliothek is None:
            self._rueckruf = None
            return
        try:
            if ref:
                bibliothek.UnregisterEventHotKey(ref)
            if handler_ref:
                bibliothek.RemoveEventHandler(handler_ref)
        except Exception as fehler:  # noqa: BLE001 — beim Beenden nicht mehr wichtig
            _LOG.debug("Die Abmeldung des Tastenkürzels misslang: %s", fehler)

        # Erst jetzt: Carbon kennt den Rückruf nicht mehr.
        self._rueckruf = None

    # -- Innereien ------------------------------------------------------------

    def _zuruecksetzen(self) -> None:
        """Räumt nach einem misslungenen Versuch auf."""
        ref, self._handler_ref = self._handler_ref, None
        if self._bibliothek is not None and ref:
            try:
                self._bibliothek.RemoveEventHandler(ref)
            except Exception as fehler:  # noqa: BLE001
                _LOG.debug("Der Rückruf ließ sich nicht entfernen: %s", fehler)
        self._bibliothek = None
        self._ausgeloest = None
        self._rueckruf = None

    def _bei_hotkey(self, aufruf, ereignis, nutzerdaten) -> int:
        """Der Rückruf von Carbon.

        Er läuft im Haupt-Thread, weil der Rückruf am Anwendungsziel hängt und
        die Ereignisschleife dort läuft. Trotzdem wird hier nichts mit Qt
        gemacht: Der Aufruf landet in der Warteschlange, genau wie beim
        pynput-Weg. Ein Fehler darf den Rückruf nicht beenden — Carbon würde ihn
        sonst abmelden und das Kürzel wäre still tot.
        """
        try:
            if self._ausgeloest is not None:
                self._ausgeloest()
        except Exception as fehler:  # noqa: BLE001
            _LOG.debug("Das Tastenkürzel löste einen Fehler aus: %s", fehler)
        return 0  # noErr
